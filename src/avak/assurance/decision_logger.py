"""Karar günlüğü: kare başına bir JSONL satırı.

Bu dosya güvence zincirinin ham kanıtıdır: ne görüldü, zarf neredeydi,
ihlal var mıydı, sistem ne yaptı. ★B (assurance case) ve ★C (regression
diff) bu kayıttan beslenir. JSONL seçimi bilinçli: satır-akışlı yazılır,
süreç kırılsa bile o ana kadarki kayıt geçerli kalır; diff'lenebilir.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import IO, Any

from typing_extensions import Self

from avak.assurance.odd_monitor import ImageStats, OddViolation
from avak.data.auair_loader import Telemetry
from avak.inference.pipeline import InferenceResult


class DecisionLogger:
    def __init__(self, path: str | Path) -> None:
        self._fh: IO[str] = open(path, "w", encoding="utf-8")  # noqa: SIM115 — close() kapatır

    def log_step(
        self,
        frame_name: str,
        telemetry: Telemetry,
        image_stats: ImageStats,
        result: InferenceResult,
        kept_detections_n: int,
        discarded: dict[str, int],
        violations: tuple[OddViolation, ...],
        state: str,
    ) -> None:
        record: dict[str, Any] = {
            "ts": telemetry.ts,
            "frame": frame_name,
            "telemetry": {
                "altitude_agl_m": round(telemetry.altitude_agl_m, 3),
                "ground_speed_m_s": round(telemetry.ground_speed_m_s, 3),
            },
            "image_stats": {
                "brightness_mean": round(image_stats.brightness_mean, 1),
                "contrast_std": round(image_stats.contrast_std, 1),
            },
            "detections": [
                {k: round(v, 4 if k == "confidence" else 1) if isinstance(v, float) else v
                 for k, v in asdict(d).items()}
                for d in result.detections
            ],
            "kept_detections": kept_detections_n,
            "discarded_by_invariant": discarded,
            "odd_state": "VIOLATED" if violations else "OK",
            "violations": [asdict(v) for v in violations],
            "action": state,
            "latency_ms": round(result.latency_ms, 2),
            "model_id": result.model_id,
        }
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._fh.flush()    # kırılmaya dayanıklılık: her satır anında diskte

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
