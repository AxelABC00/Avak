# AVAK — Aerial Vision Assurance Kit

> **EASA W-shape uyumlu, açık kaynak bir havadan görü güvence (assurance) referans uygulaması.**
> Bir drone nesne-tespit yapay zekâsının güvenlik argümanını, çalışan test kanıtından
> **otomatik üretir** ve doğruluğunu **fault-injection** ile kanıtlar.

![durum](https://img.shields.io/badge/durum-erken_geliştirme-orange)
![lisans](https://img.shields.io/badge/lisans-Apache--2.0-blue)
![python](https://img.shields.io/badge/python-3.11-blue)

📖 **Hiç bilmiyorsan buradan başla:** [`docs/proje_nedir.md`](docs/proje_nedir.md) — jargonsuz, sade anlatım.
📐 **Tam teknik tasarım:** [`AVAK_proje_spec_v5.md`](AVAK_proje_spec_v5.md)

---

## İçindekiler
- [Tez](#tez)
- [Neden önemli? (problem ve boşluk)](#neden-önemli-problem-ve-boşluk)
- [Özgün katkı](#özgün-katkı)
- [Ne yapar? (somut akış)](#ne-yapar-somut-akış)
- [Mimari](#mimari)
- [Kapsam — bilinçli olarak dar](#kapsam--bilinçli-olarak-dar)
- [Hedefler (kabul ölçütleri)](#hedefler-kabul-ölçütleri)
- [Teknoloji ve veri](#teknoloji-ve-veri)
- [Proje durumu](#proje-durumu)
- [Yol haritası](#yol-haritası)
- [Dürüstlük ve sınırlar](#dürüstlük-ve-sınırlar)
- [Kurulum](#kurulum)
- [Lisans ve atıf](#lisans-ve-atıf)

---

## Tez

> **Bir havadan ML sisteminin güvenlik argümanı, elle değil, çalışan sistemin test kanıtından
> otomatik doğar ve onunla senkron kalır — bir gereksinim kırılınca argüman kendiliğinden
> "desteklenmiyor" hâline gelir.**

AVAK yapay zekânın *kendisini* yazmaz (Ultralytics YOLO11 hazır). AVAK, o yapay zekânın
**güvenli kullanıldığını gösteren kanıt zincirini** otomatikleştiren güvence katmanını yazar.

**Net amaç:** Otonom hedef/nesne tespiti yapan hava sistemleri için, güvenlik argümanını test
kanıtından otomatik üreten ve sağlamlığını fault-injection ile kanıtlayan açık kaynak
**Run-Time Assurance (RTA)** referansı — sivil çerçevede (EASA W-shape; Issue 2 uyumlu,
Proposed Issue 3 farkında) geliştirildi, askeri airworthiness dünyasına (MIL-HDBK-516C,
STANAG 4671) taşınabilir. Ayrıntı: [`docs/defense_alignment.md`](docs/defense_alignment.md).

---

## Neden önemli? (problem ve boşluk)

Havacılık ve savunmada bir yapay zekâ sistemini sahaya süremezsin; önce **"bu güvenli" diyen
yapılandırılmış bir kanıt dosyası** sunman gerekir: hangi koşullarda çalışır, sınırları ne,
bir şey ters giderse ne yapar, bunu nasıl test ettin. Avrupa havacılık otoritesi EASA'nın bunun
için tanımladığı yaşam döngüsüne **W-shape** denir.

**Boşluk:** Bu süreç bugün büyük ölçüde **elle, dağınık, Excel'le** yürütülüyor. Akademik
literatür *nasıl yapılması gerektiğini* tartışıyor; YOLO + drone repoları bol. Ama ikisini
birleştiren, **çalışan, açık kaynak, kanıtı otomatik üreten bir referans uygulama yok.**

**AVAK bu boşluğu doldurur.** Önemi de buradan gelir: bu, "bir model daha eğittim" değil,
**bir yapay zekânın güvenliğinin nasıl denetlenebilir ve kanıtlanabilir kılınacağını çalışır
halde gösteren** bir referanstır. Savunma/İHA üreticilerinin, otonomi startuplarının ve
sertifikasyon ekiplerinin hepsinin bu kanıtı üretme zorunluluğu var.

---

## Özgün katkı

Projenin değeri yeni bir algoritma değil — **kimsenin açık kaynakta düzgün birleştirmediği
güvence entegrasyonu** ve onu otomatikleştirmek. Üç derin çekirdek:

| | Katkı | Neden özgün |
|---|-------|-------------|
| **★A** | **Sınıf-bazlı ODD izleme** | Tek sistem-sınırı yerine her nesne sınıfı için ayrı operasyonel sınır; `lighting` gibi parametreler metadata varsayımı değil **görüntüden ölçülür**; ve monitörün doğruluğu **gerçek ground-truth'a karşı ölçülür** (yakaladığı ihlal gerçekten ihlal mi?). |
| **★B** | **Otomatik assurance case (GSN)** | Güvenlik argümanı test kanıtından kendiliğinden doğar; test kırılınca ilgili dal kırmızıya döner. **Headline katkı.** Açık kaynakta CI'dan beslenen çalışan örnek yok. |
| **★C** | **Compliance regression diff** | Modelin yeni sürümü güvence metriklerinde *gerilemiş* mi? Sıradan ML CI yalnız accuracy bakar; AVAK uyum regresyonunu yakalar — **gerçek bir sürüm geçişiyle gösterilir** (yolov8n → yolo11n), uydurma loglarla değil. |

**Asıl ayırt edici: doğruluğu kanıtlamak.** Çoğu proje "aracım çalışıyor" der. AVAK
**"aracım doğru"** der ve bunu **fault-injection** ile kanıtlar — kuralları kasıtlı kırıp
denetçinin gerçekten yakaladığını gösterir. Yani *"monitör yazdım"* değil,
**"monitörün doğru çalıştığını kanıtladım."** Mühendislik olgunluğu burada.

**Dürüst novelty sınırı:** GSN, ODD ve regression diff ayrı ayrı yeni değil. Katkı, bunları
EASA W-shape'e eşlenmiş, çalışan, açık kaynak ve kanıtı-otomatik tek bir referansta
birleştirmek ve sağlamlığını fault-injection ile göstermektir. Bu bir **sistem/mühendislik
katkısıdır** ve böyle sunulur.

---

## Ne yapar? (somut akış)

Gerçek AU-AIR drone verisini (kare + telemetri: irtifa, hız, GPS, IMU) replay eder. Her kare için:

1. **Model bütünlüğü:** ağırlık dosyasının parmak izi beklenenle aynı mı? Değilse sistem başlamaz.
2. **Tespit:** YOLO11 nesneleri tanır (GPU'da ~6 ms).
3. **ODD kontrolü (★A):** o anki telemetri güvenli zarfın içinde mi? Sistem + sınıf bazında.
4. **İhlalde:** en yakın geçerli değer not edilir, durum **HOLD**'a alınır.
5. **Kayıt:** kare kare `decision_log.jsonl`.
6. **Assurance case (★B):** tüm kanıttan otomatik renkli güvenlik argümanı (SVG) üretilir.

Ek araçlar: ODD-sınırlı görüntü-kalitesi robustness ölçümü, sürümler arası compliance diff (★C).

---

## Mimari

```
 AU-AIR replay ──▶ YOLO11 (dependency) ──┐
 (kare+telemetri)                         ▼
                          ┌─────────── Assurance Layer (öz kod) ───────────┐
                          │  ODD Monitor (★A) │ Invariant Checker          │
                          │        │                    │                   │
                          │        ▼                    ▼                   │
                          │  Decision Logger (JSONL) ─▶ State Machine        │
                          │                                NORMAL / HOLD     │
                          └───────────────────┬───────────────────────────┘
                                              ▼
   ImgQuality Probe   Regression Diff (★C)   Assurance Case Gen (★B)
          └──────────────────┴────────────────────┘
                              ▼
              docs/assurance_case.svg   ◀── tüm kanıtın bağlandığı omurga
                              ▲
              FAULT INJECTION ─┘  (gereksinimi kır → doğru düğüm kırmızı mı?)
```

---

## Kapsam — bilinçli olarak dar

Kapsam yönetimi projenin temel ilkesidir: az sayıda bileşen, derinlemesine ve **doğrulanmış**
biçimde geliştirilir. Her bileşenin kabul ölçütü "çalışması" değil, doğruluğunun kanıtlanmasıdır.

**Çekirdek (yapılır):** AU-AIR loader · inference wrapper · sınıf-bazlı ODD monitor ·
invariant checker · decision logger · state machine (NORMAL/HOLD) · ODD-sınırlı görüntü-kalitesi
probe · regression diff · otomatik assurance case · fault-injection doğrulaması.

**Kapsam dışı / opsiyonel (çekirdek bitmeden yapılmaz):** STL temporal mantık · closed-loop
simülasyon (AirSim) · conformal prediction · EVADE/kaçınma · PGD adversarial · web dashboard ·
sentetik veri. Bunlar bilinçli olarak ertelendi; gerekçeler [`AVAK_proje_spec_v5.md`](AVAK_proje_spec_v5.md)
Bölüm 13'te.

> Kapsam disiplini bir tasarım kararıdır: dar tutulan çekirdek, her bileşenin fault-injection
> ile doğrulanmasına imkân verir.

---

## Hedefler (kabul ölçütleri)

Proje aşağıdaki ölçülebilir hedefler karşılandığında ilk sürümünü (v1.0) yayınlar:

1. **ODD monitörü doğrulanmış:** AU-AIR ground-truth'una karşı precision/recall raporu üretilir;
   `lighting` parametresi görüntüden ölçülür, eşikleri veri dağılımından türetilir.
2. **Assurance case sağlam:** `avak assurance-case` GSN grafiğini üretir; fault-injection
   testinde kasıtlı kırılan gereksinim, ilgili hedef düğümünü `UNSUPPORTED` durumuna düşürür.
3. **Regresyon yakalanır:** `avak regression`, iki gerçek model sürümü (yolov8n → yolo11n)
   arasındaki uyum farkını raporlar; enjekte edilen bilinen gerileme tespit edilir (exit ≠ 0).
4. **Performans zarfı:** uçtan uca karar süresi medyan 50 ms altında kalır.
5. **Sürekli entegrasyon:** tüm testler CI'da yeşildir; assurance case SVG'si CI artefaktı
   olarak yayınlanır.

---

## Teknoloji ve veri

| | |
|---|---|
| **Model** | Ultralytics YOLO11n (hazır, dependency; yolov8n yalnız ★C regression baseline'ı) |
| **Veri** | AU-AIR — 32.823 etiketli kare, **telemetrili** (irtifa 2.8–30.6 m, hız 0–4.5 m/s), 8 sınıf, CC-BY |
| **Diller/araçlar** | Python 3.11 · pydantic · OpenCV · graphviz · pytest · ruff · mypy |
| **Donanım** | GPU (geliştirme: RTX 5070, CUDA 12.8, torch cu128) |
| **Lisans** | Kendi kodu Apache-2.0 |

> **Veri notu:** AU-AIR'ın resmi linki çöküktü; çalışan bir ayna (Google Drive + gdown) ile
> kurtarıldı ve formatı doğrulandı. Ham veri "kirli" (irtifa mm, anahtar tipo'ları); loader
> bunu tek noktada temizler. Ayrıntı: [`docs/proje_nedir.md`](docs/proje_nedir.md).

---

## Proje durumu

**Erken geliştirme — temel ve veri hattı kuruldu, güvence çekirdeği henüz başlıyor.**

| Aşama | Durum |
|-------|-------|
| Repo, lisans, yönetişim (CLAUDE.md, agent'lar) | ✅ Tamam |
| Ortam: torch cu128 + RTX 5070 + YOLO inference (6 ms) | ✅ Doğrulandı |
| AU-AIR verisi: yerelde, format + telemetri doğrulandı (32.823/32.823 hizalı) | ✅ Tamam |
| **AU-AIR loader** (anti-corruption layer, lint+tip temiz, test edildi) | ✅ **Tamam** |
| Inference wrapper (YOLO + invariant) | ⏳ Sıradaki |
| ODD monitor (★A) · assurance case (★B) · regression (★C) · fault injection | ⬜ Planlı |

---

## Yol haritası

1. **İskelet & veri** — paket, AU-AIR loader, inference wrapper *(devam ediyor)*
2. **Specs & ODD** — pydantic şemalar, sınıf-bazlı ODD, MLMD invariant'ları
3. **ODD monitor + doğrulama (★A)** — runtime izleme, ground-truth'a karşı precision/recall
4. **Assurance case + fault injection (★B)** — GSN üreteç, "argüman yalan söylemiyor" kanıtı
5. **Robustness + regression (★C) + doküman + demo**

Ayrıntılı haftalık plan: [`AVAK_proje_spec_v5.md`](AVAK_proje_spec_v5.md) Bölüm 9.

---

## Dürüstlük ve sınırlar

- **Sertifikalı güvenli bir dron değil** — güvenliğin *kanıtının nasıl üretileceğini* gösteren
  bir metodoloji/referans uygulamadır.
- **Yeni bir AI algoritması değil** — katkı güvence entegrasyonu ve otomasyonudur.
- **Replay'dir, canlı uçuş değil** — canlı simülasyon opsiyonel/ileriki adımdır.
- **Lisans:** kendi kodu Apache-2.0; bağımlılık Ultralytics YOLO **AGPL-3.0** — ticari
  kullanımda copyleft tetiklenir.
- **Askeri standart iddiası yok:** savunma çerçeveleriyle hiza **kavramsaldır**
  ([`docs/defense_alignment.md`](docs/defense_alignment.md)); hiçbir STANAG/MIL sertifikasyonu
  iddia edilmez.

Tüm sınırlar: [`docs/limitations.md`](docs/limitations.md).

---

## Kurulum

> Henüz erken geliştirme; uçtan uca CLI tamamlanınca güncellenecek.

```bash
git clone https://github.com/AxelABC00/Avak.git
cd Avak
python -m venv .venv && . .venv/Scripts/activate   # Windows
pip install -e ".[dev]"
# AU-AIR verisi (gdown ile): bkz. docs/proje_nedir.md
```

---

## Lisans ve atıf

- **Lisans:** Apache-2.0 ([`LICENSE`](LICENSE))
- **Atıf:** [`CITATION.cff`](CITATION.cff)

Geri bildirim, hata bildirimi ve katkı önerileri GitHub issue'ları üzerinden kabul edilir.
