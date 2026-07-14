"""Ultralytics YOLO çevresinde ince inference wrapper.

Üç sorumluluk:
1. YOLO çıktısını projenin temiz iç modeline (`Detection`) çevirmek —
   Ultralytics API'sine bağımlılık yalnızca bu dosyada yaşar.
2. COCO sınıflarını AU-AIR sınıf diline eşlemek (★A doğrulaması için şart).
3. Load-time bütünlük: ağırlık dosyasının SHA-256'sını doğrulamak.

Bilinçli sınır: COCO'da "Van" ve "Trailer" sınıfı YOKTUR — hazır model bu iki
AU-AIR sınıfını üretemez (van'lar tipik olarak car/truck olarak tespit edilir).
Bu, pretrained model kullanmanın bilinen ve belgelenen bir kısıtıdır.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from ultralytics import YOLO

# COCO sınıf indeksi -> AU-AIR sınıf adı. Yalnızca eşleşebilen sınıflar;
# listede olmayan tüm COCO tespitleri (kuş, uçak, ...) elenir (MLMD INV-01 ruhu).
COCO_TO_AUAIR: dict[int, str] = {
    0: "Human",      # person
    1: "Bicycle",    # bicycle
    2: "Car",        # car
    3: "Motorbike",  # motorcycle
    5: "Bus",        # bus
    7: "Truck",      # truck
    # "Van" ve "Trailer" -> COCO'da karşılığı yok (bkz. modül docstring'i)
}


class IntegrityError(RuntimeError):
    """Model ağırlık dosyası beklenen parmak iziyle uyuşmuyor."""


@dataclass(frozen=True)
class Detection:
    """Tek bir tespit — temiz iç model, xyxy pikselleri AU-AIR sınıf adıyla."""

    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float
    cls_name: str          # AU-AIR dili: Human, Car, ...


@dataclass(frozen=True)
class InferenceResult:
    """Bir karenin inference çıktısı + izlenebilirlik verisi."""

    detections: tuple[Detection, ...]
    latency_ms: float      # REQ-PERF-01 kanıtı buradan beslenir
    model_id: str          # "yolo11n@sha256:..." — decision log'a yazılır


def sha256_file(path: str | Path) -> str:
    """Dosyanın SHA-256 özetini hesaplar (bellek dostu, parça parça okur)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class DetectionPipeline:
    """YOLO'yu yükler, bütünlüğünü doğrular, kareleri temiz modele çevirir."""

    def __init__(
        self,
        weights: str | Path = "yolo11n.pt",
        expected_sha256: str | None = None,
        min_confidence: float = 0.25,     # MLMD INV-02 varsayılanı
        device: str | int = 0,
    ) -> None:
        weights = Path(weights)
        actual = sha256_file(weights) if weights.exists() else None
        if expected_sha256 is not None:
            # Bütünlük kontrolü isteniyorsa dosya var olmak ZORUNDA —
            # "indirilecek" diye kontrolü atlamak sessiz bir güvenlik deliği olur.
            if actual is None:
                raise IntegrityError(f"ağırlık dosyası bulunamadı: {weights}")
            if actual != expected_sha256.removeprefix("sha256:"):
                raise IntegrityError(
                    f"ağırlık hash uyuşmazlığı: beklenen {expected_sha256}, bulunan {actual}"
                )
        self._model = YOLO(str(weights))
        self._min_conf = min_confidence
        self._device = device
        stem = weights.stem
        self.model_id = f"{stem}@sha256:{actual or 'unverified'}"

    def predict(self, frame_bgr: np.ndarray) -> InferenceResult:
        """Tek kare BGR görüntüden AU-AIR dilinde tespit listesi üretir."""
        t0 = time.perf_counter()
        result = self._model.predict(
            frame_bgr, conf=self._min_conf, device=self._device, verbose=False
        )[0]
        latency_ms = (time.perf_counter() - t0) * 1000.0

        dets: list[Detection] = []
        boxes = result.boxes
        if boxes is not None:           # tespit yoksa ultralytics None dönebilir
            for i in range(len(boxes)):
                coco_id = int(boxes.cls[i].item())
                auair_name = COCO_TO_AUAIR.get(coco_id)
                if auair_name is None:  # eşlenemeyen sınıf -> ele (INV-01)
                    continue
                x1, y1, x2, y2 = (float(v) for v in boxes.xyxy[i].tolist())
                dets.append(
                    Detection(x1, y1, x2, y2, float(boxes.conf[i].item()), auair_name)
                )

        return InferenceResult(tuple(dets), latency_ms, self.model_id)


if __name__ == "__main__":
    # Duman testi: gerçek bir AU-AIR karesi üzerinde uçtan uca kare -> tespit.
    from avak.data.auair_loader import AuairLoader

    loader = AuairLoader()
    frame = loader[0]
    img = loader.read_image(frame)

    pipe = DetectionPipeline()
    pipe.predict(img)                      # warmup (ilk çağrı CUDA init içerir)
    res = pipe.predict(img)

    print(f"model: {res.model_id[:32]}...")
    print(f"latency: {res.latency_ms:.1f} ms")
    print(f"ground-truth kutu: {len(frame.boxes)} | tespit: {len(res.detections)}")
    for d in res.detections[:5]:
        print(f"  {d.cls_name:10s} conf={d.confidence:.2f} "
              f"[{d.x1:.0f},{d.y1:.0f},{d.x2:.0f},{d.y2:.0f}]")
    loader.close()
