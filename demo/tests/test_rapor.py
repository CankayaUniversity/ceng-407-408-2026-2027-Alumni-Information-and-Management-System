"""T03, T09, T14, T15: rapor, dosya ve yetki."""
import csv
import io
import zipfile
from datetime import date, datetime, timedelta

import pytest
from django.utils import timezone
from openpyxl import load_workbook

from accounts.models import Assignment
from cards import services
from cards.models import CardApplication
from graduates.models import Degree
from reporting.datasets import Filters, dataset
from reporting.exports import create_export, run_pending_exports
from reporting.metrics import dashboard
from reporting.models import ExportJob
from shipping import services as shipping
from shipping.models import Shipment


def body(response):
    return b"".join(response.streaming_content)


def export_rows(client, kind, fmt="csv", **filters):
    response = client.post(f"/ofis/disa-aktar/{kind}/", {"bicim": fmt, **filters}, follow=True)
    data = body(response)
    if fmt == "csv":
        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))
    rows = list(load_workbook(io.BytesIO(data)).active.iter_rows(values_only=True))
    return [dict(zip(rows[0], r, strict=True)) for r in rows[1:]] if rows else []


def test_t03_manager_sees_both_coordinator_only_own(client, make_graduate, make_staff, units):
    make_graduate("A", "2025-06-30")
    make_graduate("B", "2026-06-30")
    make_graduate("A", "2023-06-30")
    period = {"start": "2025-01-01", "end": "2026-12-31"}
    for user, expected in ((make_staff("MANAGER"), {"S00001", "S00002"}), (make_staff("COORDINATOR", unit="A"), {"S00001"})):
        client.force_login(user)
        page = client.get("/ofis/raporlar/degrees/", period).content.decode()
        assert {n for n in ("S00001", "S00002", "S00003") if n in page} == expected
        assert f"{len(expected)} diploma" in page
        for fmt in ("csv", "xlsx"):
            assert {r["Öğrenci no"] for r in export_rows(client, "degrees", fmt, **period)} == expected


def test_r2_two_degrees_are_scoped_separately(client, make_graduate, make_staff, units):
    graduate = make_graduate("A", "2023-06-30")
    Degree.objects.create(graduate=graduate, obs_degree_id="D-X", student_number="DIGER", degree_level="MASTER",
                          department=units["B"], graduation_date=date(2026, 6, 30))
    client.force_login(make_staff("COORDINATOR", unit="A"))
    assert "DIGER" not in client.get("/ofis/raporlar/degrees/").content.decode()
    assert [r["Öğrenci no"] for r in export_rows(client, "degrees")] == ["S00001"]
    client.force_login(make_staff("MANAGER"))
    assert "2 diploma, 1 kişi" in client.get("/ofis/raporlar/degrees/").content.decode()


def test_coordinator_file_has_no_contact_details(client, make_graduate, make_staff):
    make_graduate("A")
    client.force_login(make_staff("COORDINATOR", unit="A"))
    assert "E-posta" not in export_rows(client, "degrees")[0]


def test_t09_foreign_department_is_refused(client, make_graduate, make_staff, units):
    make_graduate("B")
    client.force_login(make_staff("COORDINATOR", unit="A"))
    b = units["B"]
    for query in ({"department": b.pk}, {"faculty": b.faculty_id}):
        assert client.get("/ofis/panel/", query).status_code == 403
        assert client.get("/ofis/raporlar/degrees/", query).status_code == 403
        assert client.post("/ofis/disa-aktar/degrees/", {"bicim": "csv", **query}).status_code == 403
    assert client.post("/ofis/disa-aktar/photos/").status_code == 403
    assert client.post("/ofis/disa-aktar/cargo/", {"bicim": "csv"}).status_code == 403
    assert not ExportJob.objects.exists()


def approve(app, clerk):
    services.decide(app.current_photo_id, clerk, True)


def test_t09_ended_assignment_closes_old_file(client, clerk, make_app, make_staff):
    approve(make_app(), clerk)
    client.force_login(clerk)
    client.post("/ofis/disa-aktar/photos/")
    job = ExportJob.objects.get()
    assert client.get(f"/ofis/dosyalar/{job.pk}/").status_code == 200
    other = make_staff("CARD")
    client.force_login(other)
    assert client.get(f"/ofis/dosyalar/{job.pk}/").status_code == 404
    client.force_login(clerk)
    Assignment.objects.filter(user=clerk).update(ends_on=timezone.localdate() - timedelta(days=1))
    assert client.get(f"/ofis/dosyalar/{job.pk}/").status_code in (302, 403)


def test_t09_narrowed_scope_blocks_old_file(client, make_graduate, make_staff, units):
    make_graduate("A")
    make_graduate("B")
    manager = make_staff("MANAGER")
    client.force_login(manager)
    export_rows(client, "degrees")
    job = ExportJob.objects.get()
    Assignment.objects.filter(user=manager).update(all_units=False, department=units["A"])
    assert client.get(f"/ofis/dosyalar/{job.pk}/").status_code == 403


def test_t09_queued_file_rechecks_permission(settings, make_graduate, make_staff, access):
    settings.EXPORT_SYNC_LIMIT = 0
    make_graduate("A")
    manager = make_staff("MANAGER")
    first = create_export(access(manager), "degrees", "csv", Filters())
    assert first.status == "PENDING" and run_pending_exports() == 1
    first.refresh_from_db()
    assert first.status == "DONE" and first.row_count == 1
    second = create_export(access(manager), "degrees", "csv", Filters())
    Assignment.objects.filter(user=manager).delete()
    run_pending_exports()
    second.refresh_from_db()
    assert second.status == "BLOCKED" and not second.file


def test_t14_seventy_photos_then_one_missing(make_app, clerk, access, client, photo, reason):
    apps = [make_app() for _ in range(70)]
    services.decide(apps[0].current_photo_id, clerk, False, reason)
    services.resubmit(apps[0].pk, photo(200))
    for app in apps:
        app.refresh_from_db()
        approve(app, clerk)
    waiting = make_app()
    client.force_login(clerk)

    def package():
        client.post("/ofis/disa-aktar/photos/")
        job = ExportJob.objects.first()
        archive = zipfile.ZipFile(io.BytesIO(body(client.get(f"/ofis/dosyalar/{job.pk}/"))))
        manifest = list(csv.DictReader(io.StringIO(archive.read("manifest.csv").decode("utf-8-sig")), delimiter=";"))
        return job, [n for n in archive.namelist() if n.endswith(".jpg")], manifest

    job, names, manifest = package()
    assert len(names) == len(manifest) == 70 and job.missing == []
    number = apps[0].degree.student_number
    assert f"{number}_v2.jpg" in names and f"{number}_v1.jpg" not in names
    assert not any(waiting.degree.student_number in n for n in names)
    victim = apps[5].current_photo
    victim.file.storage.delete(victim.file.name)
    job, names, manifest = package()
    assert len(names) == 69 and len(manifest) == 70 and job.row_count == 69
    assert job.missing == [{"id": apps[5].degree.student_number, "surum": 1, "neden": "Dosya bulunamadı"}]
    assert "1 eksik kayıt" in client.get("/ofis/dosyalar/").content.decode()


def test_t08_new_year_boundary_loses_nothing(printed, clerk, make_staff, access):
    tz = timezone.get_current_timezone()
    days = [datetime(2025, 12, 31, 0, 0, tzinfo=tz), datetime(2025, 12, 31, 23, 59, tzinfo=tz),
            datetime(2026, 1, 1, 0, 0, tzinfo=tz), datetime(2026, 1, 1, 23, 59, tzinfo=tz), datetime(2026, 1, 2, 0, 0, tzinfo=tz)]
    for day in days:
        shipping.dispatch(printed().pk, clerk, at=day)
    who = access(make_staff("MANAGER"))
    count = lambda a, b: dataset("shipments", who, Filters(start=a, end=b)).count()  # noqa: E731
    new_year, eve = date(2026, 1, 1), date(2025, 12, 31)
    assert count(eve, new_year) == 4 and count(eve, eve) == 2 and count(new_year, new_year) == 2


def test_last_thirty_days_is_exactly_thirty(client, make_staff):
    from reporting.views import presets

    label, query, _ = presets(Filters())[0]
    today = timezone.localdate()
    assert label == "Son 30 gün" and f"start={today - timedelta(days=29)}" in query and f"end={today}" in query


@pytest.mark.parametrize("kind", ["applications", "decisions", "shipments", "returns", "degrees"])
def test_t15_panel_screen_and_file_agree(client, printed, make_app, clerk, make_staff, access, reason, kind):
    apps = [printed(province=p, district=d) for p, d in (("Ankara", "Mamak"), ("İzmir", "Konak"), ("Bursa", "Nilüfer"))]
    for app in apps:
        shipping.dispatch(app.pk, clerk)
    shipping.register_return(apps[1].pk, clerk, "MOVED")
    shipping.dispatch(apps[1].pk, clerk, "PAID")
    services.decide(make_app().current_photo_id, clerk, False, reason)
    make_app(unit="B")
    CardApplication.objects.filter(pk=apps[2].pk).update(applied_at=timezone.now() - timedelta(days=60))
    Shipment.objects.filter(application=apps[2]).update(dispatched_at=timezone.now() - timedelta(days=60))
    today = timezone.localdate()
    period = {"start": (today - timedelta(days=29)).isoformat(), "end": today.isoformat()}
    if kind == "degrees":
        period = {"start": "2025-01-01", "end": "2025-12-31"}
    user = make_staff("MANAGER")
    client.force_login(user)
    f = Filters(start=date.fromisoformat(period["start"]), end=date.fromisoformat(period["end"]))
    tiles = [t for t in dashboard(access(user), f)["tiles"] if t[2] == kind and t[0] != "Mezun (kişi)"]
    assert tiles and any(t[1] for t in tiles)
    for label, value, _, only in tiles:
        params = period | ({"only": only} if only else {})
        page = client.get(f"/ofis/raporlar/{kind}/", params)
        assert page.context["sayfa"].paginator.count == value, label
        for fmt in ("csv", "xlsx"):
            assert len(export_rows(client, kind, fmt, **params)) == value, label
    if kind == "shipments":
        assert {t[0]: t[1] for t in tiles} == {"Şehir içi gönderim": 1, "Şehir dışı gönderim": 2, "Elden teslim": 0}


def test_export_neutralizes_formulas_and_keeps_leading_zeros(client, make_graduate, make_staff):
    graduate = make_graduate()
    graduate.full_name = "=HYPERLINK(1)"
    graduate.save()
    graduate.degrees.update(student_number="001234")
    client.force_login(make_staff("MANAGER"))
    assert export_rows(client, "degrees")[0]["Ad soyad"] == "'=HYPERLINK(1)"
    row = export_rows(client, "degrees", "xlsx")[0]
    assert row["Öğrenci no"] == "001234" and row["Ad soyad"] == "=HYPERLINK(1)"
