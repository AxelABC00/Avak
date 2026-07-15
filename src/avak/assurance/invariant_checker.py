"""MLMD invariant denetleyicisi.

Pipeline'ın bazı invariant'ları (INV-01 sınıf eşleme, INV-02 güven eşiği)
zaten uyguladığı doğrudur — ama güvence katmanı pipeline'a GÜVENMEZ, bağımsız
doğrular (defence in depth). Burada ihlal edilen tespit sessizce elenir ve
hangi invariant'ın kaç tespiti elediği raporlanır (decision log'a yazılır).
"""

from __future__ import annotations

from collections import Counter

from avak.inference.pipeline import Detection
from avak.schemas import MlmdSpec

MIN_CONFIDENCE = 0.25       # INV-02
MIN_BBOX_AREA_PX2 = 10.0    # INV-03


class InvariantChecker:
    def __init__(self, mlmd: MlmdSpec) -> None:
        self._mlmd = mlmd   # izlenebilirlik: hangi spec sürümüne göre denetlendi

    def filter(
        self, detections: tuple[Detection, ...]
    ) -> tuple[tuple[Detection, ...], dict[str, int]]:
        """Geçerli tespitleri ve invariant başına elenen sayıyı döndürür."""
        kept: list[Detection] = []
        discarded: Counter[str] = Counter()
        for d in detections:
            if d.confidence < MIN_CONFIDENCE:
                discarded["INV-02"] += 1
                continue
            area = (d.x2 - d.x1) * (d.y2 - d.y1)
            if area < MIN_BBOX_AREA_PX2:
                discarded["INV-03"] += 1
                continue
            kept.append(d)
        return tuple(kept), dict(discarded)
