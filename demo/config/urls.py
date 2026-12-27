from django.conf import settings
from django.urls import path

from accounts import views as accounts
from accounts.models import IdentityFlow
from cards import views as cards
from catalogue import views as manage
from graduates import views as portal
from reporting import views as reports

urlpatterns = [
    path("", accounts.home, name="anasayfa"),
    path("gizlilik/", accounts.privacy, name="gizlilik"),
    path("robots.txt", accounts.robots, name="robots"),
    path("sitemap.xml", accounts.sitemap, name="sitemap"),
    # Giriş ve kurtarma
    path("giris/", accounts.sign_in, name="giris"),
    path("giris/kimlik/", accounts.start_identity, name="giris-kimlik"),
    path("giris/donus/", accounts.identity_callback, name="giris-donus"),
    path("giris/kayit-bul/", accounts.lookup, name="kayit-bul"),
    path("giris/baglanti-gonderildi/", accounts.link_sent, name="baglanti-gonderildi"),
    path("baglanti/<str:token>/", accounts.open_link, name="baglanti"),
    path("eposta-dogrula/<int:graduate_id>/<str:token>/", accounts.verify_email, name="eposta-dogrula"),
    path("kurtarma/", accounts.recovery, name="kurtarma"),
    path("kurtarma/kayit-bul/", accounts.lookup, {"purpose": IdentityFlow.RECOVERY}, name="kurtarma-kayit"),
    path("kurtarma/telefon/", accounts.recovery_phone, name="kurtarma-telefon"),
    path("kurtarma/kod/", accounts.recovery_code, name="kurtarma-kod"),
    path("cikis/", accounts.sign_out, name="cikis"),
    path("rol/", accounts.switch_role, name="rol"),
    # Mezun portalı
    path("portal/", portal.overview, name="portal"),
    path("portal/iletisim/", portal.contact, name="iletisim"),
    path("portal/adresler/", portal.addresses, name="adresler"),
    path("portal/kart/", portal.my_card, name="kartim"),
    path("portal/kart-istemiyorum/", portal.decline, name="kart-istemiyorum"),
    path("portal/iletiler/", portal.messages_view, name="iletiler"),
    path("ilceler/", portal.districts, name="ilceler"),
    path("fotograf/<int:pk>/", portal.photo, name="fotograf"),
    # Kart ve gönderim personeli
    path("ofis/", cards.office, name="ofis"),
    path("ofis/kuyruk/", cards.queue, name="kuyruk"),
    path("ofis/kuyruk/<int:pk>/ata/", cards.assign, name="is-ata"),
    path("ofis/is/", cards.manual_task, name="elle-is"),
    path("ofis/toplu/", cards.bulk, name="toplu"),
    path("ofis/basvurular/", cards.applications, name="basvurular"),
    path("ofis/basvurular/<int:pk>/", cards.application, name="basvuru"),
    path("ofis/gonderim/", reports.cargo_page, name="kargo"),
    path("ofis/fotograf-paketi/", reports.photo_pack, name="foto-paketi"),
    path("ofis/ice-aktar/", cards.import_page, name="ice-aktar"),
    path("ofis/ice-aktar/sablon/", cards.import_template, name="ice-aktar-sablon"),
    path("ofis/ice-aktar/<int:pk>/", cards.import_preview, name="ice-aktar-onizle"),
    path("ofis/gonderim-sorunlari/", manage.mail_problems, name="iletisorun"),
    # Raporlar
    path("ofis/panel/", reports.dashboard_view, name="rapor"),
    path("ofis/raporlar/", reports.report, name="rapor-tablo"),
    path("ofis/raporlar/<str:kind>/", reports.report, name="rapor-tur"),
    path("ofis/disa-aktar/<str:kind>/", reports.export, name="disa-aktar"),
    path("ofis/dosyalar/", reports.files, name="dosyalar"),
    path("ofis/dosyalar/<int:pk>/", reports.download, name="dosya-indir"),
    # Yönetim
    path("ofis/ayarlar/", manage.settings_page, name="ayarlar"),
    path("ofis/atamalar/", manage.assignments, name="atamalar"),
    path("ofis/obs/", manage.obs_page, name="obs"),
    path("ofis/islem-kayitlari/", manage.audit_page, name="denetim"),
]

if settings.TEST_PROVIDERS:
    from testproviders import views as test

    urlpatterns += [
        path("test/e-devlet/", test.identity_page, name="test-edevlet"),
        path("test/gelen-kutusu/", test.inbox, name="test-kutu"),
        path("test/kesinti/", test.switches, name="test-kesinti"),
        path("test/worker/", test.run_worker, name="test-worker"),
    ]
