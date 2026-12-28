"""Ölçümler doğru mu? Beklenen sayılar elle hesaplanmış küçük kayıtlardan gelir."""

from __future__ import annotations

import gzip
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from avak.assurance.assurance_case import build_case, load_specs
from avak.assurance.evidence import write_evidence
from avak.assurance.odd_monitor import OddMonitor
from avak.decision.state_machine import StateMachine
from avak.evaluation import (
    Record,
    detector_latency,
    detector_performance,
    evaluate,
    hold_transition,
    load_labels,
    load_recording,
    model_integrity,
    monitor_rules,
    monitor_vs_labels,
    odd_coverage,
)

SPECS = load_specs("specs")
ODD, MLMD = SPECS.odd, SPECS.mlmd
DEMO = Path("demo/recording.jsonl.gz")
LABELS = Path("demo/ground_truth.jsonl.gz")


def _raw(i: int, altitude: float = 20.0, **changes: Any) -> dict[str, Any]:
    return {
        "ts": i * 0.2, "frame": f"f{i}",
        "telemetry": {"altitude_agl_m": altitude, "ground_speed_m_s": 1.0},
        "image_stats": {"brightness_mean": 120.0, "contrast_std": 40.0},
        "detections": [], "latency_ms": 10.0,
        "model_id": f"m@{MLMD.model.weights_hash}", **changes}


def _det(x: float, cls_name: str = "Car", confidence: float = 0.9) -> dict[str, Any]:
    return {"x1": x, "y1": 0, "x2": x + 100, "y2": 100,
            "confidence": confidence, "cls_name": cls_name}


def _load(tmp_path: Path, rows: list[dict[str, Any]]) -> list[Record]:
    path = tmp_path / "recording.jsonl"
    path.write_text("\n".join(map(json.dumps, rows)))
    return load_recording(path, ODD, MLMD)


def test_detector_performance_by_hand(tmp_path: Path) -> None:
    records = _load(tmp_path, [
        # iki tespit aynı etiketin üstünde: yalnız biri doğru; 200'deki sınıf yanlış
        _raw(0, detections=[_det(0), _det(5), _det(200, "Truck")]),
        _raw(1, detections=[_det(51)]),                       # IoU 49/151: eşleşmez
        _raw(2, altitude=40.0, detections=[_det(0)]),         # sistem ODD'si dışında
        _raw(3, altitude=7.0, detections=[_det(0)]),          # Car bandı (10-30) dışında
    ])
    labels: Any = [((0, 0, 100, 100, "Car"), (200, 0, 300, 100, "Van")),
                   ((0, 0, 100, 100, "Car"),),
                   ((0, 0, 100, 100, "Car"),),
                   ((0, 0, 100, 100, "Car"), (0, 0, 50, 50, "Human"))]
    samples, metrics = detector_performance(records, labels, ODD, MLMD)
    assert samples == {"labelled_objects": 4, "detections": 4}
    assert metrics == {"recall": 1 / 4, "precision": 1 / 4}


def test_coverage_needs_thirty_frames_per_bin(tmp_path: Path) -> None:
    rows = [_raw(i, altitude=30.0) for i in range(30)]        # üst sınır son kutuya girer
    rows += [_raw(30 + i, altitude=6.0) for i in range(29)]   # 29 kare yetmez
    rows += [_raw(60 + i, altitude=31.0) for i in range(40)]  # ODD dışı sayılmaz
    _, metrics = odd_coverage(_load(tmp_path, rows), ODD)
    assert metrics["altitude_bins_covered"] == 0.1


def test_latency_is_the_median(tmp_path: Path) -> None:
    rows = [_raw(i, latency_ms=ms) for i, ms in enumerate([10.0, 20.0, 900.0])]
    assert detector_latency(_load(tmp_path, rows))[1] == {"median_latency_ms": 20.0}


def test_alarms_against_labels(tmp_path: Path) -> None:
    records = _load(tmp_path, [
        _raw(0, altitude=26.0, detections=[_det(0, "Human")]),    # doğru alarm
        _raw(1, altitude=26.0),                                   # kaçan insan
        _raw(2, altitude=26.0, detections=[_det(0, "Human")]),    # yanlış alarm
        _raw(3, altitude=20.0, detections=[_det(0, "Human", 0.3)]),   # yalnız güven ihlali
    ])
    human: Any = ((0, 0, 9, 9, "Human"),)
    samples, metrics = monitor_vs_labels(records, [human, human, (), human], ODD)
    assert samples == {"true_alarm_situations": 2, "alarms": 2}
    assert metrics == {"alarm_recall": 0.5, "alarm_precision": 0.5}


def test_missing_decisions_are_filled_in_per_segment(tmp_path: Path) -> None:
    rows = [_raw(i, altitude=40.0) for i in range(5)]
    rows += [_raw(100 + i, altitude=40.0) for i in range(2)]      # 19 s sonra: yeni kesit
    got = [r.action for r in _load(tmp_path, rows)]
    assert got == ["NORMAL", "NORMAL", "NORMAL", "HOLD", "HOLD", "NORMAL", "NORMAL"]


def test_partly_decided_recording_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="every record or in none"):
        _load(tmp_path, [_raw(0, violations=[], action="NORMAL"), _raw(1)])


def test_other_model_in_the_records_is_counted(tmp_path: Path) -> None:
    rows = [_raw(0), _raw(1, model_id="other@sha256:" + "0" * 64)]
    _, metrics = model_integrity(_load(tmp_path, rows), MLMD)
    assert metrics == {"tampered_files_accepted": 0, "intact_files_refused": 0,
                       "records_from_other_model": 1}


def test_broken_integrity_gate_is_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("avak.evaluation.verify_weights", lambda *_: None)
    assert model_integrity(_load(tmp_path, [_raw(0)]), MLMD)[1]["tampered_files_accepted"] == 4


def test_tampered_log_is_measured() -> None:
    """Kayıttaki tek bir silinmiş ihlal ve tek bir değişmiş durum görülür."""
    records = load_recording(DEMO, ODD, MLMD)
    i = next(i for i, r in enumerate(records) if r.violations)
    records[i] = records[i].model_copy(update={"violations": ()})
    assert monitor_rules(records, ODD, MLMD)[1] == {"disagreements": 1}
    records = load_recording(DEMO, ODD, MLMD)
    records[0] = records[0].model_copy(update={"action": "HOLD"})
    assert hold_transition(records, ODD)[1] == {"wrong_states": 1}


def test_broken_monitor_and_state_machine_are_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    records = load_recording(DEMO, ODD, MLMD)
    with monkeypatch.context() as m:
        m.setattr(OddMonitor, "check", lambda *_: ())
        assert monitor_rules(records, ODD, MLMD)[1]["disagreements"] >= 776    # kayıttaki ihlalli kareler
    monkeypatch.setattr(StateMachine, "update", lambda *_: "NORMAL")
    assert hold_transition(records, ODD)[1]["wrong_states"] > 0


def test_labels_must_cover_the_recording(tmp_path: Path) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text('{"frame": "f0", "boxes": []}\n')
    with pytest.raises(ValueError, match="no labels for 1 frames, e.g. f1"):
        load_labels(path, _load(tmp_path, [_raw(0), _raw(1)]))


def test_demo_recording_end_to_end(tmp_path: Path) -> None:
    evidence, hold = evaluate(SPECS, Path("specs"), DEMO, LABELS)
    assert (hold.segments, hold.hold, hold.hold_without_confidence_rule) == (47, 33, 3)
    for e in evidence:
        write_evidence(tmp_path, e)
    case = build_case(SPECS, tmp_path)
    assert {n.id: n.status for n in case.nodes if n.type == "Solution"} == {
        "Sn-COV": "UNSUPPORTED", "Sn-DET": "UNSUPPORTED", "Sn-PERF": "UNSUPPORTED",
        "Sn-ROB": "UNDEVELOPED", "Sn-ODD": "SUPPORTED", "Sn-ODD-ACC": "UNSUPPORTED",
        "Sn-HOLD": "SUPPORTED", "Sn-HASH": "SUPPORTED", "Sn-REG": "UNDEVELOPED",
        "Sn-CASE": "UNDEVELOPED"}


def test_without_labels_only_label_evidence_is_missing() -> None:
    names = {e.evidence for e in evaluate(SPECS, Path("specs"), DEMO, None)[0]}
    assert names == {"odd_coverage", "detector_latency", "monitor_rules", "hold_transition",
                     "model_integrity"}


def test_hashes_come_from_what_was_read(tmp_path: Path) -> None:
    """Başka kayıt ya da MLMD'de başka model: kanıt STALE olur."""
    other = tmp_path / "recording.jsonl.gz"
    lines = gzip.decompress(DEMO.read_bytes()).decode().splitlines()
    other.write_bytes(gzip.compress("\n".join(lines[:600]).encode(), mtime=0))
    specs = tmp_path / "specs"
    shutil.copytree("specs", specs)
    mlmd = specs / "MLMD.yaml"
    mlmd.write_text(mlmd.read_text().replace(MLMD.model.weights_hash, "sha256:" + "0" * 64))

    def stale(directory: Path, recording: Path) -> dict[str, tuple[str, ...]]:
        loaded = load_specs(directory)
        out = tmp_path / f"evidence-{directory.name}-{recording.name}"
        for e in evaluate(loaded, directory, recording, None)[0]:
            write_evidence(out, e)
        return {n.id: n.reasons for n in build_case(loaded, out).nodes if n.status == "STALE"}

    assert set(stale(Path("specs"), other)) == {"Sn-COV", "Sn-PERF", "Sn-ODD", "Sn-HOLD", "Sn-HASH"}
    assert stale(specs, DEMO) == {
        "Sn-PERF": ("measured with another model than the specs name",),
        "Sn-HASH": ("measured with another model than the specs name",)}
