"""E-posta işlerini oluşturur. Gönderimi worker yapar."""
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from catalogue.models import PortalSettings

from .models import EmailJob


def _create(graduate, kind, key, subject, body, application=None, private=False):
    contact = getattr(graduate, "contact", None)
    to, now = contact.email if contact else "", timezone.now()
    job, _ = EmailJob.objects.get_or_create(
        dedupe_key=key,
        defaults={
            "graduate": graduate, "application": application, "kind": kind, "to": to, "subject": subject, "body": body,
            "private": private, "created_at": now, "next_attempt_at": now,
            "status": EmailJob.Status.PENDING if to else EmailJob.Status.FAILED,
            "last_error": "" if to else "E-posta adresi yok",
        },
    )
    return job


def queue_private_email(graduate, kind, key, subject, body):
    return _create(graduate, kind, key, subject, body, private=True)


def _portal_link():
    return f"{settings.SITE_URL}{reverse('kartim')}"


def queue_status_email(event):
    app, status = event.application, event.to_status
    subject, text = STATUS_MESSAGES[status]
    if status == "CORRECTION":
        decision = app.current_photo.decision
        text = f"Fotoğrafınız uygun bulunmadı.\nGerekçe: {decision.reason.text}."
        if decision.reason.advice:
            text += f"\nÖneri: {decision.reason.advice}"
        if decision.note:
            text += f"\nOfisin notu: {decision.note}"
        text += "\nYeni fotoğrafı aynı başvurudan yükleyebilirsiniz."
    elif status == "SHIPPED":
        shipment = app.shipments.last()
        if shipment and shipment.number > 1:
            subject, text = "Kartınız yeniden kargoya verildi", "Kartınız yeniden kargoya verildi."
            text += f"\nÜcret seçeneği: {shipment.get_fee_display()}"
        if shipment and shipment.fee == "RECIPIENT":
            text += "\nKargo alıcı ödemelidir. Ücreti kartı teslim alırken ödersiniz."
        if shipment and shipment.tracking_no:
            text += f"\nTakip numarası: {shipment.tracking_no}"
    elif status == "RETURNED":
        text += (
            f"\nNeden: {event.detail}\nİade gelen kart ücretsiz yeniden gönderilmez. Kartınızı okuldan teslim alabilir "
            "veya ücretli kargo isteyebilirsiniz.\nTercihinizi portaldan bildirin. Kargo istiyorsanız adresinizi kontrol edin."
        )
    body = f"Merhaba {app.graduate.full_name},\n\n{text}\n\nBaşvurunuzu buradan izleyebilirsiniz: {_portal_link()}\n\nMezun Ofisi"
    return _create(app.graduate, f"status:{status}", f"event:{event.pk}", subject, body, app)


STATUS_MESSAGES = {
    "IN_REVIEW": ("Başvurunuz alındı", "Mezun kartı başvurunuz alındı ve inceleme sırasına eklendi."),
    "CORRECTION": ("Fotoğrafınız uygun bulunmadı", ""),
    "RESUBMITTED": ("Yeni fotoğrafınız alındı", "Yeni fotoğrafınız alındı ve inceleme sırasına eklendi."),
    "READY_TO_PRINT": ("Başvurunuz onaylandı", "Başvurunuz onaylandı. Kartınız basım sırasında."),
    "PRINTING": ("Kartınız basıma alındı", "Kartınız basıma alındı."),
    "PRINTED": ("Kartınız basıldı", "Kartınız basıldı. Gönderim için hazırlanıyor."),
    "SHIPPED": ("Kartınız kargoya verildi", "Kartınız kargoya verildi."),
    "READY_FOR_PICKUP": ("Kartınız teslime hazır", "Kartınızı Mezun Ofisi'nden teslim alabilirsiniz."),
    "DELIVERED": ("Kartınız teslim edildi", "Kartınız teslim edildi. İyi günlerde kullanın."),
    "RETURNED": ("Kartınız teslim edilemedi", "Kargo, kartınızı teslim edemedi ve kart ofise döndü."),
}

REMINDERS = {
    "DRAFT": ("Başvurunuz fotoğraf bekliyor", "Başlattığınız mezun kartı başvurusunda fotoğraf eksik. Fotoğraf yüklemeden başvurunuz ofise ulaşmaz."),
    "CORRECTION": ("Hatırlatma: yeni fotoğrafınızı bekliyoruz", "Kart başvurunuz için yeni bir fotoğraf yüklemeniz gerekiyor."),
    "READY_FOR_PICKUP": ("Hatırlatma: kartınız sizi bekliyor", "Kartınız Mezun Ofisi'nde teslim almanızı bekliyor."),
}


def queue_reminder(app, number):
    """Hatırlatmayı hazırlar. Aynı hatırlatma daha önce hazırlandıysa False döner."""
    subject, text = REMINDERS[app.status]
    body = f"Merhaba {app.graduate.full_name},\n\n{text}\n\n{_portal_link()}\n\nMezun Ofisi"
    # Durum değişirse anahtar da değişir, yani her bekleyiş kendi hatırlatmasını alır.
    key = f"reminder:{app.pk}:{app.status}:{int(app.status_changed_at.timestamp())}:{number}"
    if EmailJob.objects.filter(dedupe_key=key).exists():
        return False
    _create(app.graduate, f"reminder:{app.status}", key, subject, body, app)
    return True


def queue_benefits_email(graduate):
    body = (
        f"Merhaba {graduate.full_name},\n\nMezun kartı istemediğinizi bildirdiniz. Kartın geçtiği anlaşmalı "
        f"kurumların listesi:\n{PortalSettings.load().partners_url}\n\n"
        f"Fikrinizi değiştirirseniz portaldan başvurabilirsiniz:\n{_portal_link()}\n\nMezun Ofisi"
    )
    return _create(graduate, "benefits", f"benefits:{graduate.pk}", "Mezun kartı avantajları", body)


def retry(job):
    """Gönderilemeyen iletiyi güncel adresle yeniden sıraya koyar."""
    contact = getattr(job.graduate, "contact", None)
    if job.status not in (EmailJob.Status.FAILED, EmailJob.Status.PENDING) or not (contact and contact.email):
        return False
    return bool(
        EmailJob.objects.filter(pk=job.pk, status=job.status).update(
            to=job.to if job.private else contact.email, status=EmailJob.Status.PENDING, attempts=0,
            next_attempt_at=timezone.now(), last_error="",
        )
    )
