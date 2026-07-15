"""Karar durum makinesi: NORMAL / HOLD.

RTA (ASTM F3269) dilinde HOLD = "recovery function"a geçiş: monitor zarf
dışına çıkıldığını belli bir süre boyunca gözlerse sistem güvenli duruma
çekilir. Anlık tek-kare ihlali HOLD tetiklemez (sensör gürültüsüne tolerans);
ihlal `max_consecutive_seconds_outside_odd`'dan uzun sürerse tetiklenir.

HOLD'dan çıkış YALNIZCA manuel reset'tir (human-on-the-loop): sistem kendi
kendine "geçti" diyemez — bu bilinçli bir güvence kararıdır.
"""

from __future__ import annotations

from typing import Literal

from avak.schemas import OperationalEnvelope

State = Literal["NORMAL", "HOLD"]


class StateMachine:
    def __init__(self, envelope: OperationalEnvelope) -> None:
        self._max_outside_s = envelope.max_consecutive_seconds_outside_odd
        self._state: State = "NORMAL"
        self._outside_since: float | None = None   # ihlal serisinin başlangıç ts'i

    @property
    def state(self) -> State:
        return self._state

    def update(self, ts: float, odd_violated: bool) -> State:
        """Her kare çağrılır; süre-tabanlı NORMAL -> HOLD geçişini uygular."""
        if self._state == "HOLD":
            return self._state          # yalnız manuel reset çıkarır
        if not odd_violated:
            self._outside_since = None
            return self._state
        if self._outside_since is None:
            self._outside_since = ts
        elif ts - self._outside_since > self._max_outside_s:
            self._state = "HOLD"
        return self._state

    def reset(self) -> None:
        """Manuel operatör reset'i (human-on-the-loop): HOLD -> NORMAL."""
        self._state = "NORMAL"
        self._outside_since = None
