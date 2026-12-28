"""Kanıt dosyaları: ne ölçüldü, kaç örnekle, hangi girdilerle.

Kanıt dosyası HÜKÜM TAŞIMAZ — "geçti/kaldı" diye bir alan yoktur ve eklenirse dosya
reddedilir (``extra="forbid"``). Hükmü, ölçütleri ``specs/requirements.yaml``'dan okuyan
``assurance_case.py`` verir; böylece ölçüm yapan kod kendi notunu veremez.

Yeni bir ölçüm eklemek (ör. robustness): ölçümü yap, ``Evidence`` kur, ``write_evidence``
çağır. Dosya adı gereksinimin ``evidence`` alanıdır.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StrictInt

from avak import __version__
from avak.schemas import Sha256


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence: str                              # dosya adıyla aynı olmalı
    produced_by: str                           # yeniden üretmek için komut
    tool_version: str = __version__
    inputs: dict[str, Sha256]                  # rol -> ölçümde kullanılan dosyanın özeti
    samples: dict[str, StrictInt]
    metrics: dict[str, FiniteFloat] = Field(min_length=1)   # NaN/sonsuz reddedilir


class EvidenceError(ValueError):
    """Kanıt dosyası var ama okunamıyor ya da şemaya uymuyor."""


def write_evidence(directory: str | Path, evidence: Evidence) -> Path:
    path = Path(directory) / f"{evidence.evidence}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence.model_dump(), indent=2) + "\n", encoding="utf-8")
    return path


def read_evidence(directory: str | Path, name: str) -> Evidence | None:
    """Kanıtı okur; dosya yoksa None, bozuksa EvidenceError."""
    path = Path(directory) / f"{name}.json"
    if not path.exists():
        return None
    try:
        evidence = Evidence.model_validate_json(path.read_text(encoding="utf-8"))
    except ValueError as exc:      # bozuk JSON, bozuk UTF-8 ve şema hatası dahil
        first_line = str(exc).splitlines()[0]
        raise EvidenceError(f"{path.name} is not a valid evidence file ({first_line})") from exc
    if evidence.evidence != name:
        raise EvidenceError(f"{path.name} holds evidence for '{evidence.evidence}'")
    return evidence
