"""Arka plan süreci: e-posta, hatırlatma ve büyük dosyalar."""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from cards.models import CardApplication, Status
from catalogue.models import PortalSettings

from .models import EmailJob
from .services import queue_reminder

log = logging.getLogger("mezun.worker")
BACKOFF = [timedelta(minutes=m) for m in (1, 5, 15, 60)]
MAX_ATTEMPTS = len(BACKOFF) + 1
STALE_AFTER = timedelta(minutes=10)


def _claim():
    """Sıradaki iletiyi bu süreç için ayırır. İki worker aynı iletiyi alamaz."""
    skip = connection.features.has_select_for_update_skip_locked
    with transaction.atomic():
        job = (
            EmailJob.objects.select_for_update(skip_locked=skip, of=("self",) if skip else ())
            .filter(status=EmailJob.Status.PENDING, next_attempt_at__lte=timezone.now())
            .order_by("created_at", "id")
            .first()
        )
        if job is None:
            return None
        if job.kind.startswith("reminder:"):
            status = CardApplication.objects.filter(pk=job.application_id).values_list("status", flat=True).first()
            if status != job.kind.split(":")[1]:
                job.status = EmailJob.Status.CANCELLED
                job.save(update_fields=["status"])
                return job
        job.status, job.locked_at = EmailJob.Status.SENDING, timezone.now()
        job.save(update_fields=["status", "locked_at"])
        return job


def _deliver(job):
    if settings.TEST_PROVIDERS:
        from testproviders.models import TestSwitch

        if TestSwitch.load().mail_down:
            raise ConnectionError("Posta servisi yanıt vermiyor (test kesintisi)")
    EmailMessage(job.subject, job.body, to=[job.to], headers={"Message-ID": f"<mezun-{job.pk}@mezun.example>"}).send()


def send_due_emails(limit=100):
    sent = 0
    # Süreç gönderirken kapandıysa sonuç bilinmez. Çift ileti yerine elle denetime bırakılır.
    EmailJob.objects.filter(status=EmailJob.Status.SENDING, locked_at__lt=timezone.now() - STALE_AFTER).update(
        status=EmailJob.Status.FAILED, last_error="Gönderim yarıda kaldı, sonucu bilinmiyor"
    )
    for _ in range(limit):
        job = _claim()
        if job is None:
            break
        if job.status != EmailJob.Status.SENDING:
            continue
        try:
            _deliver(job)
        except Exception as exc:  # Her posta hatası kayda geçer ve kart sürecini durdurmaz.
            job.attempts += 1
            final = job.attempts >= MAX_ATTEMPTS
            job.status = EmailJob.Status.FAILED if final else EmailJob.Status.PENDING
            if not final:
                job.next_attempt_at = timezone.now() + BACKOFF[job.attempts - 1]
            job.last_error = (str(exc) if isinstance(exc, ConnectionError) else type(exc).__name__)[:200]
            job.save(update_fields=["status", "attempts", "next_attempt_at", "last_error"])
            log.warning("E-posta %s gönderilemedi (%s. deneme)", job.pk, job.attempts)
        else:
            job.status, job.sent_at, job.last_error = EmailJob.Status.SENT, timezone.now(), ""
            job.attempts += 1
            job.save(update_fields=["status", "sent_at", "attempts", "last_error"])
            sent += 1
    return sent


def create_reminders(now=None):
    now = now or timezone.now()
    conf, created = PortalSettings.load(), 0
    rules = [
        (Status.CORRECTION, conf.reminder_days, conf.reminder_max),
        (Status.DRAFT, conf.reminder_days, conf.reminder_max),
        (Status.READY_FOR_PICKUP, conf.pickup_reminder_days, conf.reminder_max),
    ]
    for status, days, maximum in rules:
        for number in range(1, maximum + 1):
            due = CardApplication.objects.filter(
                status=status, status_changed_at__lte=now - timedelta(days=days * number)
            ).select_related("graduate__contact")
            for app in due:
                created += queue_reminder(app, number)
    return created


def problem_jobs():
    return EmailJob.objects.filter(Q(status=EmailJob.Status.FAILED) | Q(status=EmailJob.Status.PENDING, attempts__gt=0))


def run_once():
    from reporting.exports import run_pending_exports

    return {"hatirlatma": create_reminders(), "eposta": send_due_emails(), "dosya": run_pending_exports()}
