"""Monitör ve durum makinesi için İKİNCİ, bağımsız yazılmış denetçi.

Aynı kuralları kasıtlı olarak düz ve yavaş biçimde uygular; monitörün hiçbir yardımcı
fonksiyonunu (Bound.contains, clamp, dedup) kullanmaz. İkisi arasındaki tek bir fark
bile hatadır (back-to-back test). Sınırı: kuralın KENDİSİ yanlışsa ikisi de aynı yanlışı
yapar — bu yöntem yalnızca uygulama hatasını yakalar.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from avak.assurance.odd_monitor import ImageStats
from avak.inference.pipeline import Detection
from avak.schemas import OddSpec

Verdict = tuple[str, str, str | None]      # (seviye, parametre, sınıf)


def _outside(value: float, limits: tuple[float, float | None]) -> bool:
    low, high = limits
    return value < low or (high is not None and value > high)


def expected_violations(
    odd: OddSpec,
    altitude: float,
    speed: float,
    stats: ImageStats,
    detections: Iterable[Detection],
) -> set[Verdict]:
    out: set[Verdict] = set()
    sp = odd.system_parameters
    if _outside(altitude, sp.altitude_agl_m.range):
        out.add(("system", "altitude_agl_m", None))
    if _outside(speed, sp.ground_speed_m_s.range):
        out.add(("system", "ground_speed_m_s", None))
    if _outside(stats.brightness_mean, sp.lighting.brightness_mean.range):
        out.add(("system", "brightness_mean", None))
    if _outside(stats.contrast_std, sp.lighting.contrast_std.range):
        out.add(("system", "contrast_std", None))
    for d in detections:
        if d.cls_name not in odd.class_parameters:
            continue
        rule = odd.class_parameters[d.cls_name]
        if _outside(altitude, rule.altitude_agl_m.range):
            out.add(("class", "altitude_agl_m", d.cls_name))
        if d.confidence < rule.min_confidence:
            out.add(("class", "min_confidence", d.cls_name))
    return out


def expected_states(ts: Sequence[float], violated: Sequence[bool], limit_s: float) -> list[str]:
    """Tek uçuş kesiti için beklenen durumlar; ``ts`` artan sırada olmalı.

    Her kareden geriye bakılır: baştan sona ihlalli ve ``limit_s``'den uzun bir aralık
    bulunduysa o kare ve sonrası HOLD'dur.
    """
    for now in range(len(ts)):
        start = now
        while start >= 0 and violated[start]:
            if ts[now] - ts[start] > limit_s:
                return ["NORMAL"] * now + ["HOLD"] * (len(ts) - now)
            start -= 1
    return ["NORMAL"] * len(ts)
