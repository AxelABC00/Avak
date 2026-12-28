"""Assurance case üreteci (★B): argüman ağacı + kanıt dosyaları -> her düğümün durumu.

Durum hiçbir yerde saklanmaz, her seferinde hesaplanır:

- Solution: kanıt dosyası yoksa UNDEVELOPED; kanıtın girdileri ya da araç sürümü bugünkü
  yapılandırmayla uyuşmuyorsa STALE; dosya bozuksa, örnek azsa ya da ölçüt tutmuyorsa
  UNSUPPORTED; aksi hâlde SUPPORTED.
- Goal/Strategy: yalnızca çocuklarından (bkz. ``combine``).

Üreteç kanıta güvenmez: hangi girdilerin gerektiğini kanıt değil gereksinim söyler, beklenen
özetler de spec dosyalarından hesaplanır.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, TypeVar

import yaml
from pydantic import BaseModel

from avak import __version__
from avak.assurance.evidence import EvidenceError, read_evidence
from avak.inference.pipeline import sha256_file
from avak.schemas import (
    CaseNode,
    CaseSpec,
    DatasetsSpec,
    MlmdSpec,
    OddSpec,
    Requirement,
    RequirementsSpec,
)

Status = Literal["SUPPORTED", "UNSUPPORTED", "STALE", "UNDEVELOPED"]

_FILES = {
    "odd": "ODD.yaml",
    "mlmd": "MLMD.yaml",
    "requirements": "requirements.yaml",
    "case": "assurance_case.yaml",
    "datasets": "datasets.yaml",
}

_Model = TypeVar("_Model", bound=BaseModel)


@dataclass(frozen=True)
class Specs:
    """Bir spec dizininin tamamı + her girdi rolünün beklenen SHA-256 özeti."""

    odd: OddSpec
    mlmd: MlmdSpec
    requirements: dict[str, Requirement]
    datasets: DatasetsSpec
    case: CaseSpec
    hashes: dict[str, str]


def load_specs(directory: str | Path = "specs") -> Specs:
    """Spec dosyalarını yükler; birbirine uymuyorlarsa ValueError."""
    root = Path(directory)

    def load(role: str, model: type[_Model]) -> _Model:
        text = (root / _FILES[role]).read_text(encoding="utf-8")
        return model.model_validate(yaml.safe_load(text))

    mlmd = load("mlmd", MlmdSpec)
    datasets = load("datasets", DatasetsSpec)
    case = load("case", CaseSpec)
    requirements = {r.id: r for r in load("requirements", RequirementsSpec).requirements}

    hashes = {role: sha256_file(root / name) for role, name in _FILES.items()}
    hashes["model"] = mlmd.model.weights_hash.removeprefix("sha256:")
    clash = hashes.keys() & datasets.datasets.keys()
    if clash:
        raise ValueError(f"dataset names already in use: {sorted(clash)}")
    hashes |= {name: d.sha256 for name, d in datasets.datasets.items()}

    # Gereksinim <-> Solution birebir: argümandan sessizce düşen gereksinim hatadır.
    used = sorted(n.requirement for n in case.nodes if n.requirement is not None)
    if used != sorted(requirements):
        raise ValueError(
            "every requirement needs exactly one Solution node; "
            f"mismatch: {sorted(set(used) ^ set(requirements)) or 'a requirement is used twice'}"
        )
    for r in requirements.values():
        unknown = set(r.inputs) - hashes.keys()
        if unknown:
            raise ValueError(f"{r.id}: unknown inputs {sorted(unknown)}")
    return Specs(load("odd", OddSpec), mlmd, requirements, datasets, case, hashes)


@dataclass(frozen=True)
class NodeResult:
    id: str
    type: str
    parent: str | None
    text: str
    status: Status | None                 # Context düğümünün durumu yoktur
    reasons: tuple[str, ...] = ()         # neden SUPPORTED değil (ya da ölçülen değerler)
    requirement: str | None = None


@dataclass(frozen=True)
class CaseResult:
    nodes: tuple[NodeResult, ...]
    requirements: dict[str, Requirement]

    def __getitem__(self, node_id: str) -> NodeResult:
        return next(n for n in self.nodes if n.id == node_id)

    @property
    def top(self) -> NodeResult:
        return next(n for n in self.nodes if n.parent is None)

    def to_json(self) -> dict[str, Any]:
        """Makine okur çıktı; ``traceability`` gereksinim -> kod/test/durum tablosudur."""
        return {
            "tool_version": __version__,
            "top_goal": self.top.id,
            "status": self.top.status,
            "nodes": [asdict(n) for n in self.nodes],
            "traceability": [
                {
                    "requirement": r.id,
                    "text": r.text,
                    "implementation": r.implementation,
                    "tests": r.tests,
                    "evidence": f"{r.evidence}.json",
                    "node": n.id,
                    "status": n.status,
                }
                for n in self.nodes
                if n.requirement is not None
                for r in (self.requirements[n.requirement],)
            ],
        }


def judge(
    req: Requirement, evidence_dir: str | Path, hashes: dict[str, str]
) -> tuple[Status, tuple[str, ...]]:
    """Tek bir gereksinimin durumunu kanıt dosyasından hesaplar."""
    try:
        evidence = read_evidence(evidence_dir, req.evidence)
    except EvidenceError as exc:
        return "UNSUPPORTED", (str(exc),)
    if evidence is None:
        return "UNDEVELOPED", (f"no {req.evidence}.json",)

    stale = [f"measured with another {role} than the specs name" if role in evidence.inputs
             else f"evidence does not name its {role}"
             for role in req.inputs
             if evidence.inputs.get(role) != hashes[role]]
    if evidence.tool_version != __version__:
        stale.append(f"measured with avak {evidence.tool_version}, this is {__version__}")
    if stale:
        return "STALE", tuple(stale)

    problems: list[str] = []
    for name, minimum in req.min_samples.items():
        n = evidence.samples.get(name)
        if n is None or n < minimum:
            problems.append(f"{name}: {n if n is not None else 'missing'}, need {minimum}")
    for c in req.criteria:
        value = evidence.metrics.get(c.metric)
        if value is None:
            problems.append(f"{c.metric} is missing")
        elif not c.holds(value):
            problems.append(f"{c.metric} = {value:.4g}, need {c.op} {c.value:g}")
    if problems:
        return "UNSUPPORTED", tuple(problems)
    return "SUPPORTED", tuple(f"{c.metric} = {evidence.metrics[c.metric]:.4g}"
                              for c in req.criteria)


def combine(children: list[Status]) -> Status:
    """Ebeveynin durumu: en kötü çocuk kazanır.

    Bayat kanıt "desteklenmiyor" sayılır. Çocuğu olmayan hedef, kanıtsız bir iddiadır.
    """
    if any(s in ("UNSUPPORTED", "STALE") for s in children):
        return "UNSUPPORTED"
    if not children or "UNDEVELOPED" in children:
        return "UNDEVELOPED"
    return "SUPPORTED"


def _context_text(node: CaseNode, specs: Specs) -> str:
    if node.source == "odd":
        p = specs.odd.system_parameters
        alt, speed = p.altitude_agl_m.range, p.ground_speed_m_s.range
        return (f"ODD {specs.odd.odd_version}: altitude {alt[0]:g}-{alt[1]:g} m, "
                f"ground speed {speed[0]:g}-{speed[1]:g} m/s")
    if node.source == "model":
        digest = specs.hashes["model"]
        return f"Model {specs.mlmd.model.identifier}, sha256 {digest[:8]}…{digest[-4:]}"
    return specs.datasets.summary


def build_case(specs: Specs, evidence_dir: str | Path) -> CaseResult:
    """Bütün ağacı değerlendirir."""
    results: dict[str, NodeResult] = {}

    def visit(node: CaseNode) -> Status:
        status: Status
        reasons: tuple[str, ...]
        if node.requirement is not None:
            status, reasons = judge(
                specs.requirements[node.requirement], evidence_dir, specs.hashes)
        else:
            children = {c.id: visit(c) for c in specs.case.children(node.id)}
            status = combine(list(children.values()))
            reasons = tuple(f"{i}: {s}" for i, s in children.items() if s != "SUPPORTED")
        results[node.id] = NodeResult(
            node.id, node.type, node.parent, node.text, status, reasons, node.requirement)
        return status

    visit(specs.case.root)
    for node in specs.case.nodes:
        if node.type == "Context":
            results[node.id] = NodeResult(
                node.id, node.type, node.parent, _context_text(node, specs), None)
    return CaseResult(tuple(results[n.id] for n in specs.case.nodes), specs.requirements)
