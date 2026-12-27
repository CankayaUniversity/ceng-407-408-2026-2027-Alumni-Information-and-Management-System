"""T04, T05, T06, T07, T10, T11: başvuru, karar, ileti ve hatırlatma."""
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from cards import services
from cards.models import CardApplication, PhotoVersion, ReviewDecision, WorkItem
from catalogue.models import PortalSettings
from config.errors import RuleError, StaleDecision
from notifications.models import EmailJob
from notifications.worker import MAX_ATTEMPTS, create_reminders, send_due_emails
from testproviders.models import TestSwitch


def queue(kind):
    return WorkItem.objects.filter(kind=kind, closed_at=None).count()


def test_t04_no_photo_no_application(as_graduate, make_graduate):
    graduate = make_graduate()
    client = as_graduate(graduate)
    degree = graduate.degrees.first().pk
    client.post("/portal/kart/", {"islem": "gonder", "diploma": degree, "teslimat": "HOME"})
    assert not CardApplication.objects.exists() and queue("REVIEW") == 0
    client.post("/portal/kart/", {"islem": "taslak", "diploma": degree, "teslimat": "HOME"})
    assert CardApplication.objects.get().status == "DRAFT" and queue("REVIEW") == 0


@pytest.mark.parametrize("bad", ["metin", "kucuk", "gif", "buyuk"])
def test_t04_bad_file_is_refused(as_graduate, make_graduate, photo, settings, bad):
    from django.core.files.uploadedfile import SimpleUploadedFile

    if bad == "buyuk":
        settings.PHOTO_MAX_BYTES = 100
    upload = {"metin": lambda: SimpleUploadedFile("a.jpg", b"<script>", "image/jpeg"), "kucuk": lambda: photo(size=(50, 50)),
              "gif": lambda: photo(fmt="GIF"), "buyuk": photo}[bad]()
    graduate = make_graduate()
    as_graduate(graduate).post(
        "/portal/kart/", {"islem": "gonder", "diploma": graduate.degrees.first().pk, "teslimat": "HOME", "foto": upload}
    )
    assert not CardApplication.objects.exists()


def test_someone_elses_degree_cannot_be_used(as_graduate, make_graduate, photo):
    mine, other = make_graduate(), make_graduate()
    data = {"islem": "gonder", "diploma": other.degrees.first().pk, "teslimat": "HOME", "foto": photo()}
    assert as_graduate(mine).post("/portal/kart/", data).status_code == 404


def test_photo_metadata_is_removed(make_app):
    from PIL import Image

    app = make_app()
    with Image.open(app.current_photo.file) as image:
        assert image.format == "JPEG" and not image.getexif()


def test_t05_only_current_version_can_be_approved(make_app, clerk, make_staff, photo, reason):
    other, app = make_staff("CARD"), make_app()
    v1 = app.current_photo_id
    services.decide(v1, clerk, False, reason)
    services.resubmit(app.pk, photo(99))
    with pytest.raises(StaleDecision):
        services.decide(v1, other, True)
    app.refresh_from_db()
    assert app.status == "RESUBMITTED"
    services.decide(app.current_photo_id, clerk, True)
    with pytest.raises(StaleDecision):
        services.decide(app.current_photo_id, other, False, reason)
    assert list(ReviewDecision.objects.order_by("photo__number").values_list("approved", flat=True)) == [False, True]


def test_t05_same_photo_and_missing_reason_are_refused(make_app, clerk, photo, reason):
    app = make_app()
    with pytest.raises(RuleError, match="gerekçe"):
        services.decide(app.current_photo_id, clerk, False)
    services.decide(app.current_photo_id, clerk, False, reason)
    with pytest.raises(RuleError, match="aynısını"):
        services.resubmit(app.pk, photo(1))
    assert PhotoVersion.objects.count() == 1


def test_print_requires_approval(make_app, clerk):
    with pytest.raises(RuleError, match="onaylı değil"):
        services.start_printing(make_app().pk, clerk)


def test_t06_mail_outage_does_not_stop_process(printed):
    TestSwitch.objects.create(pk=1, mail_down=True)
    app = printed()
    assert app.status == "PRINTED"
    kinds = set(EmailJob.objects.values_list("kind", flat=True))
    assert kinds == {f"status:{s}" for s in ("IN_REVIEW", "READY_TO_PRINT", "PRINTING", "PRINTED")}
    assert send_due_emails() == 0
    assert set(EmailJob.objects.values_list("status", "attempts")) == {("PENDING", 1)}
    TestSwitch.objects.update(mail_down=False)
    EmailJob.objects.update(next_attempt_at=timezone.now())
    assert send_due_emails() == 4 and send_due_emails() == 0
    assert sum("basıldı" in m.subject for m in mail.outbox) == 1


def test_t06_mail_gives_up_and_is_listed(make_app, client, clerk):
    make_app()
    TestSwitch.objects.create(pk=1, mail_down=True)
    for _ in range(MAX_ATTEMPTS):
        EmailJob.objects.update(next_attempt_at=timezone.now())
        send_due_emails()
    job = EmailJob.objects.get()
    assert job.status == "FAILED"
    client.force_login(clerk)
    assert "Başvurunuz alındı" in client.get("/ofis/gonderim-sorunlari/").content.decode()
    TestSwitch.objects.update(mail_down=False)
    client.post("/ofis/gonderim-sorunlari/", {"ileti": job.pk})
    assert send_due_emails() == 1


def test_t06_failed_transition_leaves_no_mail(printed, clerk):
    app = printed()
    before = EmailJob.objects.count()
    with pytest.raises(RuleError):
        services.mark_printed(app.pk, clerk)
    assert EmailJob.objects.count() == before


def test_t07_benefits_mail_is_prepared_once_with_consent(as_graduate, make_graduate):
    graduate = make_graduate()
    client = as_graduate(graduate)
    client.post("/portal/kart-istemiyorum/", {})
    assert not EmailJob.objects.filter(kind="benefits").exists()
    for _ in range(2):
        client.post("/portal/kart-istemiyorum/", {"izin": "1"})
        client.post("/portal/iletisim/", {"phone": "05321234567", "email": "yeni@example.com"})
    job = EmailJob.objects.get(kind="benefits")
    assert "https://kariyermezun.cankaya.edu.tr/anlasmali-kurumlar/" in job.body


def test_t10_reason_timeline_and_single_reminder(as_graduate, make_app, clerk, reason):
    app = make_app()
    services.decide(app.current_photo_id, clerk, False, reason, "Duvar gri")
    page = as_graduate(app.graduate).get("/portal/kart/").content.decode()
    for text in ("Arka plan beyaz değil", "Beyaz arka plan kullanın", "Duvar gri", "İncelemede", "Düzeltme bekliyor"):
        assert text in page
    now = timezone.now()
    assert create_reminders(now + timedelta(days=6, hours=23)) == 0
    assert create_reminders(now + timedelta(days=7, minutes=1)) == 1
    assert create_reminders(now + timedelta(days=30)) == 0


def test_t10_reminder_cancelled_after_upload(make_app, clerk, reason, photo):
    app = make_app()
    services.decide(app.current_photo_id, clerk, False, reason)
    create_reminders(timezone.now() + timedelta(days=8))
    services.resubmit(app.pk, photo(50))
    send_due_emails()
    assert EmailJob.objects.get(kind="reminder:CORRECTION").status == "CANCELLED"


def test_t10_reminder_settings_are_used(make_app, clerk, reason):
    PortalSettings.objects.create(pk=1, reminder_days=3, reminder_max=2)
    app = make_app()
    services.decide(app.current_photo_id, clerk, False, reason)
    now = timezone.now()
    assert create_reminders(now + timedelta(days=4)) == 1
    assert create_reminders(now + timedelta(days=7)) == 1
    assert create_reminders(now + timedelta(days=60)) == 0


def test_t11_one_decision_and_resubmit_queue(client, clerk, make_app, photo, reason):
    first, second = make_app(), make_app()
    client.force_login(clerk)
    client.post(f"/ofis/basvurular/{first.pk}/", {"islem": "onayla", "foto": first.current_photo_id})
    first.refresh_from_db()
    assert first.status == "READY_TO_PRINT" and queue("REVIEW") == 1 and queue("PRINT") == 1
    data = {"islem": "reddet", "foto": second.current_photo_id, "gerekce": reason.pk}
    client.post(f"/ofis/basvurular/{second.pk}/", data)
    assert queue("RESUBMITTED") == 0
    services.resubmit(second.pk, photo(77))
    page = client.get("/ofis/kuyruk/?tur=RESUBMITTED").content.decode()
    assert "Yeniden yüklenen fotoğraf<b>1</b>" in page and second.graduate.full_name in page


def test_t11_bulk_approval_reports_every_record(client, clerk, make_app, photo, reason):
    apps = [make_app() for _ in range(5)]
    stale = apps[0].current_photo_id
    services.decide(stale, clerk, False, reason)
    services.resubmit(apps[0].pk, photo(60))
    client.force_login(clerk)
    data = {"islem": "onayla", "secim": [stale, *[a.current_photo_id for a in apps[1:]]]}
    page = client.post("/ofis/toplu/", data, follow=True).content.decode()
    assert "4 kayıt işlendi" in page and "1 kayıt işlenemedi" in page
    apps[0].refresh_from_db()
    assert apps[0].status == "RESUBMITTED"


def test_card_staff_cannot_touch_other_faculty(client, make_staff, make_app):
    app = make_app(unit="B")
    client.force_login(make_staff("CARD", faculty="A"))
    data = {"islem": "onayla", "foto": app.current_photo_id}
    assert client.post(f"/ofis/basvurular/{app.pk}/", data).status_code == 404
    client.post("/ofis/toplu/", {"islem": "onayla", "secim": [app.current_photo_id]})
    app.refresh_from_db()
    assert app.status == "IN_REVIEW"
    assert client.get(f"/fotograf/{app.current_photo_id}/").status_code == 404
