# Mezun Bilgi Sistemi

Mezun kartı başvurusu, fotoğraf onayı, basım, gönderim ve raporlama için Django uygulaması. CENG 407/408 bitirme projesi. Bütün kişiler ve kayıtlar kurgusaldır.

## Çalıştırma

**Docker olmadan (Windows):** `baslat.bat` dosyasına çift tıklayın. İlk açılışta veritabanını kurar, demo verisini yükler, uygulamayı <http://localhost:8000> adresinde açar. Veriler SQLite dosyasında (`var/`) durur.

**Docker ile (PostgreSQL 18 ve Mailpit):** `.env.example` dosyasını `.env` adıyla kopyalayıp değerleri değiştirin.

```
docker compose up --build
```

Docker kurulumu henüz denenmedi.

Uygulama <http://localhost:8000>, posta kutusu <http://localhost:8025> adresinde açılır.

Demo verisini baştan kurmak için `sifirla.bat` dosyasını çalıştırın. Kimlerle giriş yapılacağı ve sunum akışı: [docs/KULLANIM.md](docs/KULLANIM.md)

İlk tarayıcı prototipi [index.html](index.html) dosyasındadır. Uygulamadan bağımsızdır, tarayıcıda tek başına açılır.

## Yapı

| Klasör | Görev |
| --- | --- |
| `accounts` | Giriş, telefon kurtarma, roller, görev atamaları, işlem kaydı |
| `graduates` | Mezun, diploma, iletişim, adres, OBS aktarımı, mezun portalı |
| `cards` | Başvuru, fotoğraf sürümleri, karar, durum makinesi, iş kuyruğu, Excel ile aktarma |
| `shipping` | Gönderim, iade, il ve ilçe denetimi |
| `notifications` | E-posta işleri, hatırlatma, arka plan süreci (`run_worker`) |
| `reporting` | Raporlar, analiz paneli, Excel, CSV ve fotoğraf paketi |
| `catalogue` | Ayarlar (anlaşmalı kurumlar sayfasının ve e-bültenin adresi dâhil) |
| `testproviders` | Test e-Devlet, test OBS, test SMS, demo verisi |

Kart durumu yalnızca `cards/services.py` içindeki `move` ile değişir. Durum, geçmiş, iş kuyruğu ve e-posta işi aynı veritabanı işleminde yazılır.

## Testler

```
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

Eşzamanlılık testleri yalnızca PostgreSQL ile çalışır. Bunun için `DATABASE_URL` tanımlayın. Son sonuçlar: [docs/TEST-SONUCLARI.md](docs/TEST-SONUCLARI.md)

## Gerçek bağlantılara geçiş

`TEST_PROVIDERS=0` yapıldığında uygulama, gerçek bağlantılar tanımlanmadan açılmaz.

| Değişken | Uygulanacak sınıf |
| --- | --- |
| `IDENTITY_PROVIDER` | `accounts.identity.IdentityProvider` |
| `OBS_ADAPTER` | `graduates.obs.ObsAdapter` |
| `SMS_SENDER` | `accounts.identity.SmsSender` |
| `EMAIL_HOST` | Kurumun SMTP sunucusu |

Canlı kurulumda ayrıca `DEBUG=0`, `HTTPS=1`, `SECRET_KEY` ve `ALLOWED_HOSTS` tanımlanır.

## Bu sürümde olmayanlar

- Yapay zekâ özelliği, canlı e-Devlet, canlı OBS ve gerçek SMS sonraki döneme bırakıldı.
- Test e-Devlet ayrı bir kapsayıcı değildir, uygulamanın içinde çalışır.
- Aydınlatma metni ve saklama süreleri üniversiteden onay bekler.

## Lisanslar

Bootstrap 5.3.3 (MIT). İl ve ilçe verisi turkey-neighbourhoods 4.0.3 (MIT). Demo portreleri SFHQ veri kümesinden sentetik yüzlerdir (MIT). Raleway yazı tipi (SIL OFL 1.1). Lisans metinleri `licenses` ve `static/vendor` klasörlerindedir.
