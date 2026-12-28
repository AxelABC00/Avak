"""AVAK komut satırı arayüzü.

- `demo`: depodaki kaydı ölçer, kanıtı yazar, argümanı kurar (torch ve görüntü gerekmez).
- `evaluate`: aynı ölçümü verilen kayıt için yapar, yalnız kanıt dosyası yazar.
- `assurance-case`: kanıt dosyalarından GSN argümanını hesaplar ve çizer. Çıkış kodu:
  0 = kök hedef destekleniyor, 1 = desteklenmiyor, 2 = argüman kurulamadı.
- `run`: AU-AIR replay üzerinde uçtan uca döngü (veri seti ve `.[inference]` gerekir).
  `--override-altitude` telemetri irtifasını sabitler; HOLD geçişini görmek için.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from avak.assurance.assurance_case import CaseResult, build_case, load_specs
from avak.assurance.decision_logger import DecisionLogger
from avak.assurance.evidence import write_evidence
from avak.assurance.fault_injection import Injection, inject_faults, to_evidence, to_markdown
from avak.assurance.gsn_svg import render_svg
from avak.data.auair_loader import AuairLoader
from avak.evaluation import HoldSummary, evaluate
from avak.inference.pipeline import DetectionPipeline, IntegrityError
from avak.runner import run_frames
from avak.schemas import load_mlmd, load_odd

INPUT_ERRORS = (OSError, ValueError, yaml.YAMLError)      # pydantic hatası da ValueError


def cmd_run(args: argparse.Namespace) -> int:
    odd = load_odd(args.odd)
    mlmd = load_mlmd(args.mlmd)
    # Varsayılan model MLMD'dekidir ve parmak izi doğrulanır; kullanıcı --weights ile
    # başka model verdiyse doğrulama atlanır (bilinçli) ve kayıtta o modelin özeti yazar.
    weights = args.weights or mlmd.model.identifier
    expected = mlmd.model.weights_hash if args.weights is None else None
    try:
        pipe = DetectionPipeline(weights=weights, expected_sha256=expected)
    except IntegrityError as exc:
        print(f"avak: {exc}\nsource: {mlmd.model.source}", file=sys.stderr)
        return 2
    loader = AuairLoader()
    end = min(args.start + args.frames, len(loader))
    with DecisionLogger(args.out) as logger:
        hold_at = run_frames(loader, pipe, odd, mlmd, range(args.start, end), logger,
                             args.override_altitude)
    loader.close()
    print(f"{end - args.start} frames -> {args.out}")
    print(f"first HOLD: {hold_at}" if hold_at else "no HOLD")
    return 0


def _measure(
    specs_dir: Path, recording: Path, ground_truth: Path | None, evidence_dir: Path
) -> tuple[HoldSummary, list[Injection]]:
    """Kaydı ve üretecin kendisini ölçer, kanıt dosyalarını yazar."""
    specs = load_specs(specs_dir)
    evidence, hold = evaluate(specs, specs_dir, recording, ground_truth)
    injections = inject_faults(specs)
    if any(r.evidence == "fault_injection" for r in specs.requirements.values()):
        evidence.append(to_evidence(specs, injections))
    for e in evidence:
        write_evidence(evidence_dir, e)
    return hold, injections


def _print_hold(hold: HoldSummary) -> None:
    print(f"HOLD: {hold.hold} of {hold.segments} recorded segments reach it; "
          f"{hold.hold_without_confidence_rule} would without the min_confidence rules")


def _write_case(case: CaseResult, svg: Path, json_path: Path | None) -> None:
    svg.parent.mkdir(parents=True, exist_ok=True)
    svg.write_text(render_svg(case), encoding="utf-8")
    if json_path is not None:
        json_path.write_text(json.dumps(case.to_json(), indent=2) + "\n", encoding="utf-8")
    for node in case.nodes:
        if node.status is not None:
            detail = f"  ({'; '.join(node.reasons)})" if node.type == "Solution" else ""
            print(f"{node.id:<11}{node.status:<12}{node.text}{detail}")
    print(f"\n{case.top.id} is {case.top.status} -> {svg}")


def cmd_demo(args: argparse.Namespace) -> int:
    specs_dir, demo, out = Path("specs"), Path("demo"), args.out
    try:
        hold, injections = _measure(
            specs_dir, demo / "recording.jsonl.gz", demo / "ground_truth.jsonl.gz",
            out / "evidence")
        case = build_case(load_specs(specs_dir), out / "evidence")
    except INPUT_ERRORS as exc:
        print(f"avak: {exc}\nRun `avak demo` in the root of the repository.", file=sys.stderr)
        return 2
    _write_case(case, out / "case.svg", out / "case.json")
    (out / "fault_injection_matrix.md").write_text(to_markdown(injections), encoding="utf-8")
    _print_hold(hold)
    print(f"Fault injection: {sum(i.correct for i in injections)} of {len(injections)} broken "
          "inputs changed exactly the expected nodes")
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    try:
        hold, _ = _measure(args.specs, args.recording, args.ground_truth, args.evidence)
    except INPUT_ERRORS as exc:
        print(f"avak: cannot evaluate: {exc}", file=sys.stderr)
        return 2
    _print_hold(hold)
    print(f"evidence -> {args.evidence}")
    return 0


def cmd_assurance_case(args: argparse.Namespace) -> int:
    if not args.evidence.is_dir():
        print(f"avak: no such evidence directory: {args.evidence}", file=sys.stderr)
        return 2
    try:
        case = build_case(load_specs(args.specs), args.evidence)
    except INPUT_ERRORS as exc:
        print(f"avak: cannot build the case: {exc}", file=sys.stderr)
        return 2
    _write_case(case, args.out, args.json)
    return 0 if case.top.status == "SUPPORTED" else 1


def main() -> int:
    p = argparse.ArgumentParser(prog="avak", description="Assurance case from recorded detector evidence")
    sub = p.add_subparsers(dest="cmd", required=True)

    demo = sub.add_parser("demo", help="measure the bundled recording and build its argument")
    demo.add_argument("--out", type=Path, default=Path("demo_out"), help="default: demo_out")
    demo.set_defaults(func=cmd_demo)

    ev = sub.add_parser("evaluate", help="turn a recording into evidence files")
    ev.add_argument("--recording", type=Path, required=True, help="JSONL, may be gzipped")
    ev.add_argument("--ground-truth", type=Path, default=None, help="labels for the same frames")
    ev.add_argument("--evidence", type=Path, required=True, help="directory to write to")
    ev.add_argument("--specs", type=Path, default=Path("specs"), help="spec directory")
    ev.set_defaults(func=cmd_evaluate)

    run = sub.add_parser("run", help="run detector and monitor on AU-AIR frames")
    run.add_argument("--frames", type=int, default=50)
    run.add_argument("--start", type=int, default=0)
    run.add_argument("--out", default="decision_log.jsonl")
    run.add_argument("--weights", default=None,
                     help="default: the model in the MLMD file, hash checked")
    run.add_argument("--odd", default="specs/ODD.yaml")
    run.add_argument("--mlmd", default="specs/MLMD.yaml")
    run.add_argument("--override-altitude", type=float, default=None,
                     help="replace the recorded altitude (metres), e.g. to force HOLD")
    run.set_defaults(func=cmd_run)

    case = sub.add_parser("assurance-case", help="build the GSN argument from evidence files")
    case.add_argument("--evidence", type=Path, required=True, help="directory with *.json evidence")
    case.add_argument("--out", type=Path, required=True, help="SVG file to write")
    case.add_argument("--json", type=Path, default=None, help="also write node and requirement status")
    case.add_argument("--specs", type=Path, default=Path("specs"), help="spec directory")
    case.set_defaults(func=cmd_assurance_case)

    args = p.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
