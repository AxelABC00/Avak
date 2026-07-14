# AVAK — Proje Çalışma Kuralları (Claude Code)

Bu dosya her oturumda otomatik yüklenir. Aşağıdaki kurallar **bağlayıcıdır**.

## Proje özeti

AVAK (Aerial Vision Assurance Kit): EASA W-shape uyumlu, YOLO11 + AU-AIR üzerine açık kaynak
Run-Time Assurance (RTA) referans uygulaması. **Aktif spec: `AVAK_proje_spec_v5.md`, v5.1
revizyonu** (eski sürümler `archive/`). Savunma konumlandırması: spec §2.5 +
`docs/defense_alignment.md` (RTA/ASTM F3269 dili; sertifikasyon İDDİA EDİLMEZ).

**Tez:** Güvenlik argümanı (GSN assurance case) çalışan test kanıtından otomatik doğar;
kanıt kırılınca argüman düğümü düşer. Doğruluk **fault-injection** ile kanıtlanır.

**Çekirdek (sadece bunlar):** ★A sınıf-bazlı ODD monitor (ground-truth'a karşı doğrulanır;
`lighting` görüntü istatistiğinden ölçülür, eşikler AU-AIR dağılımından türetilir),
★B otomatik assurance case (fault-injection ile sağlamlık), ★C compliance regression diff
(gerçek sürüm geçişi yolov8n→yolo11n ile gösterilir).

## 1. Kapsam disiplini (EN ÖNEMLİ KURAL)

- Proje **bilerek küçük**. Yeni özellik/modül/bağımlılık önermeden önce: "bu v5 çekirdeğinde mi?"
- v5'te **opsiyonel** işaretli her şey (STL/`rtamt`, closed-loop sim/AirSim, conformal prediction,
  EVADE state, PGD/`torchattacks`) çekirdek bitmeden **YAPILMAZ**. Önermeden önce kullanıcıya sor.
- Scope creep şüphesinde `scope-guard` agent'ına danış.
- "Daha iyi olur" gerekçesiyle kapsam büyütme. Az ama derin ve doğru.

## 2. Öğrenme modu (bu bir öğrenme projesi)

Kullanıcı yaparken öğreniyor. Her kod oturumunda:
1. **Önce kavramı anlat** (3-5 cümle) ve *neden* böyle yaptığımızı söyle.
2. Kodu **küçük parçalar** halinde yaz — tek seferde 200 satır dökme.
3. Her parçada "bu ne yapıyor"u kısaca açıkla.
4. Kullanıcı anlamadan bir sonraki parçaya geçme.
5. EASA/ODD/GSN gibi kavramlar geçtiğinde `assurance-tutor` agent'ı devreye girebilir.

## 3. Dürüstlük (olgunluk = sınırları bilmek)

- Bu proje "güvenlik kanıtı metodolojisi" gösterir; "sertifikalı güvenli dron" **DEĞİL**. Abartma.
- Kabul kriteri "çalışıyor mu" değil **"doğru mu"** (fault-injection ile kanıtla).
- Counterfactual'ı şişirme: "en yakın geçerli değer" basit kırpmadır, XAI diye satma.
- Bilinen sınırlar `docs/limitations.md`'de tutulur ve güncel kalır.

## 4. Git / commit kuralları

- Commit mesajlarına **"Co-Authored-By: Claude" EKLEME.**
- `main` üzerinde doğrudan çalışmak yerine anlamlı küçük commit'ler; gerekirse branch.
- Remote: `https://github.com/AxelABC00/Avak`. Commit kimliği: Alperen Berke Çetinkaya.
- Push veya dışa dönük işlemleri kullanıcı onayı olmadan yapma.

## 5. Kod kalitesi

- `ruff` + `mypy` temiz olmalı. `pytest` yeşil olmalı.
- src layout: `src/avak/...`. Testler `tests/`. Spec dosyaları `specs/`.
- Yeni kod çevresindeki kodun stiline uysun.

## 6. Agent'lar

- `scope-guard` — bir işin v5 kapsamında olup olmadığını denetler.
- `assurance-tutor` — EASA/ODD/GSN kavramlarını öğretir (önce anlat, sonra kod).
- `assurance-reviewer` — kodu/spec'i W-shape uyumu + fault-injection felsefesi açısından review eder.

## 7. Kullanıcıya mutlaka danışılacak kararlar

- Session 4 öncesi: ODD monitör mimarisi.
- Session 7 öncesi: fault-injection tasarımı (hangi gereksinimi nasıl kıracağız — projenin kalbi).
- ODD-içi perturbasyon eşikleri / herhangi bir "uydurma sayı" riski olan mühendislik kararı.
