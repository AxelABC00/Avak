"""AU-AIR üzerinde YOLO fine-tune scripti.

Kullanım: python scripts/train_model.py <model>   (örn. yolo11n | yolov8n)

Aynı hiperparametrelerle iki farklı nesli eğitir ki ★C (compliance regression
diff) karşılaştırması adil olsun: tek değişken model mimarisi.
"""

from __future__ import annotations

import sys

from ultralytics import YOLO


def main() -> None:
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows cp1254 tuzağı
    model_name = sys.argv[1] if len(sys.argv) > 1 else "yolo11n"

    if "--resume" in sys.argv:
        # Yarım kalan eğitime kaldığı epoch'tan devam et (checkpoint: last.pt).
        ckpt = f"runs/detect/runs/{model_name}_auair/weights/last.pt"
        YOLO(ckpt).train(resume=True)
        print(f"EGITIM BITTI: {model_name} (resume)")
        return

    model = YOLO(f"{model_name}.pt")
    model.train(
        data="data/auair_yolo/data.yaml",
        epochs=30,
        imgsz=640,
        batch=32,
        device=0,
        seed=42,          # tekrarlanabilirlik
        workers=4,
        project="runs",
        name=f"{model_name}_auair",
        exist_ok=True,
    )
    print(f"EGITIM BITTI: {model_name}")


if __name__ == "__main__":
    main()
