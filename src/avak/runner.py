"""Uçtan uca güvence döngüsü: kare -> tespit -> invariant -> ODD monitor -> durum -> kayıt.

`avak run` ve demo kaydını üreten betik aynı döngüyü kullanır.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from avak.assurance.decision_logger import DecisionLogger
from avak.assurance.invariant_checker import InvariantChecker
from avak.assurance.odd_monitor import OddMonitor, compute_image_stats
from avak.data.auair_loader import AuairLoader
from avak.decision.state_machine import StateMachine
from avak.inference.pipeline import DetectionPipeline
from avak.schemas import MlmdSpec, OddSpec

# Kayıtta bundan uzun boşluk = yeni uçuş kesiti; durum makinesi baştan başlar.
SEGMENT_GAP_S = 1.0


def starts_new_segment(previous_ts: float | None, ts: float) -> bool:
    return previous_ts is None or not 0 <= ts - previous_ts <= SEGMENT_GAP_S


def run_frames(
    loader: AuairLoader,
    pipe: DetectionPipeline,
    odd: OddSpec,
    mlmd: MlmdSpec,
    indices: Iterable[int],
    logger: DecisionLogger,
    override_altitude: float | None = None,
) -> str | None:
    """Kareleri işler ve kaydeder; ilk HOLD karesinin adını döndürür (yoksa None)."""
    checker = InvariantChecker(mlmd)
    monitor = OddMonitor(odd)
    machine = StateMachine(odd.operational_envelope)
    previous_ts: float | None = None
    first_hold: str | None = None

    for i in indices:
        frame = loader[i]
        tel = frame.telemetry
        if override_altitude is not None:
            tel = replace(tel, altitude_agl_m=override_altitude)
        if starts_new_segment(previous_ts, tel.ts):
            machine.reset()
        previous_ts = tel.ts

        img = loader.read_image(frame)
        stats = compute_image_stats(img)
        result = pipe.predict(img)
        kept, discarded = checker.filter(result.detections)
        violations = monitor.check(tel.altitude_agl_m, tel.ground_speed_m_s, stats, kept)
        state = machine.update(tel.ts, bool(violations))
        if state == "HOLD" and first_hold is None:
            first_hold = frame.image_name
        logger.log_step(frame.image_name, tel, stats, result,
                        len(kept), discarded, violations, state)
    return first_hold
