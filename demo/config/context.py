from django.conf import settings
from django.db.models import Count

from cards.models import WorkItem
from catalogue.models import PortalSettings

# Ayrıntı sayfasında menüde işaretlenecek bölüm.
PARENTS = {"basvuru": "basvurular", "rapor-tur": "rapor-tablo", "ice-aktar-onizle": "ice-aktar"}


def queue_counts(access):
    rows = WorkItem.objects.filter(access.scope("application__degree__"), closed_at=None)
    return dict(rows.order_by().values_list("kind").annotate(n=Count("pk")))


def staff_nav(access):
    if access.is_card:
        return [
            ("kuyruk", "İş kuyruğu", sum(queue_counts(access).values())),
            ("basvurular", "Başvurular", 0),
            ("kargo", "Gönderim", 0),
            ("foto-paketi", "Fotoğraf paketi", 0),
            ("ice-aktar", "Excel ile aktar", 0),
            ("iletisorun", "Gönderim sorunları", 0),
            ("dosyalar", "Dosyalarım", 0),
        ]
    if access.is_manager:
        return [
            ("rapor", "Analiz paneli", 0),
            ("rapor-tablo", "Raporlar", 0),
            ("dosyalar", "Dosyalarım", 0),
            ("ice-aktar", "Excel ile aktar", 0),
            ("obs", "OBS aktarımı", 0),
            ("iletisorun", "Gönderim sorunları", 0),
            ("atamalar", "Roller ve atamalar", 0),
            ("ayarlar", "Ayarlar", 0),
            ("denetim", "İşlem kayıtları", 0),
        ]
    if access.is_coordinator:
        return [("rapor", "Analiz paneli", 0), ("rapor-tablo", "Raporlar", 0), ("dosyalar", "Dosyalarım", 0)]
    return []


def portal(request):
    match = getattr(request, "resolver_match", None)
    page = match.url_name if match else ""
    data = {"TEST_PROVIDERS": settings.TEST_PROVIDERS, "ESNEK": settings.LENIENT_INPUT, "page": page, "ust": PARENTS.get(page, "")}
    staff = getattr(request, "staff", None)
    if staff:
        data["nav"] = staff_nav(staff)
    elif getattr(request, "graduate", None):
        data["nav"] = [
            ("portal", "Genel bakış", 0), ("kartim", "Mezun kartım", 0), ("iletisim", "İletişim bilgilerim", 0),
            ("adresler", "Adreslerim", 0), ("iletiler", "İletilerim", 0),
        ]
        conf = PortalSettings.load()
        data["dis_baglantilar"] = [
            (title, url) for title, url in (("Anlaşmalı kurumlar", conf.partners_url), ("E-bülten", conf.newsletter_url)) if url
        ]
    return data
