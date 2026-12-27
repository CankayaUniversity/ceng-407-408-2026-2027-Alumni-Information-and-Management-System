from django.db import models


class Faculty(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=120)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Department(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=120)
    faculty = models.ForeignKey(Faculty, on_delete=models.PROTECT, related_name="departments")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class AcademicStatus(models.TextChoices):
    GRADUATED = "GRADUATED", "Mezun"
    CLEARANCE_PENDING = "CLEARANCE_PENDING", "İlişik kesme sürüyor"
    NOT_GRADUATED = "NOT_GRADUATED", "Mezun değil"


class Graduate(models.Model):
    """OBS'deki kişi. Akademik alanlar yalnızca OBS aktarımıyla değişir."""

    obs_person_id = models.CharField(max_length=64, unique=True)
    full_name = models.CharField(max_length=160)
    academic_status = models.CharField(max_length=20, choices=AcademicStatus.choices)
    source_updated_at = models.DateTimeField()
    source_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    # Mezunun kart istemediğini bildirdiği an.
    card_declined_at = models.DateTimeField(null=True, blank=True)
    commercial_consent = models.BooleanField(default=False)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class Degree(models.Model):
    class Level(models.TextChoices):
        ASSOCIATE = "ASSOCIATE", "Ön lisans"
        BACHELOR = "BACHELOR", "Lisans"
        MASTER = "MASTER", "Yüksek lisans"
        DOCTORATE = "DOCTORATE", "Doktora"

    graduate = models.ForeignKey(Graduate, on_delete=models.CASCADE, related_name="degrees")
    obs_degree_id = models.CharField(max_length=64)
    student_number = models.CharField(max_length=30, blank=True, db_index=True)
    degree_level = models.CharField(max_length=20, choices=Level.choices)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="degrees")
    graduation_date = models.DateField(db_index=True)

    class Meta:
        ordering = ["-graduation_date", "id"]
        constraints = [
            models.UniqueConstraint(fields=["graduate", "obs_degree_id"], name="unique_degree_per_graduate")
        ]

    def __str__(self):
        return f"{self.department} · {self.get_degree_level_display()} · {self.graduation_date.year}"


class ContactInfo(models.Model):
    """Portalın topladığı iletişim bilgisi. OBS aktarımı bu tabloya dokunmaz."""

    graduate = models.OneToOneField(Graduate, on_delete=models.CASCADE, related_name="contact")
    phone = models.CharField(max_length=20, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    email = models.EmailField(blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_complete(self):
        return bool(self.phone and self.email)


class Address(models.Model):
    class Kind(models.TextChoices):
        HOME = "HOME", "Ev adresi"
        WORK = "WORK", "İş yeri adresi"

    graduate = models.ForeignKey(Graduate, on_delete=models.CASCADE, related_name="addresses")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    province = models.CharField(max_length=40, blank=True)
    district = models.CharField(max_length=60, blank=True)
    line = models.CharField(max_length=300, blank=True)
    employer = models.CharField(max_length=160, blank=True)
    recipient = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["graduate", "kind"], name="one_address_per_kind")]

    @property
    def address_only(self):
        return ", ".join(p for p in (self.line, self.district, self.province) if p)

    def __str__(self):
        return ", ".join(p for p in (self.employer, self.address_only) if p)


class ObsBatch(models.Model):
    """Bir OBS aktarımının özeti."""

    class Status(models.TextChoices):
        DONE = "DONE", "Tamamlandı"
        INTERRUPTED = "INTERRUPTED", "Yarıda kaldı"

    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.INTERRUPTED)
    inserted = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    unchanged = models.PositiveIntegerField(default=0)
    ignored = models.PositiveIntegerField(default=0)
    rejected = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-started_at", "-id"]


class ObsIssue(models.Model):
    """Aktarılamayan kayıt. Yalnızca satır numarası ve neden tutulur."""

    batch = models.ForeignKey(ObsBatch, on_delete=models.CASCADE, related_name="issues")
    row = models.PositiveIntegerField()
    reason = models.CharField(max_length=200)
    resolved = models.BooleanField(default=False)

    class Meta:
        ordering = ["batch", "row"]
