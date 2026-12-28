"""REQ-FUNC-02: yanlış ağırlıkla sistem başlamaz; model sınıfları doğru adla kaydedilir.

torch/ultralytics gerekmez: yerlerine sahte modüller konur, sınanan AVAK'ın kendi kodudur.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from avak.data.auair_loader import AUAIR_CLASSES
from avak.inference.pipeline import DetectionPipeline, IntegrityError

COCO_HEAD = ["person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck"]


class _Scalar(float):
    def item(self) -> float:
        return float(self)


def _install_fake_yolo(monkeypatch: pytest.MonkeyPatch, names: list[str]) -> list[str]:
    """Her sınıftan bir kutu döndüren sahte YOLO; yüklenen ağırlıkları listeler."""
    loaded: list[str] = []

    class Boxes:
        def __init__(self) -> None:
            self.cls = [_Scalar(i) for i in range(len(names))]
            self.conf = [_Scalar(0.9)] * len(names)
            self.xyxy = np.tile([0.0, 0.0, 50.0, 50.0], (len(names), 1))

        def __len__(self) -> int:
            return len(names)

    class FakeYolo:
        def __init__(self, weights: str) -> None:
            loaded.append(weights)

        def predict(self, *_: object, **__: object) -> list[SimpleNamespace]:
            return [SimpleNamespace(boxes=Boxes(), names=dict(enumerate(names)))]

    module = ModuleType("ultralytics")
    module.YOLO = FakeYolo  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ultralytics", module)
    return loaded


@pytest.fixture
def weights(tmp_path: Path) -> Path:
    path = tmp_path / "model.pt"
    path.write_bytes(b"weights")
    return path


def test_wrong_hash_refuses_to_start(monkeypatch: pytest.MonkeyPatch, weights: Path) -> None:
    loaded = _install_fake_yolo(monkeypatch, COCO_HEAD)
    with pytest.raises(IntegrityError):
        DetectionPipeline(weights, expected_sha256="sha256:" + "0" * 64, device="cpu")
    assert loaded == []         # model belleğe hiç alınmadı


def test_missing_weights_refuse_to_start(tmp_path: Path) -> None:
    with pytest.raises(IntegrityError):
        DetectionPipeline(tmp_path / "yok.pt", expected_sha256="sha256:" + "0" * 64)


def test_matching_hash_starts(monkeypatch: pytest.MonkeyPatch, weights: Path) -> None:
    loaded = _install_fake_yolo(monkeypatch, COCO_HEAD)
    digest = hashlib.sha256(b"weights").hexdigest()
    pipe = DetectionPipeline(weights, expected_sha256=f"sha256:{digest}", device="cpu")
    assert loaded == [str(weights)] and pipe.model_id == f"model@sha256:{digest}"


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (COCO_HEAD, ["Human", "Bicycle", "Car", "Motorbike", "Bus", "Truck"]),
        (AUAIR_CLASSES, AUAIR_CLASSES),     # fine-tuned model: 1=Car, "Bicycle" değil
    ],
)
def test_classes_mapped_by_name(
    monkeypatch: pytest.MonkeyPatch, weights: Path, names: list[str], expected: list[str]
) -> None:
    _install_fake_yolo(monkeypatch, names)
    result = DetectionPipeline(weights, device="cpu").predict(np.zeros((60, 60, 3), np.uint8))
    assert [d.cls_name for d in result.detections] == expected


def test_assurance_layer_imports_without_torch_or_opencv() -> None:
    """Hafif kurulum sözü: CLI, torch/ultralytics/cv2 yüklemeden açılır."""
    code = (
        "import sys, avak.cli; "
        "print([m for m in ('torch', 'ultralytics', 'cv2') if m in sys.modules])"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
