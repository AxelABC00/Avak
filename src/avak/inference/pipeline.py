"""Ultralytics YOLO çevresinde ince inference wrapper.

Üç sorumluluk:
1. YOLO çıktısını projenin temiz iç modeline (`Detection`) çevirmek —
   Ultralytics API'sine bağımlılık yalnızca bu dosyada yaşar.
2. Model sınıflarını AU-AIR sınıf diline eşlemek (★A doğrulaması için şart).
   Eşleme sınıf ADIYLA yapılır, indeksle değil: AU-AIR'da eğitilmiş modelde
   1=Car iken COCO'da 1=bicycle'dır; indeksle eşlemek sınıfları sessizce karıştırır.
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

from avak.data.auair_loader import AUAIR_CLASSES

# COCO sınıf adı -> AU-AIR sınıf adı. Yalnızca eşleşebilen sınıflar;
# listede olmayan tüm COCO tespitleri (kuş, uçak, ...) elenir (MLMD INV-01 ruhu).
COCO_TO_AUAIR: dict[str, str] = {
    "person": "Human",
    "bicycle": "Bicycle",
    "car": "Car",
    "motorcycle": "Motorbike",
    "bus": "Bus",
    "truck": "Truck",
    # "Van" ve "Trailer" -> COCO'da karşılığı yok (bkz. modül docstring'i)
}


def to_auair_class(model_class_name: str) -> str | None:
    """Modelin sınıf adını AU-AIR diline çevirir; karşılığı yoksa None (elenir)."""
    if model_class_name in AUAIR_CLASSES:      # AU-AIR'da eğitilmiş model
        return model_class_name
    return COCO_TO_AUAIR.get(model_class_name)


def pick_device() -> str:
    """Eldeki en hızlı torch cihazı: CUDA, Apple MPS, yoksa CPU."""
    import torch

    if torch.cuda.is_available():
        return "cuda:0"
    return "mps" if torch.backends.mps.is_available() else "cpu"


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


def verify_weights(path: str | Path, expected_sha256: str) -> None:
    """Dosya yoksa ya da parmak izi beklenenle aynı değilse IntegrityError."""
    path = Path(path)
    # Dosya var olmak ZORUNDA — "indirilecek" diye kontrolü atlamak sessiz bir
    # güvenlik deliği olur.
    if not path.exists():
        raise IntegrityError(f"ağırlık dosyası bulunamadı: {path}")
    actual = sha256_file(path)
    if actual != expected_sha256.removeprefix("sha256:"):
        raise IntegrityError(
            f"ağırlık hash uyuşmazlığı: beklenen {expected_sha256}, bulunan {actual}"
        )


class DetectionPipeline:
    """YOLO'yu yükler, bütünlüğünü doğrular, kareleri temiz modele çevirir."""

    def __init__(
        self,
        weights: str | Path = "yolo11n.pt",
        expected_sha256: str | None = None,
        min_confidence: float = 0.25,     # MLMD INV-02 varsayılanı
        device: str | None = None,        # None -> pick_device()
    ) -> None:
        weights = Path(weights)
        if expected_sha256 is not None:
            verify_weights(weights, expected_sha256)
        actual = sha256_file(weights) if weights.exists() else None
        # Tembel import: torch/ultralytics yalnız gerçek çıkarımda gerekir
        # (pip install "avak[inference]"); güvence katmanı onlarsız çalışır.
        from ultralytics import YOLO

        self._model = YOLO(str(weights))
        self._min_conf = min_confidence
        self._device = device if device is not None else pick_device()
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
                auair_name = to_auair_class(result.names[int(boxes.cls[i].item())])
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
