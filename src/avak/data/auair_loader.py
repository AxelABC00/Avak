"""AU-AIR veri okuyucu (replay).

Ham AU-AIR formatını (kirli: irtifa mm, tipo anahtarlar, tuhaf bbox) okuyup
projenin geri kalanının kullanacağı TEMİZ iç modele çevirir. Bu bir
"anti-corruption layer"dır: AU-AIR'a özgü tuhaflıklar sadece bu dosyada yaşar.
"""

from __future__ import annotations

import json
import math
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

# annotations.json'daki "categories" listesinin sırası = sınıf indeksi.
# bbox'taki "class" alanı bu listeye 0-indeksli işaret eder (0=Human, 1=Car, ...).
AUAIR_CLASSES = ["Human", "Car", "Truck", "Van", "Motorbike", "Bicycle", "Bus", "Trailer"]


# --- 1) Temiz iç model (ham AU-AIR'dan tamamen bağımsız) -------------------

@dataclass(frozen=True)
class Telemetry:
    """Bir karenin uçuş verisi — hepsi SI birimlerinde, temiz."""

    ts: float                   # epoch saniyesi (state machine süre ölçümü için)
    altitude_agl_m: float       # metre (ham veri mm'di, /1000 yapıldı)
    ground_speed_m_s: float     # m/s (linear_x/y/z bileşenlerinin büyüklüğü)
    latitude: float
    longitude: float
    roll: float                 # radyan (IMU angle_phi)
    pitch: float                # radyan (IMU angle_theta)
    yaw: float                  # radyan (IMU angle_psi)


@dataclass(frozen=True)
class GtBox:
    """Ground-truth (gerçek) etiket kutusu — xyxy formatında."""

    x1: int
    y1: int
    x2: int
    y2: int
    cls_id: int
    cls_name: str


@dataclass(frozen=True)
class Frame:
    """Tek bir kare: kimlik + telemetri + gerçek kutular. Görüntü tembel yüklenir."""

    image_name: str
    width: int
    height: int
    telemetry: Telemetry
    boxes: tuple[GtBox, ...]


# --- 2) Ham -> temiz dönüşüm (tüm AU-AIR tuhaflıkları burada) --------------

def _parse_box(raw: dict) -> GtBox:
    # AU-AIR bbox: {top, left, height, width} = (y, x, h, w). xyxy'ye çeviriyoruz.
    x1, y1 = int(raw["left"]), int(raw["top"])
    x2, y2 = x1 + int(raw["width"]), y1 + int(raw["height"])
    cid = int(raw["class"])
    return GtBox(x1, y1, x2, y2, cid, AUAIR_CLASSES[cid])


def _parse_frame(raw: dict) -> Frame:
    t = raw["time"]
    # AU-AIR 'time' alanı tuhaftır (ölçülerek doğrulandı): tarih/saat/sn
    # alanları SEKANSIN BAŞLANGIÇ anıdır (sekans adıyla birebir aynı) ve tüm
    # karelerde sabittir; 'ms' ise kayıt başından beri geçen MİLİSANİYEdir
    # (ardışık kareler 200 ms arayla -> 5 fps). ts = başlangıç + ms/1000.
    ts = (
        datetime(int(t["year"]), int(t["month"]), int(t["day"]),
                 int(t["hour"]), int(t["min"]), int(t["sec"]),
                 tzinfo=timezone.utc).timestamp()
        + float(t["ms"]) / 1000.0
    )
    tel = Telemetry(
        ts=ts,
        altitude_agl_m=raw["altitude"] / 1000.0,          # mm -> m  (KRİTİK dönüşüm)
        ground_speed_m_s=math.sqrt(
            raw["linear_x"] ** 2 + raw["linear_y"] ** 2 + raw["linear_z"] ** 2
        ),
        latitude=raw["latitude"],
        longitude=raw["longtitude"],                       # ham veride tipo: "longtitude"
        roll=raw["angle_phi"],
        pitch=raw["angle_theta"],
        yaw=raw["angle_psi"],
    )
    return Frame(
        image_name=raw["image_name"],
        width=int(float(raw["image_width:"])),             # ham anahtarda iki nokta var!
        height=int(float(raw["image_height"])),
        telemetry=tel,
        boxes=tuple(_parse_box(b) for b in raw["bbox"]),
    )


# --- 3) Loader: zip'leri açar, metadata'yı erken okur, görüntüyü tembel verir ---

class AuairLoader:
    """AU-AIR zip'lerinden kareleri okur.

    Metadata (annotations) baştan parse edilir (~1-2 sn). Görüntüler ise
    yalnızca istendiğinde zip'ten okunup decode edilir (2.3 GB'ı RAM'e almayız).
    """

    def __init__(
        self,
        annotations_zip: str | Path = "data/auair_annotations.zip",
        images_zip: str | Path = "data/auair_images.zip",
    ) -> None:
        self._imgs_zip = zipfile.ZipFile(images_zip)
        # zip içindeki yol "images/frame_xxx.jpg"; dosya adıyla eşlemek için index:
        self._img_index = {
            Path(n).name: n
            for n in self._imgs_zip.namelist()
            if n.lower().endswith((".jpg", ".jpeg", ".png"))
        }
        with zipfile.ZipFile(annotations_zip) as az:
            data = json.loads(az.read("annotations.json"))
        self.frames: list[Frame] = [_parse_frame(a) for a in data["annotations"]]
        # annotations.json zaman sıralı DEĞİL (ölçüldü: ardışık girdiler arası
        # negatif ts deltaları). Replay gerçek uçuş akışı olmalı -> ts'e göre
        # sırala. Sekans tarihleri ayrık olduğundan global sıralama yeterli.
        self.frames.sort(key=lambda f: f.telemetry.ts)

    def __len__(self) -> int:
        return len(self.frames)

    def __getitem__(self, idx: int) -> Frame:
        return self.frames[idx]

    def read_image(self, frame: Frame | str) -> np.ndarray:
        """Bir karenin görüntüsünü zip'ten okuyup BGR numpy dizisi olarak döndürür."""
        import cv2  # tembel: telemetri/etiket okumak OpenCV gerektirmez

        name = frame.image_name if isinstance(frame, Frame) else frame
        raw = self._imgs_zip.read(self._img_index[name])
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if img is None:  # bozuk/eksik veri — sessizce geçme
            raise ValueError(f"görüntü decode edilemedi: {name}")
        return img

    def close(self) -> None:
        self._imgs_zip.close()


if __name__ == "__main__":
    # Hızlı duman testi: ilk kareyi özetle.
    loader = AuairLoader()
    print(f"toplam kare: {len(loader)}")
    f = loader[0]
    print(f"kare: {f.image_name}  ({f.width}x{f.height})")
    t = f.telemetry
    print(f"  irtifa: {t.altitude_agl_m:.2f} m | hız: {t.ground_speed_m_s:.3f} m/s")
    print(f"  kutu sayısı: {len(f.boxes)} | ilk: {f.boxes[0] if f.boxes else '-'}")
    img = loader.read_image(f)
    print(f"  görüntü şekli: {img.shape}")
    loader.close()
