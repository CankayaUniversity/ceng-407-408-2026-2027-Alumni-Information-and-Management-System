import io
import time
from datetime import date

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from accounts.access import StaffAccess
from accounts.models import Assignment, User
from cards import services
from cards.models import RejectionReason
from graduates.models import ContactInfo, Department, Faculty
from graduates.obs import import_person, parse_record
from shipping.services import save_address
from testproviders.models import TestPerson


def pytest_sessionstart(session):
    """Windows'ta açık kaldığı için silinemeyen eski test veritabanlarını temizler."""
    for path in settings.VAR_DIR.glob("test-*.sqlite3*"):
        if time.time() - path.stat().st_mtime > 600:
            path.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def _isolated(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.TEST_PROVIDERS = True
    settings.LENIENT_INPUT = False
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"


def make_photo(seed=1, name="foto.jpg", size=(480, 600), fmt="JPEG"):
    out = io.BytesIO()
    Image.new("RGB", size, (seed * 37 % 256, seed * 91 % 256, seed * 53 % 256)).save(out, fmt)
    return SimpleUploadedFile(name, out.getvalue(), "image/jpeg")


@pytest.fixture
def photo():
    return make_photo


@pytest.fixture
def units(db):
    a = Faculty.objects.create(code="TEST-ENG", name="Mühendislik")
    b = Faculty.objects.create(code="TEST-ART", name="Fen-Edebiyat")
    return {
        "A": Department.objects.create(code="TEST-CENG", name="Bilgisayar", faculty=a),
        "A2": Department.objects.create(code="TEST-IE", name="Endüstri", faculty=a),
        "B": Department.objects.create(code="TEST-PSY", name="Psikoloji", faculty=b),
    }


def make_record(n, unit, day="2025-06-30", status="GRADUATED", stamp="2026-01-01T00:00:00+03:00", **extra):
    degree = {
        "degree_id": f"D-{n}", "student_number": f"S{n:05d}", "degree_level": "BACHELOR",
        "faculty_code": unit.faculty.code, "department_code": unit.code, "graduation_date": day,
    }
    return {"person_id": f"P-{n}", "full_name": f"Kişi {n}", "academic_status": status, "source_updated_at": stamp,
            "degrees": [degree]} | extra


@pytest.fixture
def record():
    return make_record


@pytest.fixture
def make_graduate(units):
    from graduates.models import Graduate

    counter = iter(range(1, 10_000))

    def make(unit="A", day="2025-06-30", province="Ankara", district="Çankaya", contact=True, identity=True):
        n = next(counter)
        payload = make_record(n, units[unit], day)
        import_person(parse_record(payload))
        graduate = Graduate.objects.get(obs_person_id=f"P-{n}")
        if identity:
            TestPerson.objects.create(national_id=f"{n:011d}", birth_date=date(2000, 1, 1), payload=payload)
        if contact:
            now = timezone.now()
            ContactInfo.objects.create(
                graduate=graduate, phone=f"+9050000{n:05d}", email=f"m{n}@example.com", email_verified_at=now
            )
        if province is not None:
            save_address(graduate, "HOME", province=province, district=district, line="Örnek Sok. No: 1")
        return graduate

    return make


@pytest.fixture
def make_staff(units):
    def make(role, unit=None, faculty=None, code=None, **dates):
        user = User.objects.create(username=code or f"u{User.objects.count()}", first_name="Test", last_name=role)
        user.external_id = user.username
        user.save()
        scope = {"department": units[unit]} if unit else {"faculty": units[faculty].faculty} if faculty else {"all_units": True}
        Assignment.objects.create(user=user, role=role, starts_on=date(2020, 1, 1), **scope, **dates)
        return user

    return make


@pytest.fixture
def clerk(make_staff):
    return make_staff("CARD", code="kart")


@pytest.fixture
def reason(db):
    return RejectionReason.objects.create(text="Arka plan beyaz değil", advice="Beyaz arka plan kullanın.")


@pytest.fixture
def access():
    return lambda user: StaffAccess(User.objects.get(pk=user.pk))


@pytest.fixture
def make_app(make_graduate, photo):
    counter = iter(range(1, 10_000))

    def make(method="HOME", graduate=None, **kwargs):
        graduate = graduate or make_graduate(**kwargs)
        return services.submit(graduate, graduate.degrees.first(), method, photo(next(counter)))

    return make


@pytest.fixture
def printed(make_app, clerk):
    def make(**kwargs):
        app = make_app(**kwargs)
        services.decide(app.current_photo_id, clerk, True)
        services.start_printing(app.pk, clerk)
        return services.mark_printed(app.pk, clerk)

    return make


@pytest.fixture
def as_graduate(client):
    def login(graduate):
        session = client.session
        session["graduate_id"] = graduate.pk
        session.save()
        return client

    return login
