# AVAK Nedir? — Sade Anlatım

> Bu doküman, EASA / ODD / assurance gibi kavramları hiç bilmeyen birinin de projeyi
> baştan sona anlaması için yazıldı. Teknik ayrıntı için [`AVAK_proje_spec_v5.md`](../AVAK_proje_spec_v5.md),
> bilinen sınırlar için [`limitations.md`](limitations.md).

---

## Tek paragrafta

AVAK, bir drone kamerasındaki nesne tanıma yapay zekâsının (Ultralytics YOLO11) **etrafına bir
denetim katmanı** örer. Bu katman sürekli şunu sorar: *"Bu yapay zekâ şu an güvenli kabul edilen
koşullarda mı çalışıyor? Kararları kurallara uyuyor mu? Uymuyorsa ne oldu, sistem ne yaptı?"*
Ve en önemlisi: tüm bunların **yazılı kanıtını otomatik üretir.** Yapay zekânın kendisini
yazmıyoruz (o hazır); biz onun "güvenli kullanıldığını gösteren kanıt dosyasını" otomatikleştiriyoruz.

---

## Hangi problemi çözüyor?

Havacılıkta veya savunmada bir yapay zekâyı öylece uçuramazsın. Önce **"bu sistem güvenli"
diyen bir kanıt dosyası** sunman gerekir: hangi koşullarda çalışır, sınırları ne, bir şey
ters giderse ne yapar, bunu nasıl test ettin? (Avrupa havacılık otoritesi EASA'nın bunun için
tanımladığı sürece **W-shape** deniyor.)

Bugün bu kanıtı herkes **elle, Excel'le, dağınık** üretiyor. Akademik makaleler bu işin
*nasıl yapılması gerektiğini* anlatıyor ama ortada **çalışan, açık kaynak bir örnek yok.**

**AVAK bu boşluğu dolduruyor:** kanıtı elle değil, çalışan sistemin test sonuçlarından
**otomatik** üreten ve "yalan söylemediğini" kanıtlayan bir referans uygulama.

### Bir benzetme
Bir köprünün güvenli olduğunu söylemek yetmez; sensör verisi, yük testleri ve bir mühendislik
raporu gerekir. Dahası: testlerden biri başarısız olduğunda raporun otomatik olarak "bu madde
artık desteklenmiyor" demesi gerekir. AVAK, yapay zekâ için tam bunu yapar — **rapor, test
kanıtıyla canlı bağlıdır.**

---

## Çalıştırınca somut olarak ne olur?

Gerçek AU-AIR drone verisini (32.823 kare, her kareye eşlik eden **irtifa, hız, GPS, IMU**
telemetrisi) veriyoruz. Her kare için sırayla:

1. **Model doğrulanır:** ağırlık dosyasının parmak izi beklenenle aynı mı? Değilse sistem
   hiç başlamaz (yanlış/bozuk model çalışmasın).
2. **Nesneler tanınır:** YOLO11 araba, insan, kamyon vb. tespit eder (GPU'da ~6 ms).
3. **ODD kontrolü (çekirdek):** O anki telemetri "güvenli zarfın" içinde mi?
   - Örn. gerçek veride irtifa çoğunlukla 20 m civarı; ama bazı kareler **5 m'nin altında** —
     bunlar **doğal kural ihlalleri.**
   - Dahası **sınıfa özel** kural: "insan tespit edersem daha düşük irtifa gerekir" gibi.
4. **İhlal olursa:** sistem "en yakın geçerli değeri" not eder (örn. *"irtifa 2.8 m'ydi,
   güvenli alt sınır 5 m"*) ve durumunu **HOLD**'a (beklemeye) alır.
5. **Her şey kaydedilir:** kare kare bir `decision_log.jsonl` dosyasına — tespitler, telemetri,
   ihlaller, alınan karar.
6. **Kanıt grafiği üretilir:** tüm bunlardan otomatik bir **güvenlik argümanı** (renkli bir
   ağaç, SVG): testler geçtiyse yeşil, geçmediyse kırmızı.

---

## Mini sözlük (jargonu çözelim)

| Terim | Sade anlamı | AVAK'taki örneği |
|-------|-------------|------------------|
| **ODD** (Operational Design Domain) | Sistemin "güvenli çalışırım" dediği koşullar zarfı | İrtifa 5–60 m, gündüz, açık hava |
| **Telemetri** | Drone'un anlık uçuş verisi | İrtifa, hız, GPS, IMU |
| **MLMD** | Modelin künyesi + uyması gereken kurallar (invariant) | "güven < 0.25 olan tespiti at" |
| **W-shape** | EASA'nın yapay zekâ güvence yaşam döngüsü süreci | Projenin uyduğu çerçeve |
| **Assurance case / GSN** | "Sistem güvenli, çünkü işte kanıtlar" diyen yapılandırılmış argüman ağacı | `assurance_case.svg` |
| **Fault injection** | Bir şeyi kasıtlı bozup testin gerçekten yakaladığını doğrulamak | Kuralı kır → doğru düğüm kırmızıya dönüyor mu? |

---

## Özgün katkı: üç çekirdek

1. **★A — Sınıf-bazlı ODD izleme.** Tek bir sistem sınırı değil, her nesne sınıfı için ayrı
   sınır. Ve monitörün **doğruluğu gerçek veriyle ölçülür** (yakaladığı ihlaller gerçekten
   ihlal mi?).
2. **★B — Otomatik assurance case.** Güvenlik argümanı test kanıtından kendiliğinden doğar;
   bir test kırılınca ilgili dal kırmızıya döner. **Headline katkı bu.**
3. **★C — Compliance regression diff.** Modelin yeni sürümü, eskisine göre güvence
   metriklerinde *gerilemiş* mi? Sıradan ML bunu kontrol etmez; AVAK eder.

### Asıl fark: doğruluğu kanıtlamak
Çoğu proje "aracım çalışıyor" der. AVAK **"aracım doğru"** der ve bunu **fault injection** ile
kanıtlar: kuralları kasıtlı kırıp denetçinin gerçekten yakaladığını gösterir. Yani
*"monitör yazdım"* değil, *"monitörün doğru çalıştığını kanıtladım."* Olgunluk burada.

---

## Ne DEĞİL (dürüstlük)

- **Sertifikalı güvenli bir dron değil.** Güvenliğin *kanıtının nasıl üretileceğini* gösteren
  bir **metodoloji/referans uygulamadır.**
- **Yeni bir yapay zekâ algoritması değil.** Model (YOLO11) hazır. Katkı, kimsenin düzgün
  yapmadığı **güvence entegrasyonu** ve onu otomatikleştirmek.
- **Canlı uçuş değil.** Kayıtlı veri (replay) üzerinde çalışır; canlı simülasyon ileriki,
  opsiyonel bir adım.
- Detaylı sınırlar (lisans dahil): [`limitations.md`](limitations.md).

---

## Teknik özet

| | |
|---|---|
| **Model** | Ultralytics YOLO11 (hazır, dependency) |
| **Veri** | AU-AIR — 32.823 kare, telemetrili, gerçek drone (CC-BY) |
| **Dil/araçlar** | Python 3.11, pydantic (şema), graphviz (argüman grafiği), pytest |
| **Donanım** | GPU üzerinde çalışır (geliştirme: RTX 5070, CUDA 12.8) |
| **Lisans** | Kendi kodu Apache-2.0 |

---

## Şu anki durum

- ✅ Ortam hazır (GPU + model çıkarımı doğrulandı, ~6 ms)
- ✅ Gerçek AU-AIR verisi yerelde, formatı incelendi, telemetri teyit edildi
- ⏳ Sıradaki: AU-AIR veri okuyucusu (loader) — projenin ilk öz kodu

---

## Hedef kullanıcılar

- **Savunma / İHA geliştirme ekipleri:** otonom nesne-tespit sistemleri için W-shape/RTA
  kanıtını bugün elle üreten ekiplere somut, çalıştırılabilir bir başlangıç noktası.
- **Sertifikasyon / V&V–T&E mühendisleri:** "test kanıtından otomatik üretilen ve
  fault-injection ile doğrulanan assurance case" pratiğinin uçtan uca örneği.
- **Araştırmacılar:** açık kaynakta eşi bulunmayan bir referans uygulama; runtime assurance
  ve dynamic safety case çalışmaları için tekrarlanabilir deney zemini.
