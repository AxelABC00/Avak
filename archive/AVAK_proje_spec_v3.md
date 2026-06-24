# AVAK v3: Aerial Vision Assurance Kit

**Alt başlık:** EASA W-shape lifecycle uyumlu, Ultralytics YOLOv8 üzerine inşa edilmiş açık kaynak referans uygulama. İçinde dört özgün katkı: sınıf-bazlı ODD, runtime counterfactual logging, ODD-kısıtlı adversarial robustness testi, compliance regression diff.

**v2'den farkı:** v2 sadece W-shape iskeleti idi. v3 buna dört küçük ama yeni tasarım katkısı ekler. Sonuç hâlâ 5 haftada bitirilebilir; kapsam patlamadı.

---

## 1. Tek Cümlede Proje

CV pipeline'ı (Ultralytics YOLOv8 + AU-AIR datası) üzerine kurulmuş, EASA AI Concept Paper Issue 2'deki W-shape geliştirme döngüsünün asgari yaşayan uygulaması; runtime'da ODD ve invariant ihlallerini sınıf-bazlı izleyen, counterfactual açıklamalar üreten, ODD-içi adversarial dayanıklılığı ölçen ve model versiyonları arası compliance regresyonunu tespit eden açık kaynak referans repo.

---

## 2. Motivasyon ve Boşluk

Açık kaynakta YOLO + drone repoları bol. EASA W-shape üzerine akademik makaleler dolu. Açık kaynak çalıştırılabilir referans uygulama yok. Senin yapacağın iş bu boşluğu doldurmak.

Üstüne v3'teki dört ek, projeyi "var olanı birleştirme" seviyesinden "küçük ama yeni katkılar içeren referans uygulama" seviyesine çıkarır. Dördü de literatürde tartışılan ama açık kaynak implementasyonu olmayan konular:

| Katkı | Literatürde durum | AVAK katkısı |
|-------|------------------|--------------|
| Sınıf-bazlı ODD | Tek sistem-ODD'si standart, sınıf-bazlı tartışılıyor (NASA NTRS) | İlk somut YAML şeması + monitor |
| Counterfactual decision logging | EASA "explainability" objektifi var, somut yöntem yok | Her ihlalde "ne değişseydi geçerdi" çıktısı |
| ODD-kısıtlı adversarial robustness | Robustness testi sınırsız epsilon ile yapılıyor | Perturbasyonu ODD içinde tutarak ölçüm |
| Compliance regression diff | ML CI yalnız accuracy bakıyor | Compliance metriklerini sürümler arası diff |

---

## 3. Yapı Taşları

Hiçbiri fork değil, hepsi dependency:

| Bileşen | Paket | Rolü |
|---------|-------|------|
| Detection + tracking | `ultralytics>=8.2,<9.0` | YOLO + ByteTrack/BoT-SORT, tek çağrı |
| Veri | AU-AIR (Bozcani et al., 2020) | RGB + telemetri (altitude, hız, GPS) senkron |
| Schema | `pydantic>=2.0` | YAML spec parse + validate |
| Adversarial | `torchattacks>=3.5` | PGD/FGSM hazır implementasyonu |
| Test | `pytest`, `pytest-html`, `pytest-benchmark` | Test + rapor |
| Diff | `deepdiff` | Regression diff için |
| Lint | `ruff`, `mypy` | Kalite |

---

## 4. AU-AIR Notu

- 32.823 anotasyonlu kare, 8 sınıf (person, car, van, truck, motorbike, bike, bus, trailer).
- Her kareye eşlik eden meta: lat, lon, altitude, hız, IMU.
- Bunlar ODD parametrelerinin gerçek dağılımını çıkarmak için yeterli; uydurma veri gerektirmez.
- Resmi loader: https://bozcani.github.io/auairdataset

**Pre-flight check:** İndirme linki çalışıyor mu doğrula. Yedek: VisDrone-DET (telemetri yok, manuel ekleyebilirsin) veya UAVDT.

---

## 5. Sistem Mimarisi

```
┌─────────────────────────────────────────────────────────────────────────┐
│                            AVAK Pipeline                                  │
│                                                                           │
│   ┌──────────────────┐         ┌──────────────────────────────────┐     │
│   │ AU-AIR Replay    │────────▶│  ultralytics YOLO + ByteTrack    │     │
│   │ frame + telem.   │         │  (dependency, sen yazmıyorsun)   │     │
│   └──────────────────┘         └────────────────┬─────────────────┘     │
│                                                   │                       │
│                                                   ▼                       │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │                   Assurance Layer (senin kodun)                  │   │
│   │                                                                   │   │
│   │   ┌─────────────────┐    ┌──────────────────┐                   │   │
│   │   │ ODD Monitor     │    │ Invariant        │                   │   │
│   │   │ • system-level  │    │ Checker (MLMD)   │                   │   │
│   │   │ • per-class ←★1 │    └────────┬─────────┘                   │   │
│   │   └────────┬────────┘             │                              │   │
│   │            │                       │                              │   │
│   │            ▼                       ▼                              │   │
│   │   ┌──────────────────────────────────────────┐                   │   │
│   │   │  Decision Logger                          │                   │   │
│   │   │  • JSONL stream                           │                   │   │
│   │   │  • counterfactual on violation ←★2       │                   │   │
│   │   └──────────────────┬───────────────────────┘                   │   │
│   │                       │                                            │   │
│   │                       ▼                                            │   │
│   │   ┌─────────────────────────┐                                    │   │
│   │   │ State Machine            │                                    │   │
│   │   │ NORMAL / EVADE / HOLD    │                                    │   │
│   │   └─────────────────────────┘                                    │   │
│   └───────────────────────────────────────────────────────────────────┘   │
│                                                                            │
│   ┌───────────────────────────────┐     ┌─────────────────────────────┐  │
│   │ Robustness Probe ←★3          │     │ Regression Diff ←★4         │  │
│   │ ODD-kısıtlı PGD/FGSM         │     │ baseline.jsonl vs candidate │  │
│   └───────────────────────────────┘     └─────────────────────────────┘  │
│                                                                            │
└──────────────────────────────────────────────────────────────────────────┘
```

★1-4: v3'teki dört özgün katkı.

---

## 6. Compliance Spec Dosyaları

### 6.1 `specs/ODD.yaml` (★1 — sınıf-bazlı genişletmeli)

```yaml
odd_version: "1.0"
system: "AVAK aerial object detector"

# Sistem seviyesinde temel ODD
system_parameters:
  altitude_agl_m:        {range: [5, 60]}
  ground_speed_m_s:      {range: [0, 15]}
  lighting:              {enum: [daylight]}
  weather:               {enum: [clear, light_cloud]}
  viewing_angle_deg:     {range: [-90, -30]}

# Sınıfa özel ek kısıtlar (★1)
# Bir sınıf detect edildiğinde hem sistem-ODD hem class-ODD karşılanmalı
class_parameters:
  person:
    altitude_agl_m:      {range: [5, 25]}   # daha düşük altitude'de güvenli
    min_confidence:      0.60
  vehicle:               # car|van|truck|bus|trailer için ortak
    altitude_agl_m:      {range: [10, 60]}
    min_confidence:      0.50
  motorbike:
    altitude_agl_m:      {range: [10, 40]}
    min_confidence:      0.55
  bike:
    altitude_agl_m:      {range: [5, 30]}
    min_confidence:      0.55

operational_envelope:
  max_consecutive_seconds_outside_odd: 0.5
  fallback_state: "HOLD"
```

### 6.2 `specs/MLMD.yaml`

```yaml
mlmd_version: "1.0"
model:
  identifier: "yolov8n.pt"
  source: "ultralytics 8.2.x"
  weights_hash: "sha256:..."
input:
  shape: [1, 3, 640, 640]
  dtype: "uint8"
  color_space: "RGB"
output:
  schema: "ultralytics.engine.results.Results"
invariants:
  - {id: "INV-01", statement: "Sadece target_classes valid"}
  - {id: "INV-02", statement: "confidence < 0.25 discard"}
  - {id: "INV-03", statement: "bbox alanı < 10 px² discard"}
performance_envelope:
  max_inference_latency_ms: 50
  min_throughput_fps: 20
```

### 6.3 `specs/requirements.md`

10-15 gereksinim. Örnek:

```markdown
**REQ-FUNC-01** Sistem, 15 m mesafedeki 0.5 m çapındaki bir hedefi 200 ms içinde tespit etmelidir.

**REQ-ASSUR-01** Sistem-ODD ve class-ODD ihlalleri runtime'da izlenmelidir.

**REQ-ASSUR-02** Her ODD ihlali için counterfactual açıklama log'a yazılmalıdır.

**REQ-ROBUST-01** Sistem, ODD'nin lighting parametresi içinde tutulan ±%20 parlaklık 
perturbasyonu altında mAP düşüşü %10'u aşmamalıdır.

**REQ-CI-01** Yeni model versiyonu, baseline'a göre compliance metriklerinde regresyon 
yapmamalıdır.

**REQ-PERF-01** End-to-end inference + karar 50 ms'yi geçmemelidir (median).
```

### 6.4 `specs/traceability.csv`

```csv
req_id,description,test_file,impl_files,status,evidence
REQ-FUNC-01,Detect 0.5m target at 15m within 200ms,tests/test_func_01.py,src/avak/inference/pipeline.py,,
REQ-ASSUR-01,Runtime ODD monitoring (system + per-class),tests/test_assur_01.py,src/avak/assurance/odd_monitor.py,,
REQ-ASSUR-02,Counterfactual logging,tests/test_assur_02.py,src/avak/assurance/counterfactual.py,,
REQ-ROBUST-01,ODD-constrained adversarial robustness,tests/test_robust_01.py,src/avak/robustness/odd_constrained_probe.py,,
REQ-CI-01,Compliance regression diff,tests/test_regression_01.py,src/avak/regression/diff.py,,
...
```

### 6.5 `specs/w_shape_mapping.md`

EASA Concept Paper Issue 2'deki en az 6 objective'i artefakta bağlayan tablo (örnek):

| EASA Objective | Açıklama | Repo Artefaktı |
|---------------|----------|----------------|
| DA-01 Trustworthiness analysis | Sistem seviyesinde güven analizi | `docs/trustworthiness.md` |
| DM-04 Data completeness vs ODD | Eğitim verisi ODD'yi kapsamalı | `scripts/coverage_check.py` çıktısı |
| LM-09 Output specification | Çıktı garantileri | `specs/MLMD.yaml` invariants |
| IS-03 Runtime monitoring | Runtime ODD denetimi | `src/avak/assurance/odd_monitor.py` |
| EXP-02 Explainability | Karar açıklanabilirliği | `src/avak/assurance/counterfactual.py` |
| ROB-01 Adversarial robustness | Bozulma altında performans | `src/avak/robustness/odd_constrained_probe.py` |

---

## 7. Modüller

### 7.1 `src/avak/inference/pipeline.py`
Çok ince wrapper. Ultralytics çağrısı + invariant filtreleme.

### 7.2 `src/avak/assurance/odd_monitor.py` (★1)
İki seviyeli kontrol:
- **System-level:** telemetri ↔ `system_parameters` karşılaştırması.
- **Per-class:** her tespit edilen sınıf için, o anki telemetri o sınıfın `class_parameters` kısıtlarını da sağlamalı.

İhlal varsa `OddViolation(ts, level, parameter, value, expected, class_id|None)` üretir.

### 7.3 `src/avak/assurance/counterfactual.py` (★2)
ODD violation aldığında "minimum değişiklikle hangi durumda compliant olunurdu" hesaplar.

```python
def compute_counterfactual(violation: OddViolation, odd: ODD) -> Counterfactual:
    """
    Tek parametrede ihlal: o parametrenin valid aralığına en yakın değeri öner.
    Çoklu ihlal: her ihlal eden parametre için ayrı counterfactual.
    """
    return Counterfactual(
        parameter=violation.parameter,
        actual_value=violation.value,
        nearest_valid=...,
        delta=...,
        rationale=f"{violation.parameter} valid range: {violation.expected}"
    )
```

`decision_logger` her violation log'una bunu otomatik ekler.

### 7.4 `src/avak/assurance/decision_logger.py`
Her step için JSONL kaydı:

```json
{
  "ts": "2026-05-14T10:23:45.123Z",
  "frame_id": 1234,
  "telemetry": {"altitude_agl_m": 65, "speed_m_s": 8.2, ...},
  "detections": [{"track_id": 7, "class": "car", "conf": 0.83}],
  "odd_state": "VIOLATED",
  "violations": [
    {
      "level": "system",
      "parameter": "altitude_agl_m",
      "value": 65,
      "expected": "[5, 60]",
      "counterfactual": {"nearest_valid": 60, "delta": -5}
    }
  ],
  "action": "HOLD",
  "model_id": "yolov8n@sha256:..."
}
```

### 7.5 `src/avak/assurance/invariant_checker.py`
MLMD invariant'larını uygular (confidence threshold, bbox area).

### 7.6 `src/avak/decision/state_machine.py`
3 state: `NORMAL`, `EVADE`, `HOLD`. Geçişler:
- `NORMAL → EVADE`: en yakın hedef `min_safe_distance_m` altına düştü
- `* → HOLD`: ODD ihlali süresi `max_consecutive_seconds_outside_odd` aştı
- `EVADE → NORMAL`: tehlike geçti
- `HOLD → NORMAL`: manuel reset

### 7.7 `src/avak/robustness/odd_constrained_probe.py` (★3)
ODD parametresi içinde kalan perturbasyonlar uygular.

```python
class OddConstrainedProbe:
    """
    ODD'nin izin verdiği aralıkta görsel bozulma uygular,
    detection performansındaki düşüşü ölçer.
    """
    def __init__(self, odd: ODD):
        self.odd = odd

    def brightness_perturbation(self, frame, lux_range):
        # lux_range ⊆ odd.lighting kısıtı içinde kalmalı
        # epsilon = max delta within ODD bounds
        ...

    def torchattacks_pgd_constrained(self, frame, eps_visible_only=True):
        # PGD ama epsilon ODD'nin parlaklık/kontrast 
        # toleransına denk gelecek şekilde sınırlı
        ...

    def measure_degradation(self, baseline_dets, perturbed_dets) -> dict:
        # mAP düşüşü, kaybedilen track ID sayısı, false positive artışı
        ...
```

Test çıktısı tablo:

| Perturbasyon | ODD-içi mi | mAP düşüşü |
|--------------|------------|------------|
| Brightness ±10% | ✓ | %2.3 |
| Brightness ±25% | ✓ (daylight sınırı) | %4.1 |
| PGD ε=2/255 | ✓ | %8.7 |
| PGD ε=8/255 | ✗ (ODD-dışı) | (baseline yok) |

### 7.8 `src/avak/regression/diff.py` (★4)
İki çalıştırma arasında compliance metriklerini karşılaştırır.

```python
def diff_runs(baseline: Path, candidate: Path) -> RegressionReport:
    """
    İki decision_log.jsonl al, karşılaştır:
      - ODD violation count (system + per-class)
      - mean detection confidence
      - HOLD/EVADE transition sayıları
      - REQ pass/fail durumu (her REQ ayrı satır)
    Regression varsa exit code != 0.
    """
```

CLI:
```
$ avak regression --baseline runs/v1/log.jsonl --candidate v2.pt --clip demo.json
═══ Compliance Diff ═══
ODD violations (sys):    v1=3   → v2=2   (-1, ✓)
ODD violations (cls):    v1=12  → v2=15  (+3, ✗ REGRESSION)
Mean confidence:         v1=0.71 → v2=0.68 (-0.03, ⚠)
HOLD transitions:        v1=1   → v2=0   (-1, ✓)
REQ-FUNC-01:            v1=PASS → v2=FAIL  ← REGRESSION
Exit: 1 (regression)
```

### 7.9 `src/avak/data/auair_loader.py`
AU-AIR replay + telemetry sync.

---

## 8. Dizin Yapısı

```
avak/
├── README.md
├── LICENSE                    # Apache-2.0
├── pyproject.toml
├── specs/
│   ├── ODD.yaml              # ★1 sınıf-bazlı genişletilmiş
│   ├── MLMD.yaml
│   ├── requirements.md
│   ├── traceability.csv
│   └── w_shape_mapping.md
├── src/avak/
│   ├── inference/pipeline.py
│   ├── assurance/
│   │   ├── odd_monitor.py    # ★1
│   │   ├── counterfactual.py # ★2
│   │   ├── decision_logger.py
│   │   └── invariant_checker.py
│   ├── decision/state_machine.py
│   ├── robustness/
│   │   └── odd_constrained_probe.py  # ★3
│   ├── regression/
│   │   └── diff.py           # ★4
│   ├── data/auair_loader.py
│   ├── schemas.py            # pydantic modelleri
│   └── cli.py
├── tests/
│   ├── test_func_*.py
│   ├── test_assur_*.py
│   ├── test_robust_01.py     # ★3
│   ├── test_regression_01.py # ★4
│   └── conftest.py
├── scripts/
│   ├── coverage_check.py
│   ├── generate_trace_report.py
│   └── mlmd_validator.py
├── docs/
│   ├── architecture.md
│   ├── w_shape_explained.md
│   ├── trustworthiness.md
│   └── how_to_extend.md
└── demo/
    ├── demo_video.mp4
    └── screenshots/
```

---

## 9. Haftalık Plan (5 hafta)

### Hafta 1 — Iskelet, replay, inference
- pyproject.toml, src layout, pre-commit
- AU-AIR loader (frame + telemetry sync)
- Ultralytics pipeline wrapper, basit CLI
- **Acceptance:** `avak run --scene clip01.json` ile ekranda bbox + track_id + telemetri

### Hafta 2 — Specs + runtime monitor + counterfactual
- pydantic schemas (ODD class-conditional dahil)
- `specs/ODD.yaml`, `specs/MLMD.yaml`, `specs/requirements.md` taslakları
- `odd_monitor.py` (★1 system + per-class)
- `counterfactual.py` (★2)
- `decision_logger.py` (counterfactual log'a entegre)
- `invariant_checker.py`
- `state_machine.py`
- **Acceptance:** Clip çalıştırınca `decision_log.jsonl` + `odd_violations.json`; yapay ODD-dışı telemetride state HOLD + counterfactual logda görünür

### Hafta 3 — Testler + traceability + coverage
- `traceability.csv` doldur
- 5 functional + 3 assurance + 1 perf test
- `coverage_check.py` (AU-AIR vs ODD heatmap)
- `generate_trace_report.py` HTML rapor
- GitHub Actions CI
- **Acceptance:** `pytest` GREEN, HTML rapor her REQ için pass/fail

### Hafta 4 — Robustness probe + regression diff
- `odd_constrained_probe.py` (★3): brightness ve PGD perturbasyonları, ODD sınırına göre epsilon hesabı
- `test_robust_01.py`: ODD-içi/dışı kıyaslama tablosu üretir
- `regression/diff.py` (★4): iki JSONL al, fark çıkar, CLI rapor
- `test_regression_01.py`: yapay v1/v2 log'larıyla diff doğrulaması
- **Acceptance:** Robustness raporu mAP düşüşü tablosu üretir; `avak regression` komutu çalışır ve regression durumunda non-zero exit döndürür

### Hafta 5 — Doküman + demo + cila
- README (mimari diyagramı, kurulum, demo gif/video)
- `docs/w_shape_explained.md` (EASA W-shape kısa Türkçe)
- `docs/architecture.md`, `docs/trustworthiness.md`
- 30-60 saniyelik demo videosu (replay + decision_log + counterfactual overlay)
- (Opsiyonel) Cosys-AirSim closed-loop ek demo
- **Acceptance:** Hiç bilmeyen biri README'yi okuyup `pip install -e .` + `avak run` ile 5 dakikada çalıştırabiliyor

---

## 10. Kabul Kriterleri (Hepsi Zorunlu)

1. `pytest` en az 11 PASS, 0 FAIL (5 func + 3 assur + 1 robust + 1 regression + 1 perf).
2. `coverage_check.py` ODD parametre dağılımını heatmap olarak gösterir.
3. `decision_log.jsonl` schema valid, her violation için counterfactual içerir.
4. Yapay ODD-dışı telemetri testi: state HOLD'a geçer, counterfactual log doğru.
5. `odd_constrained_probe` çıktısı en az 3 perturbasyon türü × 2 şiddet seviyesi tablosu üretir.
6. `avak regression` komutu iki JSONL'i diff'ler, regression durumunda exit code != 0.
7. README'de mimari diyagramı, kurulum, demo video link.
8. `w_shape_mapping.md` EASA Concept Paper Issue 2'den en az 6 objective ↔ artefakt eşlemesi.
9. GitHub Actions CI yeşil.

---

## 11. Stretch (Yapma Mecbur Değilsin)

- **OOD detection (image-level):** ODD monitor'a görüntü tabanlı ikinci katman. Basit autoencoder reconstruction error.
- **Cosys-AirSim closed-loop:** replay yerine canlı simülatör. Drone'a karar geri gönder.
- **Web dashboard:** FastAPI + minimal React, decision log live stream + ODD timeline.
- **Synthetic ODD coverage:** Stable Diffusion ile ODD'nin az kapsanan bölgeleri için sentetik frame'ler.

---

## 12. CV'de Nasıl Geçer

```
AVAK: HAVADAN GÖRÜ İÇİN W-SHAPE UYUMLU REFERANS UYGULAMA                   tarih
• EASA AI Concept Paper Issue 2'nin (Mart 2024) W-shape geliştirme döngüsünün asgari yaşayan 
  uygulamasını açık kaynak olarak yayımladım; Ultralytics YOLOv8 ve AU-AIR datası üzerine 
  ODD spec, MLMD invariant'ları, runtime ODD monitor ve state machine entegre ettim.
• Sistem-seviyesi ve sınıf-bazlı ODD ihlallerini izleyen runtime katman geliştirdim; her ihlalde 
  counterfactual açıklama üretip pydantic-doğrulanmış JSONL olarak izlenebilirlik matrisine bağladım.
• ODD-içi adversarial perturbasyon altında performans düşüşünü ölçen probe ve model versiyonları 
  arası compliance regression diff aracını ekledim (torchattacks, deepdiff).
```

Üç madde, üç katmanlı katkı: temel pipeline + assurance layer + iki tane özgün analiz aracı.

---

## 13. Referans Okuma Sırası

1. **EASA AI Concept Paper Issue 2** (Mart 2024) — temel doküman, baştan oku
2. **AU-AIR paper** (Bozcani & Akman, 2020, arXiv:2001.11737) — datasetin yapısı
3. **Ultralytics YOLOv8 docs** — özellikle `model.track()` ve tracker config
4. **NASA NTRS-20230002398** — ODD formalizasyon, data-centric yaklaşım
5. **Torens et al. AIAA SciTech 2023** — runtime ODD monitoring referansı
6. **TRADES paper** (Zhang et al., 2019) — kendi projende kullanmıştın, robustness probe için tekrar bak
7. **ASAM OpenODD** — ODD format şablonu

---

## 14. Claude Code Notları

Her session bir hedefe odaklan. Hepsini tek oturuma sıkıştırma.

| Session | Hedef | Çıktı |
|---------|-------|-------|
| 1 | Iskelet | `pyproject.toml`, dizin, `pip install -e .` |
| 2 | AU-AIR loader + pipeline | `avak run` ile detection görüyor |
| 3 | Schemas + specs | pydantic modelleri, ODD.yaml class-conditional |
| 4 | ODD monitor + counterfactual + decision logger | ★1 + ★2 birlikte |
| 5 | Invariant checker + state machine | NORMAL/EVADE/HOLD geçişleri |
| 6 | Testler + traceability + coverage | pytest GREEN, HTML rapor |
| 7 | Robustness probe | ★3 — torchattacks ile ODD-kısıtlı PGD |
| 8 | Regression diff | ★4 — JSONL karşılaştırma + CLI |
| 9 | Doküman + demo | README, w_shape_mapping, demo video |

Her session başında Claude Code'a sadece o session'ın bölümünü ver. Tüm doc'u verirsen scope creep olur.

**Mutlaka dön bana:**
- Session 4 öncesi (assurance layer mimari kararları).
- Session 7 öncesi (ODD-içi PGD epsilon hesabı, ince mühendislik kararı; uydurma sayı koymaktan kaçınmak için tartışalım).
