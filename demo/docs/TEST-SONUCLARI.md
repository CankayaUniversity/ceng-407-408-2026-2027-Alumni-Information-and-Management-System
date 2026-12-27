# Test sonuçları

27 Aralık 2026, Windows 10, Python 3.13, Django 5.2.

| Veritabanı | Geçen | Atlanan | Kalan |
| --- | --- | --- | --- |
| PostgreSQL 18.6 | 98 | 0 | 0 |
| SQLite | 93 | 5 (eşzamanlılık, PostgreSQL gerekir) | 0 |

## Kabul senaryoları

| Senaryo | Ne denetlendi | Dosya |
| --- | --- | --- |
| T01 | Mezun girer, ilişik kesmesi süren ve mezun olmayan giremez, OBS kesintisinde kayıt değişmez | `test_giris.py` |
| T02 | Kayıt bulma tek başına erişim vermez, yeni telefon bir kez kaydolur, kullanılmış kod geçmez | `test_giris.py` |
| T03 | Yönetici iki bölümü, koordinatör yalnızca kendi bölümünü görür; ekran, CSV ve Excel aynıdır | `test_rapor.py` |
| T04 | Fotoğrafsız başvuru sunucuda kayıt açmaz, düğme kapalıdır | `test_kart.py`, `test_tarayici.py` |
| T05 | Eski fotoğraf sürümüne karar verilemez | `test_kart.py`, `test_es_zamanli.py` |
| T06 | Posta kesintisinde süreç devam eder, "basıldı" iletisi bir kez gider | `test_kart.py`, `test_es_zamanli.py` |
| T07 | Avantaj iletisi izinle ve bir kez hazırlanır | `test_kart.py` |
| T08 | 31 Aralık ve 1 Ocak kayıpsız sayılır, eksik il kontrole ayrılır | `test_rapor.py`, `test_gonderim.py` |
| T09 | Başka bölümün verisi dönmez, görevi biten personel eski dosyayı açamaz | `test_rapor.py` |
| T10 | Ret gerekçesi ve geçmiş görünür, hatırlatma bir kez oluşur | `test_kart.py` |
| T11 | Tek kararla onay, yeniden yükleme sayacı | `test_kart.py` |
| T12 | 100 satırlık Excel: 94 satır aktarıldı, 6 hatalı satır listelendi | `test_gonderim.py` |
| T08 | Ankara içi ilk kargo alıcı ödemeli, şehir dışı ve elden teslim ücretsiz | `test_gonderim.py` |
| T13 | İade, adres düzeltme ve ücretli yeniden gönderim; ilk gönderim değişmez, ücretsiz yeniden gönderim reddedilir | `test_gonderim.py` |
| T14 | 70 fotoğraflı ZIP; bir dosya silinince 69 fotoğraf ve eksik kayıt raporu | `test_rapor.py` |
| T15 | Panel sayısı, ekran, CSV ve Excel satır sayısı aynıdır | `test_rapor.py` |
| T16 | İş yeri teslimatı kurum, alıcı ve kendi iline göre sınıflanır | `test_gonderim.py` |

Tarayıcı testi, başvurudan iadeye kadar olan akışı Edge üzerinde baştan sona yürütür.

## Denenmeyenler

- Docker Compose kurulumu bu bilgisayarda Docker olmadığı için çalıştırılmadı. Aynı ayarlar (`DEBUG=0`, PostgreSQL 18, waitress, worker) Docker dışında denendi.
- Gerçek SMTP sunucusuna veya Mailpit'e gönderim denenmedi.
- Canlı e-Devlet, OBS ve SMS bağlantısı yoktur.
- Yük testi ve bağımsız güvenlik testi yapılmadı.
- Birim personeliyle kabul testi yapılmadı.
