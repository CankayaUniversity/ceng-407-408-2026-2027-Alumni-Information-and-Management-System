"""Excel veya CSV ile toplu içe aktarma. Her satır ya uygulanır ya da nedeniyle listelenir."""
import csv
import io
from datetime import date, datetime, time

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from catalogue.models import PortalSettings
from config.errors import RuleError
from graduates.models import Address, Degree
from shipping.geo import fold, resolve_district, resolve_province
from shipping.services import deliver, dispatch, register_return

from . import services
from .models import CardApplication, CardImport, DeliveryMethod, Status

S = Status
COLUMNS = ["ogrenci_no", "durum", "teslimat_tipi", "il", "ilce", "adres", "kurum", "alici", "telefon", "tarih"]
IMPORT_STATUSES = [
    S.IN_REVIEW, S.READY_TO_PRINT, S.PRINTING, S.PRINTED, S.SHIPPED, S.READY_FOR_PICKUP, S.DELIVERED, S.RETURNED,
]
STATUS_BY_TEXT = {fold(Status(s).label): s for s in IMPORT_STATUSES}
DELIVERY = {"sehir ici": "LOCAL", "sehir disi": "NONLOCAL", "is yeri": "WORK", "elden teslim": "PICKUP"}
DELIVERY_LABELS = ["Şehir içi", "Şehir dışı", "İş yeri", "Elden teslim"]
HISTORIC = (S.PRINTED, S.SHIPPED, S.READY_FOR_PICKUP, S.DELIVERED)
CHAIN = [S.READY_TO_PRINT, S.PRINTING, S.PRINTED]


# --- Okuma ---


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    return str(value).strip()


def read_rows(upload):
    if upload.size > settings.IMPORT_MAX_BYTES:
        raise RuleError("Dosya en fazla 5 MB olabilir.")
    name, limit = upload.name.lower(), settings.IMPORT_MAX_ROWS + 2
    try:
        if name.endswith(".xlsx"):
            book = load_workbook(upload, read_only=True, data_only=True)
            table = [[_cell(c) for c in row] for row in book.worksheets[0].iter_rows(max_row=limit, max_col=40, values_only=True)]
        elif name.endswith(".csv"):
            text = upload.read().decode("utf-8-sig")
            sep = max(";,\t", key=text.split("\n", 1)[0].count)
            table = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), delimiter=sep)]
        else:
            raise RuleError("Yalnızca .xlsx veya .csv dosyası yüklenebilir.")
    except RuleError:
        raise
    except Exception as exc:
        raise RuleError("Dosya okunamadı. Şablonu kullanarak yeniden deneyin.") from exc
    if not table:
        raise RuleError("Dosya boş.")
    header = [fold(h).replace(" ", "_") for h in table[0]]
    if missing := [c for c in ("ogrenci_no", "durum") if c not in header]:
        raise RuleError(f"Eksik sütun: {', '.join(missing)}")
    rows = []
    for number, values in enumerate(table[1:], 2):
        if any(values):
            data = dict(zip(header, values, strict=False))
            rows.append({"row": number, **{c: data.get(c, "") for c in COLUMNS}})
    if not rows:
        raise RuleError("Dosyada veri satırı yok.")
    if len(rows) > settings.IMPORT_MAX_ROWS:
        raise RuleError(f"Bir dosyada en fazla {settings.IMPORT_MAX_ROWS} satır olabilir.")
    return rows


# --- Doğrulama ---


def _fail(text):
    raise RuleError(text)


def _path(app, target):
    """Mevcut başvuruyu hedefe götüren geçişler."""
    if app.status == target:
        _fail("zaten bu durumda")
    if app.status in (S.DRAFT, S.IN_REVIEW, S.CORRECTION, S.RESUBMITTED):
        _fail("önce fotoğraf için karar verilmeli")
    out = S.SHIPPED if app.is_cargo else S.READY_FOR_PICKUP
    routes = {S.SHIPPED: [S.DELIVERED, S.RETURNED], S.READY_FOR_PICKUP: [S.DELIVERED], S.RETURNED: [out], S.DELIVERED: []}
    if app.status in routes:
        if target not in routes[app.status]:
            _fail(f"“{app.get_status_display()}” durumundan bu duruma geçilemez")
        return [target]
    full = [*CHAIN, out, S.DELIVERED]
    start = full.index(app.status)
    if target not in full[start + 1 :]:
        _fail(f"“{app.get_status_display()}” durumundan bu duruma geçilemez")
    return full[start + 1 : full.index(target) + 1]


def _address(row, delivery, graduate):
    """Satırdaki adresi, yoksa mezunun kayıtlı adresini döndürür."""
    if delivery == "PICKUP":
        return None
    kind = Address.Kind.WORK if delivery == "WORK" else Address.Kind.HOME
    if any(row[c] for c in ("il", "ilce", "adres", "kurum", "alici")):
        data = {
            "province": row["il"], "district": row["ilce"], "line": row["adres"], "employer": row["kurum"],
            "recipient": row["alici"], "phone": row["telefon"],
        }
        if kind == Address.Kind.WORK and not (row["kurum"] and row["alici"] and row["telefon"]):
            _fail("iş yeri için kurum, alıcı ve telefon gerekli")
    else:
        saved = Address.objects.filter(graduate=graduate, kind=kind).first()
        if saved is None:
            _fail("adres yok")
        data = {f: getattr(saved, f) for f in ("province", "district", "line", "employer", "recipient", "phone")}
    province = resolve_province(data["province"])
    if province is None:
        _fail("il tanınmadı")
    if resolve_district(province, data["district"]) is None:
        _fail("ilçe tanınmadı")
    if not data["line"]:
        _fail("açık adres eksik")
    local = province == resolve_province(PortalSettings.load().local_province)
    if delivery == "LOCAL" and not local or delivery == "NONLOCAL" and local:
        _fail(f"teslimat tipi ile il uyuşmuyor ({province})")
    return data


def check_row(row, access):
    """Satırı uygulanabilir plana çevirir. Sorun varsa RuleError verir."""
    if not row["ogrenci_no"]:
        _fail("öğrenci no boş")
    if not row["durum"]:
        _fail("durum boş")
    target = STATUS_BY_TEXT.get(fold(row["durum"]))
    if target is None:
        _fail(f"durum tanınmadı: {row['durum'][:40]}")
    delivery = None
    if row["teslimat_tipi"]:
        delivery = DELIVERY.get(fold(row["teslimat_tipi"]))
        if delivery is None:
            _fail(f"teslimat tipi tanınmadı: {row['teslimat_tipi'][:40]}")
    degrees = list(
        Degree.objects.filter(access.scope(), student_number=row["ogrenci_no"]).select_related("graduate")[:2]
    )
    if not degrees:
        _fail("öğrenci no bulunamadı")
    if len(degrees) > 1:
        _fail("öğrenci no birden çok kayıtla eşleşiyor")
    degree = degrees[0]
    app = CardApplication.objects.filter(graduate=degree.graduate).first()
    method = {"LOCAL": "HOME", "NONLOCAL": "HOME", "WORK": "WORK", "PICKUP": "PICKUP"}.get(delivery)
    when = timezone.now()
    if row["tarih"]:
        try:
            day = datetime.strptime(row["tarih"], "%d.%m.%Y").date()
        except ValueError:
            _fail("tarih gg.aa.yyyy biçiminde olmalı")
        if day > timezone.localdate():
            _fail("tarih ileri bir gün olamaz")
        when = timezone.make_aware(datetime.combine(day, time(12))) if day < timezone.localdate() else when
    plan = {"degree": degree, "app": app, "target": target, "when": when, "method": method, "address": None}

    if app is None:
        if delivery is None:
            _fail("yeni kayıt için teslimat tipi gerekli")
        plan["address"] = _address(row, delivery, degree.graduate)
        if target == S.IN_REVIEW:
            plan["result"] = "Taslak açılır, mezundan fotoğraf istenir"
        elif target not in HISTORIC:
            _fail("onaylı fotoğraf olmadan bu durum verilemez")
        elif target == S.SHIPPED and method == "PICKUP" or target == S.READY_FOR_PICKUP and method != "PICKUP":
            _fail("durum ile teslimat tipi uyuşmuyor")
        else:
            plan["result"] = f"Yeni kayıt: {Status(target).label}"
        return plan

    if delivery and app.status in services.BEFORE_DISPATCH:
        plan["address"] = _address(row, delivery, degree.graduate)
        app.delivery_method = method
    plan["path"] = _path(app, target)
    if target == S.RETURNED and app.status != S.SHIPPED:
        _fail("kart kargoda değil")
    if app.status == S.RETURNED and target == S.SHIPPED:
        _fail("iade gelen kart ücretli gönderilir, ücret seçeneğini başvuru sayfasından girin")
    plan["result"] = f"{app.get_status_display()} → {Status(target).label}"
    return plan


def preview(upload, access):
    rows, seen = read_rows(upload), {}
    for row in rows:
        row["error"], row["result"], row["name"] = "", "", ""
        try:
            if (first := seen.setdefault(row["ogrenci_no"], row["row"])) != row["row"] and row["ogrenci_no"]:
                _fail(f"aynı öğrenci no {first}. satırda da var")
            plan = check_row(row, access)
            row["result"], row["name"] = plan["result"], plan["degree"].graduate.full_name
        except RuleError as exc:
            row["error"] = str(exc)
    return CardImport.objects.create(created_by=access.user, filename=upload.name[:200], rows=rows)


# --- Uygulama ---


@transaction.atomic
def _apply(row, access):
    plan = check_row(row, access)
    actor, target, when, app = access.user, plan["target"], plan["when"], plan["app"]
    graduate = plan["degree"].graduate
    if plan["address"]:
        kind = Address.Kind.WORK if plan["method"] == "WORK" else Address.Kind.HOME
        Address.objects.update_or_create(graduate=graduate, kind=kind, defaults=_resolved(plan["address"]))
    if app is None:
        if target == S.IN_REVIEW:
            services.save_draft(graduate, plan["degree"], plan["method"])
            return
        # Geçmiş kayıt: eski sistemde basılmış kart. Mezuna eski tarihli ileti gitmez.
        app = CardApplication.objects.create(
            graduate=graduate, degree=plan["degree"], delivery_method=plan["method"], status=S.PRINTED, imported=True,
            applied_at=when, printed_at=when, status_changed_at=when,
        )
        app.events.create(to_status=S.PRINTED, at=when, actor=actor, detail="Excel ile aktarıldı")
        services.sync_work(app)
        if target != S.PRINTED:
            dispatch(app.pk, actor, notify=False, at=when)
        if target == S.DELIVERED:
            deliver(app.pk, actor, notify=False, at=when)
        return
    app = services.lock(app.pk)
    if plan["method"] and app.status in services.BEFORE_DISPATCH and app.delivery_method != plan["method"]:
        app.delivery_method = DeliveryMethod(plan["method"])
        app.save(update_fields=["delivery_method"])
    for step in plan["path"]:
        # Aradaki adımlar geçmişe yazılır, mezuna yalnızca son durum bildirilir.
        last = step == target
        if step in (S.SHIPPED, S.READY_FOR_PICKUP):
            dispatch(app.pk, actor, notify=last)
        elif step == S.DELIVERED:
            deliver(app.pk, actor, notify=last)
        elif step == S.RETURNED:
            register_return(app.pk, actor, "NOT_FOUND", notify=last)
        else:
            services.move(services.lock(app.pk), step, actor, "Excel ile", last)


def _resolved(data):
    province = resolve_province(data["province"])
    return {**data, "province": province, "district": resolve_district(province, data["district"])}


def apply_import(import_id, access):
    """Önizlenen dosyayı bir kez uygular. Bu arada değişen satırlar hata olarak kaydedilir."""
    if not CardImport.objects.filter(pk=import_id, created_by=access.user, applied_at=None).update(
        applied_at=timezone.now()
    ):
        raise RuleError("Bu dosya daha önce uygulanmış.")
    batch = CardImport.objects.get(pk=import_id)
    for row in batch.rows:
        if row["error"]:
            continue
        try:
            _apply(row, access)
        except RuleError as exc:
            row["error"] = str(exc)
    batch.save(update_fields=["rows"])
    return batch


def template_workbook():
    book = Workbook()
    sheet = book.active
    sheet.title = "Kayıtlar"
    sheet.append(COLUMNS)
    for cell in sheet[1]:
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="DFF0EB")
    for letter, width in zip("ABCDEFGHIJ", (16, 18, 16, 14, 16, 40, 24, 22, 16, 14), strict=True):
        sheet.column_dimensions[letter].width = width
    for row in range(2, 501):
        for letter in "AIJ":
            sheet[f"{letter}{row}"].number_format = "@"
    for letter, options in (("B", [Status(s).label for s in IMPORT_STATUSES]), ("C", DELIVERY_LABELS)):
        rule = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
        sheet.add_data_validation(rule)
        rule.add(f"{letter}2:{letter}2001")
    sheet.freeze_panes = "A2"
    info = book.create_sheet("Açıklama")
    for line in (
        ("Sütun", "Açıklama"),
        ("ogrenci_no", "Zorunlu. Kayıt bu numarayla bulunur, bulunamayan satır listelenir."),
        ("durum", "Zorunlu. Listeden seçin. Tanınmayan durum hata olarak gösterilir."),
        ("teslimat_tipi", "Yeni kayıtta zorunlu: Şehir içi, Şehir dışı, İş yeri, Elden teslim."),
        ("il, ilce, adres", "Boş bırakılırsa mezunun kayıtlı adresi kullanılır."),
        ("kurum, alici, telefon", "İş yeri tesliminde zorunlu."),
        ("tarih", "İsteğe bağlı, gg.aa.yyyy. Yalnızca eski sistemden gelen yeni kayıtta kullanılır."),
    ):
        info.append(line)
    info.column_dimensions["A"].width, info.column_dimensions["B"].width = 24, 90
    return book
