# AVAK - Aerial Vision Assurance Kit

[![3B canlandırma: dönel kavşağın üstünde drone, algılayıcının çerçeveleri ve BEKLE paneli](docs/replay.jpg)](https://axelabc00.github.io/Avak/?lang=tr)

**[3B canlandırmayı aç](https://axelabc00.github.io/Avak/?lang=tr)**: gerçek bir dönel kavşakta kaydedilmiş yedi uçuş,
algılayıcının bulduğu nesneler ve monitörün "bekle" dediği an. Tarayıcıda çalışır.

[English](README.md)

AVAK, bir drone nesne tespitçisi için güvence argümanını (assurance case) hesaplar. Bu argüman
"şunu iddia ediyoruz, çünkü kanıtı şu" diyen bir ağaçtır. Genelde elle çizilir; model ya da
veri değişse de "sorun yok" demeye devam eder. Burada her düğümün durumu, her seferinde kanıt
dosyalarından yeniden hesaplanır.

![Demo kaydından hesaplanan argüman](docs/case.svg)

En üstteki hedef **desteklenmiyor**. Bu bir hata değil, demonun gerçek sonucudur.

## Deneyin (2 dakika; GPU ve torch gerekmez)

```bash
git clone https://github.com/AxelABC00/Avak.git
cd Avak
python3 -m venv .venv && . .venv/bin/activate
pip install .
avak demo
```

Çıktının sonu:

```text
G1 is UNSUPPORTED -> demo_out/case.svg
HOLD: 33 of 47 recorded segments reach it; 3 would without the min_confidence rules
Fault injection: 85 of 85 broken inputs changed exactly the expected nodes
```

Demo, 8 gerçek uçuştan kaydedilmiş 1.000 kareyi (AU-AIR, görüntüler hariç) yeniden ölçer ve
sonuçları `demo_out/` klasörüne yazar.

## Sonuç ne diyor?

- **Tespitçi zayıf:** hazır `yolo11n`, etiketli nesnelerin %25'ini buluyor; tespitlerinin %22'si
  doğru. Ölçüt ikisi için de %50.
- **Veri, bildirilen koşulları kapsamıyor:** en yüksek hız 3,7 m/s; ODD 0-15 m/s diyor.
- **Monitör kurallarını hatasız uyguluyor**, ama yalnız tespitçinin gördüğünü bilir. Etiketlere
  göre verilmesi gereken sınıf-irtifa alarmlarının %53'ünü veriyor.
- **HOLD çok sık:** 47 kesitin 33'ü. Çoğu asgari güven kuralından geliyor.
- **Robustness ve eski modelle karşılaştırma henüz yazılmadı** (UNDEVELOPED).

Ölçütler kayıttan önce yazıldı, sonuca bakılarak değiştirilmedi. Kanıt bilerek bozulduğunda
85 denemenin 85'inde yalnız beklenen düğümler değişti:
[docs/fault_injection_matrix.md](docs/fault_injection_matrix.md).

## Kendi tespitçiniz ve veriniz

Her kare için bir JSON satırı yazın, `specs/` klasörünü kopyalayıp kendi sisteminize göre
düzenleyin, sonra `avak evaluate` ve `avak assurance-case` komutlarını çalıştırın. Biçim ve
örnek: [README.md](README.md#your-own-detector-and-data).

## Ne değildir?

Bir dronun güvenli olduğunun kanıtı ya da sertifika belgesi değildir. EASA'ya veya başka bir
standarda uyum iddia etmez. Gerçek bir dronda denenmedi; HOLD yalnız kayda yazılan bir durumdur.
Bütün sınırlar: [docs/limitations.md](docs/limitations.md). Benzer araçlar:
[README.md](README.md#related-tools).

Yazarın AU-AIR ile eğittiği modelin sonuçları daha önceki ölçümlerdir; ağırlıkları depoda yoktur.

## Lisans

Kod Apache-2.0. `demo/` içindeki veriler AU-AIR'dan gelir ve lisansı belirsizdir:
[demo/NOTICE.md](demo/NOTICE.md). İsteğe bağlı Ultralytics YOLO AGPL-3.0 lisanslıdır.
