"""AVAK komut satırı arayüzü.

    avak run [--frames N] [--start I] [--out decision_log.jsonl]
             [--weights yolo11n.pt] [--override-altitude M]

`run`: AU-AIR replay üzerinde uçtan uca güvence döngüsü —
loader -> YOLO -> invariant checker -> ODD monitor -> state machine -> JSONL.

`--override-altitude`: telemetri irtifasını sabit bir değere zorlar; yapay
ODD-dışı koşul üretip HOLD geçişini gözlemlemek için (Hafta 2 kabul senaryosu).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace

from avak.assurance.decision_logger import DecisionLogger
from avak.assurance.invariant_checker import InvariantChecker
from avak.assurance.odd_monitor import OddMonitor, compute_image_stats
from avak.data.auair_loader import AuairLoader
from avak.decision.state_machine import StateMachine
from avak.inference.pipeline import DetectionPipeline
from avak.schemas import load_mlmd, load_odd


def cmd_run(args: argparse.Namespace) -> int:
    odd = load_odd(args.odd)
    mlmd = load_mlmd(args.mlmd)

    loader = AuairLoader()
    # MLMD'de tanımlı (konuşlu) model kullanılıyorsa bütünlük doğrulaması yap;
    # kullanıcı --weights ile farklı model verdiyse doğrulama atlanır (bilinçli).
    expected = (mlmd.model.weights_hash
                if args.weights == mlmd.model.identifier else None)
    pipe = DetectionPipeline(weights=args.weights, expected_sha256=expected)
    checker = InvariantChecker(mlmd)
    monitor = OddMonitor(odd)
    sm = StateMachine(odd.operational_envelope)

    end = min(args.start + args.frames, len(loader))
    hold_at: str | None = None
    with DecisionLogger(args.out) as logger:
        for i in range(args.start, end):
            frame = loader[i]
            tel = frame.telemetry
            if args.override_altitude is not None:
                tel = replace(tel, altitude_agl_m=args.override_altitude)

            img = loader.read_image(frame)
            stats = compute_image_stats(img)
            result = pipe.predict(img)
            kept, discarded = checker.filter(result.detections)
            violations = monitor.check(
                tel.altitude_agl_m, tel.ground_speed_m_s, stats, kept)
            state = sm.update(tel.ts, bool(violations))
            if state == "HOLD" and hold_at is None:
                hold_at = frame.image_name
            logger.log_step(frame.image_name, tel, stats, result,
                            len(kept), discarded, violations, state)

    loader.close()
    n = end - args.start
    print(f"{n} kare islendi -> {args.out}")
    print(f"son durum: {sm.state}" + (f" (HOLD tetiklendi: {hold_at})" if hold_at else ""))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="avak", description="AVAK guvence katmani CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="AU-AIR replay uzerinde guvence dongusu")
    run.add_argument("--frames", type=int, default=50)
    run.add_argument("--start", type=int, default=0)
    run.add_argument("--out", default="decision_log.jsonl")
    run.add_argument("--weights",
                     default="runs/detect/runs/yolo11n_auair/weights/best.pt",
                     help="varsayılan: AU-AIR fine-tuned model (MLMD ile eşleşir)")
    run.add_argument("--odd", default="specs/ODD.yaml")
    run.add_argument("--mlmd", default="specs/MLMD.yaml")
    run.add_argument("--override-altitude", type=float, default=None,
                     help="telemetri irtifasini sabitle (yapay ihlal senaryosu)")
    run.set_defaults(func=cmd_run)

    args = p.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
