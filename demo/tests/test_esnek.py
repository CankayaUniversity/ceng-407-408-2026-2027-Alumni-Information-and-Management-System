"""Demo modu: biçimi bozuk bilgi girişi durdurmaz, kart süreci yine sonuna kadar yürür."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from accounts.forms import LookupForm
from cards import services
from cards.models import CardApplication, WorkItem
from config.errors import RuleError
from graduates.models import ContactInfo
from notifications.models import EmailJob
from notifications.worker import send_due_emails
from shipping import services as shipping


@pytest.fixture(autouse=True)
def _lenient(settings):
    settings.LENIENT_INPUT = True


@pytest.mark.parametrize("fmt, size", [("JPEG", (20, 20)), ("BMP", (900, 200)), ("WEBP", (60, 90)), ("GIF", (50, 50))])
def test_messy_data_goes_through_the_whole_flow(fmt, size, make_graduate, as_graduate, clerk, photo):
    graduate = make_graduate()
    client = as_graduate(graduate)
    client.post("/portal/iletisim/", {"phone": "12 abc", "email": "eposta degil"})
    contact = ContactInfo.objects.get(graduate=graduate)
    assert (contact.phone, contact.email) == ("12 abc", "eposta degil")
    client.post("/portal/adresler/", {"tur": "HOME", "HOME-province": "asdf", "HOME-district": "", "HOME-line": "x"})
    client.post("/portal/kart/", {
        "islem": "gonder", "diploma": graduate.degrees.first().pk, "teslimat": "HOME", "foto": photo(fmt=fmt, size=size),
    })
    app = CardApplication.objects.get(graduate=graduate)
    assert app.status == "IN_REVIEW" and WorkItem.objects.filter(application=app, kind="ADDRESS", closed_at=None).exists()
    assert client.get("/portal/kart/").status_code == client.get("/portal/").status_code == 200

    services.decide(app.current_photo_id, clerk, True)
    services.start_printing(app.pk, clerk)
    services.mark_printed(app.pk, clerk)
    client = Client()  # Personel ayrı oturumda.
    client.force_login(clerk)
    for url in (f"/ofis/basvurular/{app.pk}/", "/ofis/gonderim/", "/ofis/kuyruk/?tur=ADDRESS"):
        assert client.get(url).status_code == 200
    # Kargo adresi belirsizken kart gönderilmez. Personel adresi aynı sayfadan düzeltir.
    with pytest.raises(RuleError, match="il belirsiz"):
        shipping.dispatch(app.pk, clerk)
    form = {"islem": "adres", "province": "ankara", "district": "cankaya", "line": "x"}
    page = client.get(f"/ofis/basvurular/{app.pk}/")
    prefix = page.context["adres_form"].prefix
    client.post(f"/ofis/basvurular/{app.pk}/", {(f"{prefix}-{k}" if prefix and k != "islem" else k): v for k, v in form.items()})
    assert shipping.dispatch(app.pk, clerk).shipment_class == "LOCAL"
    send_due_emails()
    assert EmailJob.objects.filter(graduate=graduate, kind="status:SHIPPED").exists()


def test_short_identity_number_is_padded():
    form = LookupForm({"national_id": "42", "birth_date": "2000-05-14", "graduation_year": "2023"})
    assert form.is_valid() and form.cleaned_data["national_id"] == "00000000042"


def test_missing_photo_address_and_non_image_are_still_refused(make_graduate, photo):
    graduate = make_graduate()
    degree = graduate.degrees.first()
    with pytest.raises(RuleError, match="yüklemelisiniz"):
        services.submit(graduate, degree, "HOME", None)
    with pytest.raises(RuleError, match="okunamadı"):
        services.submit(graduate, degree, "HOME", SimpleUploadedFile("a.jpg", b"metin"))
    with pytest.raises(RuleError, match="adres girilmemiş"):
        services.submit(graduate, degree, "WORK", photo())
    assert not CardApplication.objects.exists()
