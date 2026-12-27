"""T01, T02 ve giriş güvenliği."""
import re
from datetime import timedelta

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from accounts import services
from accounts.models import EmailLink, OfficeReview, RecoveryRequest
from config.errors import RuleError
from graduates.models import ContactInfo, Graduate
from notifications.worker import send_due_emails
from testproviders.models import TestPerson, TestSms, TestSwitch


def identity_login(client, national_id, kind="mezun", follow=True):
    page = client.post("/giris/kimlik/", {"tur": kind})
    back = client.post(page.url, {"kimlik": national_id})
    return client.get(back.url, follow=follow)


def link_from_mail():
    send_due_emails()
    return re.search(r"http://\S+(/baglanti/\S+/)", mail.outbox[-1].body)[1]


def test_t01_only_graduate_enters_and_completes_contact(client, make_graduate, units, record):
    graduate = make_graduate(contact=False)
    page = identity_login(client, "00000000001")
    # İlk girişte her sayfa iletişim formuna yönlenir, iki alan da zorunludur.
    assert page.redirect_chain[-1][0] == "/portal/iletisim/"
    assert client.get("/portal/kart/").url == "/portal/iletisim/"
    client.post("/portal/iletisim/", {"phone": "0532 123 45 67", "email": ""})
    assert not ContactInfo.objects.filter(graduate=graduate).exists()
    client.post("/portal/iletisim/", {"phone": "0532 123 45 67", "email": "a@example.com"})
    assert client.get("/portal/").status_code == 200
    assert ContactInfo.objects.get(graduate=graduate).phone == "+905321234567"


@pytest.mark.parametrize("status", ["CLEARANCE_PENDING", "NOT_GRADUATED"])
def test_t01_others_are_refused(client, units, record, status):
    TestPerson.objects.create(national_id="00000000009", birth_date="2000-01-01", payload=record(9, units["A"], status=status))
    page = identity_login(client, "00000000009")
    assert services.NOT_ELIGIBLE in page.content.decode()
    assert "graduate_id" not in client.session


def test_t01_unknown_and_ambiguous_are_refused(client, units, record):
    for n in (1, 2):
        TestPerson.objects.create(national_id="00000000008", birth_date="2000-01-01", payload=record(n, units["A"]))
    for number in ("00000000008", "00000000007"):
        assert services.NOT_ELIGIBLE in identity_login(client, number).content.decode()
        assert "graduate_id" not in client.session


def test_t01_obs_outage_keeps_status(client, make_graduate):
    graduate = make_graduate()
    TestSwitch.objects.create(pk=1, obs_down=True)
    assert services.OBS_DOWN in identity_login(client, "00000000001").content.decode()
    assert "graduate_id" not in client.session
    graduate.refresh_from_db()
    assert graduate.academic_status == "GRADUATED"


def test_t01_session_closes_when_obs_status_changes(as_graduate, make_graduate):
    graduate = make_graduate()
    client = as_graduate(graduate)
    assert client.get("/portal/").status_code == 200
    Graduate.objects.filter(pk=graduate.pk).update(academic_status="CLEARANCE_PENDING")
    assert client.get("/portal/").url == "/giris/"


def test_callback_requires_matching_state_and_single_use_code(client, make_graduate):
    make_graduate()
    page = client.post("/giris/kimlik/", {"tur": "mezun"})
    back = client.post(page.url, {"kimlik": "00000000001"}).url
    assert "graduate_id" not in Client().session
    other = Client()
    assert other.get(back).url == "/giris/"
    client.get(re.sub("state=.*", "state=yanlis", back))
    assert "graduate_id" not in client.session
    client.post("/giris/kimlik/", {"tur": "mezun"})
    state = client.session["pending_identity"]["state"]
    code = re.search("code=([^&]+)", back)[1]
    client.get(f"/giris/donus/?code={code}&state={state}")
    assert "graduate_id" in client.session
    client.post("/cikis/")
    client.post("/giris/kimlik/", {"tur": "mezun"})
    client.get(f"/giris/donus/?code={code}&state={client.session['pending_identity']['state']}")
    assert "graduate_id" not in client.session


LOOKUP = {"national_id": "00000000001", "birth_date": "2000-01-01", "graduation_year": 2025}


def test_t02_lookup_alone_gives_no_access(client, make_graduate):
    make_graduate()
    found = client.post("/giris/kayit-bul/", LOOKUP, follow=True)
    missing = client.post("/giris/kayit-bul/", LOOKUP | {"national_id": "00000000099"}, follow=True)
    strip = lambda r: re.sub(r"csrf\S+", "", r.content.decode())  # noqa: E731
    assert strip(found) == strip(missing)
    assert "graduate_id" not in client.session and EmailLink.objects.count() == 1
    link = link_from_mail()
    client.get(link)
    assert "graduate_id" not in client.session  # GET bağlantıyı tüketmez.
    client.post(link)
    assert "graduate_id" in client.session
    assert Client().post(link).url == "/giris/"


def test_t02_phone_recovery_saves_once(client, make_graduate):
    graduate = make_graduate()
    client.post("/kurtarma/kayit-bul/", LOOKUP)
    client.post(link_from_mail())
    assert "graduate_id" not in client.session  # Kurtarma bağlantısı oturum açmaz.
    client.post("/kurtarma/telefon/", {"phone": "0555 111 22 33"})
    code = re.search(r"\d{6}", TestSms.objects.first().text)[0]
    old_phone = graduate.contact.phone
    client.post("/kurtarma/kod/", {"code": f"{(int(code) + 1) % 10**6:06d}"})
    assert ContactInfo.objects.get(graduate=graduate).phone == old_phone
    assert client.post("/kurtarma/kod/", {"code": code}).url == "/giris/"
    contact = ContactInfo.objects.get(graduate=graduate)
    assert contact.phone == "+905551112233" and contact.phone_verified_at
    assert "graduate_id" not in client.session
    request = RecoveryRequest.objects.get()
    with pytest.raises(RuleError):
        services.confirm_recovery(request.pk, code)


def test_t02_code_expires_and_attempts_are_limited(make_graduate):
    row = services.start_recovery(make_graduate())
    services.send_recovery_code(row, "+905551112233")
    code = re.search(r"\d{6}", TestSms.objects.first().text)[0]
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    for _ in range(services.MAX_CODE_ATTEMPTS):
        with pytest.raises(RuleError):
            services.confirm_recovery(row.pk, wrong)
    with pytest.raises(RuleError, match="Çok fazla"):
        services.confirm_recovery(row.pk, code)
    services.send_recovery_code(row, "+905551112233")
    code = re.search(r"\d{6}", TestSms.objects.first().text)[0]
    RecoveryRequest.objects.update(code_expires_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(RuleError, match="süresi"):
        services.confirm_recovery(row.pk, code)


def test_t02_code_is_bound_to_person_and_request(make_graduate):
    first, second = services.start_recovery(make_graduate()), services.start_recovery(make_graduate())
    services.send_recovery_code(first, "+905551112233")
    code = re.search(r"\d{6}", TestSms.objects.first().text)[0]
    services.send_recovery_code(second, "+905551112233")
    if code not in TestSms.objects.first().text:
        with pytest.raises(RuleError):
            services.confirm_recovery(second.pk, code)


def test_t02_without_verified_email_goes_to_office(client, make_graduate):
    graduate = make_graduate(contact=False)
    client.post("/giris/kayit-bul/", LOOKUP)
    client.post("/giris/kayit-bul/", LOOKUP)
    assert OfficeReview.objects.filter(graduate=graduate).count() == 1
    assert not EmailLink.objects.exists()


def test_lookup_is_rate_limited(client, make_graduate):
    make_graduate()
    for _ in range(services.THROTTLE_LIMIT):
        client.post("/giris/kayit-bul/", LOOKUP | {"national_id": "00000000099"})
    client.post("/giris/kayit-bul/", LOOKUP)
    assert not EmailLink.objects.exists()


def test_expired_or_changed_email_link_is_refused(client, make_graduate):
    graduate = make_graduate()
    client.post("/giris/kayit-bul/", LOOKUP)
    link = link_from_mail()
    services.save_contact(graduate, graduate.contact.phone, "yeni@example.com")
    client.post(link)
    assert "graduate_id" not in client.session


def test_national_id_is_not_stored_in_portal_tables(client, make_graduate):
    from django.apps import apps

    make_graduate()
    client.post("/giris/kayit-bul/", LOOKUP)
    identity_login(client, "00000000001")
    for model in apps.get_models():
        if model._meta.app_label in ("testproviders", "sessions"):
            continue
        for row in model.objects.values():
            assert "00000000001" not in map(str, row.values()), model


def test_staff_needs_current_assignment(client, make_staff):
    make_staff("CARD", code="biten", ends_on=timezone.localdate() - timedelta(days=1))
    make_staff("CARD", code="aktif")
    assert "Geçerli bir görev atamanız" in identity_login(client, "biten", "personel").content.decode()
    assert identity_login(client, "aktif", "personel").redirect_chain[-1][0] == "/ofis/kuyruk/"
