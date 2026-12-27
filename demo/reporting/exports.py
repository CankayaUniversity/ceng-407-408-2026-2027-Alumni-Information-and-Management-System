"""Dosya üretimi ve indirme yetkisi."""
import csv
import hashlib
import io
import logging
import zipfile
from datetime import date

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill

from accounts import audit
from accounts.access import StaffAccess
from cards.models import CardApplication

from .datasets import ALLOWED_KINDS, Filters, dataset, table
from .models import ExportJob

log = logging.getLogger("mezun.dosya")
FORMATS = {"xlsx", "csv"}


def _safe(value):
    """Formül olarak çalışabilecek metni etkisizleştirir."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(header, rows):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([v.strftime("%d.%m.%Y") if isinstance(v, date) else "" if v is None else _safe(v) for v in row])
    return out.getvalue().encode("utf-8-sig")


def to_xlsx(header, rows, title="Rapor"):
    book = Workbook(write_only=True)
    sheet = book.create_sheet(title[:31])
    sheet.freeze_panes = "A2"
    for i, name in enumerate(header):
        sheet.column_dimensions[chr(65 + i)].width = max(12, min(38, len(name) + 8))
    head = []
    for name in header:
        cell = WriteOnlyCell(sheet, name)
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="DFF0EB")
        head.append(cell)
    sheet.append(head)
    for row in rows:
        cells = []
        for value in row:
            cell = WriteOnlyCell(sheet, value)
            if isinstance(value, date):
                cell.number_format = "dd.mm.yyyy"
            elif isinstance(value, str):
                cell.data_type = "s"
            cells.append(cell)
        sheet.append(cells)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def photo_name(photo):
    app = photo.application
    return f"{app.degree.student_number or f'B{app.pk}'}_v{photo.number}.jpg"


def build_photo_zip(records):
    """Seçilen her kayıt ya pakete girer ya da nedeniyle eksik listesine yazılır."""
    out, missing, manifest, used = io.BytesIO(), [], [], set()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        for photo in records:
            name, reason = photo_name(photo), ""
            if name in used:
                name = f"B{photo.application_id}_{name}"
            used.add(name)
            try:
                with photo.file.open("rb") as handle:
                    data = handle.read()
                if hashlib.sha256(data).hexdigest() != photo.sha256:
                    reason = "Dosya değişmiş veya bozuk"
            except OSError:
                reason = "Dosya bulunamadı"
            if reason:
                missing.append({"id": name.rsplit("_v", 1)[0], "surum": photo.number, "neden": reason})
            else:
                archive.writestr(name, data)
            manifest.append([
                photo.application_id, photo.application.degree.student_number, photo.number, "" if reason else name,
                "Eksik" if reason else "Eklendi", reason, photo.sha256,
            ])
        header = ["basvuru", "ogrenci_no", "surum", "dosya", "sonuc", "neden", "sha256"]
        archive.writestr("manifest.csv", to_csv(header, manifest))
    return out.getvalue(), missing


# --- İşler ---


def create_export(access, kind, fmt, filters):
    fmt = "zip" if kind == "photos" else fmt
    if kind != "photos" and fmt not in FORMATS:
        raise PermissionDenied
    ids = list(dataset(kind, access, filters).values_list("pk", flat=True))
    job = ExportJob.objects.create(
        kind=kind, fmt=fmt, requester=access.user, role=access.role, filters=filters.as_json(), record_ids=ids
    )
    audit.record(access.user, "export.create", f"{kind}:{job.pk}:{len(ids)}")
    if len(ids) <= (settings.EXPORT_SYNC_LIMIT if kind != "photos" else 200):
        build(job)
    return job


def allowed_records(job):
    """Sabitlenen kayıtları şimdiki yetkiyle okur. Bir kayıt bile yetki dışıysa None döner."""
    access = StaffAccess(job.requester, job.role)
    if access.role != job.role or job.kind not in ALLOWED_KINDS[access.role]:
        return None, None
    if job.kind == "cargo":
        # Kart bu arada kargoya verilmiş olabilir. Seçim yine de değişmez.
        source = CardApplication.objects.filter(access.scope("degree__")).select_related(
            "graduate__contact", "degree__department__faculty"
        ).prefetch_related("graduate__addresses")
    else:
        source = dataset(job.kind, access, Filters())
    found = {r.pk: r for r in source.filter(pk__in=job.record_ids)}
    if len(found) != len(job.record_ids):
        return None, None
    return access, [found[pk] for pk in job.record_ids]


def still_authorized(job):
    return allowed_records(job)[0]


def build(job):
    job.status, job.started_at = ExportJob.Status.RUNNING, timezone.now()
    job.save(update_fields=["status", "started_at"])
    try:
        access, records = allowed_records(job)
        if access is None:
            job.status = ExportJob.Status.BLOCKED
        else:
            if job.kind == "photos":
                data, job.missing = build_photo_zip(records)
                job.row_count = len(records) - len(job.missing)
            else:
                header, rows = table(job.kind, access, records)
                data = to_csv(header, rows) if job.fmt == "csv" else to_xlsx(header, rows, job.get_kind_display())
                job.row_count = len(rows)
            job.file.save(f"{job.kind}-{job.pk}.{job.fmt}", ContentFile(data), save=False)
            job.status = ExportJob.Status.DONE
    except Exception:
        log.exception("Dosya %s hazırlanamadı", job.pk)
        job.status = ExportJob.Status.FAILED
    job.finished_at = timezone.now()
    job.save()
    return job


def run_pending_exports(limit=5):
    done = 0
    skip = connection.features.has_select_for_update_skip_locked
    for _ in range(limit):
        with transaction.atomic():
            job = (
                ExportJob.objects.select_for_update(skip_locked=skip)
                .filter(status=ExportJob.Status.PENDING)
                .order_by("id")
                .first()
            )
            if job is None:
                break
            job.status = ExportJob.Status.RUNNING
            job.save(update_fields=["status"])
        build(job)
        done += 1
    return done
