# İşlem planı

Kaynak: proje kapsamı v1.0, gereksinim matrisi (31 gereksinim, 18 talep), OBS veri sözleşmesi v0.1, giriş ve yetki belgesi, ortam belgesi, mevcut demo.

**Bu dönem:** kapsam belgesindeki Faz 1 ve Faz 2.
**Sonraki dönem (Faz 3):** yapay zekâ özelliği, canlı OBS ve e-Devlet bağlantısı, kurumsal e-posta, pilot.

## Adımlar

Bütün adımlar 27 Aralık 2026'da tamamlandı. Denenmeyenler [test sonuçlarında](TEST-SONUCLARI.md) yazılıdır.

| # | Adım | Gereksinim | Bittiğinde |
| --- | --- | --- | --- |
| 1 | Proje iskeleti: Django 5.2, PostgreSQL 18, Docker Compose, worker | D1 | Uygulama açılır, kayıtlar yeniden başlatınca kalır |
| 2 | Veri modeli ve OBS aktarımı | D1, D2 | Aynı aktarım iki kez çalışınca kayıt çoğalmaz |
| 3 | Test e-Devlet, test OBS, giriş ve telefon kurtarma | G1–G5 | T01, T02 |
| 4 | Kart başvurusu, fotoğraf sürümleri, durum makinesi | M1, M2, K1, K2 | T04, T05, T10 |
| 5 | E-posta işleri, tekrar deneme ve hatırlatma | M3, K3, K4, D3 | T06, T07, T10 |
| 6 | Personel paneli: iş kuyruğu, tek kararla onay, toplu onay | A1–A3 | T11 |
| 7 | Gönderim, adres kontrolü, iade, yeniden gönderim | K5, A5, A7, M4 | T08, T13, T16 |
| 8 | Excel ile içe aktarma, fotoğraf paketi ve manifest | A4, A6, K6 | T12, T14 |
| 9 | Raporlar, analiz paneli, Excel ve CSV, bölüm yetkisi | R1–R4 | T03, T09, T15 |
| 10 | Anlaşmalı kurumlar sayfasına ve e-bültene bağlantı, ayarlar | M5, M6 | Panelden değişince portalda görünür |
| 11 | Otomatik testler ve tarayıcıda uçtan uca deneme | T01–T16 | Test sonuç raporu |

## Varsayımlar

Birimden yanıt bekleyen sorular için seçilen değerler. Yıldızlı olanlar panelde **Ayarlar** ekranından değişir.

| Soru | Seçim |
| --- | --- |
| S1 | İlişkisel veritabanı kullanılır (PostgreSQL) |
| S2 | Profil ve fotoğraf tek kararla onaylanır |
| S3 | Ret gerekçeleri listeden seçilir, liste panelden yönetilir * |
| S4 | 7 gün sonra, en fazla 1 hatırlatma * |
| S5 | İş yeri için kurum, alıcı ve telefon zorunlu. Kampüsten teslim açık * |
| S6 | İlk gönderimde Ankara içi kargo alıcı ödemeli, şehir dışı ücretsizdir (kaynak: üniversitenin Mezun Kartı sayfası; şehir dışının ücretsiz olduğu varsayımdır). Birimin kuralı: iade gelen kart ücretsiz kargoya verilmez. Okuldan teslim alınır veya ücretli (ya da alıcı ödemeli) kargoyla gider |
| S7 | Şablonda öğrenci no, durum, teslimat tipi ve adres sütunları bulunur |
| S9 | Şehir içi, Ankara il sınırıdır * |
| S10 | Kişi ve diploma sayısı ayrı ayrı gösterilir |
| S14 | Bağlantı yöntemi belli olana kadar test OBS bağdaştırıcısı kullanılır |
