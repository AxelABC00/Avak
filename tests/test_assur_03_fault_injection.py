"""REQ-ASSUR-03: bozulan kanıt tam olarak ilgili düğümü ve atalarını değiştirir.

Atalar burada elle yazılıdır: enjeksiyon modülünün beklentisi de böylece sınanır.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from avak.assurance import assurance_case, fault_injection
from avak.assurance.assurance_case import load_specs
from avak.assurance.fault_injection import FAULTS, Injection, inject_faults, to_evidence
from avak.cli import main

SPECS = load_specs("specs")
INJECTIONS = inject_faults(SPECS)
GOAL = {"Sn-COV": "G2", "Sn-DET": "G3", "Sn-PERF": "G3", "Sn-ROB": "G3", "Sn-ODD": "G4",
        "Sn-ODD-ACC": "G4", "Sn-HOLD": "G4", "Sn-HASH": "G5", "Sn-REG": "G5", "Sn-CASE": "G6"}
STATUS = {"failed metric": "UNSUPPORTED", "too few samples": "UNSUPPORTED",
          "missing file": "UNDEVELOPED", "wrong input hash": "STALE"}


def _changed(target: str, fault: str) -> list[dict[str, Any]]:
    return [dict(i.observed) for i in INJECTIONS if (i.target, i.fault) == (target, fault)]


def _with_ancestors(solutions: set[str], status: str) -> dict[str, str]:
    above = "UNDEVELOPED" if status == "UNDEVELOPED" else "UNSUPPORTED"
    parents = {GOAL[s] for s in solutions} | {"S1", "G1"}
    return dict.fromkeys(parents, above) | dict.fromkeys(solutions, status)


@pytest.mark.parametrize("fault", FAULTS)
@pytest.mark.parametrize("solution", GOAL)
def test_broken_file_changes_its_node_and_ancestors(solution: str, fault: str) -> None:
    results = _changed(solution, fault)
    assert results
    assert all(r == _with_ancestors({solution}, STATUS[fault]) for r in results)


@pytest.mark.parametrize("node", ["G1", "S1", *sorted(set(GOAL.values()))])
def test_goal_without_evidence(node: str) -> None:
    below = {s for s, g in GOAL.items() if node in (g, "S1", "G1")}
    assert _changed(node, "no evidence below") == [_with_ancestors(below, "UNDEVELOPED")]


def test_other_model_makes_only_model_evidence_stale() -> None:
    assert _changed("model", "changed config") == [_with_ancestors(
        {"Sn-DET", "Sn-PERF", "Sn-ROB", "Sn-ODD-ACC", "Sn-HASH", "Sn-REG"}, "STALE")]


def test_every_node_and_every_input_is_broken() -> None:
    nodes = {n.id for n in SPECS.case.nodes if n.type != "Context"}
    assert nodes == {*GOAL, *GOAL.values(), "S1", "G1"}
    inputs = {role for r in SPECS.requirements.values() for role in r.inputs}
    assert {i.target for i in INJECTIONS} == nodes | inputs
    evidence = to_evidence(SPECS, INJECTIONS)
    assert evidence.metrics == {"wrong_reactions": 0, "nodes_never_broken": 0}


@pytest.mark.parametrize("ignored", ["STALE", "UNDEVELOPED"])
def test_a_generator_that_ignores_a_status_is_measured(
    monkeypatch: pytest.MonkeyPatch, ignored: str
) -> None:
    real = assurance_case.combine
    monkeypatch.setattr(assurance_case, "combine",
                        lambda children: real([c for c in children if c != ignored] or ["SUPPORTED"]))
    assert to_evidence(SPECS, inject_faults(SPECS)).metrics["wrong_reactions"] > 0


def test_untested_node_is_counted() -> None:
    without: list[Injection] = [i for i in INJECTIONS if i.target != "Sn-HOLD"]
    assert to_evidence(SPECS, without).metrics["nodes_never_broken"] == 1


def test_demo_writes_the_published_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """docs/ altındaki resim ve tablo elle değişmiş ya da eski olamaz."""
    monkeypatch.setattr(sys, "argv", ["avak", "demo", "--out", str(tmp_path)])
    assert main() == 0
    out = capsys.readouterr().out
    assert "G1 is UNSUPPORTED" in out
    assert "HOLD: 33 of 47 recorded segments" in out
    for name in ("case.svg", "fault_injection_matrix.md"):
        assert (tmp_path / name).read_text() == (Path("docs") / name).read_text(), name


def test_markdown_shows_a_wrong_reaction() -> None:
    wrong = [Injection(i.target, i.fault, i.detail, i.expected, {}) if i.target == "Sn-DET" else i
             for i in INJECTIONS]
    assert "| Sn-DET | 0/2 | 0/1 | 0/1 | 0/5 |" in fault_injection.to_markdown(wrong)
