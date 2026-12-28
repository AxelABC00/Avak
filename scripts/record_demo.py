"""demo/ klasöründeki kaydı üretir (AU-AIR verisi + `pip install -e ".[inference]"` gerekir).

    python scripts/record_demo.py --weights yolo11n.pt --out demo

Kare seçimi sabit kuralla yapılır, sonuca bakılarak DEĞİL: 8 uçuşun her birinden, uçuş
boyunca eşit aralıklı 5 pencere x 25 ardışık kare = 1000 kare. Görüntü kaydedilmez.
"""

from __future__ import annotations

import argparse
import gzip
import json
import tempfile
from itertools import groupby
from pathlib import Path

import numpy as np

from avak.assurance.decision_logger import DecisionLogger
from avak.data.auair_loader import AuairLoader
from avak.inference.pipeline import DetectionPipeline, sha256_file
from avak.runner import run_frames
from avak.schemas import load_mlmd, load_odd

WINDOWS_PER_FLIGHT = 5
FRAMES_PER_WINDOW = 25


def select_indices(loader: AuairLoader) -> list[int]:
    def flight(i: int) -> str:
        return loader[i].image_name[: len("frame_20190829091111")]

    out: list[int] = []
    for _, group in groupby(range(len(loader)), key=flight):
        flight_idx = list(group)
        step = len(flight_idx) // WINDOWS_PER_FLIGHT
        for w in range(WINDOWS_PER_FLIGHT):
            start = w * step + (step - FRAMES_PER_WINDOW) // 2      # dilimin ortası
            out += flight_idx[start : start + FRAMES_PER_WINDOW]
    return out


def write_gz(path: Path, data: bytes) -> None:
    path.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))  # mtime=0: aynı girdi, aynı özet
    print(f"{path}  {path.stat().st_size / 1024:.0f} KB  sha256 {sha256_file(path)}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--weights", default="yolo11n.pt")
    p.add_argument("--out", type=Path, default=Path("demo"))
    args = p.parse_args()

    odd, mlmd = load_odd(), load_mlmd()
    loader = AuairLoader()
    pipe = DetectionPipeline(args.weights, expected_sha256=mlmd.model.weights_hash)
    pipe.predict(np.zeros((1080, 1920, 3), np.uint8))       # ısınma: ilk çağrı ölçülmez
    indices = select_indices(loader)

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log.jsonl"
        with DecisionLogger(log) as logger:
            run_frames(loader, pipe, odd, mlmd, indices, logger)
        args.out.mkdir(parents=True, exist_ok=True)
        write_gz(args.out / "recording.jsonl.gz", log.read_bytes())

    labels = "".join(
        json.dumps({"frame": f.image_name,
                    "boxes": [[b.x1, b.y1, b.x2, b.y2, b.cls_name] for b in f.boxes]}) + "\n"
        for f in (loader[i] for i in indices)
    )
    write_gz(args.out / "ground_truth.jsonl.gz", labels.encode())
    loader.close()


if __name__ == "__main__":
    main()
