from datetime import timedelta
from urllib.parse import urlencode

from django.urls import reverse
from django.utils import timezone

from accounts.identity import Identity, IdentityProvider

from .models import TestAuthCode


class TestIdentityProvider(IdentityProvider):
    """Yönlendirme ve tek kullanımlık kodla çalışan kurgusal e-Devlet."""

    __test__ = False

    def authorize_url(self, state, staff=False):
        return reverse("test-edevlet") + "?" + urlencode({"state": state, "tur": "personel" if staff else "mezun"})

    def exchange(self, code):
        fresh = TestAuthCode.objects.filter(code=code, used=False, created_at__gt=timezone.now() - timedelta(minutes=5))
        row = fresh.first()
        if row is None or not fresh.filter(pk=row.pk).update(used=True):
            return None
        return Identity(subject=row.subject, is_staff=row.is_staff)
