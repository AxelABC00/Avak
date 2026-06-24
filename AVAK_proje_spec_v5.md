# AVAK v5: Aerial Vision Assurance Kit

**Alt başlık:** EASA W-shape uyumlu, Ultralytics YOLOv8 üzerine kurulu açık kaynak referans uygulama. Tek bir net tez, üç derin çekirdek, ve hepsinin doğruluğunu kanıtlayan bir fault-injection omurgası.

**v4'ten farkı (neden küçüldü):** v4 yedi katkıya yayılmıştı; bazıları sığdı (counterfactual = kırpma, ODD-kısıtlı PGD = bulanık). v5 odaklanır: **az ama derin ve doğru.** Yedi katkı → üç derin çekirdek + doğrulama omurgası. Süre 6 → 5 hafta. Amaç "çok şey yapmak" değil, **doğru işi doğru yapmak ve yaparken öğrenmek.**

---

## 0. Bu Doküman ve Öğrenme Yaklaşımı

Bu proje aynı zamanda bir **öğrenme projesi**. O yüzden:

- **Her hafta bir kavram öğreneceksin**, sadece kod yazmayacaksın. Aşağıda her hafta için "bu hafta ne öğreneceksin" notu var.
- **Claude Code'a kural:** her oturumda önce kavramı 3-5 cümleyle anlat, *neden* böyle yaptığını söyle, sonra kodu küçük parçalar halinde yaz. Tek seferde 200 satır dökme. Kullanıcı her parçayı anlamadan ilerleme.
- **Okuma → yapma bağı:** her haftanın referans okuması o haftanın koduyla doğrudan bağlı (Bölüm 14).
- Hedef: proje bittiğinde sadece bir repo'n değil, **EASA assurance, ODD, runtime monitoring ve safety-case kavramlarını gerçekten bilen** biri olman.

---

## 1. Tek Cümlede Proje

YOLOv8 + AU-AIR üzerine kurulu, havadan nesne tespiti yapan bir ML sisteminin **güvenlik argümanını (assurance case) çalışan test kanıtından otomatik üreten ve onunla senkron tutan**; sınıf-bazlı ODD ihlallerini runtime izleyen ve bu izleyicinin **doğruluğunu fault-injection ile kanıtlayan** açık kaynak W-shape referans uygulaması.

---

## 2. Tez ve Özgün Katkı

### 2.1 Tek tez

> **Bir havadan ML sisteminin güvenlik argümanı, elle değil, çalışan sistemin test kanıtından otomatik doğar ve onunla senkron kalır — bir gereksinim kırılınca argüman kendiliğinden "desteklenmiyor" hâline gelir.**

Bu açık kaynakta gerçekten yok. Headline bu. Diğer her şey bu teze kanıt üreten parçalar.

### 2.2 Üç derin çekirdek

| # | Katkı | Neden özgün/değerli | Derinlik = doğru yapmak |
|---|-------|---------------------|--------------------------|
| **★A** | Sınıf-bazlı ODD monitor | Tek sistem-ODD'si standart; sınıf-bazlı somut implementasyon yok | Monitörü **AU-AIR ground-truth'una karşı doğrula** (kendi precision/recall'u) |
| **★B** | Otomatik assurance case (GSN) | CI kanıtından beslenen, ML/CV için açık kaynak çalışan örnek yok | **Fault injection:** gereksinim kır → doğru Goal kırmızı (argüman yalan söylemiyor kanıtı) |
| **★C** | Compliance regression diff | ML CI yalnız accuracy bakar; compliance regresyonu bakılmaz | **Bilinen gerileme enjekte et → yakalıyor mu** doğrula |

### 2.3 Asıl fark: doğruluğu kanıtlamak

Bu projenin CV/portföyde fark yaratan yanı feature sayısı değil, **olgunluk:** her aracın sadece çalıştığını değil, *doğru* olduğunu fault-injection ile kanıtlıyoruz. "Monitör yazdım" değil — **"monitörün doğruluğunu kanıtladım."** Bu yaklaşım bizzat özgün bir açı.

### 2.4 Dürüst novelty sınırı

GSN, ODD, regression diff ayrı ayrı yeni değil. Novelty = **bunların EASA W-shape'e eşlenmiş, çalışan, açık kaynak, kanıtı-otomatik bir referansta birleştirilmesi** + assurance case'in sağlamlığının fault-injection ile gösterilmesi. Yeni algoritma iddiası yok; **sistem/mühendislik katkısı.** (Bkz. Bölüm 11.)

---

## 3. Yapı Taşları

Hiçbiri fork değil, hepsi dependency:

| Bileşen | Paket | Rolü |
|---------|-------|------|
| Detection + tracking | `ultralytics>=8.2,<9.0` | YOLO + tracker, tek çağrı |
| Veri | AU-AIR (Bozcani et al., 2020) | RGB + telemetri senkron |
| Schema | `pydantic>=2.0` | YAML spec parse + validate |
| Assurance case (★B) | `graphviz` | GSN grafiği render |
| Görüntü-kalitesi robustness | `opencv-python`, `numpy` | brightness/kontrast/gürültü (PGD YOK, bkz. §11) |
| Test | `pytest`, `pytest-html` | Test + rapor |
| Diff (★C) | `deepdiff` | Regression diff |
| Lint | `ruff`, `mypy` | Kalite |

> v4'teki `rtamt` (STL) ve `torchattacks` (PGD) **çıkarıldı** — opsiyonele indi (§13). Daha az bağımlılık = daha az kurulum derdi = daha çok öğrenme.

---

## 4. AU-AIR Notu

- 32.823 anotasyonlu kare, 8 sınıf, her kareye eşlik eden telemetri (lat, lon, altitude, hız, IMU).
- ODD parametrelerinin gerçek dağılımını çıkarmaya yeter; uydurma veri yok.
- **★A'nın doğrulaması bu ground-truth sayesinde mümkün** — AU-AIR seçiminin asıl sebebi bu.
- Loader: https://bozcani.github.io/auairdataset — **Pre-flight:** link çalışıyor mu doğrula. Yedek: VisDrone-DET / UAVDT.

---

## 5. Sistem Mimarisi (v5 — yalın)

```
┌───────────────────────────────────────────────────────────────────┐
│                          AVAK Pipeline v5                          │
│                                                                     │
│  ┌──────────────┐      ┌──────────────────────────┐                │
│  │ AU-AIR Replay│─────▶│ ultralytics YOLO+track    │                │
│  │ frame+telem. │      │ (dependency)              │                │
│  └──────────────┘      └────────────┬──────────────┘                │
│                                      ▼                               │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │              Assurance Layer (senin kodun)                  │    │
│  │  ┌──────────────────┐   ┌──────────────────────────────┐   │    │
│  │  │ ODD Monitor (★A) │   │ Invariant Checker (MLMD)     │   │    │
│  │  │ system+per-class │   └──────────────┬───────────────┘   │    │
│  │  │ +en yakın geçerli│                  │                    │    │
│  │  │  değer önerisi   │                  ▼                    │    │
│  │  └────────┬─────────┘   ┌──────────────────────────────┐   │    │
│  │           └────────────▶│ Decision Logger (JSONL)      │   │    │
│  │                         └──────────────┬───────────────┘   │    │
│  │                                         ▼                    │    │
│  │                         ┌──────────────────────────────┐   │    │
│  │                         │ State Machine NORMAL/HOLD     │   │    │
│  │                         └──────────────────────────────┘   │    │
│  └────────────────────────────────────────────────────────────┘    │
│                                                                     │
│  ┌──────────────────┐  ┌───────────────────┐  ┌────────────────┐   │
│  │ ImgQuality Probe │  │ Regression Diff(★C)│  │ Assurance Case │   │
│  │ ODD-sınırlı      │  │ baseline ↔ cand    │  │ Gen (★B) → GSN │   │
│  └────────┬─────────┘  └─────────┬─────────┘  └───────┬────────┘   │
│           └──────────────────────┴────────────────────┘            │
│                                   ▼                                 │
│                  ┌─────────────────────────────┐                   │
│                  │ docs/assurance_case.svg     │  ◀ tüm kanıt burada │
│                  └─────────────────────────────┘                   │
│                                                                     │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │ FAULT INJECTION (doğrulama omurgası) — §10                  │   │
│  │ gereksinim kır → Goal kırmızı mı? ihlal enjekte et→yakalıyor?│   │
│  └────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────────────────────────────────────┘
```

State machine basitleşti: sadece `NORMAL` / `HOLD` (EVADE opsiyonele gitti — bkz §13).

---

## 6. Spec Dosyaları

### 6.1 `specs/ODD.yaml` (★A)

```yaml
odd_version: "1.0"
system: "AVAK aerial object detector"

system_parameters:
  altitude_agl_m:   {range: [5, 60]}
  ground_speed_m_s: {range: [0, 15]}
  lighting:         {enum: [daylight]}
  weather:          {enum: [clear, light_cloud]}
  viewing_angle_deg:{range: [-90, -30]}

class_parameters:                 # sınıf-bazlı ek kısıt (★A çekirdeği)
  person:    {altitude_agl_m: {range: [5, 25]}, min_confidence: 0.60}
  vehicle:   {altitude_agl_m: {range: [10, 60]}, min_confidence: 0.50}
  motorbike: {altitude_agl_m: {range: [10, 40]}, min_confidence: 0.55}
  bike:      {altitude_agl_m: {range: [5, 30]},  min_confidence: 0.55}

operational_envelope:
  max_consecutive_seconds_outside_odd: 0.5
  fallback_state: "HOLD"
```

### 6.2 `specs/MLMD.yaml`

```yaml
mlmd_version: "1.0"
model: {identifier: "yolov8n.pt", source: "ultralytics 8.2.x", weights_hash: "sha256:..."}
input: {shape: [1,3,640,640], dtype: "uint8", color_space: "RGB"}
invariants:
  - {id: "INV-01", statement: "Sadece target_classes valid"}
  - {id: "INV-02", statement: "confidence < 0.25 discard"}
  - {id: "INV-03", statement: "bbox alanı < 10 px² discard"}
performance_envelope: {max_inference_latency_ms: 50, min_throughput_fps: 20}
```

### 6.3 `specs/requirements.md`
10-12 gereksinim. Örnek:
```markdown
REQ-FUNC-01   Hedef 15 m'de 200 ms içinde tespit edilmeli.
REQ-ASSUR-01  Sistem-ODD ve class-ODD ihlalleri runtime izlenmeli. (★A)
REQ-ASSUR-02  ODD monitörünün doğruluğu ground-truth'a karşı ölçülmeli. (★A doğrulama)
REQ-ASSUR-03  Güvenlik argümanı test kanıtından otomatik üretilmeli; kanıt kırılınca Goal düşmeli. (★B)
REQ-ROBUST-01 ODD-içi ±%20 parlaklıkta mAP düşüşü %10'u aşmamalı.
REQ-CI-01     Yeni sürüm compliance metriklerinde regresyon yapmamalı. (★C)
REQ-PERF-01   End-to-end karar 50 ms'yi geçmemeli (median).
```

### 6.4 `specs/traceability.csv`
```csv
req_id,description,test_file,impl_files,evidence_node,status
REQ-ASSUR-01,Per-class ODD monitoring,tests/test_assur_01.py,src/avak/assurance/odd_monitor.py,Sn-ODD,
REQ-ASSUR-02,ODD monitor accuracy vs GT,tests/test_assur_02.py,src/avak/assurance/odd_monitor.py,Sn-ODD-ACC,
REQ-ASSUR-03,Auto assurance case soundness,tests/test_assur_03.py,src/avak/assurance/assurance_case.py,Sn-CASE,
REQ-ROBUST-01,ODD-bounded image quality robustness,tests/test_robust_01.py,src/avak/robustness/img_quality_probe.py,Sn-ROB,
REQ-CI-01,Compliance regression diff,tests/test_regression_01.py,src/avak/regression/diff.py,Sn-REG,
```

### 6.5 `specs/assurance_case.yaml` (★B)
GSN: Goal → Strategy → Solution (kanıt). `assurance_case.py` her Solution'ı `traceability.csv` status'una göre yeşil/kırmızı/gri boyar.
```yaml
gsn_version: "1.0"
nodes:
  - {id: G1, type: Goal, text: "AVAK tanımlı ODD içinde kabul edilebilir güvenli"}
  - {id: S1, type: Strategy, text: "W-shape objektifleri üzerinden argüman"}
  - {id: G2, type: Goal, text: "ODD tanımlı ve doğru izleniyor"}
  - {id: G3, type: Goal, text: "Bozulma altında performans kabul edilebilir"}
  - {id: Sn-ODD,     type: Solution, evidence: REQ-ASSUR-01}
  - {id: Sn-ODD-ACC, type: Solution, evidence: REQ-ASSUR-02}
  - {id: Sn-ROB,     type: Solution, evidence: REQ-ROBUST-01}
edges:
  - {from: G1, to: S1}
  - {from: S1, to: G2}
  - {from: S1, to: G3}
  - {from: G2, to: Sn-ODD}
  - {from: G2, to: Sn-ODD-ACC}
  - {from: G3, to: Sn-ROB}
```

### 6.6 `specs/w_shape_mapping.md`
EASA Concept Paper Issue 2'den en az 6 objective ↔ artefakt (DA-01, DM-04, LM-09, IS-03, ROB-01, DA-EXP/assurance argument).

---

## 7. Modüller (yalın liste)

| Modül | Katkı | Ne yapar |
|-------|-------|----------|
| `inference/pipeline.py` | — | Ultralytics çağrısı + invariant filtre + load-time hash check (hafif) |
| `assurance/odd_monitor.py` | ★A | system + per-class ODD; ihlalde en yakın geçerli değeri de önerir (eski counterfactual, artık alçakgönüllü bir özellik) |
| `assurance/decision_logger.py` | — | Her step JSONL |
| `assurance/invariant_checker.py` | — | MLMD invariant'ları |
| `assurance/assurance_case.py` | ★B | GSN + traceability status → renkli SVG; çözülmemiş Goal varsa exit≠0 |
| `decision/state_machine.py` | — | NORMAL / HOLD |
| `robustness/img_quality_probe.py` | — | ODD-sınırlı brightness/kontrast/gürültü; mAP düşüşü tablosu (PGD YOK) |
| `regression/diff.py` | ★C | İki JSONL diff; regresyonda exit≠0 |
| `data/auair_loader.py` | — | Replay + telemetry sync + ground-truth erişimi (★A doğrulaması için) |
| `schemas.py`, `cli.py` | — | pydantic modelleri, CLI |

> **`counterfactual.py` ayrı modül olarak yok.** "En yakın geçerli değer" önerisi `odd_monitor.py` içinde küçük bir fonksiyon — dürüstçe konumlandırıldı, ayrı katkı diye şişirilmedi.

---

## 8. Dizin Yapısı (v5 — küçük)

```
avak/
├── README.md
├── LICENSE                  # Apache-2.0
├── pyproject.toml
├── CITATION.cff
├── specs/
│   ├── ODD.yaml
│   ├── MLMD.yaml
│   ├── requirements.md
│   ├── traceability.csv
│   ├── assurance_case.yaml
│   └── w_shape_mapping.md
├── src/avak/
│   ├── inference/pipeline.py
│   ├── assurance/
│   │   ├── odd_monitor.py
│   │   ├── assurance_case.py
│   │   ├── decision_logger.py
│   │   └── invariant_checker.py
│   ├── decision/state_machine.py
│   ├── robustness/img_quality_probe.py
│   ├── regression/diff.py
│   ├── data/auair_loader.py
│   ├── schemas.py
│   └── cli.py
├── tests/
│   ├── test_func_*.py
│   ├── test_assur_*.py        # 01 monitör, 02 doğruluk, 03 case soundness
│   ├── test_robust_01.py
│   ├── test_regression_01.py
│   ├── test_fault_injection.py  # doğrulama omurgası
│   └── conftest.py
├── scripts/coverage_check.py
├── docs/
│   ├── architecture.md
│   ├── w_shape_explained.md
│   └── assurance_case.svg     # OTOMATİK
└── demo/  (video + screenshots)
```

---

## 9. Haftalık Plan (5 hafta) — her hafta bir kavram

### Hafta 1 — İskelet + AU-AIR + inference
**Öğreneceğin:** Python paket yapısı (src layout, pyproject), Ultralytics API, drone telemetrisinin yapısı.
- pyproject, src layout, pre-commit, CITATION.cff
- AU-AIR loader (frame + telemetry + ground-truth)
- Ultralytics wrapper + load-time hash check + basit CLI
- **Acceptance:** `avak run --scene clip01.json` → ekranda bbox + track_id + telemetri.

### Hafta 2 — ODD kavramı + sınıf-bazlı monitor (★A)
**Öğreneceğin:** ODD nedir (EASA bağlamında), pydantic ile şema doğrulama, runtime monitoring mantığı.
- pydantic schemas + `ODD.yaml`, `MLMD.yaml`
- `odd_monitor.py` (system + per-class + en yakın geçerli değer önerisi)
- `decision_logger.py`, `invariant_checker.py`, `state_machine.py` (NORMAL/HOLD)
- **Acceptance:** Clip → `decision_log.jsonl`; yapay ODD-dışı telemetride HOLD + öneri logda.

### Hafta 3 — Doğrulama: monitör doğru mu? (★A doğrulama)
**Öğreneceğin:** Bir izleyicinin kendi doğruluğunu ölçmek (precision/recall), ground-truth kıyaslama.
- ODD monitörünü AU-AIR ground-truth'una karşı ölç: yakaladığı ihlaller gerçek mi?
- `test_assur_02.py`: monitör doğruluk metriği
- `scripts/coverage_check.py` (AU-AIR vs ODD heatmap)
- **Acceptance:** Monitör için precision/recall raporu üretilir; coverage heatmap çıkar.

### Hafta 4 — Assurance case + fault injection (★B + omurga)
**Öğreneceğin:** GSN/safety-case nedir, kanıt zinciri, "argümanın sağlamlığı" kavramı.
- `assurance_case.yaml` + `assurance_case.py` → renkli GSN SVG
- `test_fault_injection.py`: bir gereksinimi kasıtlı kır → doğru Goal kırmızıya dönüyor mu?
- **Acceptance:** `avak assurance-case` SVG üretir; fault injection testinde kırık kanıt → ilgili Goal `UNSUPPORTED`. **Bu projenin kalbi.**

### Hafta 5 — Robustness + regression + doküman + demo
**Öğreneceğin:** Görüntü-kalitesi robustness ölçümü, ML için regression testi, açık kaynak repo hijyeni.
- `img_quality_probe.py` (ODD-sınırlı brightness/kontrast/gürültü) + `test_robust_01.py`
- `regression/diff.py` (★C) + bilinen gerileme enjekte eden test
- README (mimari + assurance_case.svg gömülü + kurulum), `w_shape_explained.md`, 30-60 sn demo
- **Acceptance:** robustness tablosu; `avak regression` regresyonda exit≠0; README ile yabancı 5 dk'da çalıştırır.

---

## 10. Kabul Kriterleri — "çalışıyor" değil "doğru"

1. `pytest` GREEN: en az 5 func + 3 assur + 1 robust + 1 regression + **1 fault-injection** + 1 perf.
2. `decision_log.jsonl` schema valid; her ODD ihlali için en yakın geçerli değer önerisi içerir.
3. **★A doğruluk:** ODD monitörünün AU-AIR ground-truth'a karşı precision/recall raporu üretilir.
4. **★B sağlamlık (kalp):** fault injection testinde bir gereksinim kırılınca doğru Goal `UNSUPPORTED` olur — argüman yalan söylemez.
5. **★C:** bilinen bir gerileme enjekte edildiğinde `avak regression` yakalar, exit≠0.
6. `img_quality_probe` en az 3 perturbasyon × 2 şiddet tablosu üretir.
7. `avak assurance-case` `docs/assurance_case.svg` üretir.
8. README'de mimari, assurance case SVG, kurulum, demo; `w_shape_mapping.md` ≥6 objective.
9. GitHub Actions CI yeşil, assurance case SVG'sini artefakt yükler.

---

## 11. Bilinen Sınırlar / Dürüstlük Notları

Bunları repo'ya `docs/limitations.md` olarak da koy — "yazar sınırların farkında" sinyali olgunluktur.

1. **Lisans (ticari hedef için kritik):** Ultralytics YOLOv8 **AGPL-3.0**. Repo açık kaynak (Apache-2.0) yayınlamak sorun değil; ama **ürünleştirirsen** AGPL copyleft tetiklenir → ya Ultralytics ticari lisansı ya permissive bir detektöre geçiş gerekir. Şirket planlarken bunu unutma.
2. **Kanıt türü:** Proje, dronun güvenli *olduğunu* değil, **güvenlik kanıtının nasıl otomatik üretileceğini** gösterir. "Safety case methodology demo" — "certified safe drone" değil. README'de böyle yaz.
3. **Counterfactual'ı şişirmedik:** "En yakın geçerli değer" basit kırpma; XAI diye satılmıyor, ODD monitörünün küçük bir özelliği.
4. **Adversarial yerine görüntü-kalitesi:** Piksel-uzayı PGD'yi ODD'ye eşlemek kavramsal olarak bulanıktı; çıkardık. Brightness/kontrast/gürültü ODD içinde temiz tanımlı — onu tuttuk.
5. **Replay, canlı değil:** ODD ihlalleri yapay enjekte ediliyor. Canlı/closed-loop simülasyon opsiyonel (§13).

---

## 12. CV'de Nasıl Geçer

```
AVAK: HAVADAN GÖRÜ İÇİN W-SHAPE ASSURANCE REFERANS UYGULAMASI            tarih
• EASA W-shape döngüsünün açık kaynak yaşayan uygulamasını yayımladım; YOLOv8 + AU-AIR
  üzerine sınıf-bazlı ODD runtime monitor ve karar state machine'i entegre ettim.
• Güvenlik argümanını (GSN assurance case) test kanıtından otomatik üreten ve fault-injection
  ile sağlamlığını kanıtlayan bir üreteç geliştirdim — kanıt kırılınca argüman düğümü düşüyor.
• ODD monitörünün doğruluğunu ground-truth'a karşı ölçtüm, sürümler arası compliance
  regression diff ekledim; tüm zinciri izlenebilirlik matrisine ve CI'ya bağladım.
```

Vurgu: **olgunluk** (doğruladım, sınırları biliyorum), feature sayısı değil.

---

## 13. Opsiyonel (Çekirdek sağlam bitmeden DOKUNMA)

Bunlar projeyi büyütür — sadece çekirdek bitip sağlamsa ve zaman/istek varsa:
- **STL temporal monitor (`rtamt`):** ad-hoc süre sayacını formel temporal mantığa taşır. Akademik rigor katar.
- **Closed-loop simülasyon (Cosys-AirSim):** canlı uçuş, ODD ihlali doğal oluşur. En etkileyici demo; ayrı faz, AU-AIR replay fallback.
- **Conformal prediction:** kalibre belirsizlik. Paper için değerli, OD için zor.
- **EVADE state + mesafe-bazlı kaçınma.**

---

## 14. Referans Okuma (haftaya bağlı)

| Hafta | Oku | Neden o hafta |
|-------|-----|----------------|
| 1 | AU-AIR paper (arXiv:2001.11737), Ultralytics docs | loader + inference |
| 2 | EASA AI Concept Paper Issue 2 (ODD bölümleri), NASA NTRS-20230002398 | ODD kavramı + sınıf-bazlı |
| 3 | (precision/recall temel) | monitör doğrulama |
| 4 | GSN Community Standard v3, Denney & Pai "Dynamic Safety Cases" | assurance case + fault injection |
| 5 | TRADES (robustness sezgisi), ASAM OpenODD | probe + ODD format |

---

## 15. Claude Code Oturum Planı + Öğrenme Modu

**Her oturumda Claude Code'a kural:** (1) önce kavramı kısaca anlat ve *neden*ini söyle, (2) kodu küçük parçalar halinde yaz, (3) her parçada "bu ne yapıyor"u açıkla, (4) kullanıcı anlamadan ilerleme.

| Session | Hedef | Çıktı |
|---------|-------|-------|
| 1 | İskelet + hash check | `pip install -e .` çalışıyor |
| 2 | AU-AIR loader + pipeline | `avak run` detection görüyor |
| 3 | Schemas + ODD/MLMD specs | pydantic + class-conditional ODD |
| 4 | ODD monitor + logger + state machine | ★A çalışıyor |
| 5 | Monitör doğrulama + coverage | ★A doğruluk raporu |
| 6 | Assurance case generator | ★B — GSN SVG |
| 7 | Fault injection | ★B sağlamlık kanıtı (kalp) |
| 8 | Img-quality probe + regression diff | robustness tablosu + ★C |
| 9 | Doküman + demo + limitations.md | README, demo, dürüstlük notları |

**Mutlaka dön bana:**
- Session 4 öncesi: ODD monitör mimarisi.
- Session 7 öncesi: fault injection nasıl tasarlanacak (hangi gereksinimleri nasıl kıracağız) — projenin kalbi, birlikte tasarlayalım.

---

## 16. v4 → v5 Değişiklik Özeti

| Alan | v4 | v5 |
|------|----|----|
| Katkı | 7 (yayılmış) | 3 derin çekirdek + doğrulama omurgası |
| Süre | 6 hafta | 5 hafta |
| Bağımlılık | rtamt, torchattacks dahil | çıkarıldı (opsiyonele) |
| Counterfactual | ayrı "katkı" | ODD monitörünün küçük özelliği |
| Adversarial | ODD-kısıtlı PGD (bulanık) | temiz görüntü-kalitesi robustness |
| Asıl vurgu | feature sayısı | **doğruluğu kanıtlamak (fault injection)** |
| Öğrenme | yok | her haftaya kavram + "önce anlat" kuralı |
| Dürüstlük | dağınık | `docs/limitations.md` + §11 |
