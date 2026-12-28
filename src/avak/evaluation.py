"""Karar günlüğünden kanıt üretir: ``specs/requirements.yaml``'da adı geçen metrikler.

torch, OpenCV ya da görüntü gerekmez; kayıttaki sayılar yeter. Girdiler:

- kayıt (JSONL, .gz olabilir): kare başına telemetri, ışık istatistiği, tespitler, süre ve
  model kimliği. ``violations`` ve ``action`` alanları hiçbir karede yoksa AVAK'ın monitörü
  ile durum makinesi burada koşturulup doldurulur (kendi dedektörünü denemek için).
- etiketler (isteğe bağlı): verilmezse etiket isteyen kanıtlar yazılmaz, UNDEVELOPED kalır.

Bu modül hüküm vermez; ölçütleri ``assurance_case.py`` uygular. Robustness ve sürüm
karşılaştırması burada ÖLÇÜLMEZ: ilki görüntü, ikincisi ikinci bir modelin kaydını ister.
"""

from __future__ import annotations

import gzip
import random
import statistics
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from avak.assurance.assurance_case import Specs
from avak.assurance.evidence import Evidence
from avak.assurance.invariant_checker import InvariantChecker
from avak.assurance.odd_monitor import ImageStats, OddMonitor
from avak.assurance.reference_checker import Verdict, expected_states, expected_violations
from avak.decision.state_machine import StateMachine
from avak.inference.pipeline import Detection, IntegrityError, sha256_file, verify_weights
from avak.runner import starts_new_segment
from avak.schemas import Bound, MlmdSpec, OddSpec

IOU_MATCH = 0.5
COVERAGE_BINS, MIN_FRAMES_PER_BIN = 10, 30
GENERATED_CASES = 5000
Box = tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat, str]     # x1, y1, x2, y2, sınıf


# --- Dosya biçimi -------------------------------------------------------------

class _Row(BaseModel):
    """Kayıttaki fazladan alanlar (ör. ``odd_state``) yok sayılır."""

    model_config = ConfigDict(frozen=True)


class _Telemetry(_Row):
    altitude_agl_m: FiniteFloat
    ground_speed_m_s: FiniteFloat


class _Violation(_Row):
    level: str
    parameter: str
    cls_name: str | None


class Record(_Row):
    ts: FiniteFloat                     # saniye
    frame: str
    telemetry: _Telemetry
    image_stats: ImageStats
    detections: tuple[Detection, ...]
    latency_ms: FiniteFloat
    model_id: str = Field(pattern=r"@sha256:[0-9a-f]{64}$")
    violations: tuple[_Violation, ...] | None = None
    action: Literal["NORMAL", "HOLD"] | None = None

    @property
    def model_sha256(self) -> str:
        return self.model_id.rpartition("@sha256:")[2]

    @property
    def verdicts(self) -> set[Verdict]:
        return {(v.level, v.parameter, v.cls_name) for v in self.violations or ()}


class _Labels(_Row):
    frame: str
    boxes: tuple[Box, ...]


def _lines(path: Path) -> list[str]:
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    return [line for line in raw.decode("utf-8").splitlines() if line.strip()]


def _parse(path: Path, model: type[Any]) -> list[Any]:
    out = []
    for n, line in enumerate(_lines(path), 1):
        try:
            out.append(model.model_validate_json(line))
        except ValueError as exc:
            raise ValueError(f"{path.name}, line {n}: {exc}") from exc
    if not out:
        raise ValueError(f"{path.name} is empty")
    return out


def split_segments(records: Iterable[Record]) -> list[list[Record]]:
    """Canlı döngüyle aynı kural: zaman boşluğunda yeni uçuş kesiti başlar."""
    segments: list[list[Record]] = []
    previous: float | None = None
    for r in records:
        if starts_new_segment(previous, r.ts):
            segments.append([])
        segments[-1].append(r)
        previous = r.ts
    return segments


def load_recording(path: Path, odd: OddSpec, mlmd: MlmdSpec) -> list[Record]:
    records: list[Record] = _parse(path, Record)
    decided = {(r.violations is not None, r.action is not None) for r in records}
    if decided == {(True, True)}:
        return records
    if decided != {(False, False)}:
        raise ValueError(f"{path.name}: give 'violations' and 'action' in every record or in none")
    return _decide(records, odd, mlmd)


def _decide(records: list[Record], odd: OddSpec, mlmd: MlmdSpec) -> list[Record]:
    """Kararsız kayda AVAK'ın monitörünü ve durum makinesini uygular."""
    checker, monitor = InvariantChecker(mlmd), OddMonitor(odd)
    out: list[Record] = []
    for segment in split_segments(records):
        machine = StateMachine(odd.operational_envelope)
        for r in segment:
            found = monitor.check(r.telemetry.altitude_agl_m, r.telemetry.ground_speed_m_s,
                                  r.image_stats, checker.filter(r.detections)[0])
            out.append(r.model_copy(update={
                "violations": tuple(_Violation(level=v.level, parameter=v.parameter,
                                               cls_name=v.cls_name) for v in found),
                "action": machine.update(r.ts, bool(found))}))
    return out


def load_labels(path: Path, records: Sequence[Record]) -> list[tuple[Box, ...]]:
    """Etiketleri kayıtla aynı sırada döndürür; bir karenin etiketi yoksa hata verir."""
    rows: list[_Labels] = _parse(path, _Labels)
    by_frame = {row.frame: row.boxes for row in rows}
    if len(by_frame) != len(rows):
        raise ValueError(f"{path.name}: a frame is labelled twice")
    missing = [r.frame for r in records if r.frame not in by_frame]
    if missing:
        raise ValueError(f"{path.name}: no labels for {len(missing)} frames, e.g. {missing[0]}")
    return [by_frame[r.frame] for r in records]


# --- Ölçümler: her biri (örnek sayıları, metrikler) döndürür --------------------

Measurement = tuple[dict[str, int], dict[str, float]]


def _covered(values: Iterable[float], bound: Bound, name: str) -> float:
    low, high = bound.range
    if high is None:
        raise ValueError(f"ODD range of {name} has no upper limit; coverage is undefined")
    counts = Counter(min(int((v - low) / (high - low) * COVERAGE_BINS), COVERAGE_BINS - 1)
                     for v in values if low <= v <= high)
    return sum(n >= MIN_FRAMES_PER_BIN for n in counts.values()) / COVERAGE_BINS


def odd_coverage(records: Sequence[Record], odd: OddSpec) -> Measurement:
    p = odd.system_parameters
    return {"frames": len(records)}, {
        "altitude_bins_covered": _covered(
            (r.telemetry.altitude_agl_m for r in records), p.altitude_agl_m, "altitude"),
        "ground_speed_bins_covered": _covered(
            (r.telemetry.ground_speed_m_s for r in records), p.ground_speed_m_s, "ground speed"),
        "brightness_bins_covered": _covered(
            (r.image_stats.brightness_mean for r in records),
            p.lighting.brightness_mean, "brightness"),
    }


def _iou(a: Box, d: Detection) -> float:
    w = min(a[2], d.x2) - max(a[0], d.x1)
    h = min(a[3], d.y2) - max(a[1], d.y1)
    if w <= 0 or h <= 0:
        return 0.0
    union = ((a[2] - a[0]) * (a[3] - a[1]) + (d.x2 - d.x1) * (d.y2 - d.y1) - w * h)
    return float(w * h / union)


def _true_positives(labels: Sequence[Box], detections: Sequence[Detection]) -> int:
    """Güveni yüksek tespit önce seçer; her etiket en çok bir kez eşleşir."""
    free = list(labels)
    hits = 0
    for d in sorted(detections, key=lambda d: -d.confidence):
        best = max((b for b in free if b[4] == d.cls_name),
                   key=lambda b: _iou(b, d), default=None)
        if best is not None and _iou(best, d) >= IOU_MATCH:
            free.remove(best)
            hits += 1
    return hits


def detector_performance(
    records: Sequence[Record], labels: Sequence[tuple[Box, ...]], odd: OddSpec, mlmd: MlmdSpec
) -> Measurement:
    """Yalnız ODD içinde: sistem sınırları tutan kareler, irtifa bandı tutan sınıflar.

    Sınıfın asgari güveni burada uygulanmaz; o monitörün kuralıdır, tespitin tanımı değil.
    """
    checker = InvariantChecker(mlmd)
    n_labels = n_detections = hits = 0
    for r, boxes in zip(records, labels, strict=True):
        altitude = r.telemetry.altitude_agl_m
        if expected_violations(odd, altitude, r.telemetry.ground_speed_m_s, r.image_stats, ()):
            continue

        def inside(cls_name: str, altitude: float = altitude) -> bool:
            rule = odd.class_parameters.get(cls_name)
            return rule is None or rule.altitude_agl_m.contains(altitude)

        wanted = [b for b in boxes if inside(b[4])]
        found = [d for d in checker.filter(r.detections)[0] if inside(d.cls_name)]
        n_labels += len(wanted)
        n_detections += len(found)
        hits += _true_positives(wanted, found)
    return {"labelled_objects": n_labels, "detections": n_detections}, {
        "recall": hits / n_labels if n_labels else 0.0,
        "precision": hits / n_detections if n_detections else 0.0,
    }


def detector_latency(records: Sequence[Record]) -> Measurement:
    return {"frames": len(records)}, {
        "median_latency_ms": statistics.median(r.latency_ms for r in records)}


def _near(rng: random.Random, limits: tuple[float, float | None], spread: float) -> float:
    """Aralığın sınırlarında ve çevresinde değer: hataların saklandığı yer orası."""
    edges = [x for x in limits if x is not None]
    return rng.choice(edges) + rng.choice([0.0, 0.0, rng.uniform(-spread, spread)])


def monitor_rules(records: Sequence[Record], odd: OddSpec, mlmd: MlmdSpec) -> Measurement:
    """Monitör ile ikinci denetçi: kayıttaki kareler + sınırlara yığılmış üretilmiş durumlar."""
    checker, monitor = InvariantChecker(mlmd), OddMonitor(odd)

    def verdicts(alt: float, speed: float, stats: ImageStats,
                 detections: tuple[Detection, ...]) -> set[Verdict]:
        return {(v.level, v.parameter, v.cls_name)
                for v in monitor.check(alt, speed, stats, detections)}

    wrong = 0
    for r in records:
        args = (r.telemetry.altitude_agl_m, r.telemetry.ground_speed_m_s,
                r.image_stats, checker.filter(r.detections)[0])
        want = expected_violations(odd, *args)
        wrong += not (r.verdicts == want == verdicts(*args))

    rng = random.Random(0)
    p = odd.system_parameters
    classes = sorted(odd.class_parameters)
    for _ in range(GENERATED_CASES):
        bands = [p.altitude_agl_m, *(odd.class_parameters[c].altitude_agl_m for c in classes)]
        detections = tuple(
            Detection(0, 0, 9, 9, _near(rng, (odd.class_parameters[c].min_confidence, None), 0.2), c)
            for c in rng.choices(classes, k=rng.randint(0, 4) if classes else 0))
        args = (_near(rng, rng.choice(bands).range, 5.0),
                _near(rng, p.ground_speed_m_s.range, 5.0),
                ImageStats(_near(rng, p.lighting.brightness_mean.range, 20.0),
                           _near(rng, p.lighting.contrast_std.range, 20.0)),
                detections)
        wrong += verdicts(*args) != expected_violations(odd, *args)
    return ({"recorded_frames": len(records), "generated_cases": GENERATED_CASES},
            {"disagreements": wrong})


def monitor_vs_labels(
    records: Sequence[Record], labels: Sequence[tuple[Box, ...]], odd: OddSpec
) -> Measurement:
    """Sınıf-irtifa alarmı (kare, sınıf) çiftleri; doğrusu aynı kuralın etiketlere uygulanışı."""
    truth: set[tuple[int, str]] = set()
    alarms: set[tuple[int, str]] = set()
    for i, (r, boxes) in enumerate(zip(records, labels, strict=True)):
        for cls_name in {b[4] for b in boxes} & odd.class_parameters.keys():
            band = odd.class_parameters[cls_name].altitude_agl_m
            if not band.contains(r.telemetry.altitude_agl_m):
                truth.add((i, cls_name))
        alarms |= {(i, c) for level, parameter, c in r.verdicts
                   if (level, parameter) == ("class", "altitude_agl_m") and c is not None}
    right = len(truth & alarms)
    return {"true_alarm_situations": len(truth), "alarms": len(alarms)}, {
        "alarm_recall": right / len(truth) if truth else 0.0,
        "alarm_precision": right / len(alarms) if alarms else 0.0,
    }


def _excursions(length: int) -> list[list[bool]]:
    """Bir kesite enjekte edilecek ihlal desenleri (True = ODD dışı kare)."""
    patterns = [[True] * k for k in range(1, 9)]
    patterns += [[True] * k + [False] + [True] * k for k in (2, 3)]    # tek iyi kare sayacı sıfırlar
    return [[False] + p + [False] * (length - len(p) - 1)
            for p in patterns if len(p) < length]


def hold_transition(records: Sequence[Record], odd: OddSpec) -> Measurement:
    """Kayıttaki durumlar + aynı zaman damgalarına enjekte edilmiş irtifa ihlalleri."""
    limit = odd.operational_envelope.max_consecutive_seconds_outside_odd
    p = odd.system_parameters
    inside = [_middle(b) for b in (p.altitude_agl_m, p.ground_speed_m_s,
                                   p.lighting.brightness_mean, p.lighting.contrast_std)]
    outside = p.altitude_agl_m.range[0] - 1.0
    monitor = OddMonitor(odd)
    wrong = excursions = 0
    for segment in split_segments(records):
        ts = [r.ts for r in segment]
        want = expected_states(ts, [bool(r.violations) for r in segment], limit)
        wrong += sum(r.action != state for r, state in zip(segment, want, strict=True))
        for pattern in _excursions(len(segment)):
            machine = StateMachine(odd.operational_envelope)
            got = [machine.update(t, bool(monitor.check(
                       outside if bad else inside[0], inside[1], ImageStats(inside[2], inside[3]))))
                   for t, bad in zip(ts, pattern, strict=True)]
            want = expected_states(ts, pattern, limit)
            wrong += sum(a != b for a, b in zip(got, want, strict=True))
            excursions += 1
    return ({"recorded_frames": len(records), "injected_excursions": excursions},
            {"wrong_states": wrong})


def _middle(bound: Bound) -> float:
    low, high = bound.range
    return low + 1.0 if high is None else (low + high) / 2


def model_integrity(records: Sequence[Record], mlmd: MlmdSpec) -> Measurement:
    """Bütünlük kapısı küçük geçici dosyalarla sınanır: ağırlıklar depoda yok."""
    original = bytes(range(256)) * 64
    flipped = bytearray(original)
    flipped[len(flipped) // 2] ^= 1
    tampered = [bytes(flipped), original[:-1], original + b"\0", b""]

    def accepted(content: bytes) -> bool:
        path.write_bytes(content)
        try:
            verify_weights(path, digest)
        except IntegrityError:
            return False
        return True

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "model.pt"
        path.write_bytes(original)
        digest = f"sha256:{sha256_file(path)}"
        refused = 0 if accepted(original) else 1
        passed = sum(map(accepted, tampered))
    declared = mlmd.model.weights_hash.removeprefix("sha256:")
    return (
        {"tampered_files": len(tampered), "intact_files": 1, "records": len(records)},
        {"tampered_files_accepted": passed, "intact_files_refused": refused,
         "records_from_other_model": sum(r.model_sha256 != declared for r in records)},
    )


# --- Hepsi bir arada ------------------------------------------------------------

@dataclass(frozen=True)
class HoldSummary:
    """Kaç kesit HOLD'a ulaştı; asgari güven kuralı olmasaydı kaçı ulaşırdı."""

    segments: int
    hold: int
    hold_without_confidence_rule: int


def summarize_hold(records: Sequence[Record], odd: OddSpec) -> HoldSummary:
    limit = odd.operational_envelope.max_consecutive_seconds_outside_odd
    segments = split_segments(records)
    without = sum(
        "HOLD" in expected_states(
            [r.ts for r in s],
            [any(parameter != "min_confidence" for _, parameter, _ in r.verdicts) for r in s],
            limit)
        for s in segments)
    return HoldSummary(
        len(segments), sum(any(r.action == "HOLD" for r in s) for s in segments), without)


def evaluate(
    specs: Specs, spec_dir: Path, recording: Path, ground_truth: Path | None
) -> tuple[list[Evidence], HoldSummary]:
    """Kaydı ölçer. Girdi özetleri okunan dosyalardan, model özeti kayıttan alınır.

    Bu yüzden spec'te yazan veri ya da model başkaysa kanıt STALE olur, sessizce geçmez.
    """
    odd, mlmd = specs.odd, specs.mlmd
    records = load_recording(recording, odd, mlmd)
    used = {
        "odd": sha256_file(spec_dir / "ODD.yaml"),
        "mlmd": sha256_file(spec_dir / "MLMD.yaml"),
        "model": Counter(r.model_sha256 for r in records).most_common(1)[0][0],
        "recording": sha256_file(recording),
    }
    measurements: dict[str, Callable[[], Measurement]] = {
        "odd_coverage": lambda: odd_coverage(records, odd),
        "detector_latency": lambda: detector_latency(records),
        "monitor_rules": lambda: monitor_rules(records, odd, mlmd),
        "hold_transition": lambda: hold_transition(records, odd),
        "model_integrity": lambda: model_integrity(records, mlmd),
    }
    if ground_truth is not None:
        labels = load_labels(ground_truth, records)
        used["ground_truth"] = sha256_file(ground_truth)
        measurements["detector_performance"] = (
            lambda: detector_performance(records, labels, odd, mlmd))
        measurements["monitor_vs_labels"] = lambda: monitor_vs_labels(records, labels, odd)

    out = []
    for r in specs.requirements.values():
        if r.evidence in measurements:
            samples, metrics = measurements[r.evidence]()
            out.append(Evidence(
                evidence=r.evidence, produced_by="avak evaluate",
                inputs={role: used[role] for role in r.inputs if role in used},
                samples=samples, metrics=metrics))
    return out, summarize_hold(records, odd)
