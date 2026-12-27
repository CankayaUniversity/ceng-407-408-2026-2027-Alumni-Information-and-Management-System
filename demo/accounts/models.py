from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils import timezone


class User(AbstractUser):
    """Personel hesabı. Mezunlar ayrı tutulur ve bu tabloda yer almaz."""

    external_id = models.CharField(max_length=64, unique=True, null=True, blank=True)

    def __str__(self):
        return self.get_full_name() or self.username


class Role(models.TextChoices):
    MANAGER = "MANAGER", "Mezun birimi yöneticisi"
    CARD = "CARD", "Kart ve gönderim personeli"
    COORDINATOR = "COORDINATOR", "Bölüm koordinatörü"


class AssignmentQuerySet(models.QuerySet):
    def current(self, today=None):
        today = today or timezone.localdate()
        return self.filter(starts_on__lte=today).filter(Q(ends_on__isnull=True) | Q(ends_on__gte=today))


class Assignment(models.Model):
    """Bir personelin rolü ve birim kapsamı. Her istekte yeniden okunur."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="assignments")
    role = models.CharField("rol", max_length=20, choices=Role.choices)
    all_units = models.BooleanField("tüm fakülteler", default=False)
    faculty = models.ForeignKey(
        "graduates.Faculty", verbose_name="fakülte", null=True, blank=True, on_delete=models.PROTECT
    )
    department = models.ForeignKey(
        "graduates.Department", verbose_name="bölüm", null=True, blank=True, on_delete=models.PROTECT
    )
    starts_on = models.DateField("başlangıç", default=timezone.localdate)
    ends_on = models.DateField("bitiş", null=True, blank=True)

    objects = AssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["user__first_name", "role"]
        constraints = [
            models.CheckConstraint(
                name="assignment_exactly_one_scope",
                condition=(
                    Q(all_units=True, faculty__isnull=True, department__isnull=True)
                    | Q(all_units=False, faculty__isnull=False, department__isnull=True)
                    | Q(all_units=False, faculty__isnull=True, department__isnull=False)
                ),
            ),
            models.CheckConstraint(
                name="coordinator_needs_department",
                condition=~Q(role="COORDINATOR") | Q(department__isnull=False),
            ),
        ]

    @property
    def scope_label(self):
        return "Tüm fakülteler" if self.all_units else str(self.department or self.faculty)


class IdentityFlow(models.TextChoices):
    LOGIN = "LOGIN", "Giriş"
    RECOVERY = "RECOVERY", "Telefon kurtarma"


class EmailLink(models.Model):
    """Daha önce doğrulanmış e-postaya giden tek kullanımlık sahiplik bağlantısı."""

    graduate = models.ForeignKey("graduates.Graduate", on_delete=models.CASCADE)
    purpose = models.CharField(max_length=10, choices=IdentityFlow.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    email = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)


class RecoveryRequest(models.Model):
    """Kimliği doğrulanmış bir mezunun telefon değiştirme talebi."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Açık"
        DONE = "DONE", "Tamamlandı"
        FAILED = "FAILED", "Başarısız"

    graduate = models.ForeignKey("graduates.Graduate", on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    new_phone = models.CharField(max_length=20, blank=True)
    code_hash = models.CharField(max_length=64, blank=True)
    code_expires_at = models.DateTimeField(null=True, blank=True)
    code_used_at = models.DateTimeField(null=True, blank=True)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    codes_sent = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()


class OfficeReview(models.Model):
    """Kullanılabilir kanalı kalmayan mezun için ofis incelemesi. Kendi başına erişim vermez."""

    graduate = models.ForeignKey("graduates.Graduate", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["graduate"], condition=Q(closed_at__isnull=True), name="one_open_office_review"
            )
        ]


class Throttle(models.Model):
    """Başarısız deneme sayacı. Anahtar, kişisel veri içermeyen bir özettir."""

    key = models.CharField(max_length=64, unique=True)
    count = models.PositiveIntegerField(default=0)
    window_started_at = models.DateTimeField()


class AuditEntry(models.Model):
    """Kim, neyi, ne zaman yaptı. Kişisel veri yazılmaz, yalnızca kayıt numarası tutulur."""

    at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-at", "-id"]
