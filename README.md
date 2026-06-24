# AVAK — Aerial Vision Assurance Kit

> EASA W-shape uyumlu, açık kaynak bir **havadan görü güvence (assurance)** referans uygulaması.
> Ultralytics YOLOv8 + AU-AIR üzerine kurulu; bir ML sisteminin güvenlik argümanını
> çalışan test kanıtından **otomatik üretir** ve doğruluğunu **fault-injection** ile kanıtlar.

**Durum:** 🚧 Erken geliştirme (v5 spec). Bu bir öğrenme + portföy projesidir.

---

## Tez

> Bir havadan ML sisteminin güvenlik argümanı, elle değil, çalışan sistemin test kanıtından
> otomatik doğar ve onunla senkron kalır — bir gereksinim kırılınca argüman kendiliğinden
> "desteklenmiyor" hâline gelir.

## Ne yapar (hedef)

- **Sınıf-bazlı ODD izleme:** sistem-seviyesi + her nesne sınıfı için ayrı operasyonel sınır kontrolü; doğruluğu AU-AIR ground-truth'una karşı ölçülür.
- **Otomatik assurance case (GSN):** gereksinim → test → kanıt zincirini renkli bir güvenlik argümanı grafiğine (SVG) dönüştürür; test kırılınca ilgili hedef kırmızıya döner.
- **Fault injection:** argümanın *sağlam* olduğunu kanıtlar — kasıtlı kırılan bir gereksinim doğru hedefi düşürüyor mu?
- **Compliance regression diff:** model sürümleri arası güvence metriklerindeki gerilemeyi yakalar.

## Önemli — dürüstlük notu

Bu proje, bir dronun güvenli *olduğunu* değil, **güvenlik kanıtının nasıl otomatik üretileceğini**
gösterir. Bir *metodoloji/referans uygulamadır*, sertifikalı bir ürün değil.
Detaylı sınırlar için: [`docs/limitations.md`](docs/limitations.md).

## Kurulum (yakında)

```bash
pip install -e .
avak run --scene clip01.json
```

## Belgeler

- Tam tasarım: [`AVAK_proje_spec_v5.md`](AVAK_proje_spec_v5.md)
- Mimari: `docs/architecture.md`
- W-shape açıklaması: `docs/w_shape_explained.md`
- Bilinen sınırlar: `docs/limitations.md`

## Lisans

Bu deponun kendi kaynağı **Apache-2.0** ([`LICENSE`](LICENSE)).
Bağımlılık olan Ultralytics YOLOv8 **AGPL-3.0** lisanslıdır; ticari kullanım planlıyorsanız
`docs/limitations.md` içindeki lisans notunu okuyun.
