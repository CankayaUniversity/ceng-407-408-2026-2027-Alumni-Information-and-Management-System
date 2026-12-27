from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class PortalSettings(models.Model):
    """Tek satırlık ayar kaydı. Birimin yanıt beklenen kararları burada değişir."""

    partners_url = models.URLField(
        "anlaşmalı kurumlar sayfası", default="https://kariyermezun.cankaya.edu.tr/anlasmali-kurumlar/"
    )
    newsletter_url = models.URLField(
        "e-bülten bağlantısı", blank=True, default="https://kariyermezun.cankaya.edu.tr/box/e-bulten/"
    )
    reminder_days = models.PositiveSmallIntegerField(
        "düzeltme hatırlatması (gün)", default=7, validators=[MinValueValidator(1), MaxValueValidator(90)]
    )
    reminder_max = models.PositiveSmallIntegerField(
        "en fazla hatırlatma", default=1, validators=[MaxValueValidator(5)]
    )
    pickup_reminder_days = models.PositiveSmallIntegerField(
        "teslim alma hatırlatması (gün)", default=14, validators=[MinValueValidator(1), MaxValueValidator(90)]
    )
    local_province = models.CharField("şehir içi sayılan il", max_length=40, default="Ankara")
    pickup_enabled = models.BooleanField("kampüsten elden teslim", default=True)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]
