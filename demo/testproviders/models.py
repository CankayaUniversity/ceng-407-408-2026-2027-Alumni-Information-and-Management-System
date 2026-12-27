from django.db import models


class TestPerson(models.Model):
    """Test OBS'deki kurgusal kişi. Kimlik numarası portal tablolarına kopyalanmaz."""

    __test__ = False

    national_id = models.CharField(max_length=11, db_index=True)
    birth_date = models.DateField()
    label = models.CharField(max_length=120, blank=True)
    payload = models.JSONField()
    featured = models.BooleanField(default=False)

    class Meta:
        ordering = ["-featured", "id"]


class TestAuthCode(models.Model):
    """Test e-Devlet'in portala verdiği tek kullanımlık kod."""

    __test__ = False

    code = models.CharField(max_length=64, unique=True)
    subject = models.CharField(max_length=64)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    used = models.BooleanField(default=False)


class TestSwitch(models.Model):
    """Kesinti benzetimleri."""

    __test__ = False

    obs_down = models.BooleanField(default=False)
    mail_down = models.BooleanField(default=False)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class TestSms(models.Model):
    __test__ = False

    to = models.CharField(max_length=20)
    text = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
