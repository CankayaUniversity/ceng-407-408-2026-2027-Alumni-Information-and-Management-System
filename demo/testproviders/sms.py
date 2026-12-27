from accounts.identity import SmsSender

from .models import TestSms


class TestSmsSender(SmsSender):
    __test__ = False

    def send(self, to, text):
        TestSms.objects.create(to=to, text=text)
