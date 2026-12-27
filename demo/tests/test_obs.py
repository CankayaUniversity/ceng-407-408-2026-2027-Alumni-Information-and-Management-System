"""OBS veri sözleşmesi kuralları ve yönetim ekranları."""
import pytest
from django.utils import timezone

from accounts.models import Assignment, User
from graduates.models import ContactInfo, Degree, Graduate, ObsBatch
from graduates.obs import ObsUnavailable, RecordRejected, import_person, parse_record, run_import


class Source:
    def __init__(self, records, fail_after=None):
        self.records, self.fail_after = records, fail_after

    def all_records(self):
        for i, record in enumerate(self.records):
            if i == self.fail_after:
                raise ObsUnavailable
            yield record


def counts(batch):
    return batch.inserted, batch.updated, batch.unchanged, batch.ignored, batch.rejected


def test_repeat_update_old_and_conflict(units, record):
    base = record(1, units["A"])
    assert counts(run_import(Source([base]))) == (1, 0, 0, 0, 0)
    assert counts(run_import(Source([base]))) == (0, 0, 1, 0, 0)
    newer = base | {"full_name": "Yeni Ad", "source_updated_at": "2026-02-01T00:00:00+03:00"}
    assert counts(run_import(Source([newer]))) == (0, 1, 0, 0, 0)
    assert counts(run_import(Source([base]))) == (0, 0, 0, 1, 0)
    assert counts(run_import(Source([newer | {"full_name": "Çelişen"}]))) == (0, 0, 0, 0, 1)
    assert Graduate.objects.get().full_name == "Yeni Ad" and Degree.objects.count() == 1


def test_missing_rows_and_contacts_are_untouched(units, record):
    base = record(1, units["A"])
    run_import(Source([base, record(2, units["A"])]))
    ContactInfo.objects.create(graduate=Graduate.objects.first(), phone="+905000000000", email="a@example.com")
    extra = {**base["degrees"][0], "degree_id": "D-9", "department_code": units["B"].code, "faculty_code": units["B"].faculty.code}
    run_import(Source([base | {"degrees": [extra], "source_updated_at": "2026-03-01T00:00:00+03:00"}]))
    assert Graduate.objects.count() == 2 and Degree.objects.filter(graduate__obs_person_id="P-1").count() == 2
    assert ContactInfo.objects.get().phone == "+905000000000"


@pytest.mark.parametrize("change", [
    {"person_id": ""}, {"full_name": None}, {"academic_status": "MEZUN"}, {"source_updated_at": "2026-01-01T00:00:00"},
    {"source_updated_at": "dün"}, {"degrees": []}, {"degrees": None},
])
def test_invalid_person_is_rejected_whole(units, record, change):
    batch = run_import(Source([record(1, units["A"]) | change, record(2, units["A"])]))
    assert counts(batch) == (1, 0, 0, 0, 1) and batch.issues.get().row == 1


@pytest.mark.parametrize("change", [
    {"degree_level": "PHD"}, {"graduation_date": "30.06.2025"}, {"department_code": "YOK"}, {"faculty_code": "TEST-ART"},
])
def test_invalid_degree_rejects_person(units, record, change):
    bad = record(1, units["A"])
    bad["degrees"].append({**bad["degrees"][0], "degree_id": "D-2", **change})
    assert counts(run_import(Source([bad]))) == (0, 0, 0, 0, 1)
    assert not Graduate.objects.exists() and not Degree.objects.exists()


def test_duplicate_degree_and_optional_number(units, record):
    twice = record(1, units["A"])
    twice["degrees"] *= 2
    with pytest.raises(RecordRejected):
        parse_record(twice)
    row = record(2, units["A"])
    del row["degrees"][0]["student_number"]
    assert import_person(parse_record(row)) == "inserted"


def test_interrupted_import_can_continue(units, record):
    rows = [record(n, units["A"]) for n in range(1, 5)]
    first = run_import(Source(rows, fail_after=2))
    assert first.status == ObsBatch.Status.INTERRUPTED and Graduate.objects.count() == 2
    assert counts(run_import(Source(rows))) == (2, 0, 2, 0, 0)


# --- Atama yönetimi ---


def test_manager_grants_and_ends_assignment(client, make_staff, units):
    client.force_login(make_staff("MANAGER"))
    client.post("/ofis/atamalar/", {"personel": "1", "kod": "yeni", "ad": "Yeni", "soyad": "Kişi"})
    user = User.objects.get(username="yeni")
    assert not user.has_usable_password()
    today = timezone.localdate().isoformat()
    client.post("/ofis/atamalar/", {"ata": "1", "user": user.pk, "role": "COORDINATOR", "all_units": "on", "starts_on": today})
    assert not user.assignments.exists()
    data = {"ata": "1", "user": user.pk, "role": "COORDINATOR", "department": units["A"].pk, "starts_on": today}
    client.post("/ofis/atamalar/", data)
    assert user.assignments.current().count() == 1
    client.post("/ofis/atamalar/", {"bitir": user.assignments.get().pk})
    assert user.assignments.current().count() == 0


def test_manager_cannot_grant_beyond_own_scope(client, make_staff, units):
    client.force_login(make_staff("MANAGER", faculty="A"))
    target = make_staff("CARD", unit="B")
    today = timezone.localdate().isoformat()
    before = Assignment.objects.count()
    for scope in ({"all_units": "on"}, {"faculty": units["B"].faculty_id}, {"department": units["B"].pk}):
        client.post("/ofis/atamalar/", {"ata": "1", "user": target.pk, "role": "CARD", "starts_on": today, **scope})
    assert client.post("/ofis/atamalar/", {"bitir": target.assignments.get().pk}).status_code == 404
    assert Assignment.objects.count() == before


def test_partner_and_newsletter_changes_reach_graduate(client, make_staff, make_graduate):
    from django.test import Client

    client.force_login(make_staff("MANAGER"))
    client.post("/ofis/ayarlar/", {
        "ayar": "1", "partners_url": "https://example.org/kurumlar", "newsletter_url": "https://example.org/bulten", "reminder_days": 5, "reminder_max": 1,
        "pickup_reminder_days": 10, "local_province": "ankara", "pickup_enabled": "on",
    })
    other = Client()
    session = other.session
    session["graduate_id"] = make_graduate().pk
    session.save()
    page = other.get("/portal/").content.decode()
    assert 'href="https://example.org/kurumlar"' in page and page.count('href="https://example.org/bulten"') == 2


def test_newsletter_opens_the_university_page_and_can_be_hidden(client, as_graduate, make_graduate):
    from catalogue.models import PortalSettings

    link = 'href="https://kariyermezun.cankaya.edu.tr/box/e-bulten/"'
    graduate = as_graduate(make_graduate())
    assert link in client.get("/").content.decode() and graduate.get("/portal/").content.decode().count(link) == 2
    PortalSettings.objects.update(newsletter_url="")
    assert "bülten" not in client.get("/").content.decode() + graduate.get("/portal/").content.decode()
