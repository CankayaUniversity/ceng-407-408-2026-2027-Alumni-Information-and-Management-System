from django.conf import settings
from django.db import models
from django.db.models import Q

from cards.models import CardApplication


class ShipmentClass(models.TextChoices):
    LOCAL = "LOCAL", "Şehir içi"
    NONLOCAL = "NONLOCAL", "Şehir dışı"
    PICKUP = "PICKUP", "Elden teslim"


class FeeOption(models.TextChoices):
    FREE = "FREE", "Ücretsiz"
    PAID = "PAID", "Ücretli"
    RECIPIENT = "RECIPIENT", "Alıcı ödemeli"


# Birimin kuralı: iade gelen kart ücretsiz kargoya verilmez.
RESHIP_FEES = [(f.value, f.label) for f in (FeeOption.PAID, FeeOption.RECIPIENT)]


class ReturnReason(models.TextChoices):
    NOT_FOUND = "NOT_FOUND", "Adreste bulunamadı"
    BAD_ADDRESS = "BAD_ADDRESS", "Adres eksik veya hatalı"
    MOVED = "MOVED", "Alıcı taşınmış"
    REFUSED = "REFUSED", "Teslim alınmadı"


class Shipment(models.Model):
    """Her gönderim ayrı kayıttır. Yeniden gönderim öncekinin üzerine yazmaz."""

    application = models.ForeignKey(CardApplication, on_delete=models.CASCADE, related_name="shipments")
    number = models.PositiveIntegerField()
    shipment_class = models.CharField(max_length=10, choices=ShipmentClass.choices)
    fee = models.CharField(max_length=10, choices=FeeOption.choices, default=FeeOption.FREE)
    tracking_no = models.CharField(max_length=60, blank=True)
    # Gönderim anındaki adresin kopyası.
    recipient = models.CharField(max_length=160, blank=True)
    employer = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address_line = models.CharField(max_length=300, blank=True)
    district = models.CharField(max_length=60, blank=True)
    province = models.CharField(max_length=40, blank=True)
    dispatched_at = models.DateTimeField(db_index=True)
    dispatched_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    delivered_at = models.DateTimeField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    return_reason = models.CharField(max_length=12, choices=ReturnReason.choices, blank=True)

    class Meta:
        ordering = ["dispatched_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["application", "number"], name="unique_shipment_number"),
            models.CheckConstraint(
                name="return_has_date_and_reason",
                condition=(Q(returned_at__isnull=True) & Q(return_reason=""))
                | (Q(returned_at__isnull=False) & ~Q(return_reason="")),
            ),
        ]

    @property
    def address_text(self):
        parts = [self.employer, self.address_line, self.district, self.province]
        return ", ".join(p for p in parts if p)
