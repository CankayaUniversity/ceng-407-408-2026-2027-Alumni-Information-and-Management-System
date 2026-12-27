from django.conf import settings
from django.db import models


class ExportJob(models.Model):
    """Hazırlanan dosya. İsteyen kişi, süzgeçler ve kayıt numaraları sabitlenir."""

    class Kind(models.TextChoices):
        APPLICATIONS = "applications", "Kart başvuruları"
        DECISIONS = "decisions", "Fotoğraf kararları"
        SHIPMENTS = "shipments", "Gönderimler"
        RETURNS = "returns", "İadeler"
        DEGREES = "degrees", "Mezuniyet kayıtları"
        CARGO = "cargo", "Kargo listesi"
        PHOTOS = "photos", "Fotoğraf paketi"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Sırada"
        RUNNING = "RUNNING", "Hazırlanıyor"
        DONE = "DONE", "Hazır"
        FAILED = "FAILED", "Hazırlanamadı"
        BLOCKED = "BLOCKED", "Yetki değişti"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    fmt = models.CharField(max_length=5)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    # Dosyayı isterken kullanılan rol. İndirmede bu rolün hâlâ geçerli olduğu denetlenir.
    role = models.CharField(max_length=20)
    filters = models.JSONField(default=dict)
    record_ids = models.JSONField(default=list)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    file = models.FileField(upload_to="disa-aktarim/", blank=True)
    row_count = models.PositiveIntegerField(default=0)
    # Fotoğraf paketinde bulunamayan kayıtlar: [{"id", "surum", "neden"}]
    missing = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
