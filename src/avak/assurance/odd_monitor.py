"""Sınıf-bazlı ODD runtime monitörü (★A).

RTA (ASTM F3269) dilinde "safety monitor": her karede sistemin tanımlı
operasyonel zarf (ODD) içinde olup olmadığını denetler.

Üç denetim seviyesi:
1. **Sistem telemetrisi** — irtifa, yer hızı ODD sınırlarına karşı.
2. **Işık (görüntüden)** — `lighting` parametresi metadata varsayımı değildir;
   karenin parlaklık/kontrast istatistiği ölçülür (DLR CEAS 2025 yaklaşımı).
3. **Sınıf-bazlı** — tespit edilen her sınıf için ek kısıtlar (irtifa bandı,
   asgari güven). Bir sınıf tespit edildiğinde HEM sistem HEM sınıf zarfı
   sağlanmalıdır.

Gürültü kontrolü: aynı karede aynı (seviye, parametre, sınıf) üçlüsü için tek
ihlal üretilir (en kötü değerle) — 5 araba 5 özdeş ihlal yaratmaz.

`nearest_valid` alanı basit sınıra-kırpmadır (mütevazı bir kolaylık; XAI değildir).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from avak.inference.pipeline import Detection
from avak.schemas import Bound, OddSpec

Level = Literal["system", "class"]


@dataclass(frozen=True)
class ImageStats:
    """Karenin ışık istatistikleri — lighting ODD parametresinin veri kaynağı."""

    brightness_mean: float   # gri tonlama ortalaması (0-255)
    contrast_std: float      # gri tonlama standart sapması


def compute_image_stats(frame_bgr: np.ndarray) -> ImageStats:
    import cv2  # tembel: yalnız gerçek görüntü ölçülürken gerekir

    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    return ImageStats(float(gray.mean()), float(gray.std()))


@dataclass(frozen=True)
class OddViolation:
    """Tek bir ODD ihlali kaydı — decision log'a bu haliyle yazılır."""

    level: Level
    parameter: str           # örn. "altitude_agl_m", "brightness_mean"
    value: float
    expected: str            # insan-okunur sınır, örn. "[5.0, 30.0]"
    nearest_valid: float     # sınıra kırpılmış en yakın geçerli değer
    cls_name: str | None = None   # level="class" ise hangi sınıf


def _clamp(value: float, bound: Bound) -> float:
    lo, hi = bound.range
    if value < lo:
        return lo
    if hi is not None and value > hi:
        return hi
    return value


def _expected(bound: Bound) -> str:
    lo, hi = bound.range
    return f"[{lo}, {'inf' if hi is None else hi}]"


class OddMonitor:
    """OddSpec'e karşı kare-bazlı denetim. Durum tutmaz (saf fonksiyon gibi)."""

    def __init__(self, odd: OddSpec) -> None:
        self._odd = odd

    def check(
        self,
        altitude_agl_m: float,
        ground_speed_m_s: float,
        image_stats: ImageStats,
        detections: tuple[Detection, ...] = (),
    ) -> tuple[OddViolation, ...]:
        sp = self._odd.system_parameters
        out: list[OddViolation] = []

        # 1) Sistem telemetrisi
        for param, value, bound in (
            ("altitude_agl_m", altitude_agl_m, sp.altitude_agl_m),
            ("ground_speed_m_s", ground_speed_m_s, sp.ground_speed_m_s),
        ):
            if not bound.contains(value):
                out.append(OddViolation("system", param, value,
                                        _expected(bound), _clamp(value, bound)))

        # 2) Işık — görüntüden ölçülen değerler
        for param, value, bound in (
            ("brightness_mean", image_stats.brightness_mean, sp.lighting.brightness_mean),
            ("contrast_std", image_stats.contrast_std, sp.lighting.contrast_std),
        ):
            if not bound.contains(value):
                out.append(OddViolation("system", param, value,
                                        _expected(bound), _clamp(value, bound)))

        # 3) Sınıf-bazlı — (parametre, sınıf) başına tek ihlal, en kötü değerle
        worst_conf: dict[str, float] = {}
        seen_alt: set[str] = set()
        for det in detections:
            cp = self._odd.class_parameters.get(det.cls_name)
            if cp is None:      # ODD bu sınıf için ek kısıt tanımlamamış
                continue
            if det.cls_name not in seen_alt and not cp.altitude_agl_m.contains(altitude_agl_m):
                seen_alt.add(det.cls_name)
                out.append(OddViolation(
                    "class", "altitude_agl_m", altitude_agl_m,
                    _expected(cp.altitude_agl_m),
                    _clamp(altitude_agl_m, cp.altitude_agl_m), det.cls_name))
            if det.confidence < cp.min_confidence:
                prev = worst_conf.get(det.cls_name)
                worst_conf[det.cls_name] = (det.confidence if prev is None
                                            else min(prev, det.confidence))
        for cls_name, conf in worst_conf.items():
            floor = self._odd.class_parameters[cls_name].min_confidence
            out.append(OddViolation("class", "min_confidence", conf,
                                    f"[{floor}, 1.0]", floor, cls_name))

        return tuple(out)


if __name__ == "__main__":
    # Duman testi: gerçek spec + yapay senaryolar
    from avak.schemas import load_odd

    mon = OddMonitor(load_odd())
    ok_stats = ImageStats(brightness_mean=123.0, contrast_std=45.0)

    # Senaryo 1: her şey zarf içinde -> ihlal yok
    v = mon.check(20.0, 1.0, ok_stats)
    print(f"nominal: {len(v)} ihlal (0 beklenir)")

    # Senaryo 2: irtifa sistem zarfı dışında (35 m > 30)
    v = mon.check(35.0, 1.0, ok_stats)
    print(f"irtifa 35m: {[(x.level, x.parameter, x.nearest_valid) for x in v]}")

    # Senaryo 3: 22 m'de insan tespiti OK ama 26 m'de sınıf ihlali (Human <= 25)
    human = Detection(0, 0, 10, 10, confidence=0.9, cls_name="Human")
    v22 = mon.check(22.0, 1.0, ok_stats, (human,))
    v26 = mon.check(26.0, 1.0, ok_stats, (human, human))   # dedup: tek ihlal
    print(f"human@22m: {len(v22)} ihlal (0 beklenir) | "
          f"human@26m x2 tespit: {len(v26)} ihlal (1 beklenir: class/altitude)")

    # Senaryo 4: karanlık kare (brightness 40 < 95)
    v = mon.check(20.0, 1.0, ImageStats(40.0, 45.0))
    print(f"karanlik kare: {[(x.parameter, x.value, x.nearest_valid) for x in v]}")

    # Senaryo 5: düşük güvenli tespit (Human 0.4 < 0.60)
    weak = Detection(0, 0, 10, 10, confidence=0.4, cls_name="Human")
    v = mon.check(20.0, 1.0, ok_stats, (weak,))
    print(f"dusuk guven: {[(x.parameter, x.value, x.expected) for x in v]}")
