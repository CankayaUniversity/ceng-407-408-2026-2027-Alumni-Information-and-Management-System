from django.db import models
from django.utils import timezone


class EmailJob(models.Model):
    """Gönderilecek e-posta. Durum değişikliğiyle aynı veritabanı işleminde yazılır."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Sırada"
        SENDING = "SENDING", "Gönderiliyor"
        SENT = "SENT", "Gönderildi"
        FAILED = "FAILED", "Gönderilemedi"
        CANCELLED = "CANCELLED", "Gerek kalmadı"

    graduate = models.ForeignKey("graduates.Graduate", on_delete=models.CASCADE, related_name="emails")
    application = models.ForeignKey("cards.CardApplication", null=True, blank=True, on_delete=models.CASCADE)
    kind = models.CharField(max_length=30)
    # Aynı olay için ikinci iletiyi veritabanı engeller.
    dedupe_key = models.CharField(max_length=120, unique=True)
    to = models.EmailField(blank=True)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    # Bağlantı içeren iletiler mezun ekranında gösterilmez.
    private = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    locked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
