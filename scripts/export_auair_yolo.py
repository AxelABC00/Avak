"""AU-AIR zip'lerini Ultralytics YOLO eğitim formatına çevirir.

Dürüstlük kuralı: train/val ayrımı VİDEO SEKANSINA göre yapılır (rastgele kare
ayrımı, ardışık neredeyse-özdeş karelerin iki tarafa sızmasına — temporal
leakage — yol açar ve metrikleri yapay şişirir).

Çıktı düzeni (Ultralytics standardı):
    data/auair_yolo/
      images/{train,val}/*.jpg     (zip'ten byte kopyası, re-encode yok)
      labels/{train,val}/*.txt     (class cx cy w h — normalize)
      data.yaml
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from avak.data.auair_loader import AUAIR_CLASSES, AuairLoader, Frame

# Val sekansları: farklı iki gün, toplam ~%16 (29 Ağu + 5 Eyl öğleden sonra)
VAL_SEQUENCES = {"20190829091111", "20190905142119"}

ROOT = Path("data/auair_yolo")


def sequence_of(frame: Frame) -> str:
    return frame.image_name.split("_")[1]


def label_lines(frame: Frame) -> list[str]:
    """Bir karenin YOLO etiket satırları (normalize cx, cy, w, h)."""
    lines: list[str] = []
    for b in frame.boxes:
        # sınırlara kırp — birkaç kutu görüntü dışına taşıyor
        x1, y1 = max(0, b.x1), max(0, b.y1)
        x2, y2 = min(frame.width, b.x2), min(frame.height, b.y2)
        if x2 <= x1 or y2 <= y1:
            continue  # dejenere kutu
        cx = (x1 + x2) / 2 / frame.width
        cy = (y1 + y2) / 2 / frame.height
        w = (x2 - x1) / frame.width
        h = (y2 - y1) / frame.height
        lines.append(f"{b.cls_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
    return lines


def main() -> None:
    loader = AuairLoader()
    imgs_zip = zipfile.ZipFile("data/auair_images.zip")

    for split in ("train", "val"):
        (ROOT / "images" / split).mkdir(parents=True, exist_ok=True)
        (ROOT / "labels" / split).mkdir(parents=True, exist_ok=True)

    counts = {"train": 0, "val": 0}
    for frame in loader.frames:
        split = "val" if sequence_of(frame) in VAL_SEQUENCES else "train"
        img_out = ROOT / "images" / split / frame.image_name
        if not img_out.exists():  # idempotent: tekrar çalıştırma güvenli
            img_out.write_bytes(imgs_zip.read(f"images/{frame.image_name}"))
        lbl_out = ROOT / "labels" / split / (Path(frame.image_name).stem + ".txt")
        lbl_out.write_text("\n".join(label_lines(frame)), encoding="ascii")
        counts[split] += 1

    yaml_text = (
        f"path: {ROOT.resolve().as_posix()}\n"
        "train: images/train\n"
        "val: images/val\n"
        f"names: {dict(enumerate(AUAIR_CLASSES))}\n"
    )
    (ROOT / "data.yaml").write_text(yaml_text, encoding="utf-8")

    total = counts["train"] + counts["val"]
    print(f"train: {counts['train']} kare | val: {counts['val']} kare "
          f"(%{100 * counts['val'] // total} val)")
    print(f"data.yaml -> {ROOT / 'data.yaml'}")
    loader.close()
    imgs_zip.close()


if __name__ == "__main__":
    main()
