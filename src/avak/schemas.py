"""Spec dosyalarının (ODD.yaml, MLMD.yaml) pydantic şemaları.

Güvence ilkesi: spec dosyası da kod kadar doğrulanmış olmalıdır. Bu şemalar,
YAML yüklenirken üç hata sınıfını sistem başlamadan yakalar:

1. **Yazım hatası** — ``extra="forbid"``: tanınmayan alan reddedilir
   (örn. ``range`` yerine ``rage``).
2. **Mantık hatası** — ters aralık ``[60, 5]``, negatif süre, [0,1] dışı
   güven eşiği, bilinmeyen sınıf adı.
3. **Eksik alan** — zorunlu alanların hepsi aranır.

Modeller ``frozen=True``: yüklenen spec çalışma sırasında değiştirilemez.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from avak.data.auair_loader import AUAIR_CLASSES


class _Strict(BaseModel):
    """Tüm spec modellerinin tabanı: bilinmeyen alan hatadır, içerik donuktur."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# --- ODD ------------------------------------------------------------------

class Bound(_Strict):
    """Kapalı sayısal aralık ``[alt, üst]``; üst ``null`` olabilir (sınırsız)."""

    range: tuple[float, float | None]

    @model_validator(mode="after")
    def _check_order(self) -> "Bound":
        lo, hi = self.range
        if hi is not None and hi <= lo:
            raise ValueError(f"ters/boş aralık: [{lo}, {hi}]")
        return self

    def contains(self, value: float) -> bool:
        lo, hi = self.range
        return value >= lo and (hi is None or value <= hi)


class EnumParam(_Strict):
    enum: list[str] = Field(min_length=1)


class LightingParams(_Strict):
    """Işık ODD parametresi — görüntü istatistiğinden ölçülür (★A)."""

    brightness_mean: Bound
    contrast_std: Bound


class SystemParameters(_Strict):
    altitude_agl_m: Bound
    ground_speed_m_s: Bound
    lighting: LightingParams
    weather: EnumParam
    viewing_angle_deg: Bound


class ClassParams(_Strict):
    """Sınıf-bazlı ek ODD kısıtı (★A çekirdeği)."""

    altitude_agl_m: Bound
    min_confidence: float = Field(ge=0.0, le=1.0)


class OperationalEnvelope(_Strict):
    max_consecutive_seconds_outside_odd: float = Field(gt=0)
    fallback_state: Literal["HOLD"]


class OddSpec(_Strict):
    odd_version: str
    system: str
    system_parameters: SystemParameters
    class_parameters: dict[str, ClassParams]
    operational_envelope: OperationalEnvelope

    @field_validator("class_parameters")
    @classmethod
    def _known_classes(cls, v: dict[str, ClassParams]) -> dict[str, ClassParams]:
        unknown = set(v) - set(AUAIR_CLASSES)
        if unknown:
            raise ValueError(f"bilinmeyen sınıf(lar): {sorted(unknown)}")
        return v


# --- MLMD -----------------------------------------------------------------

class ModelInfo(_Strict):
    identifier: str
    source: str
    weights_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class InputSpec(_Strict):
    shape: tuple[int, int, int, int]
    dtype: Literal["uint8", "float32"]
    color_space: Literal["RGB", "BGR"]


class Invariant(_Strict):
    id: str = Field(pattern=r"^INV-\d{2}$")
    statement: str


class PerformanceEnvelope(_Strict):
    max_inference_latency_ms: float = Field(gt=0)
    min_throughput_fps: float = Field(gt=0)


class MlmdSpec(_Strict):
    mlmd_version: str
    model: ModelInfo
    input: InputSpec
    invariants: list[Invariant] = Field(min_length=1)
    performance_envelope: PerformanceEnvelope


# --- Yükleyiciler -----------------------------------------------------------

def load_odd(path: str | Path = "specs/ODD.yaml") -> OddSpec:
    """ODD spec'ini yükler ve doğrular; geçersizse ValidationError fırlatır."""
    return OddSpec.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def load_mlmd(path: str | Path = "specs/MLMD.yaml") -> MlmdSpec:
    """MLMD spec'ini yükler ve doğrular; geçersizse ValidationError fırlatır."""
    return MlmdSpec.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


if __name__ == "__main__":
    # Duman testi 1: gerçek spec dosyaları geçerli mi?
    odd = load_odd()
    mlmd = load_mlmd()
    print(f"ODD ok: {len(odd.class_parameters)} sınıf kısıtı, "
          f"fallback={odd.operational_envelope.fallback_state}")
    print(f"MLMD ok: {mlmd.model.identifier}, {len(mlmd.invariants)} invariant")

    # Duman testi 2: şema gerçekten yakalıyor mu? (yazım hatası + ters aralık)
    from pydantic import ValidationError

    bad = {"rage": [5, 60]}                     # 'range' yazım hatası
    try:
        Bound.model_validate(bad)
        print("HATA: yazım hatası yakalanmadı!")
    except ValidationError:
        print("yazım hatası yakalandı (extra=forbid çalışıyor)")

    try:
        Bound.model_validate({"range": [60, 5]})  # ters aralık
        print("HATA: ters aralık yakalanmadı!")
    except ValidationError:
        print("ters aralık yakalandı")
