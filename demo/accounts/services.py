"""Giriş, sahiplik doğrulama ve telefon kurtarma kuralları."""
import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from config.errors import RuleError
from graduates.models import AcademicStatus, ContactInfo, Graduate
from graduates.obs import ObsUnavailable, RecordRejected, get_obs_adapter, import_person, parse_record
from notifications.services import queue_private_email

from .identity import get_sms_sender
from .models import EmailLink, IdentityFlow, OfficeReview, RecoveryRequest, Throttle

log = logging.getLogger("mezun.giris")

LINK_LIFETIME = timedelta(minutes=30)
CODE_LIFETIME = timedelta(minutes=5)
RECOVERY_LIFETIME = timedelta(minutes=20)
MAX_CODE_ATTEMPTS = 5
MAX_CODES = 5
THROTTLE_LIMIT = 5
THROTTLE_WINDOW = timedelta(minutes=15)

OBS_DOWN = "Mezuniyet durumu doğrulanamadı. Lütfen daha sonra tekrar deneyin."
NOT_ELIGIBLE = "Giriş açılamadı. Mezuniyet kaydınız eşleşmedi veya ilişik kesme işleminiz tamamlanmamış. Mezun Ofisi ile iletişime geçebilirsiniz."


def digest(*parts):
    return hmac.new(settings.SECRET_KEY.encode(), "|".join(map(str, parts)).encode(), hashlib.sha256).hexdigest()


# --- Deneme sınırı ---


def _throttle_row(key):
    now = timezone.now()
    row, _ = Throttle.objects.get_or_create(key=digest("throttle", key), defaults={"window_started_at": now})
    if row.window_started_at < now - THROTTLE_WINDOW:
        Throttle.objects.filter(pk=row.pk).update(count=0, window_started_at=now)
        row.count = 0
    return row


def check_throttle(*keys):
    if any(_throttle_row(k).count >= THROTTLE_LIMIT for k in keys):
        raise RuleError("Çok fazla deneme yapıldı. Lütfen 15 dakika sonra tekrar deneyin.")


def count_attempt(*keys):
    for key in keys:
        Throttle.objects.filter(pk=_throttle_row(key).pk).update(count=F("count") + 1)


# --- Uygunluk ---


def eligible_graduate(records):
    """OBS yanıtını tek ve güncel bir mezuna indirger. Uygun değilse RuleError verir."""
    if len(records) != 1:
        raise RuleError(NOT_ELIGIBLE)
    try:
        person = parse_record(records[0])
        if person["academic_status"] != AcademicStatus.GRADUATED:
            raise RuleError(NOT_ELIGIBLE)
        import_person(person)
    except RecordRejected as exc:
        log.warning("OBS kaydı girişte reddedildi: %s", exc)
        raise RuleError(NOT_ELIGIBLE) from exc
    graduate = Graduate.objects.get(obs_person_id=person["person_id"])
    if graduate.academic_status != AcademicStatus.GRADUATED:
        raise RuleError(NOT_ELIGIBLE)
    return graduate


def graduate_for_identity(national_id):
    try:
        return eligible_graduate(get_obs_adapter().find_by_national_id(national_id))
    except ObsUnavailable as exc:
        raise RuleError(OBS_DOWN) from exc


def recheck_eligibility(graduate):
    try:
        records = get_obs_adapter().find_by_person_id(graduate.obs_person_id)
        if eligible_graduate(records).pk != graduate.pk:
            raise RuleError(NOT_ELIGIBLE)
    except ObsUnavailable as exc:
        raise RuleError(OBS_DOWN) from exc


# --- e-Devlet dışı yol: kayıt bulma ve e-posta bağlantısı ---


def start_lookup(national_id, birth_date, graduation_year, purpose, client):
    """Kişisel bilgi yalnızca kaydı bulur. Sonuç ne olursa olsun ekranda aynı ileti gösterilir."""
    keys = (f"lookup:{client}", f"lookup-id:{national_id}")
    check_throttle(*keys)
    count_attempt(*keys)
    try:
        records = get_obs_adapter().find_candidates(national_id, birth_date, graduation_year)
    except ObsUnavailable as exc:
        raise RuleError(OBS_DOWN) from exc
    try:
        graduate = eligible_graduate(records)
    except RuleError:
        return
    contact = ContactInfo.objects.filter(graduate=graduate, email_verified_at__isnull=False).exclude(email="").first()
    if contact is None:
        OfficeReview.objects.get_or_create(graduate=graduate, closed_at=None)
        return
    token = secrets.token_urlsafe(32)
    with transaction.atomic():
        EmailLink.objects.filter(graduate=graduate, purpose=purpose, used_at=None).update(used_at=timezone.now())
        link = EmailLink.objects.create(
            graduate=graduate,
            purpose=purpose,
            token_hash=digest("link", token),
            email=contact.email,
            expires_at=timezone.now() + LINK_LIFETIME,
        )
        action = "telefon numaranızı yenilemek" if purpose == IdentityFlow.RECOVERY else "giriş yapmak"
        queue_private_email(
            graduate,
            kind="ownership",
            key=f"link:{link.pk}",
            subject="Mezun Bilgi Sistemi doğrulama bağlantısı",
            body=(
                f"Merhaba {graduate.full_name},\n\nMezun Bilgi Sistemi'nde {action} için aşağıdaki bağlantıyı açın. "
                f"Bağlantı 30 dakika geçerlidir ve bir kez kullanılabilir.\n\n"
                f"{settings.SITE_URL}{reverse('baglanti', args=[token])}\n\n"
                "Bu isteği siz yapmadıysanız iletiyi dikkate almayın."
            ),
        )


def _open_link(token):
    return (
        EmailLink.objects.select_related("graduate")
        .filter(token_hash=digest("link", token), used_at=None, expires_at__gt=timezone.now())
        .first()
    )


def peek_link(token):
    return _open_link(token)


def consume_link(token):
    """Bağlantıyı bir kez kullanır ve OBS uygunluğunu yeniden denetler."""
    link = _open_link(token)
    if link is None:
        raise RuleError("Bağlantı geçersiz, süresi dolmuş veya daha önce kullanılmış.")
    contact = ContactInfo.objects.filter(graduate=link.graduate).first()
    if not contact or contact.email != link.email or not contact.email_verified_at:
        raise RuleError("Bağlantı artık geçerli değil. Lütfen yeni bir bağlantı isteyin.")
    recheck_eligibility(link.graduate)
    if not EmailLink.objects.filter(pk=link.pk, used_at=None).update(used_at=timezone.now()):
        raise RuleError("Bağlantı daha önce kullanılmış.")
    return link


# --- E-posta doğrulama ---


def email_token(contact):
    return digest("verify-email", contact.graduate_id, contact.email)


def queue_email_verification(contact):
    url = reverse("eposta-dogrula", args=[contact.graduate_id, email_token(contact)])
    queue_private_email(
        contact.graduate,
        kind="verify",
        key=f"verify:{contact.graduate_id}:{secrets.token_hex(6)}",
        subject="E-posta adresinizi doğrulayın",
        body=(
            f"Merhaba {contact.graduate.full_name},\n\nE-posta adresinizi doğrulamak için bağlantıyı açın. "
            "e-Devlet kullanamadığınızda giriş bağlantısı yalnızca doğrulanmış adrese gönderilir.\n\n"
            f"{settings.SITE_URL}{url}"
        ),
    )


def verify_email(graduate_id, token):
    contact = ContactInfo.objects.filter(graduate_id=graduate_id).exclude(email="").first()
    if contact is None or not constant_time_compare(token, email_token(contact)):
        raise RuleError("Doğrulama bağlantısı geçersiz. E-posta adresiniz değişmiş olabilir.")
    if not contact.email_verified_at:
        contact.email_verified_at = timezone.now()
        contact.save(update_fields=["email_verified_at", "updated_at"])


@transaction.atomic
def save_contact(graduate, phone, email):
    contact, _ = ContactInfo.objects.select_for_update().get_or_create(graduate=graduate)
    email_changed = contact.email.lower() != email.lower()
    if contact.phone != phone:
        contact.phone, contact.phone_verified_at = phone, None
    if email_changed:
        contact.email, contact.email_verified_at = email, None
    contact.save()
    if email_changed:
        queue_email_verification(contact)
    return contact


# --- Telefon kurtarma ---


def start_recovery(graduate):
    RecoveryRequest.objects.filter(graduate=graduate, status=RecoveryRequest.Status.OPEN).update(
        status=RecoveryRequest.Status.FAILED
    )
    return RecoveryRequest.objects.create(graduate=graduate, expires_at=timezone.now() + RECOVERY_LIFETIME)


def open_recovery(pk):
    return RecoveryRequest.objects.filter(
        pk=pk, status=RecoveryRequest.Status.OPEN, expires_at__gt=timezone.now()
    ).first()


def _code_hash(request_id, graduate_id, phone, code):
    # Kod; kişiye, yeni numaraya ve bu talebe bağlıdır.
    return digest("otp", request_id, graduate_id, phone, code)


def send_recovery_code(recovery, phone):
    recheck_eligibility(recovery.graduate)
    if recovery.codes_sent >= MAX_CODES:
        raise RuleError("Bu talep için kod gönderme sınırına ulaşıldı. Lütfen baştan başlayın.")
    code = f"{secrets.randbelow(10**6):06d}"
    recovery.new_phone = phone
    recovery.code_hash = _code_hash(recovery.pk, recovery.graduate_id, phone, code)
    recovery.code_expires_at = timezone.now() + CODE_LIFETIME
    recovery.code_used_at = None
    recovery.failed_attempts = 0
    recovery.codes_sent += 1
    recovery.save()
    get_sms_sender().send(phone, f"Mezun Bilgi Sistemi doğrulama kodunuz: {code}. Kod 5 dakika geçerlidir.")


def confirm_recovery(recovery_id, code):
    """Kodu tüketir ve numarayı kaydeder. Oturum açmaz."""
    with transaction.atomic():
        recovery = RecoveryRequest.objects.select_for_update().select_related("graduate").get(pk=recovery_id)
        error = None
        if recovery.status != RecoveryRequest.Status.OPEN or recovery.code_used_at:
            error = "Bu kod daha önce kullanıldı. Yeni bir talep başlatın."
        elif not recovery.code_hash or recovery.code_expires_at <= timezone.now():
            error = "Kodun süresi doldu. Yeni kod isteyin."
        elif recovery.failed_attempts >= MAX_CODE_ATTEMPTS:
            error = "Çok fazla hatalı deneme yapıldı. Yeni kod isteyin."
        elif not constant_time_compare(
            recovery.code_hash, _code_hash(recovery.pk, recovery.graduate_id, recovery.new_phone, code.strip())
        ):
            recovery.failed_attempts += 1
            recovery.save(update_fields=["failed_attempts"])
            error = "Kod hatalı."
        if error is None:
            now = timezone.now()
            contact, _ = ContactInfo.objects.get_or_create(graduate=recovery.graduate)
            contact.phone, contact.phone_verified_at = recovery.new_phone, now
            contact.save()
            recovery.code_used_at = now
            recovery.status = RecoveryRequest.Status.DONE
            recovery.save(update_fields=["code_used_at", "status"])
    # Hata işlemden sonra verilir ki hatalı deneme sayacı geri alınmasın.
    if error:
        raise RuleError(error)
    return recovery
