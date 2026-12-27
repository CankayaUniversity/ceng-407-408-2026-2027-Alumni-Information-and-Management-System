"""Aynı anda çalışan işlemler. Gerçek kilitler gerektiği için yalnızca PostgreSQL'de çalışır."""
import re
import threading

import pytest
from django.core import mail
from django.db import connection, connections

from accounts import services as access_services
from cards import services
from cards.models import CardApplication, ReviewDecision, StatusEvent
from config.errors import RuleError
from notifications.models import EmailJob
from notifications.worker import send_due_emails
from shipping import services as shipping
from shipping.models import Shipment
from testproviders.models import TestSms

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="PostgreSQL gerekir"),
]


def together(*actions):
    """İşlemleri aynı anda başlatır. Her biri için sonuç veya hata döner."""
    gate, results = threading.Barrier(len(actions)), [None] * len(actions)

    def run(i, action):
        try:
            gate.wait(5)
            results[i] = action()
        except Exception as exc:
            results[i] = exc
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run, args=(i, a)) for i, a in enumerate(actions)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    return results


def one_winner(results):
    failed = [r for r in results if isinstance(r, Exception)]
    assert len(failed) == len(results) - 1 and all(isinstance(r, RuleError) for r in failed), results


def test_two_reviewers_one_decision(make_app, make_staff, reason):
    a, b, app = make_staff("CARD"), make_staff("CARD"), make_app()
    photo = app.current_photo_id
    one_winner(together(lambda: services.decide(photo, a, True), lambda: services.decide(photo, b, False, reason)))
    assert ReviewDecision.objects.count() == 1 and StatusEvent.objects.count() == 2


def test_double_dispatch_creates_one_shipment(printed, clerk):
    app = printed()
    one_winner(together(*[lambda: shipping.dispatch(app.pk, clerk)] * 3))
    assert Shipment.objects.count() == 1
    assert EmailJob.objects.filter(kind="status:SHIPPED").count() == 1


def test_double_submit_creates_one_application(make_graduate, photo):
    graduate = make_graduate()
    degree = graduate.degrees.first()
    one_winner(together(*[lambda n=n: services.submit(graduate, degree, "HOME", photo(n)) for n in (1, 2)]))
    app = CardApplication.objects.get()
    assert app.photos.count() == 1 and app.events.count() == 1


def test_two_workers_send_each_mail_once(make_app):
    for _ in range(6):
        make_app()
    assert sum(together(send_due_emails, send_due_emails, send_due_emails)) == 6
    assert len(mail.outbox) == 6


def test_recovery_code_is_used_once(make_graduate):
    row = access_services.start_recovery(make_graduate())
    access_services.send_recovery_code(row, "+905551112233")
    code = re.search(r"\d{6}", TestSms.objects.first().text)[0]
    one_winner(together(*[lambda: access_services.confirm_recovery(row.pk, code)] * 2))
