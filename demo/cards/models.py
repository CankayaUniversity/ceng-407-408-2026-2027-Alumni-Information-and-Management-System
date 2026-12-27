import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from graduates.models import Address, Degree, Graduate


class Status(models.TextChoices):
    DRAFT = "DRAFT", "Taslak"
    IN_REVIEW = "IN_REVIEW", "İncelemede"
    CORRECTION = "CORRECTION", "Düzeltme bekliyor"
    RESUBMITTED = "RESUBMITTED", "Yeniden yüklendi"
    READY_TO_PRINT = "READY_TO_PRINT", "Basıma hazır"
    PRINTING = "PRINTING", "Basımda"
    PRINTED = "PRINTED", "Basıldı"
    SHIPPED = "SHIPPED", "Kargoya verildi"
    READY_FOR_PICKUP = "READY_FOR_PICKUP", "Teslime hazır"
    DELIVERED = "DELIVERED", "Teslim edildi"
    RETURNED = "RETURNED", "İade geldi"


STATUS_TONE = {
    Status.DRAFT: "secondary",
    Status.IN_REVIEW: "warning",
    Status.CORRECTION: "danger",
    Status.RESUBMITTED: "primary",
    Status.READY_TO_PRINT: "info",
    Status.PRINTING: "info",
    Status.PRINTED: "info",
    Status.SHIPPED: "info",
    Status.READY_FOR_PICKUP: "info",
    Status.DELIVERED: "success",
    Status.RETURNED: "danger",
}


class DeliveryMethod(models.TextChoices):
    HOME = "HOME", "Ev adresine kargo"
    WORK = "WORK", "İş yerine kargo"
    PICKUP = "PICKUP", "Kampüsten elden teslim"


class RejectionReason(models.Model):
    text = models.CharField("gerekçe", max_length=120, unique=True)
    advice = models.CharField("mezuna öneri", max_length=250, blank=True)
    active = models.BooleanField("kullanımda", default=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.text


class CardApplication(models.Model):
    graduate = models.ForeignKey(Graduate, on_delete=models.CASCADE, related_name="applications")
    # Kartın hangi diplomaya ait olduğu. Bölüm yetkisi bu diplomaya göre uygulanır.
    degree = models.ForeignKey(Degree, on_delete=models.PROTECT, related_name="applications")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    delivery_method = models.CharField(max_length=10, choices=DeliveryMethod.choices, default=DeliveryMethod.HOME)
    created_at = models.DateTimeField(auto_now_add=True)
    applied_at = models.DateTimeField(null=True, blank=True, db_index=True)
    printed_at = models.DateTimeField(null=True, blank=True)
    status_changed_at = models.DateTimeField()
    current_photo = models.ForeignKey(
        "PhotoVersion", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # İade sonrası mezunun bildirdiği tercih.
    return_preference = models.CharField(max_length=10, choices=DeliveryMethod.choices, blank=True)
    imported = models.BooleanField(default=False)

    class Meta:
        ordering = ["-applied_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["graduate"], name="one_card_application_per_graduate"),
            models.CheckConstraint(
                name="submitted_application_has_date", condition=Q(status="DRAFT") | Q(applied_at__isnull=False)
            ),
        ]

    def __str__(self):
        return f"Başvuru {self.pk}"

    @property
    def tone(self):
        return STATUS_TONE[self.status]

    @property
    def is_cargo(self):
        return self.delivery_method != DeliveryMethod.PICKUP

    @property
    def delivery_address(self):
        """Seçilen teslimat türüne ait adres. Şehir sınıfı da buradan hesaplanır."""
        if not self.is_cargo:
            return None
        kind = Address.Kind.WORK if self.delivery_method == DeliveryMethod.WORK else Address.Kind.HOME
        return next((a for a in self.graduate.addresses.all() if a.kind == kind), None)


def photo_path(instance, filename):
    return f"fotograflar/{uuid.uuid4().hex}.jpg"


class PhotoVersion(models.Model):
    application = models.ForeignKey(CardApplication, on_delete=models.CASCADE, related_name="photos")
    number = models.PositiveIntegerField()
    file = models.FileField(upload_to=photo_path)
    sha256 = models.CharField(max_length=64)
    uploaded_at = models.DateTimeField()

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["application", "number"], name="unique_photo_number")
        ]

    @property
    def decision_or_none(self):
        return getattr(self, "decision", None)


class ReviewDecision(models.Model):
    """Karar bir fotoğraf sürümüne aittir. Bir sürüm en fazla bir karar alır."""

    photo = models.OneToOneField(PhotoVersion, on_delete=models.CASCADE, related_name="decision")
    approved = models.BooleanField()
    reason = models.ForeignKey(RejectionReason, null=True, blank=True, on_delete=models.PROTECT)
    note = models.CharField(max_length=300, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    decided_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="rejection_needs_reason", condition=Q(approved=True) | Q(reason__isnull=False)
            )
        ]


class StatusEvent(models.Model):
    application = models.ForeignKey(CardApplication, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=20, choices=Status.choices, blank=True)
    to_status = models.CharField(max_length=20, choices=Status.choices)
    at = models.DateTimeField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    detail = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["at", "id"]


class WorkKind(models.TextChoices):
    RESUBMITTED = "RESUBMITTED", "Yeniden yüklenen fotoğraf"
    REVIEW = "REVIEW", "Onay bekleyen"
    ADDRESS = "ADDRESS", "Adres kontrolü gereken"
    PRINT = "PRINT", "Basıma hazır"
    SHIP = "SHIP", "Gönderim bekleyen"
    RETURN = "RETURN", "İade gelen"


class WorkItem(models.Model):
    """Bir başvurunun bekleyen işi. İş yapılınca durum makinesi kapatır."""

    application = models.ForeignKey(CardApplication, on_delete=models.CASCADE, related_name="work_items")
    kind = models.CharField(max_length=12, choices=WorkKind.choices)
    opened_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="work_items"
    )

    class Meta:
        ordering = ["opened_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["application", "kind"], condition=Q(closed_at__isnull=True), name="one_open_item_per_kind"
            )
        ]


class ManualTask(models.Model):
    """Ofisin elle eklediği iş."""

    text = models.CharField("iş", max_length=200)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = [F("done_at").asc(nulls_first=True), "created_at"]


class CardImport(models.Model):
    """Excel ile toplu içe aktarma. Önizleme kaydedilir, onaylanınca bir kez uygulanır."""

    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    filename = models.CharField(max_length=200)
    rows = models.JSONField()
    applied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def ok_rows(self):
        return [r for r in self.rows if not r["error"]]

    @property
    def error_rows(self):
        return [r for r in self.rows if r["error"]]
