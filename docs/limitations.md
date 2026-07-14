# Bilinen Sınırlar ve Dürüstlük Notları

Bu projeyi değerlendirenler için: aşağıdakiler bilinçli tercihler ve gerçek sınırlardır.
Bunları açıkça yazmak, projenin olgunluğunun bir parçasıdır.

## 1. Lisans (ticari kullanım için kritik)

Bu deponun kendi kaynağı **Apache-2.0**. Ancak bağımlılık olan **Ultralytics YOLO (v8/11) AGPL-3.0**
lisanslıdır. Sonuçları:

- **Açık kaynak / araştırma / öğrenme kullanımı:** sorun yok.
- **Ürünleştirme / SaaS / kapalı kaynak dağıtım:** AGPL'in copyleft yükümlülükleri tetiklenir.
  Bu durumda ya Ultralytics'ten **ticari lisans** alınmalı ya da detektör **permissive lisanslı**
  bir alternatifle değiştirilmelidir.

## 2. Bu bir metodoloji gösterimidir, sertifikalı sistem değil

AVAK, bir dronun güvenli *olduğunu* kanıtlamaz. **Güvenlik kanıtının (assurance case) çalışan bir
sistemden nasıl otomatik üretileceğini ve doğrulanacağını** gösterir. "Safety-case methodology
demo" — "certified safe drone" değil.

## 3. Counterfactual = en yakın geçerli değer (şişirilmedi)

ODD ihlalinde önerilen "en yakın geçerli değer", tek parametre için basit bir kırpma (clamp)
işlemidir. Açıklanabilir AI (XAI) katkısı olarak sunulmaz; ODD monitörünün küçük bir kolaylık
özelliğidir.

## 4. Adversarial yerine görüntü-kalitesi robustness

Piksel-uzayı PGD perturbasyonunu semantik ODD'ye (ışık/hava) eşlemek kavramsal olarak bulanıktı,
bu yüzden bilerek çıkarıldı. Bunun yerine ODD içinde temiz tanımlı olan **parlaklık / kontrast /
gürültü** perturbasyonları ölçülür.

## 5. Veri replay'dir, canlı değil

Sistem AU-AIR kayıtlarını yeniden oynatır; canlı/closed-loop bir simülatör değildir. Bu nedenle
ODD ihlalleri **yapay olarak enjekte edilir**. Canlı simülasyon (Cosys-AirSim) opsiyonel bir
ileri adımdır (spec Bölüm 13).

## 6. Novelty = entegrasyon, yeni algoritma değil

GSN, ODD ve regression diff ayrı ayrı yeni değildir. Bu projenin katkısı, bunları EASA W-shape'e
eşlenmiş, çalışan, açık kaynak ve **kanıtı otomatik üretilen** tek bir referansta birleştirmesi ve
assurance case'in sağlamlığını fault-injection ile göstermesidir. Bu bir **sistem/mühendislik
katkısıdır.**
