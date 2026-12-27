"""T08, T12, T13, T16: gönderim, iade ve Excel ile aktarma."""
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook

from cards import imports, services
from cards.models import CardApplication, WorkItem
from config.errors import RuleError
from notifications.models import EmailJob
from reporting.datasets import Filters, dataset, table
from shipping import services as shipping
from shipping.geo import provinces, resolve_district, resolve_province
from shipping.models import Shipment


def sheet(rows, header=imports.COLUMNS):
    book, out = Workbook(), io.BytesIO()
    book.active.append(header)
    for row in rows:
        book.active.append(row)
    book.save(out)
    return SimpleUploadedFile("liste.xlsx", out.getvalue())


def test_geo_normalizes_old_spellings():
    assert len(provinces()) == 81 and sum(map(len, provinces().values())) == 973
    for text, expected in {"ISPARTA": "Isparta", "izmir": "İzmir", " İSTANBUL ": "İstanbul", "Afyon": "Afyonkarahisar"}.items():
        assert resolve_province(text) == expected
    assert resolve_province("") is None and resolve_province("Atlantis") is None
    assert resolve_district("Ankara", "cankaya") == "Çankaya" and resolve_district("İzmir", "Çankaya") is None


def test_t08_class_and_missing_province(printed, clerk, make_graduate):
    local, far = printed(), printed(province="İzmir", district="Konak")
    broken = printed()
    shipping.save_address(broken.graduate, "HOME", province="", district="")
    assert WorkItem.objects.get(application=broken, closed_at=None).kind == "ADDRESS"
    with pytest.raises(RuleError, match="il belirsiz"):
        shipping.dispatch(broken.pk, clerk)
    assert shipping.dispatch(local.pk, clerk).shipment_class == "LOCAL"
    assert shipping.dispatch(far.pk, clerk).shipment_class == "NONLOCAL"
    shipping.save_address(broken.graduate, "HOME", province="Ankara", district="Mamak")
    assert WorkItem.objects.get(application=broken, closed_at=None).kind == "SHIP"


def test_t08_work_address_is_checked_separately(make_graduate, photo):
    graduate = make_graduate()  # Ev adresi tam, iş yeri adresi yok.
    with pytest.raises(RuleError, match="adres girilmemiş"):
        services.submit(graduate, graduate.degrees.first(), "WORK", photo())
    shipping.save_address(graduate, "WORK", province="Ankara", district="Çankaya", line="Cad. 1")
    with pytest.raises(RuleError, match="kurum adı eksik"):
        services.submit(graduate, graduate.degrees.first(), "WORK", photo())
    assert not CardApplication.objects.exists()


def test_t13_return_and_paid_reshipment_keeps_first(printed, clerk, client):
    app = printed()
    first = shipping.dispatch(app.pk, clerk)
    app.refresh_from_db()
    shipping.register_return(app.pk, clerk, "MOVED")
    client.force_login(clerk)
    assert app.graduate.full_name in client.get("/ofis/kuyruk/?tur=RETURN").content.decode()
    shipping.save_address(app.graduate, "HOME", province="İzmir", district="Bornova")
    client.post(f"/ofis/basvurular/{app.pk}/", {"islem": "gonder", "ucret": "PAID"})
    before = first.dispatched_at
    first.refresh_from_db()
    second = Shipment.objects.get(number=2)
    assert first.dispatched_at == before and first.province == "Ankara" and first.returned_at
    assert second.fee == "PAID" and second.province == "İzmir" and second.shipment_class == "NONLOCAL"
    shipping.deliver(app.pk, clerk)
    first.refresh_from_db()
    assert first.delivered_at is None


def test_returned_card_is_never_reshipped_free(printed, clerk, client, access):
    """Birimin kuralı: iade gelen kart okuldan teslim alınır veya ücretli kargoyla gider."""
    app = printed()
    shipping.dispatch(app.pk, clerk)
    shipping.register_return(app.pk, clerk, "MOVED")
    client.force_login(clerk)
    url = f"/ofis/basvurular/{app.pk}/"
    page = client.get(url).content.decode()
    assert 'value="FREE"' not in page and 'value="PAID"' in page and "Okuldan teslime ayır" in page
    for fee in ({}, {"ucret": "FREE"}):
        client.post(url, {"islem": "gonder", **fee})
        client.post("/ofis/toplu/", {"islem": "gonder", "secim": app.pk, **fee})
    row = imports.preview(sheet([[app.degree.student_number, "Kargoya verildi"]]), access(clerk)).rows[0]
    assert "ücret" in row["error"]
    app.refresh_from_db()
    assert app.status == "RETURNED" and app.shipments.count() == 1

    client.post(url, {"islem": "okuldan-teslim"})
    app.refresh_from_db()
    second = app.shipments.get(number=2)
    assert app.status == "READY_FOR_PICKUP" and second.shipment_class == "PICKUP" and second.province == ""


def test_only_returned_card_can_be_held_for_pickup(printed, clerk):
    app = printed()
    with pytest.raises(RuleError, match="Yalnızca iade"):
        shipping.hold_for_pickup(app.pk, clerk)
    app.refresh_from_db()
    assert app.status == "PRINTED" and app.delivery_method == "HOME"


def test_graduate_sees_return_options(printed, clerk, as_graduate):
    app = printed()
    shipping.dispatch(app.pk, clerk)
    shipping.register_return(app.pk, clerk, "MOVED")
    page = as_graduate(app.graduate).get("/portal/kart/").content.decode()
    assert "ücretsiz yeniden gönderilmez" in page and page.count(">Ücretli</span>") == 2
    assert "okuldan teslim" in EmailJob.objects.get(kind="status:RETURNED").body


def test_first_cargo_inside_ankara_is_paid_by_recipient(printed, clerk, client, access):
    local, far, pickup = printed(), printed(province="İzmir", district="Konak"), printed()
    services.change_delivery(pickup.pk, "PICKUP")
    names, rows = table("cargo", access(clerk), dataset("cargo", access(clerk), Filters()))
    assert {r[names.index("İl")]: r[names.index("Ücret")] for r in rows} == {"Ankara": "Alıcı ödemeli", "İzmir": "Ücretsiz"}
    client.force_login(clerk)
    assert "Alıcı ödemeli" in client.get("/ofis/gonderim/").content.decode()
    # Formdan gelen ücret ilk gönderimde dikkate alınmaz.
    client.post(f"/ofis/basvurular/{local.pk}/", {"islem": "gonder", "ucret": "FREE"})
    fees = {app.pk: shipping.dispatch(app.pk, clerk).fee for app in (far, pickup)}
    assert local.shipments.get().fee == "RECIPIENT" and fees == {far.pk: "FREE", pickup.pk: "FREE"}
    mails = {j.application_id: j.body for j in EmailJob.objects.filter(kind="status:SHIPPED")}
    assert "alıcı ödemelidir" in mails[local.pk] and "ödemeli" not in mails[far.pk]


def test_graduate_sees_fee_before_choosing(make_graduate, as_graduate):
    for province, district, shown in (("Ankara", "Mamak", True), ("İzmir", "Konak", False)):
        page = as_graduate(make_graduate(province=province, district=district)).get("/portal/kart/").content.decode()
        assert (">Alıcı ödemeli</span>" in page) is shown and "Ankara içine kargo alıcı ödemelidir" in page


def test_t16_work_address_uses_its_own_province(make_graduate, make_app, clerk, access):
    graduate = make_graduate(province="Ankara")
    shipping.save_address(graduate, "WORK", province="İzmir", district="Konak", line="Sanayi Cad. 5",
                          employer="Örnek A.Ş.", recipient="Danışma", phone="+902320000000")
    app = make_app(method="WORK", graduate=graduate)
    services.decide(app.current_photo_id, clerk, True)
    services.start_printing(app.pk, clerk)
    services.mark_printed(app.pk, clerk)
    who = access(clerk)
    header, rows = table("cargo", who, dataset("cargo", who, Filters()))
    row = dict(zip(header, rows[0], strict=True))
    assert (row["Kurum"], row["Alıcı"], row["İl"]) == ("Örnek A.Ş.", "Danışma", "İzmir")
    assert row["Şehir dışı"] == "X" and row["Şehir içi"] == ""


def test_t12_hundred_rows_and_errors_add_up(make_graduate, clerk, access, make_app):
    good, labels = [], ["Basıldı", "Kargoya verildi", "Teslim edildi"]
    for i in range(94):
        number = make_graduate(contact=False, identity=False).degrees.first().student_number
        if i % 10 == 9:
            good.append([number, "Teslime hazır", "Elden teslim"])
        elif i % 10 == 8:
            good.append([number, "Kargoya verildi", "İş yeri", "İzmir", "Konak", "Cad. 1", "Örnek A.Ş.", "Ali", "0232"])
        elif i % 2:
            good.append([number, labels[i % 3], "Şehir dışı", "Bursa", "Nilüfer", "Sok. 2"])
        else:
            good.append([number, labels[i % 3], "Şehir içi"])
    review = make_app()
    bad = [
        ["YOK-1", "Basıldı", "Şehir içi"],
        [good[0][0], "Basıldı", "Şehir içi"],  # yinelenen
        [make_graduate().degrees.first().student_number, "Uzayda", "Şehir içi"],
        [make_graduate().degrees.first().student_number, "Basıldı", "Şehir içi", "İzmir", "Konak", "Sok. 1"],
        [review.degree.student_number, "Basıldı", "Şehir içi"],
        [make_graduate().degrees.first().student_number, "", "Şehir içi"],
    ]
    batch = imports.preview(sheet(good + bad), access(clerk))
    assert (len(batch.rows), len(batch.ok_rows), len(batch.error_rows)) == (100, 94, 6)
    before = CardApplication.objects.count()
    batch = imports.apply_import(batch.pk, access(clerk))
    assert len(batch.ok_rows) + len(batch.error_rows) == 100
    assert CardApplication.objects.count() == before + 94 and Shipment.objects.count() == len(
        [r for r in good if r[1] != "Basıldı"]
    )
    for row in good:
        app = CardApplication.objects.get(degree__student_number=row[0])
        assert app.get_status_display() == row[1]
    with pytest.raises(RuleError):
        imports.apply_import(batch.pk, access(clerk))


def test_t12_existing_cards_move_step_by_step(printed, make_app, clerk, access):
    ready, done = make_app(), printed()
    services.decide(ready.current_photo_id, clerk, True)
    rows = [[ready.degree.student_number, "Kargoya verildi"], [done.degree.student_number, "Basıma hazır"]]
    batch = imports.preview(sheet(rows), access(clerk))
    assert len(batch.ok_rows) == 1 and "geçilemez" in batch.error_rows[0]["error"]
    imports.apply_import(batch.pk, access(clerk))
    ready.refresh_from_db()
    assert ready.status == "SHIPPED" and ready.printed_at
    assert list(ready.events.values_list("to_status", flat=True))[-3:] == ["PRINTING", "PRINTED", "SHIPPED"]


def test_t12_bad_files_and_template(clerk, access):
    for upload in (SimpleUploadedFile("a.xlsx", b"x"), SimpleUploadedFile("a.pdf", b"x"), sheet([]),
                   sheet([["1", "Basıldı"]], ["numara", "durum"])):
        with pytest.raises(RuleError):
            imports.preview(upload, access(clerk))
    out = io.BytesIO()
    imports.template_workbook().save(out)
    book = load_workbook(io.BytesIO(out.getvalue()))
    assert [c.value for c in book.worksheets[0][1]] == imports.COLUMNS
    assert len(book.worksheets[0].data_validations.dataValidation) == 2


def test_import_respects_scope(make_graduate, make_staff, access):
    number = make_graduate(unit="B").degrees.first().student_number
    batch = imports.preview(sheet([[number, "Basıldı", "Şehir içi"]]), access(make_staff("CARD", faculty="A")))
    assert batch.error_rows[0]["error"] == "öğrenci no bulunamadı"
