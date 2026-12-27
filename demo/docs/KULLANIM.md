# Kullanım ve sunum akışı

## Giriş yapılacak kişiler

Giriş ekranında düğmeye basınca test kimlik sağlayıcı açılır. Parola yoktur, kişi listeden seçilir.

| Kişi | Ne gösterir |
| --- | --- |
| Deniz Yıldırım | Fotoğrafı reddedilmiş, iki diplomalı mezun |
| Ada Kurtuluş | İlk kez giriş yapan mezun |
| Ege Sönmez | Kartı iade gelen mezun |
| Efe Karaca, Lara Tan | İlişik kesmesi süren ve mezun olmayan kişi, giremez |
| Murat Ergin | Kart ve gönderim personeli, tüm fakülteler |
| Derya Uçar | Kart personeli, yalnızca Mühendislik |
| Selin Aksoy | Mezun birimi yöneticisi |
| Hakan Sezer | Bilgisayar Mühendisliği koordinatörü |
| Pınar Tunç | Görevi bitmiş personel, giremez |

## Esnek giriş

Demoda biçimi bozuk telefon, e-posta, adres ve kimlik no kabul edilir. Fotoğraf küçük olabilir, JPG ve PNG dışındaki görseller de yüklenebilir (en fazla 25 MB). Tanınmayan il veya ilçe başvuruyu durdurmaz, kayıt personelin "Adres kontrolü gereken" listesine düşer ve adres düzeltilmeden kargoya verilemez.

Fotoğrafsız başvuru, hiç adres girilmemiş kargo ve hatalı Excel satırı yine kabul edilmez. Denetimleri açmak için uygulamayı `ESNEK_GIRIS=0` ortam değişkeniyle başlatın. Test sağlayıcıları kapalıyken (`TEST_PROVIDERS=0`) esnek giriş her zaman kapalıdır.

## Sunum için 8 dakikalık akış

Mezun ve personeli aynı anda göstermek için birini gizli pencerede açın.

1. **Deniz** ile girin. Mezun kartım sayfasında ret gerekçesini gösterin, yeni fotoğraf yükleyin. Örnek fotoğraflar `testproviders/data/portreler` klasöründedir.
2. **Murat** ile girin. İş kuyruğunda "Yeniden yüklenen fotoğraf" sayacı artmış olur. Deniz'i açıp onaylayın.
3. Başvurular sayfasında "Deniz" diye arayın. Basıma al, Basıldı, Kargoya ver adımlarını uygulayın.
4. Aynı sayfada iade kaydedin. Ücretsiz seçenek olmadığını, kartın okuldan teslim edilebildiğini veya ücretli gönderilebildiğini gösterin. "Ücretli" ile yeniden gönderin. İki gönderim ayrı ayrı görünür.
5. **Excel ile aktar** sayfasından şablonu indirin, bir doğru ve bir hatalı satır yazıp önizleyin.
6. **Fotoğraf paketi** sayfasından ZIP hazırlayın.
7. **Selin** ile girin. Analiz panelinde bir sayıya tıklayın, açılan listenin aynı sayıda olduğunu gösterin ve Excel indirin.
8. **Hakan** ile girin. Aynı panelde yalnızca kendi bölümü görünür.

Kesinti göstermek için **Test kutusu** sayfasından posta veya OBS kesintisini açın. İşiniz bitince kapatmayı unutmayın. E-postalar ve SMS kodları da bu sayfada görünür.

Sunumdan önce `sifirla.bat` ile veriyi yenileyin. Yedek olarak eski HTML demoyu da hazır tutun.
