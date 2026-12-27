"""Her sayfa, demo verisiyle her rolde açılır."""
from django.core.management import call_command
from django.test import Client

from accounts.models import User
from cards.models import CardApplication, PhotoVersion
from graduates.models import Graduate

PUBLIC = ["/", "/giris/", "/gizlilik/", "/robots.txt", "/sitemap.xml", "/giris/kayit-bul/", "/giris/baglanti-gonderildi/",
          "/kurtarma/", "/kurtarma/kayit-bul/", "/test/e-devlet/", "/test/e-devlet/?tur=personel", "/test/gelen-kutusu/"]
PORTAL = ["/portal/", "/portal/iletisim/", "/portal/adresler/", "/portal/kart/",
          "/portal/iletiler/"]
CARD = ["/ofis/kuyruk/", *[f"/ofis/kuyruk/?tur={t}" for t in ("REVIEW", "RESUBMITTED", "ADDRESS", "PRINT", "SHIP", "RETURN")],
        "/ofis/basvurular/", "/ofis/basvurular/?durum=SHIPPED", "/ofis/basvurular/?ara=1", "/ofis/gonderim/", "/ofis/fotograf-paketi/"]
REPORT = ["/ofis/panel/", "/ofis/panel/?start=2026-01-01&end=2026-12-31", "/ofis/raporlar/",
          *[f"/ofis/raporlar/{k}/" for k in ("applications", "decisions", "shipments", "returns", "degrees")]]
MANAGE = ["/ofis/ayarlar/", "/ofis/atamalar/", "/ofis/obs/", "/ofis/islem-kayitlari/"]
SHARED = ["/ofis/ice-aktar/", "/ofis/ice-aktar/sablon/", "/ofis/gonderim-sorunlari/"]


def staff(code):
    client = Client()
    client.force_login(User.objects.get(username=code))
    return client


def statuses(client, urls):
    return {u: s for u in urls if (s := client.get(u).status_code) != 200}


def test_all_pages_by_role(db):
    call_command("seed_demo", verbosity=0)
    assert statuses(Client(), PUBLIC) == {}
    # Oturumsuz ziyaretçi ofis ve portal sayfalarında girişe yönlenir.
    assert set(statuses(Client(), PORTAL + CARD + REPORT + MANAGE + SHARED).values()) == {302}

    everyone = Client()
    for app in {a.status: a for a in CardApplication.objects.all()}.values():
        session = everyone.session
        session["graduate_id"] = app.graduate_id
        session.save()
        assert statuses(everyone, PORTAL) == {}, app.status
    card = staff("test-kart-1")
    details = [f"/ofis/basvurular/{a.pk}/" for a in CardApplication.objects.all()]
    assert statuses(card, CARD + SHARED + details + ["/ofis/dosyalar/", f"/fotograf/{PhotoVersion.objects.first().pk}/"]) == {}
    assert set(statuses(card, REPORT + MANAGE).values()) == {403}
    manager = staff("test-yonetici")
    assert statuses(manager, REPORT + MANAGE + SHARED + ["/ofis/dosyalar/"]) == {}
    assert set(statuses(manager, CARD + details[:1]).values()) == {403}
    coordinator = staff("test-koordinator")
    assert statuses(coordinator, REPORT + ["/ofis/dosyalar/"]) == {}
    assert set(statuses(coordinator, CARD + MANAGE + SHARED).values()) == {403}
    assert coordinator.get(f"/fotograf/{PhotoVersion.objects.first().pk}/").status_code == 404
    assert staff("test-eski").get("/ofis/").status_code == 403
    # Personel oturumu mezun sayfası, mezun oturumu ofis sayfası açamaz.
    assert set(statuses(card, PORTAL).values()) == {302}
    assert set(statuses(everyone, CARD + REPORT + MANAGE).values()) == {302}
    assert Graduate.objects.count() == 148
