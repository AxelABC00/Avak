# AVAK'ın Savunma Çerçeveleriyle Hizası

> AVAK sivil bir çerçevede (EASA W-shape) geliştirilen açık kaynak bir güvence referansıdır.
> Bu doküman, aynı teknik çekirdeğin savunma dünyasının yerleşik kavram ve standartlarına
> nasıl karşılık geldiğini gösterir. **Kod değişmez; dil hizalanır.** İddialar araştırmayla
> doğrulanmıştır (2026-07); bulamadıklarımız da dürüstçe en altta listelidir.

---

## 1. Temel karşılık: Run-Time Assurance (RTA)

AVAK'ın yaptığı işin savunma/havacılık dünyasındaki yerleşik adı **Run-Time Assurance**:
yüksek performanslı ama tam doğrulanamayan bir "karmaşık fonksiyonu" (burada ML nesne tespiti),
çalışma anında bir **safety monitor** ile izleyip gerektiğinde güvenli bir duruma çekmek.
Standardı: **ASTM F3269-21** ("simplex" mimarisi).

| AVAK bileşeni | RTA / savunma karşılığı |
|---------------|------------------------|
| Sınıf-bazlı ODD monitor (★A) | **Safety monitor** (ASTM F3269-21) |
| State machine `HOLD` | **Safe-bounding / recovery function**; manuel reset = **human-on-the-loop** |
| Ground-truth doğrulama + fault injection | **V&V / T&E kanıtı** — "auditable & traceable" |
| Compliance regression diff (★C) — planlandı, henüz yazılmadı | Sürekli güncellenen yeteneklerde **regresyon V&V** |
| Otomatik GSN assurance case (★B) | Sertifikasyon otoritesinin beklediği **assurance/safety case** |

---

## 2. Çerçeve çerçeve hiza

### ABD — DoD
- **DoDD 3000.09 (Autonomy in Weapon Systems, 2023):** otonom sistemler için titiz V&V ister;
  teknolojiler "transparent, auditable, explainable" olmalı. AVAK'ın fault-injection'lı kanıt
  zinciri ve otomatik GSN case'i doğrudan bu "auditable/traceable" beklentisine hitap eder.
  `HOLD` + manuel reset, "appropriate levels of human judgment" diliyle uyumludur.
- **DoD DT&E of AI-Enabled Systems Guidebook (Şub 2025)** ve **DT&E of Autonomous Systems
  Guidebook (Eki 2025):** sürekli güncellenen sistemlerde kritik özelliklerin izleme ile
  bozulmadığının doğrulanmasını ister — ★C'nin (regression diff; planlandı, henüz yazılmadı) savunma karşılığı.
- **DARPA Assured Autonomy:** "tasarımda sağlanıp operasyonda sürekli izlenen güvence"
  (continual assurance); runtime monitor programın anahtar teknolojisi. AVAK bu tanımın
  küçük ölçekli, açık kaynak bir uygulamasıdır.

### Askeri airworthiness
- **MIL-HDBK-516C:** hava aracı sertifikasyon kriterleri; öğrenen sistemler için doğrudan yol
  sunmaz. Hakemli çalışma **arXiv 2303.15568** bir sinir ağı denetleyicisini RTA + assurance
  argument ile 516C'ye eşler — AVAK anlatısının askeri dayanağı budur.
- **STANAG 4671 / AEP-4671 (İHA airworthiness):** test kanıtının konfigürasyon yönetimi altında
  arşivlenmesini ister; **ML/ODD konusunda sessizdir.** AVAK bu felsefeyi ML bileşenlerine
  genişleten bir referans olarak konumlanır (standardın kapsadığını iddia etmez).

### NATO / UK
- **NATO:** DARB, 2023'ten beri bir AI sertifikasyon standardı geliştiriyor; revize AI Stratejisi
  (Tem 2024) "responsible AI" ilkelerini savunma planlamasına bağladı. Yayımlanmış AI'a özgü
  STANAG henüz yok → AVAK "olgunlaşan çerçeveye hazır referans" konumundadır.
- **UK JSP 936 (Dependable AI in Defence, Kas 2024):** tedarikçiden veri kaynağı + güvence
  kanıtı ister; AI risklerinin safety case'lere entegrasyonunu şart koşar. AVAK'ın
  "ODD + kanıt + otomatik case" paketi bu direktifin beklediği çıktının somut örneğidir.

### Türkiye
- **SSB "Sürü Zekası" OTAG raporu:** askeri YZ'de **güvenilirlik** (öngörülebilirlik, hata
  toleransı) ve **açıklanabilirlik** başlıklarını öne çıkarır — AVAK'ın çekirdek kavramları.
- **Ulusal YZ Stratejisi / TÜBİTAK BİLGEM B3LAB:** "güvenilir yapay zekâ damgası" hedefi ve
  ISO/IEC 42001 değerlendirmesi. AVAK, böyle bir damga/denetim için **makine-üretilir kanıt
  paketi**nin neye benzeyeceğini gösterir.
- Otonom hedef tespiti yapan yerli sistemler (kamuya açık örnekler: KEMANKEŞ 1, KIZILELMA
  EOTS entegrasyonu) tam da AVAK'ın hitap ettiği doğrulama ihtiyacını yaratır; bu şirketlerin
  kamuya açık bir güvence çerçevesi yayımlamamış olması, açık kaynak bir referansın değerini artırır.

---

## 3. Anahtar kavram sözlüğü (savunma dili ↔ AVAK)

airworthiness · run-time assurance (RTA) · simplex/recovery function · safety monitor ·
operational design domain (ODD) · V&V · T&E (TEV&V) · assurance case (GSN) ·
continual assurance · human-on-the-loop · auditable/traceable · safe-bounding

---

## 4. Dürüstlük: bulamadıklarımız / iddia etmediklerimiz

- STANAG 4671 metninde ML/runtime-monitoring/ODD kavramları **geçmez** — "uyumluyuz" değil,
  "felsefesini ML'e genişletiyoruz" diyoruz.
- NATO'nun yayımlanmış, AI'a özgü bir sertifikasyon STANAG'ı **henüz yok**.
- SSB/TÜBİTAK tarafında AI'a özgü resmî bir güvence **standardı** (strateji ötesinde) bulunamadı.
- AVAK hiçbir askeri standarda "sertifikalı/uyumlu" değildir; **kavramsal hiza** gösterir.
  (Genel sınırlar: [`limitations.md`](limitations.md).)

## 5. Kaynaklar

- ASTM F3269-21 — https://store.astm.org/f3269-21.html
- DoDD 3000.09 — https://www.esd.whs.mil/portals/54/documents/dd/issuances/dodd/300009p.pdf
- DoD DT&E of AI-Enabled Systems Guidebook (2025) — https://www.cto.mil/wp-content/uploads/2025/02/TE_of_AIES_Guidebook_Final_26Feb25.pdf
- DoD DT&E of Autonomous Systems Guidebook (2025) — https://www.cto.mil/wp-content/uploads/2025/10/DTE-of-AS-GB.pdf
- DARPA Assured Autonomy — https://www.darpa.mil/research/programs/assured-autonomy
- RTA → MIL-HDBK-516C eşlemesi — https://arxiv.org/abs/2303.15568
- UK JSP 936 Part 1 — https://assets.publishing.service.gov.uk/media/6735fc89f6920bfb5abc7b62/JSP936_Part1.pdf
- NATO revize AI Stratejisi (2024) — https://www.nato.int/cps/en/natohq/news_211498.htm
- DLR: ODD runtime monitoring (CEAS 2025) — https://link.springer.com/article/10.1007/s13272-025-00883-6
- SSB Sürü Zekası OTAG Sonuç Raporu — https://arge.ssb.gov.tr/TeknolojiYolHaritalari/PublishingImages/Sayfalar/SuruZekasi/Suru_Zekasi_OTAG_Sonuc_Raporu.pdf
- TÜBİTAK B3LAB Güvenilir YZ — https://b3lab.org/sayfa/guvenilir_yapay_zeka-68
