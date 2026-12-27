"""Kimlik sağlayıcı arayüzü. Canlı e-Devlet bağlantısı bu sınıfı uygular."""
from dataclasses import dataclass

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class Identity:
    subject: str
    is_staff: bool = False


class IdentityProvider:
    def authorize_url(self, state, staff=False):
        raise NotImplementedError

    def exchange(self, code):
        """Tek kullanımlık kodu doğrulanmış kimliğe çevirir. Geçersizse None döner."""
        raise NotImplementedError


def get_identity_provider():
    return import_string(settings.IDENTITY_PROVIDER)()


class SmsSender:
    def send(self, to, text):
        raise NotImplementedError


def get_sms_sender():
    return import_string(settings.SMS_SENDER)()
