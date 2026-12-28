"""Hata enjeksiyonu: kanıt bozulunca argümanda tam olarak doğru düğümler mi değişiyor?

Deney, her ölçütü sağlayan YAPAY kanıtla başlar (bütün düğümler SUPPORTED); gerçek kanıtla
başlasaydı zaten kırmızı olan dallarda değişiklik görünmezdi. Sonra her seferinde tek bir şey
bozulur ve üretecin çıktısı, burada ayrıca yazılmış beklentiyle karşılaştırılır:

- kanıt dosyasında: tutmayan ölçüt, az örnek, eksik dosya, başka bir girdinin özeti;
- yapılandırmada: bir girdinin beklenen özeti değişir, ona bağlı bütün kanıtlar STALE olur;
- Goal/Strategy düğümlerinde: altındaki bütün kanıt dosyaları silinir.

Bu, üretecin tepkisini sınar; tespitçi ya da monitör hakkında bir şey söylemez.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from avak.assurance.assurance_case import Specs, Status, build_case
from avak.assurance.evidence import Evidence, write_evidence
from avak.schemas import CaseNode, Requirement

OTHER_HASH = "0" * 64
FAULTS = ("failed metric", "too few samples", "missing file", "wrong input hash")


@dataclass(frozen=True)
class Injection:
    target: str                      # düğüm id'si ya da yapılandırma girdisinin adı
    fault: str                       # FAULTS'tan biri, "changed config" ya da "no evidence below"
    detail: str
    expected: dict[str, Status]      # SUPPORTED olmaması gereken düğümler; gerisi değişmemeli
    observed: dict[str, Status]

    @property
    def correct(self) -> bool:
        return self.observed == self.expected


def passing_evidence(req: Requirement, hashes: dict[str, str]) -> Evidence:
    """Her ölçütü tam sınırında sağlayan yapay kanıt (gerçek ölçüm DEĞİL)."""
    return Evidence(
        evidence=req.evidence, produced_by="synthetic evidence for fault injection",
        inputs={role: hashes[role] for role in req.inputs},
        samples=dict(req.min_samples),
        metrics={c.metric: c.value for c in req.criteria})


def _broken(req: Requirement, good: Evidence) -> list[tuple[str, str, Status, Evidence | None]]:
    """Tek bir kanıt dosyasının bütün bozuk hâlleri (None = dosya yok)."""
    out: list[tuple[str, str, Status, Evidence | None]] = [
        ("missing file", f"{req.evidence}.json", "UNDEVELOPED", None)]
    for c in req.criteria:
        value = c.value + (1e-6 if c.op == "<=" else -1e-6)
        out.append(("failed metric", c.metric, "UNSUPPORTED",
                    good.model_copy(update={"metrics": {**good.metrics, c.metric: value}})))
    for name, minimum in req.min_samples.items():
        out.append(("too few samples", name, "UNSUPPORTED",
                    good.model_copy(update={"samples": {**good.samples, name: minimum - 1}})))
    for role in req.inputs:
        out.append(("wrong input hash", role, "STALE",
                    good.model_copy(update={"inputs": {**good.inputs, role: OTHER_HASH}})))
    return out


def inject_faults(specs: Specs) -> list[Injection]:
    nodes = {n.id: n for n in specs.case.nodes if n.type != "Context"}
    solutions = [n for n in nodes.values() if n.type == "Solution"]

    def requirement(node: CaseNode) -> Requirement:
        assert node.requirement is not None       # şema: Solution'da hep dolu
        return specs.requirements[node.requirement]

    def ancestors(node: CaseNode) -> list[str]:
        out = []
        while node.parent is not None:
            node = nodes[node.parent]
            out.append(node.id)
        return out

    def expect(status: Status, broken: Iterable[CaseNode]) -> dict[str, Status]:
        """Bozulan yapraklar + ataları; ata, eksik kanıtta UNDEVELOPED, gerisinde UNSUPPORTED."""
        above: Status = "UNDEVELOPED" if status == "UNDEVELOPED" else "UNSUPPORTED"
        out: dict[str, Status] = {}
        for node in broken:
            out[node.id] = status
            out.update(dict.fromkeys(ancestors(node), above))
        return out

    injections: list[Injection] = []
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)

        def put(node: CaseNode, evidence: Evidence | None) -> None:
            if evidence is None:
                (directory / f"{requirement(node).evidence}.json").unlink()
            else:
                write_evidence(directory, evidence)

        def observe(current: Specs = specs) -> dict[str, Status]:
            return {n.id: n.status for n in build_case(current, directory).nodes
                    if n.status is not None and n.status != "SUPPORTED"}

        good = {n.id: passing_evidence(requirement(n), specs.hashes) for n in solutions}
        for node in solutions:
            put(node, good[node.id])
        if observe():
            raise ValueError(f"nodes without any Solution below them: {sorted(observe())}")

        for node in solutions:
            for fault, detail, status, evidence in _broken(requirement(node), good[node.id]):
                put(node, evidence)
                injections.append(
                    Injection(node.id, fault, detail, expect(status, [node]), observe()))
                put(node, good[node.id])

        for node in nodes.values():
            if node.type == "Solution":
                continue
            below = [s for s in solutions if node.id in ancestors(s)]
            for s in below:
                put(s, None)
            injections.append(Injection(
                node.id, "no evidence below", ", ".join(s.id for s in below),
                expect("UNDEVELOPED", below), observe()))
            for s in below:
                put(s, good[s.id])

        for role in sorted({r for n in solutions for r in requirement(n).inputs}):
            changed = replace(specs, hashes={**specs.hashes, role: OTHER_HASH})
            users = [s for s in solutions if role in requirement(s).inputs]
            injections.append(Injection(
                role, "changed config", role, expect("STALE", users), observe(changed)))
    return injections


def to_evidence(specs: Specs, injections: Sequence[Injection]) -> Evidence:
    never = [n.id for n in specs.case.nodes if n.type != "Context"
             and not any(i.target == n.id and n.id in i.observed for i in injections)]
    return Evidence(
        evidence="fault_injection", produced_by="avak evaluate",
        inputs={role: specs.hashes[role] for role in ("requirements", "case")},
        samples={"injections": len(injections)},
        metrics={"wrong_reactions": sum(not i.correct for i in injections),
                 "nodes_never_broken": len(never)})


def to_markdown(injections: Sequence[Injection]) -> str:
    """Tablo: hücrede doğru tepki / deneme sayısı."""
    def cell(target: str, fault: str) -> str:
        tried = [i for i in injections if (i.target, i.fault) == (target, fault)]
        return f"{sum(i.correct for i in tried)}/{len(tried)}"

    def changed(injection: Injection) -> str:
        groups: dict[str, list[str]] = {}
        for node, status in sorted(injection.observed.items()):
            groups.setdefault(status, []).append(node)
        return "; ".join(f"{status}: {', '.join(ids)}" for status, ids in sorted(groups.items()))

    by_fault = {fault: [i for i in injections if i.fault == fault]
                for fault in (*FAULTS, "no evidence below", "changed config")}
    lines = [
        "# Fault injection matrix",
        "",
        "Written by `avak demo`; do not edit. Every run starts from synthetic evidence that",
        "supports all nodes, breaks one thing, and compares the whole argument with the expected",
        "reaction. This tests the argument generator, not the detector or the monitor.",
        "",
        f"{sum(i.correct for i in injections)} of {len(injections)} injections changed exactly"
        + " the expected nodes.",
        "",
        "## Broken evidence file (correct reactions / injections)",
        "",
        "| Solution | " + " | ".join(FAULTS) + " | also changes |",
        "|---|" + "---|" * (len(FAULTS) + 1),
    ]
    for i in by_fault["missing file"]:
        others = ", ".join(sorted(i.observed.keys() - {i.target}))
        lines.append(f"| {i.target} | " + " | ".join(cell(i.target, f) for f in FAULTS)
                     + f" | {others} |")
    for fault, title, head in (
        ("no evidence below", "All evidence below a node removed", "Node"),
        ("changed config", "An input changes after the measurement", "Input"),
    ):
        lines += ["", f"## {title}", "", f"| {head} | correct | nodes that changed |", "|---|---|---|"]
        lines += [f"| {i.target} | {'yes' if i.correct else 'NO'} | {changed(i)} |"
                  for i in by_fault[fault]]
    return "\n".join(lines) + "\n"
