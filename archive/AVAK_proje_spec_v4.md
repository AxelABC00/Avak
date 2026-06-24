# AVAK v4: Aerial Vision Assurance Kit

**Alt başlık:** EASA W-shape lifecycle uyumlu, Ultralytics YOLOv8 üzerine inşa edilmiş açık kaynak referans uygulama. v4, runtime izleme ve analiz araçlarına **bütünleştirici bir omurga** ekler: makine-okunur assurance case (GSN), temporal-mantık runtime monitor (STL) ve AI/ML tedarik zinciri bütünlüğü.

**v3'ten farkı:** v3 dört nokta-aracı (per-class ODD, counterfactual, ODD-kısıtlı robustness, compliance diff) sunuyordu ama bunları bir arada tutan sertifikasyon omurgası yoktu. v4, bu araçları **kanıt üreten düğümler** hâline getirip otomatik bir assurance case'e bağlar; ad-hoc zamanlama kurallarını formel temporal mantığa taşır; modeli tedarik zinciri açısından doğrulanabilir kılar. Sonuç: "nokta araçları toplamı" değil, **uçtan uca denetlenebilir bir referans sistem**.

---

## 0. Bu Dokümanın Hedef Kitlesi

Bu spec üç okuyucuya birden hizmet edecek şekilde yazıldı:

1. **İmplementasyon (sen + Claude Code):** Bölüm 5-11, haftalık plan, kabul kriterleri.
2. **Akademik değerlendirici (paper):** Bölüm 2 (boşluk analizi), Bölüm 15 (paper konumlandırma).
3. **Ticari değerlendirici (şirket/yatırımcı):** Bölüm 16 (ürünleşme ve hendek analizi).

Mühendislik kapsamı 6 haftalık tek-kişi işidir. Paper ve şirket bölümleri **konumlandırmadır**, ek mühendislik yükü değildir.

---

## 1. Tek Cümlede Proje

CV pipeline'ı (Ultralytics YOLOv8 + AU-AIR datası) üzerine kurulmuş, EASA AI Concept Paper Issue 2'deki W-shape geliştirme döngüsünün asgari yaşayan uygulaması; runtime'da ODD ve invariant ihlallerini **sınıf-bazlı** ve **temporal mantıkla** izleyen, ihlallerde **counterfactual** açıklama üreten, **ODD-içi adversarial** dayanıklılığı ölçen, model versiyonları arası **compliance regresyonunu** tespit eden ve tüm bu kanıtları **otomatik bir makine-okunur assurance case'e** bağlayan, **tedarik zinciri açısından doğrulanabilir** açık kaynak referans repo.

---

## 2. Motivasyon ve Boşluk

Açık kaynakta YOLO + drone repoları bol. EASA W-shape ve safety-case üzerine akademik makaleler dolu. Ama **çalıştırılabilir, kanıtı otomatik üreten, açık kaynak bir referans uygulama yok.** AVAK bu boşluğu doldurur.

v4'teki yedi katkı, literatürde tartışılan ama açık kaynak çalışan implementasyonu olmayan konulardır:

| # | Katkı | Literatürde durum | AVAK katkısı |
|---|-------|------------------|--------------|
| ★1 | Sınıf-bazlı ODD | Tek sistem-ODD'si standart; sınıf-bazlı tartışılıyor (NASA NTRS) | İlk somut YAML şeması + monitor |
| ★2 | Counterfactual decision logging | EASA "explainability" objektifi var, somut yöntem yok | Her ihlalde "ne değişseydi geçerdi" çıktısı |
| ★3 | ODD-kısıtlı adversarial robustness | Robustness testi sınırsız epsilon ile yapılıyor | Perturbasyonu ODD içinde tutarak ölçüm |
| ★4 | Compliance regression diff | ML CI yalnız accuracy bakıyor | Compliance metriklerini sürümler arası diff |
| **★5** | **Otomatik assurance case (GSN)** | NASA AdvoCATE, dynamic safety cases akademik; **CI'dan beslenen, ML/CV için açık kaynak çalışan örnek yok** | Kanıtı testlerden otomatik toplayıp GSN argüman grafiği render eden üreteç |
| **★6** | **Temporal-mantık runtime monitor (STL)** | Torens et al. runtime ODD'yi tartışır; **ODD+invariant'lara niceliksel STL uygulayan açık repo yok** | `rtamt` ile niceliksel robustness semantiği |
| **★7** | **AI/ML tedarik zinciri bütünlüğü** | AIBOM/model imzalama savunmada konuşuluyor; ML assurance reposuna entegre örnek yok | CycloneDX AIBOM + load-time hash doğrulama |

**Boşluğun özeti:** Tek tek bu fikirlerin her biri bir makalede geçiyor. Hiçbir açık kaynak repo bunları **tek bir çalışan W-shape uygulamasında** birleştirmiyor. AVAK'ın özgünlüğü entegrasyonun kendisinde + ★5'in otomasyonunda.

---

## 3. Yapı Taşları

Hiçbiri fork değil, hepsi dependency:

| Bileşen | Paket | Rolü |
|---------|-------|------|
| Detection + tracking | `ultralytics>=8.2,<9.0` | YOLO + ByteTrack/BoT-SORT, tek çağrı |
| Veri | AU-AIR (Bozcani et al., 2020) | RGB + telemetri (altitude, hız, GPS) senkron |
| Schema | `pydantic>=2.0` | YAML spec parse + validate |
| Temporal mantık (★6) | `rtamt>=0.4` | STL/MTL online monitoring, niceliksel robustness |
| Assurance case (★5) | `graphviz` (+ `networkx` opsiyonel) | GSN düğüm grafiği render |
| Adversarial | `torchattacks>=3.5` | PGD/FGSM hazır implementasyonu |
| AIBOM (★7) | `cyclonedx-python-lib` | AI Bill of Materials (CycloneDX) |
| Test | `pytest`, `pytest-html`, `pytest-benchmark` | Test + rapor |
| Diff | `deepdiff` | Regression diff için |
| Lint | `ruff`, `mypy` | Kalite |

> **Pre-flight:** `rtamt` Windows'ta C++ derleme isteyebilir; wheel var ama doğrula. Yoksa saf-Python fallback olarak MTL kurallarını kendin yazabilirsin (basit "son N saniye penceresi" mantığı). `cyclonedx-python-lib` opsiyonel; minimal AIBOM'u elle JSON şema ile de üretebilirsin.

---

## 4. AU-AIR Notu

- 32.823 anotasyonlu kare, 8 sınıf (person, car, van, truck, motorbike, bike, bus, trailer).
- Her kareye eşlik eden meta: lat, lon, altitude, hız, IMU.
- Bunlar ODD parametrelerinin gerçek dağılımını çıkarmak için yeterli; uydurma veri gerektirmez.
- Resmi loader: https://bozcani.github.io/auairdataset
- **Pre-flight check:** İndirme linki çalışıyor mu doğrula. Yedek: VisDrone-DET (telemetri yok) veya UAVDT.

---

## 5. Sistem Mimarisi (v4)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                              AVAK Pipeline v4                                  │
│                                                                                │
│  ┌──────────────────┐         ┌──────────────────────────────────┐           │
│  │ AU-AIR Replay    │────────▶│  ultralytics YOLO + ByteTrack    │           │
│  │ frame + telem.   │         │  (dependency)                    │           │
│  └──────────────────┘         └────────────────┬─────────────────┘           │
│         ▲ AIBOM + hash check (★7)               │                              │
│         │                                        ▼                              │
│  ┌──────────────────────────────────────────────────────────────────────┐    │
│  │                   Assurance Layer (senin kodun)                        │    │
│  │  ┌─────────────────┐  ┌──────────────────┐  ┌───────────────────────┐ │    │
│  │  │ ODD Monitor     │  │ Invariant        │  │ STL Monitor (★6)      │ │    │
│  │  │ • system-level  │  │ Checker (MLMD)   │  │ • temporal kurallar   │ │    │
│  │  │ • per-class ←★1 │  └────────┬─────────┘  │ • robustness derecesi │ │    │
│  │  └────────┬────────┘           │            └───────────┬───────────┘ │    │
│  │           │                     │                         │             │    │
│  │           ▼                     ▼                         ▼             │    │
│  │  ┌────────────────────────────────────────────────────────────────┐  │    │
│  │  │  Decision Logger  • JSONL  • counterfactual (★2)  • STL robustness│  │    │
│  │  └──────────────────────────────┬─────────────────────────────────┘  │    │
│  │                                  ▼                                      │    │
│  │  ┌─────────────────────────┐                                          │    │
│  │  │ State Machine            │  NORMAL / EVADE / HOLD                   │    │
│  │  └─────────────────────────┘                                          │    │
│  └──────────────────────────────────────────────────────────────────────┘    │
│                                                                                │
│  ┌───────────────────┐  ┌──────────────────┐  ┌──────────────────────────┐   │
│  │ Robustness Probe   │  │ Regression Diff  │  │ Assurance Case Gen (★5)  │   │
│  │ ODD-kısıtlı (★3)   │  │ baseline↔cand(★4)│  │ test sonuçları→GSN grafiği│  │
│  └─────────┬─────────┘  └────────┬─────────┘  └────────────┬─────────────┘   │
│            └──────────────┬──────┴──────────────────────────┘                 │
│                           ▼                                                    │
│              ┌─────────────────────────────┐                                  │
│              │ docs/assurance_case.svg     │  ← tüm kanıtın bağlandığı omurga │
│              │ (CI'da yeşil/kırmızı update) │                                  │
│              └─────────────────────────────┘                                  │
└──────────────────────────────────────────────────────────────────────────────┘
```

★1-7: v4'teki yedi özgün katkı. ★5 (assurance case) tüm diğer artefaktların kanıtını toplayan omurgadır.

---

## 6. Compliance Spec Dosyaları

### 6.1 `specs/ODD.yaml` (★1 — sınıf-bazlı genişletmeli)

```yaml
odd_version: "1.1"
system: "AVAK aerial object detector"

system_parameters:
  altitude_agl_m:        {range: [5, 60]}
  ground_speed_m_s:      {range: [0, 15]}
  lighting:              {enum: [daylight]}
  weather:               {enum: [clear, light_cloud]}
  viewing_angle_deg:     {range: [-90, -30]}

class_parameters:
  person:
    altitude_agl_m:      {range: [5, 25]}
    min_confidence:      0.60
  vehicle:               # car|van|truck|bus|trailer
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
  weights_hash: "sha256:..."        # ★7 load-time'da doğrulanır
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

### 6.3 `specs/temporal_properties.yaml` (★6 — YENİ)

ODD/invariant kurallarının temporal-mantık (STL) karşılıkları. Ad-hoc `if` yerine deklaratif spec:

```yaml
stl_version: "1.0"
# Değişkenler decision_logger akışından beslenir (0/1 veya sürekli sinyal)
signals:
  - {name: "odd_ok",        type: "float", desc: "1 = sistem-ODD içinde"}
  - {name: "class_odd_ok",  type: "float", desc: "1 = tüm tespitler class-ODD içinde"}
  - {name: "min_dist_m",    type: "float", desc: "en yakın hedefe mesafe"}
  - {name: "latency_ms",    type: "float", desc: "step latency"}

properties:
  - id: "STL-01"
    req: "REQ-ASSUR-03"
    desc: "ODD ihlali 0.5 saniyeden uzun sürmemeli"
    # 'historically over the last 0.5s, odd_ok was true' bozulursa HOLD tetiklenir
    formula: "always (odd_ok >= 0.5) within [0, 0.5]"
    on_violation: "HOLD"
  - id: "STL-02"
    req: "REQ-PERF-01"
    desc: "latency medyan envelope'u sürekli aşmamalı"
    formula: "always (latency_ms <= 50)"
    on_violation: "FLAG"
  - id: "STL-03"
    req: "REQ-SAFE-01"
    desc: "min mesafe eşiğin altına düşerse EVADE 1 saniye içinde"
    formula: "always ((min_dist_m < 8) implies (eventually[0,1] (state == EVADE)))"
    on_violation: "FLAG"
```

> **Not:** Formül sözdizimi `rtamt`'nin desteklediği STL gramerine uyarlanacak (yukarısı okunabilirlik için sözde-STL). Online monitor her step'te **robustness derecesi** (ihlale ne kadar yakınız, sayısal) üretir; bunu decision_log'a yaz.

### 6.4 `specs/requirements.md`

12-16 gereksinim. Örnek (v4 yenileri kalın):

```markdown
REQ-FUNC-01  15 m mesafedeki 0.5 m çapındaki hedef 200 ms içinde tespit edilmeli.
REQ-ASSUR-01 Sistem-ODD ve class-ODD ihlalleri runtime'da izlenmeli.
REQ-ASSUR-02 Her ODD ihlali için counterfactual açıklama log'a yazılmalı.
**REQ-ASSUR-03 Temporal ODD/güvenlik kuralları STL ile izlenmeli; ihlal robustness derecesiyle loglanmalı.**
**REQ-ASSUR-04 Tüm gereksinim-test-kanıt zinciri makine-okunur assurance case'e bağlanmalı.**
REQ-ROBUST-01 ODD-içi ±%20 parlaklık perturbasyonunda mAP düşüşü %10'u aşmamalı.
REQ-CI-01    Yeni model versiyonu compliance metriklerinde regresyon yapmamalı.
REQ-PERF-01  End-to-end inference + karar 50 ms'yi geçmemeli (median).
**REQ-SUPPLY-01 Model ağırlıkları yüklenirken MLMD'deki hash ile doğrulanmalı; mismatch'te sistem başlamamalı.**
**REQ-SUPPLY-02 Sistem bir AIBOM (CycloneDX) üretmeli: model, bağımlılıklar, veri kaynağı.**
```

### 6.5 `specs/traceability.csv`

```csv
req_id,description,test_file,impl_files,evidence_node,status,evidence
REQ-FUNC-01,Detect 0.5m target at 15m within 200ms,tests/test_func_01.py,src/avak/inference/pipeline.py,E-FUNC-01,,
REQ-ASSUR-01,Runtime ODD monitoring,tests/test_assur_01.py,src/avak/assurance/odd_monitor.py,E-ASSUR-01,,
REQ-ASSUR-02,Counterfactual logging,tests/test_assur_02.py,src/avak/assurance/counterfactual.py,E-ASSUR-02,,
REQ-ASSUR-03,STL temporal monitoring,tests/test_assur_03.py,src/avak/assurance/stl_monitor.py,E-ASSUR-03,,
REQ-ASSUR-04,Assurance case generation,tests/test_assur_04.py,src/avak/assurance/assurance_case.py,E-ASSUR-04,,
REQ-ROBUST-01,ODD-constrained adversarial robustness,tests/test_robust_01.py,src/avak/robustness/odd_constrained_probe.py,E-ROBUST-01,,
REQ-CI-01,Compliance regression diff,tests/test_regression_01.py,src/avak/regression/diff.py,E-CI-01,,
REQ-SUPPLY-01,Load-time weights hash verification,tests/test_supply_01.py,src/avak/supply/provenance.py,E-SUPPLY-01,,
REQ-SUPPLY-02,AIBOM generation,tests/test_supply_02.py,src/avak/supply/aibom.py,E-SUPPLY-02,,
```

> `evidence_node` sütunu v4'te yeni: her REQ'yu assurance case'teki kanıt düğümüne bağlar (★5).

### 6.6 `specs/w_shape_mapping.md`

EASA Concept Paper Issue 2'den en az 8 objective ↔ artefakt:

| EASA Objective | Açıklama | Repo Artefaktı |
|---------------|----------|----------------|
| DA-01 Trustworthiness analysis | Sistem güven analizi | `docs/trustworthiness.md` + `assurance_case.svg` |
| DM-04 Data completeness vs ODD | Veri ODD'yi kapsamalı | `scripts/coverage_check.py` |
| LM-09 Output specification | Çıktı garantileri | `specs/MLMD.yaml` invariants |
| IS-03 Runtime monitoring | Runtime ODD denetimi | `odd_monitor.py` + `stl_monitor.py` (★6) |
| EXP-02 Explainability | Karar açıklanabilirliği | `counterfactual.py` (★2) |
| ROB-01 Adversarial robustness | Bozulma altında performans | `odd_constrained_probe.py` (★3) |
| **CM-01 Configuration/provenance** | **Model kaynağı ve bütünlüğü** | **`supply/provenance.py` + AIBOM (★7)** |
| **DA-EXP Assurance argument** | **Yapılandırılmış güven argümanı** | **`assurance_case.py` → GSN (★5)** |

### 6.7 `specs/assurance_case.yaml` (★5 — YENİ)

Makine-okunur GSN. Claim (G) → Strateji (S) → Kanıt (Sn) hiyerarşisi:

```yaml
gsn_version: "1.0"
nodes:
  - {id: "G1", type: "Goal", text: "AVAK havadan tespit sistemi tanımlı ODD içinde kabul edilebilir derecede güvenli"}
  - {id: "S1", type: "Strategy", text: "EASA W-shape objektifleri üzerinden argüman"}
  - {id: "G2", type: "Goal", text: "Çalışma ODD'si tanımlı ve runtime izleniyor"}
  - {id: "G3", type: "Goal", text: "Model çıktısı invariant'lara uyuyor"}
  - {id: "G4", type: "Goal", text: "Bozulma altında performans kabul edilebilir"}
  - {id: "G5", type: "Goal", text: "Model kaynağı ve bütünlüğü doğrulanmış"}
  - {id: "Sn-ASSUR-01", type: "Solution", text: "ODD monitor testi", evidence: "REQ-ASSUR-01"}
  - {id: "Sn-ASSUR-03", type: "Solution", text: "STL monitor testi",  evidence: "REQ-ASSUR-03"}
  - {id: "Sn-ROBUST-01", type: "Solution", text: "ODD-kısıtlı robustness raporu", evidence: "REQ-ROBUST-01"}
  - {id: "Sn-SUPPLY-01", type: "Solution", text: "Hash doğrulama testi", evidence: "REQ-SUPPLY-01"}
edges:
  - {from: "G1", to: "S1"}
  - {from: "S1", to: "G2"}
  - {from: "S1", to: "G3"}
  - {from: "S1", to: "G4"}
  - {from: "S1", to: "G5"}
  - {from: "G2", to: "Sn-ASSUR-01"}
  - {from: "G2", to: "Sn-ASSUR-03"}
  - {from: "G4", to: "Sn-ROBUST-01"}
  - {from: "G5", to: "Sn-SUPPLY-01"}
```

`assurance_case.py` bunu okur, `traceability.csv`'deki `status` (pytest çıktısından) ile her `Solution` düğümünü **yeşil (PASS) / kırmızı (FAIL) / gri (çalışmadı)** boyar ve `docs/assurance_case.svg` üretir.

---

## 7. Modüller

### 7.1 `src/avak/inference/pipeline.py`
Ultralytics çağrısı + invariant filtreleme + **load-time provenance check** (★7 çağrısı).

### 7.2 `src/avak/assurance/odd_monitor.py` (★1)
İki seviyeli kontrol (system + per-class). İhlalde `OddViolation(ts, level, parameter, value, expected, class_id|None)`.

### 7.3 `src/avak/assurance/counterfactual.py` (★2)
ODD violation → "minimum değişiklikle compliant olunurdu" hesabı.

```python
def compute_counterfactual(violation: OddViolation, odd: ODD) -> Counterfactual:
    return Counterfactual(
        parameter=violation.parameter,
        actual_value=violation.value,
        nearest_valid=...,
        delta=...,
        rationale=f"{violation.parameter} valid range: {violation.expected}",
    )
```

### 7.4 `src/avak/assurance/stl_monitor.py` (★6 — YENİ)
`specs/temporal_properties.yaml`'ı yükler, `rtamt` ile online monitor kurar. Her step'te sinyalleri besler, her property için **robustness derecesi** döner.

```python
class StlMonitor:
    """STL/MTL temporal kuralları rtamt ile online izler."""
    def __init__(self, spec_path: Path):
        self.specs = load_temporal_properties(spec_path)
        self._monitors = {p.id: build_rtamt(p.formula) for p in self.specs}

    def update(self, ts: float, signals: dict[str, float]) -> list[StlVerdict]:
        out = []
        for pid, mon in self._monitors.items():
            rob = mon.update(ts, list(signals.items()))   # niceliksel robustness
            out.append(StlVerdict(prop_id=pid, robustness=rob, violated=rob < 0))
        return out
```

Çıktı `StlVerdict(prop_id, robustness, violated)` → decision_log'a eklenir; `violated` ise state machine'e `on_violation` aksiyonu önerilir.

### 7.5 `src/avak/assurance/decision_logger.py`
Her step JSONL kaydı; counterfactual + STL robustness gömülü:

```json
{
  "ts": "2026-05-14T10:23:45.123Z",
  "frame_id": 1234,
  "telemetry": {"altitude_agl_m": 65, "speed_m_s": 8.2},
  "detections": [{"track_id": 7, "class": "car", "conf": 0.83}],
  "odd_state": "VIOLATED",
  "violations": [
    {"level": "system", "parameter": "altitude_agl_m", "value": 65,
     "expected": "[5, 60]", "counterfactual": {"nearest_valid": 60, "delta": -5}}
  ],
  "stl": [
    {"prop_id": "STL-01", "robustness": -0.12, "violated": true},
    {"prop_id": "STL-02", "robustness": 8.0,  "violated": false}
  ],
  "action": "HOLD",
  "model_id": "yolov8n@sha256:...",
  "aibom_ref": "aibom.cdx.json"
}
```

### 7.6 `src/avak/assurance/invariant_checker.py`
MLMD invariant'ları (confidence threshold, bbox area).

### 7.7 `src/avak/assurance/assurance_case.py` (★5 — YENİ)
`specs/assurance_case.yaml` + `traceability.csv` (test sonuçlarıyla doldurulmuş) → renkli GSN grafiği.

```python
def build_assurance_case(gsn_spec: Path, trace_csv: Path, out_svg: Path) -> AssuranceReport:
    """
    GSN düğümlerini yükle, her Solution düğümünü traceability status'a göre boya:
      PASS → yeşil, FAIL → kırmızı, MISSING → gri.
    Graphviz ile out_svg render et. Bir Solution kırmızıysa, üstündeki Goal'u
    'UNSUPPORTED' işaretle (kanıt zincirinde kırık halka).
    Çözülmemiş (gri/kırmızı) düğüm varsa exit code != 0 seçeneği.
    """
```

CLI:
```
$ avak assurance-case --gsn specs/assurance_case.yaml --trace specs/traceability.csv
═══ Assurance Case ═══
G1 Sistem güvenli .............. PARTIAL
  ├ G2 ODD izleniyor ........... SUPPORTED (2/2 kanıt yeşil)
  ├ G3 Invariant uyumu ......... SUPPORTED
  ├ G4 Robustness .............. UNSUPPORTED  ← Sn-ROBUST-01 FAIL
  └ G5 Provenance .............. SUPPORTED
SVG: docs/assurance_case.svg
Exit: 1 (1 unsupported goal)
```

### 7.8 `src/avak/decision/state_machine.py`
3 state: `NORMAL`, `EVADE`, `HOLD`. Geçişler artık STL monitor'dan da beslenir:
- `NORMAL → EVADE`: en yakın hedef `min_safe_distance_m` altına düştü (STL-03)
- `* → HOLD`: STL-01 ihlali (ODD süresi aşımı) — ad-hoc sayaç yerine STL robustness < 0
- `EVADE → NORMAL`: tehlike geçti
- `HOLD → NORMAL`: manuel reset

### 7.9 `src/avak/robustness/odd_constrained_probe.py` (★3)
ODD parametresi içinde kalan perturbasyonlar (brightness, PGD). Değişmedi (v3).

| Perturbasyon | ODD-içi mi | mAP düşüşü |
|--------------|------------|------------|
| Brightness ±10% | ✓ | %2.3 |
| Brightness ±25% | ✓ (daylight sınırı) | %4.1 |
| PGD ε=2/255 | ✓ | %8.7 |
| PGD ε=8/255 | ✗ (ODD-dışı) | (baseline yok) |

### 7.10 `src/avak/regression/diff.py` (★4)
İki decision_log diff'i. v4'te STL robustness istatistiklerini de karşılaştırır:

```
═══ Compliance Diff ═══
ODD violations (sys):    v1=3   → v2=2   (-1, ✓)
ODD violations (cls):    v1=12  → v2=15  (+3, ✗ REGRESSION)
STL-01 min robustness:   v1=-0.05 → v2=-0.20 (kötüleşti, ✗)
Mean confidence:         v1=0.71 → v2=0.68 (-0.03, ⚠)
REQ-FUNC-01:            v1=PASS → v2=FAIL  ← REGRESSION
Exit: 1
```

### 7.11 `src/avak/supply/provenance.py` (★7 — YENİ)
Load-time bütünlük doğrulama.

```python
def verify_model(weights_path: Path, mlmd: MLMD) -> None:
    """Ağırlık dosyasının SHA-256'sını MLMD.weights_hash ile karşılaştır.
    Mismatch → IntegrityError (sistem başlamaz). REQ-SUPPLY-01."""
    actual = sha256_file(weights_path)
    if actual != mlmd.model.weights_hash.removeprefix("sha256:"):
        raise IntegrityError(f"weights hash mismatch: {actual}")
```

### 7.12 `src/avak/supply/aibom.py` (★7 — YENİ)
CycloneDX formatında AI Bill of Materials üretir: model bileşeni (kaynak, hash, lisans), Python bağımlılıkları, veri kaynağı (AU-AIR sürümü/lisansı). Çıktı `aibom.cdx.json`.

### 7.13 `src/avak/data/auair_loader.py`
AU-AIR replay + telemetry sync.

---

## 8. Dizin Yapısı (v4)

```
avak/
├── README.md
├── LICENSE                          # Apache-2.0
├── pyproject.toml
├── CITATION.cff                     # paper/atıf için (★ CV/akademik)
├── specs/
│   ├── ODD.yaml                     # ★1
│   ├── MLMD.yaml
│   ├── temporal_properties.yaml     # ★6 YENİ
│   ├── assurance_case.yaml          # ★5 YENİ
│   ├── requirements.md
│   ├── traceability.csv             # evidence_node sütunu eklendi
│   └── w_shape_mapping.md
├── src/avak/
│   ├── inference/pipeline.py
│   ├── assurance/
│   │   ├── odd_monitor.py           # ★1
│   │   ├── counterfactual.py        # ★2
│   │   ├── stl_monitor.py           # ★6 YENİ
│   │   ├── assurance_case.py        # ★5 YENİ
│   │   ├── decision_logger.py
│   │   └── invariant_checker.py
│   ├── decision/state_machine.py
│   ├── robustness/odd_constrained_probe.py   # ★3
│   ├── regression/diff.py           # ★4
│   ├── supply/
│   │   ├── provenance.py            # ★7 YENİ
│   │   └── aibom.py                 # ★7 YENİ
│   ├── data/auair_loader.py
│   ├── schemas.py
│   └── cli.py
├── tests/
│   ├── test_func_*.py
│   ├── test_assur_*.py              # 01-04 (04 = assurance case)
│   ├── test_robust_01.py
│   ├── test_regression_01.py
│   ├── test_supply_*.py             # ★7 YENİ
│   └── conftest.py
├── scripts/
│   ├── coverage_check.py
│   ├── generate_trace_report.py
│   ├── generate_aibom.py            # ★7
│   └── mlmd_validator.py
├── docs/
│   ├── architecture.md
│   ├── w_shape_explained.md
│   ├── trustworthiness.md
│   ├── assurance_case.svg           # ★5 OTOMATİK ÜRETİLİR
│   └── how_to_extend.md
└── demo/
    ├── demo_video.mp4
    └── screenshots/
```

---

## 9. Haftalık Plan (6 hafta)

### Hafta 1 — İskelet, replay, inference, provenance
- pyproject.toml, src layout, pre-commit, `CITATION.cff`
- AU-AIR loader (frame + telemetry sync)
- Ultralytics pipeline wrapper, basit CLI
- `supply/provenance.py` (★7) — load-time hash check (ucuz, erken biter)
- **Acceptance:** `avak run --scene clip01.json` ekranda bbox + track_id + telemetri; yanlış hash'te sistem başlamaz.

### Hafta 2 — Specs + runtime monitor + counterfactual
- pydantic schemas (ODD class-conditional dahil)
- `ODD.yaml`, `MLMD.yaml`, `requirements.md` taslakları
- `odd_monitor.py` (★1), `counterfactual.py` (★2), `decision_logger.py`, `invariant_checker.py`, `state_machine.py`
- **Acceptance:** Clip çalıştırınca `decision_log.jsonl` + `odd_violations.json`; yapay ODD-dışı telemetride HOLD + counterfactual logda.

### Hafta 3 — STL monitor + temporal specs
- `temporal_properties.yaml` (★6)
- `stl_monitor.py` (★6) — `rtamt` entegrasyonu, robustness decision_log'a
- State machine'i STL'e bağla (ad-hoc sayaç → STL-01)
- **Acceptance:** Yapay senaryoda STL-01 robustness negatife düşer, HOLD tetiklenir, log'da `stl[].robustness` görünür.

### Hafta 4 — Testler + traceability + coverage + AIBOM
- `traceability.csv` doldur (evidence_node dahil)
- 5 functional + 4 assurance + 2 supply + 1 perf test
- `coverage_check.py` (AU-AIR vs ODD heatmap), `generate_trace_report.py`, `aibom.py` (★7)
- GitHub Actions CI
- **Acceptance:** `pytest` GREEN, HTML rapor her REQ için pass/fail, `aibom.cdx.json` üretiliyor.

### Hafta 5 — Assurance case + robustness + regression
- `assurance_case.py` (★5) — traceability status → renkli GSN SVG; CI'da otomatik
- `odd_constrained_probe.py` (★3) + `test_robust_01.py`
- `regression/diff.py` (★4) + `test_regression_01.py` (STL istatistikleri dahil)
- **Acceptance:** `avak assurance-case` SVG üretir, FAIL testte ilgili Goal kırmızı; `avak regression` non-zero exit; robustness tablosu üretilir.

### Hafta 6 — Doküman + demo + cila
- README (mimari diyagramı, assurance_case.svg gömülü, kurulum, demo video)
- `docs/w_shape_explained.md`, `architecture.md`, `trustworthiness.md`
- 30-60 sn demo videosu (replay + decision_log + counterfactual + assurance case güncellenmesi)
- **Acceptance:** Sıfırdan biri README ile `pip install -e .` + `avak run` 5 dakikada çalıştırır; assurance case SVG README'de görünür.

---

## 10. Kabul Kriterleri (Hepsi Zorunlu)

1. `pytest` en az **14 PASS, 0 FAIL** (5 func + 4 assur + 1 robust + 1 regression + 2 supply + 1 perf).
2. `coverage_check.py` ODD parametre dağılımını heatmap olarak gösterir.
3. `decision_log.jsonl` schema valid; her violation için counterfactual + her step için STL robustness içerir.
4. Yapay ODD-dışı telemetri testi: STL-01 robustness negatif → state HOLD; counterfactual log doğru.
5. `odd_constrained_probe` en az 3 perturbasyon türü × 2 şiddet tablosu üretir.
6. `avak regression` iki JSONL'i diff'ler, regression'da exit code != 0.
7. **`avak assurance-case` `docs/assurance_case.svg` üretir; bir test FAIL olduğunda ilgili Goal `UNSUPPORTED` görünür.**
8. **`provenance.py` yanlış hash'te `IntegrityError` atar; `aibom.cdx.json` valid CycloneDX üretir.**
9. README'de mimari diyagramı, **assurance case SVG'si**, kurulum, demo video.
10. `w_shape_mapping.md` EASA Concept Paper Issue 2'den en az 8 objective ↔ artefakt.
11. GitHub Actions CI yeşil; CI assurance case SVG'sini artefakt olarak yükler.

---

## 11. Stretch (Yapma Mecbur Değilsin — paper'ı güçlendirir)

- **Conformal prediction ile kalibre belirsizlik:** confidence threshold yerine dağılımdan-bağımsız garantili prediction set. OD için zor; sadece zaman kalırsa. **Paper için en değerli stretch budur.**
- **Kombinatoryal ODD coverage (t-way):** ODD parametre kombinasyonlarından hangileri hiç test edilmemiş (NIST ACTS yaklaşımı). ~2 gün.
- **Cosys-AirSim closed-loop:** replay yerine canlı simülatör; kararı drone'a geri gönder.
- **Web dashboard:** FastAPI + minimal React; decision log live stream + ODD timeline + canlı assurance case.

---

## 12. CV'de Nasıl Geçer

```
AVAK: HAVADAN GÖRÜ İÇİN W-SHAPE UYUMLU ASSURANCE REFERANS UYGULAMASI         tarih
• EASA AI Concept Paper Issue 2 W-shape döngüsünün açık kaynak yaşayan uygulamasını
  yayımladım; YOLOv8 + AU-AIR üzerine sınıf-bazlı ODD, MLMD invariant'ları, Signal
  Temporal Logic runtime monitor ve karar state machine'i entegre ettim.
• Gereksinim-test-kanıt zincirini Goal Structuring Notation assurance case'ine bağlayıp
  CI sonuçlarıyla otomatik güncellenen makine-okunur safety-case üreteci geliştirdim.
• ODD-içi adversarial perturbasyon altında performans düşüşünü ölçen probe, sürümler arası
  compliance regression diff ve CycloneDX AIBOM + load-time model bütünlüğü doğrulaması ekledim.
```

Üç madde, üç katman: pipeline + formel assurance omurgası + güvenlik/tedarik zinciri analizi.

---

## 13. Referans Okuma Sırası

1. **EASA AI Concept Paper Issue 2** (Mart 2024) — temel doküman
2. **AU-AIR paper** (Bozcani & Akman, 2020, arXiv:2001.11737)
3. **Ultralytics YOLOv8 docs** — `model.track()` + tracker config
4. **NASA NTRS-20230002398** — ODD formalizasyon
5. **Torens et al. AIAA SciTech 2023** — runtime ODD monitoring
6. **GSN Community Standard v3** (SCSC) — assurance case notasyonu (★5 için)
7. **Denney & Pai, "Dynamic Safety Cases" / AdvoCATE** (NASA) — otomatik kanıt güncelleme (★5)
8. **rtamt / Donzé & Maler STL** — Signal Temporal Logic monitoring (★6)
9. **TRADES paper** (Zhang et al., 2019) — robustness probe için
10. **ASAM OpenODD** — ODD format şablonu
11. **CycloneDX ML-BOM / AIBOM spec** — tedarik zinciri (★7)

---

## 14. Claude Code Oturum Planı

Her session bir hedefe odaklan; hepsini tek oturuma sıkıştırma.

| Session | Hedef | Çıktı |
|---------|-------|-------|
| 1 | İskelet + provenance | `pip install -e .`, hash check çalışıyor |
| 2 | AU-AIR loader + pipeline | `avak run` detection görüyor |
| 3 | Schemas + ODD/MLMD specs | pydantic modelleri, class-conditional ODD |
| 4 | ODD monitor + counterfactual + logger | ★1 + ★2 |
| 5 | STL monitor + temporal specs | ★6 — rtamt entegrasyonu |
| 6 | Invariant + state machine (STL bağlı) | NORMAL/EVADE/HOLD |
| 7 | Testler + traceability + coverage + AIBOM | pytest GREEN, ★7 |
| 8 | Assurance case generator | ★5 — GSN SVG, CI entegrasyonu |
| 9 | Robustness probe | ★3 — ODD-kısıtlı PGD |
| 10 | Regression diff | ★4 — JSONL diff + CLI |
| 11 | Doküman + demo | README, demo video, CITATION.cff |

**Mutlaka dön bana (tartışmalı mühendislik kararları):**
- Session 5 öncesi: STL formül sözdizimi ve hangi sinyalleri besleyeceğimiz (rtamt grameri ince ayar).
- Session 8 öncesi: GSN şemasının derinliği (kaç Goal/Strategy katmanı — fazla derin yapma).
- Session 9 öncesi: ODD-içi PGD epsilon hesabı (uydurma sayı koymamak için).

---

## 15. Paper Konumlandırması

> Bu bölüm **mühendislik kapsamı değil, yayın stratejisidir.** Repo bittiğinde 6-8 sayfalık bir sistem/tooling makalesi çıkarılabilir.

**İddia cümlesi:** "Açık kaynakta, EASA W-shape objektiflerini çalışan kanıt artefaktlarına bağlayan ve assurance case'i CI'dan otomatik üreten ilk referans uygulama."

**Katkı türü:** Yeni algoritma değil — **sistem/araç katkısı (tooling + integration)**. Bu tür makaleler şu mekanlara uyar:
- **SafeComp** (Computer Safety, Reliability and Security) — tam hedef kitle.
- **AIAA SciTech / DASC** (Digital Avionics) — havacılık tarafı; Torens et al. burada.
- **WAISE** (Workshop on AI Safety Engineering, SafeComp uydusu) — küçük, erişilebilir, ideal ilk hedef.
- **arXiv preprint** (cs.SE / cs.AI) — repo ile eş zamanlı, atıf toplamaya başlar.

**Dürüst novelty sınırı (paper'da böyle yaz):** GSN, STL, AIBOM ayrı ayrı yeni değil. Novelty = **bunların EASA W-shape'e eşlenmiş, çalışan, açık kaynak, CI-entegre bir referansta birleştirilmesi** ve assurance case'in test kanıtından otomatik üretilmesi. Reviewer'ın "bu zaten var" demesini, baştan "biz X+Y+Z'yi ilk kez çalışır halde birleştirdik" diyerek önle.

**Paper için minimum ek iş:** Conformal prediction stretch'ini yaparsan makale "tooling + bir methodolojik katkı" olur, kabul şansı artar. Yapmazsan saf "experience/tooling report" — yine yayınlanabilir ama daha zayıf.

**Reprodüksiyon:** `CITATION.cff`, sabitlenmiş bağımlılıklar, AU-AIR sürüm pini, CI'da üretilen artefaktlar → reviewer "çalıştırdım, gördüm" diyebilir. Bu sistem makalelerinde kabulün yarısıdır.

---

## 16. Ürünleşme / Şirket Konumlandırması

> Bu bölüm de **mühendislik kapsamı değil.** Açık kaynak repo ile ticari ürün arasındaki sınırı netleştirir ki ileride şirkete dönüştürmek istersen temel hazır olsun.

**Açık-çekirdek (open-core) modeli:** AVAK reposu Apache-2.0 açık kalır (CV + community + güven inşa eder). Ticari değer **açık kaynağın üstüne** kurulur:

| Katman | Açık (repo) | Ticari (şirket) |
|--------|-------------|-----------------|
| Pipeline + monitor | ✓ Apache-2.0 | — |
| Assurance case generator | ✓ temel GSN | Sertifikasyon-paketi export (DO-178C/EASA dosya formatları), denetçi onaylı şablonlar |
| ODD/spec | ✓ AU-AIR örneği | Müşteri platformuna özel ODD danışmanlığı + spec üretimi |
| Robustness/regression | ✓ temel | Müşteri modeli için sürekli compliance-as-a-service, dashboard, SLA |
| Veri | AU-AIR | Müşteri operasyon verisiyle ODD coverage analizi |

**Kim alır:** Savunma/sivil İHA üreticileri, drone otonomi startupları, AI assurance danışmanlıkları, sertifikasyon otoritelerine sunum yapan ekipler. Bunların hepsinin W-shape kanıtı üretme zorunluluğu var ama elle/Excel'le yapıyorlar.

**Hendek (moat):**
1. **İlk-hamle + topluluk:** Açık kaynak referans olursa "EASA W-shape deyince akla gelen repo" olur — atıf ve GitHub yıldızı bizzat satış kanalı.
2. **Domain bilgisi:** EASA objektifi ↔ ML artefakt eşlemesi nadir uzmanlık; bunu kodlamış olmak savunulabilir.
3. **Entegrasyon yüzeyi:** Müşterinin kendi modelini takıp kanıt üretebilmesi (servis) kopyalanması zor olan asıl değer.

**Dürüst risk:** Savunma satış döngüsü uzun, sertifikasyon otoritesi ilişkisi ve referans müşteri gerektirir. Bu bir "önce repo'yu tanınır yap, danışmanlıkla başla, sonra ürünleştir" yolu — tek başına bir geliştiricinin **5 yıllık** yolu, 6 haftalık değil. Repo bu yolun **inandırıcı ilk adımı**: portföy + teknik kanıt + topluluk tohumu.

**Bir sonraki somut adım (repo bittikten sonra):** WAISE/arXiv preprint + LinkedIn'de savunma AI assurance topluluğuna duyuru + 1-2 İHA ekibiyle "kendi modelinizle deneyin" görüşmesi. Talep gerçekse danışmanlıkla başla.

---

## 17. v3 → v4 Değişiklik Özeti

| Alan | v3 | v4 |
|------|----|----|
| Özgün katkı | 4 (★1-4) | 7 (★1-7): + assurance case, STL monitor, supply chain |
| Süre | 5 hafta | 6 hafta |
| Test sayısı | 11 | 14 |
| W-shape objektif | 6 | 8 |
| Bütünleştirici omurga | yok | `assurance_case.svg` (★5) |
| Zamanlama kuralları | ad-hoc sayaç | formel STL (★6) |
| Model güveni | sadece hash alanı | load-time doğrulama + AIBOM (★7) |
| Konumlandırma | sadece CV | CV + paper (B.15) + şirket (B.16) |
