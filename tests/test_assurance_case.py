"""★B: düğüm durumları kanıttan doğru hesaplanıyor mu?

Beklenen değerler burada elle yazılıdır (üreteçten türetilmez).
"""

from __future__ import annotations

import json
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest

from avak.assurance.assurance_case import Status, build_case, combine, load_specs
from avak.assurance.evidence import write_evidence
from avak.assurance.fault_injection import passing_evidence
from avak.assurance.gsn_svg import render_svg
from avak.cli import main

SPECS = load_specs("specs")


@pytest.fixture
def green(tmp_path: Path) -> Path:
    """Her ölçütü tam sınırında sağlayan yapay kanıt (gerçek ölçüm DEĞİL)."""
    out = tmp_path / "evidence"
    for r in SPECS.requirements.values():
        write_evidence(out, passing_evidence(r, SPECS.hashes))
    return out


def _edit(directory: Path, name: str, **changes: Any) -> None:
    path = directory / f"{name}.json"
    data = json.loads(path.read_text())
    for key, value in changes.items():
        data[key] = {**data[key], **value} if isinstance(value, dict) else value
    path.write_text(json.dumps(data))


def _not_supported(directory: Path) -> dict[str, str | None]:
    return {n.id: n.status for n in build_case(SPECS, directory).nodes
            if n.status not in ("SUPPORTED", None)}


def test_green_evidence_supports_everything(green: Path) -> None:
    assert _not_supported(green) == {}


@pytest.mark.parametrize(
    ("changes", "solution", "parents"),
    [
        ({"metrics": {"recall": 0.4999}}, "UNSUPPORTED", "UNSUPPORTED"),
        ({"samples": {"labelled_objects": 999}}, "UNSUPPORTED", "UNSUPPORTED"),
        ({"samples": {}, "metrics": {"recall": float("nan")}}, "UNSUPPORTED", "UNSUPPORTED"),
        ({"status": "SUPPORTED"}, "UNSUPPORTED", "UNSUPPORTED"),      # kanıt hüküm veremez
        ({"evidence": "detector_latency"}, "UNSUPPORTED", "UNSUPPORTED"),
        ({"inputs": {"model": "0" * 64}}, "STALE", "UNSUPPORTED"),
        ({"inputs": {"odd": "0" * 64}}, "STALE", "UNSUPPORTED"),
        ({"tool_version": "0.0.0"}, "STALE", "UNSUPPORTED"),
    ],
)
def test_broken_detector_evidence(
    green: Path, changes: dict[str, Any], solution: str, parents: str
) -> None:
    _edit(green, "detector_performance", **changes)
    assert _not_supported(green) == {
        "Sn-DET": solution, "G3": parents, "S1": parents, "G1": parents}


def test_missing_file_is_undeveloped(green: Path) -> None:
    (green / "hold_transition.json").unlink()
    assert _not_supported(green) == dict.fromkeys(["Sn-HOLD", "G4", "S1", "G1"], "UNDEVELOPED")


@pytest.mark.parametrize("field", ["metrics", "samples", "inputs"])
def test_missing_entry_is_never_supported(green: Path, field: str) -> None:
    path = green / "detector_performance.json"
    data = json.loads(path.read_text())
    data[field].popitem()
    path.write_text(json.dumps(data))
    assert "Sn-DET" in _not_supported(green)


@pytest.mark.parametrize("content", [b"", b"[]", b"{broken", b"\xff\xfe"])
def test_unreadable_file_is_unsupported(green: Path, content: bytes) -> None:
    (green / "odd_coverage.json").write_bytes(content)
    assert _not_supported(green)["Sn-COV"] == "UNSUPPORTED"


def test_changed_odd_file_makes_dependent_evidence_stale(green: Path, tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    shutil.copytree("specs", specs)
    with (specs / "ODD.yaml").open("a") as f:
        f.write("# changed\n")
    stale = {n.id for n in build_case(load_specs(specs), green).nodes if n.status == "STALE"}
    assert stale == {"Sn-COV", "Sn-DET", "Sn-ROB", "Sn-ODD", "Sn-ODD-ACC", "Sn-HOLD", "Sn-REG"}


@pytest.mark.parametrize(
    ("children", "expected"),
    [
        (["SUPPORTED", "SUPPORTED"], "SUPPORTED"),
        (["SUPPORTED", "UNDEVELOPED"], "UNDEVELOPED"),
        (["UNDEVELOPED", "UNSUPPORTED"], "UNSUPPORTED"),
        (["SUPPORTED", "STALE"], "UNSUPPORTED"),
        ([], "UNDEVELOPED"),
    ],
)
def test_combine(children: list[Status], expected: Status) -> None:
    assert combine(children) == expected


def test_requirement_cannot_drop_out_of_the_argument(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    shutil.copytree("specs", specs)
    path = specs / "assurance_case.yaml"
    path.write_text("\n".join(
        line for line in path.read_text().splitlines() if "Sn-DET" not in line))
    with pytest.raises(ValueError, match="REQ-FUNC-01"):
        load_specs(specs)


def test_declared_files_exist() -> None:
    for r in SPECS.requirements.values():
        for name in r.implementation + r.tests:
            assert Path(name).is_file(), f"{r.id}: {name}"


def _run(monkeypatch: pytest.MonkeyPatch, *args: object) -> int:
    monkeypatch.setattr(sys, "argv", ["avak", "assurance-case", *map(str, args)])
    return main()


def test_cli_exit_codes_and_outputs(
    green: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svg, js = tmp_path / "case.svg", tmp_path / "case.json"
    args = ("--evidence", green, "--out", svg, "--json", js)
    assert _run(monkeypatch, *args) == 0

    (green / "odd_coverage.json").unlink()
    assert _run(monkeypatch, *args) == 1
    data = json.loads(js.read_text())
    assert data["status"] == "UNDEVELOPED"
    rows = {r["requirement"]: r["status"] for r in data["traceability"]}
    assert set(rows) == set(SPECS.requirements)
    assert [k for k, v in rows.items() if v != "SUPPORTED"] == ["REQ-DATA-01"]

    assert _run(monkeypatch, "--evidence", tmp_path / "none", "--out", svg) == 2
    assert _run(monkeypatch, *args, "--specs", tmp_path / "none") == 2


def test_svg_shows_every_node_and_status_as_text(green: Path) -> None:
    _edit(green, "detector_performance", metrics={"recall": 0.1})
    _edit(green, "monitor_rules", tool_version="0.0.0")
    (green / "robustness.json").unlink()
    case = build_case(SPECS, green)
    root = ET.fromstring(render_svg(case))
    texts = [e.text or "" for e in root.iter("{http://www.w3.org/2000/svg}text")]
    for node in case.nodes:
        assert any(t.split()[:1] == [node.id] for t in texts), node.id
    for status in ("SUPPORTED", "UNSUPPORTED", "STALE", "UNDEVELOPED"):
        drawn = sum(n.status == status for n in case.nodes)
        assert texts.count(status) == drawn + 1      # +1: gösterge
