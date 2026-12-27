"""Kart başvurusunun durum makinesi. Durum yalnızca bu modülden değişir."""
from contextlib import contextmanager

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from catalogue.models import PortalSettings
from config.errors import RuleError, StaleDecision
from graduates.models import Graduate
from notifications.services import queue_benefits_email, queue_status_email

from . import photos
from .models import (
    CardApplication,
    DeliveryMethod,
    PhotoVersion,
    ReviewDecision,
    Status,
    StatusEvent,
    WorkItem,
    WorkKind,
)

S = Status
ALLOWED = {
    S.DRAFT: {S.IN_REVIEW},
    S.IN_REVIEW: {S.READY_TO_PRINT, S.CORRECTION},
    S.CORRECTION: {S.RESUBMITTED},
    S.RESUBMITTED: {S.READY_TO_PRINT, S.CORRECTION},
    S.READY_TO_PRINT: {S.PRINTING},
    S.PRINTING: {S.PRINTED},
    S.PRINTED: {S.SHIPPED, S.READY_FOR_PICKUP},
    S.SHIPPED: {S.DELIVERED, S.RETURNED},
    S.READY_FOR_PICKUP: {S.DELIVERED},
    S.RETURNED: {S.SHIPPED, S.READY_FOR_PICKUP},
    S.DELIVERED: set(),
}
REVIEWABLE = (S.IN_REVIEW, S.RESUBMITTED)
BEFORE_DISPATCH = (S.IN_REVIEW, S.CORRECTION, S.RESUBMITTED, S.READY_TO_PRINT, S.PRINTING, S.PRINTED, S.RETURNED)


def lock(pk):
    """Başvuruyu kilitler. Aynı kaydı değiştiren iki işlem sırayla çalışır."""
    return CardApplication.objects.select_for_update(of=("self",)).select_related("graduate", "degree").get(pk=pk)


def move(app, to, actor=None, detail="", notify=True, at=None):
    """Tek geçiş: durum, geçmiş, e-posta işi ve iş kuyruğu aynı işlemde yazılır."""
    if to not in ALLOWED[app.status]:
        raise RuleError(f"“{app.get_status_display()}” durumundaki başvuru “{Status(to).label}” yapılamaz.")
    now = at or timezone.now()
    previous, app.status, app.status_changed_at = app.status, to, now
    if to == S.PRINTED:
        app.printed_at = now
    app.save()
    event = StatusEvent.objects.create(
        application=app, from_status=previous, to_status=to, at=now, actor=actor, detail=detail[:300]
    )
    if notify:
        queue_status_email(event)
    sync_work(app)
    return event


def sync_work(app):
    """Açık işleri başvurunun durumuyla eşitler."""
    from shipping.services import address_problem

    needed = set()
    if app.status == S.IN_REVIEW:
        needed.add(WorkKind.REVIEW)
    elif app.status == S.RESUBMITTED:
        needed.add(WorkKind.RESUBMITTED)
    elif app.status in (S.READY_TO_PRINT, S.PRINTING):
        needed.add(WorkKind.PRINT)
    elif app.status == S.RETURNED:
        needed.add(WorkKind.RETURN)
    if app.status in BEFORE_DISPATCH:
        if address_problem(app):
            needed.add(WorkKind.ADDRESS)
        elif app.status == S.PRINTED:
            needed.add(WorkKind.SHIP)
    now = timezone.now()
    open_items = WorkItem.objects.filter(application=app, closed_at=None)
    open_items.exclude(kind__in=needed).update(closed_at=now)
    for kind in needed - set(open_items.values_list("kind", flat=True)):
        WorkItem.objects.create(application=app, kind=kind, opened_at=now)


# --- Mezun işlemleri ---


def check_method(method):
    if method not in DeliveryMethod.values:
        raise RuleError("Teslimat türü seçin.")
    if method == DeliveryMethod.PICKUP and not PortalSettings.load().pickup_enabled:
        raise RuleError("Kampüsten elden teslim şu anda kapalı.")


@contextmanager
def _discard_on_error():
    """İşlem geri alınırsa diske yazılmış fotoğrafı da siler."""
    stored = []
    try:
        yield stored
    except BaseException:
        for f in stored:
            f.storage.delete(f.name)
        raise


def _add_photo(app, content, digest, stored):
    last = app.photos.order_by("-number").first()
    if last and last.sha256 == digest:
        raise RuleError("Reddedilen fotoğrafın aynısını yüklediniz. Lütfen farklı bir fotoğraf seçin.")
    photo = PhotoVersion(
        application=app, number=(last.number + 1 if last else 1), sha256=digest, uploaded_at=timezone.now()
    )
    photo.file.save("foto.jpg", content, save=False)
    stored.append(photo.file)
    photo.save()
    app.current_photo = photo
    return photo


@transaction.atomic
def save_draft(graduate, degree, method):
    """Fotoğraf seçilmeden saklanan taslak. Ofis kuyruğuna düşmez."""
    check_method(method)
    if degree.graduate_id != graduate.pk:
        raise RuleError("Diploma bulunamadı.")
    # Çift tıklamada ikinci istek birincinin bitmesini bekler.
    Graduate.objects.select_for_update().get(pk=graduate.pk)
    app = CardApplication.objects.select_for_update().filter(graduate=graduate).first()
    if app and app.status != S.DRAFT:
        raise RuleError("Zaten bir kart başvurunuz var.")
    app = app or CardApplication(graduate=graduate, status_changed_at=timezone.now())
    app.degree, app.delivery_method = degree, method
    app.save()
    return app


def submit(graduate, degree, method, upload):
    """Başvuruyu gönderir. Fotoğraf yoksa hiçbir kayıt oluşmaz."""
    content, digest = photos.prepare(upload)
    with _discard_on_error() as stored, transaction.atomic():
        app = lock(save_draft(graduate, degree, method).pk)
        from shipping.services import address_problem

        problem = address_problem(app)
        # Esnek girişte eksik adres başvuruyu durdurmaz, personelin adres kontrolü listesine düşer.
        if problem and not (settings.LENIENT_INPUT and app.delivery_address):
            raise RuleError(f"Teslimat adresini tamamlayın: {problem}")
        _add_photo(app, content, digest, stored)
        app.applied_at = timezone.now()
        if graduate.card_declined_at:
            graduate.card_declined_at = None
            graduate.save(update_fields=["card_declined_at"])
        move(app, S.IN_REVIEW, detail="Fotoğraf v1")
    return app


def resubmit(app_id, upload):
    content, digest = photos.prepare(upload)
    with _discard_on_error() as stored, transaction.atomic():
        app = lock(app_id)
        if app.status != S.CORRECTION:
            raise RuleError("Bu başvuru yeni fotoğraf beklemiyor.")
        photo = _add_photo(app, content, digest, stored)
        move(app, S.RESUBMITTED, detail=f"Fotoğraf v{photo.number}")
    return app


@transaction.atomic
def change_delivery(app_id, method):
    app = lock(app_id)
    check_method(method)
    if app.status not in (S.DRAFT, *BEFORE_DISPATCH):
        raise RuleError("Kart gönderildikten sonra teslimat türü değiştirilemez.")
    if app.status == S.RETURNED:
        app.return_preference = method
    app.delivery_method = method
    app.save()
    sync_work(app)
    return app


@transaction.atomic
def decline_card(graduate, consent):
    """Kart istemeyen mezun. Avantaj iletisi izne bağlıdır ve bir kez hazırlanır."""
    if CardApplication.objects.filter(graduate=graduate).exclude(status=S.DRAFT).exists():
        raise RuleError("Gönderilmiş bir başvurunuz var.")
    CardApplication.objects.filter(graduate=graduate, status=S.DRAFT).delete()
    graduate.card_declined_at = graduate.card_declined_at or timezone.now()
    graduate.commercial_consent = consent
    graduate.save(update_fields=["card_declined_at", "commercial_consent"])
    if consent:
        queue_benefits_email(graduate)


# --- Personel işlemleri ---


@transaction.atomic
def decide(photo_id, actor, approved, reason=None, note=""):
    """Tek karar profili ve fotoğrafı birlikte onaylar. Karar yalnızca güncel sürüme verilir."""
    app_id = PhotoVersion.objects.values_list("application_id", flat=True).get(pk=photo_id)
    app = lock(app_id)
    photo = PhotoVersion.objects.get(pk=photo_id)
    if app.current_photo_id != photo.pk:
        raise StaleDecision("Mezun bu arada yeni bir fotoğraf yükledi. Lütfen güncel sürümü inceleyin.")
    if app.status not in REVIEWABLE or ReviewDecision.objects.filter(photo=photo).exists():
        raise StaleDecision("Bu fotoğraf için daha önce karar verilmiş.")
    if not approved and reason is None:
        raise RuleError("Ret için gerekçe seçin.")
    ReviewDecision.objects.create(
        photo=photo, approved=approved, reason=None if approved else reason, note=note[:300], reviewer=actor,
        decided_at=timezone.now(),
    )
    detail = f"Fotoğraf v{photo.number}"
    if approved:
        move(app, S.READY_TO_PRINT, actor, detail)
    else:
        move(app, S.CORRECTION, actor, f"{detail}: {reason.text}")
    return app


@transaction.atomic
def start_printing(app_id, actor):
    app = lock(app_id)
    decision = getattr(app.current_photo, "decision", None)
    if not (decision and decision.approved):
        raise RuleError("Güncel fotoğraf onaylı değil.")
    move(app, S.PRINTING, actor)
    return app


@transaction.atomic
def mark_printed(app_id, actor):
    app = lock(app_id)
    move(app, S.PRINTED, actor)
    return app
