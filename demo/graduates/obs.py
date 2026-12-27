"""OBS bağlantı katmanı ve aktarım kuralları (OBS veri sözleşmesi v0.1, bölüm 4)."""
import hashlib
import json
from datetime import date, datetime

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from .models import AcademicStatus, Degree, Department, Graduate, ObsBatch, ObsIssue


class ObsUnavailable(Exception):
    """OBS yanıt vermedi."""


class RecordRejected(Exception):
    """Kayıt sözleşmeye uymuyor. İleti kişisel veri içermez."""


class ObsAdapter:
    """OBS erişim yöntemi (API, görünüm veya dosya) belli olunca bu sınıf uygulanır."""

    def find_by_national_id(self, national_id):
        raise NotImplementedError

    def find_by_person_id(self, person_id):
        raise NotImplementedError

    def find_candidates(self, national_id, birth_date, graduation_year):
        raise NotImplementedError

    def all_records(self):
        raise NotImplementedError


def get_obs_adapter():
    return import_string(settings.OBS_ADAPTER)()


def _text(source, field, required=True):
    value = source.get(field)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value.strip():
        raise RecordRejected(f"{field} eksik veya geçersiz")
    return value.strip()


def parse_record(record):
    """Kaydı kaydetmeden önce bütünüyle doğrular."""
    if not isinstance(record, dict):
        raise RecordRejected("kayıt biçimi geçersiz")
    person = {name: _text(record, name) for name in ("person_id", "full_name", "academic_status")}
    if person["academic_status"] not in AcademicStatus.values:
        raise RecordRejected("academic_status bilinmiyor")
    try:
        stamp = datetime.fromisoformat(_text(record, "source_updated_at").replace("Z", "+00:00"))
    except ValueError as exc:
        raise RecordRejected("source_updated_at geçersiz") from exc
    if stamp.tzinfo is None:
        raise RecordRejected("source_updated_at saat dilimi içermiyor")
    person["source_updated_at"] = stamp
    degrees = record.get("degrees")
    if not isinstance(degrees, list):
        raise RecordRejected("degrees listesi eksik")
    if person["academic_status"] == AcademicStatus.GRADUATED and not degrees:
        raise RecordRejected("mezun kaydında diploma yok")
    person["degrees"], seen = [], set()
    for item in degrees:
        if not isinstance(item, dict):
            raise RecordRejected("diploma biçimi geçersiz")
        degree = {n: _text(item, n) for n in ("degree_id", "degree_level", "faculty_code", "department_code")}
        degree["student_number"] = _text(item, "student_number", required=False)
        if degree["degree_id"] in seen:
            raise RecordRejected("degree_id yineleniyor")
        seen.add(degree["degree_id"])
        if degree["degree_level"] not in Degree.Level.values:
            raise RecordRejected("degree_level bilinmiyor")
        try:
            degree["graduation_date"] = date.fromisoformat(_text(item, "graduation_date"))
        except ValueError as exc:
            raise RecordRejected("graduation_date geçersiz") from exc
        person["degrees"].append(degree)
    return person


def _content_hash(person):
    content = {k: v for k, v in person.items() if k != "source_updated_at"}
    content["degrees"] = sorted(content["degrees"], key=lambda d: d["degree_id"])
    return hashlib.sha256(json.dumps(content, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


@transaction.atomic
def import_person(person):
    """Doğrulanmış kişiyi yazar. Dönen değer: inserted, updated, unchanged, ignored veya conflict."""
    units = {
        d.code: d
        for d in Department.objects.select_related("faculty").filter(
            code__in=[x["department_code"] for x in person["degrees"]]
        )
    }
    for item in person["degrees"]:
        unit = units.get(item["department_code"])
        if unit is None:
            raise RecordRejected("department_code tanımlı değil")
        if unit.faculty.code != item["faculty_code"]:
            raise RecordRejected("bölüm belirtilen fakülteye bağlı değil")

    digest, stamp = _content_hash(person), person["source_updated_at"]
    fields = {
        "full_name": person["full_name"],
        "academic_status": person["academic_status"],
        "source_updated_at": stamp,
        "source_hash": digest,
    }
    graduate, created = Graduate.objects.select_for_update().get_or_create(
        obs_person_id=person["person_id"], defaults=fields
    )
    if not created:
        if stamp < graduate.source_updated_at:
            return "ignored"
        if digest == graduate.source_hash:
            if stamp > graduate.source_updated_at:
                graduate.source_updated_at = stamp
                graduate.save(update_fields=["source_updated_at"])
            return "unchanged"
        if stamp == graduate.source_updated_at:
            return "conflict"
        for name, value in fields.items():
            setattr(graduate, name, value)
        graduate.save()
    # Listede olmayan diploma silinmez. Eksik satır silme anlamına gelmez.
    for item in person["degrees"]:
        Degree.objects.update_or_create(
            graduate=graduate,
            obs_degree_id=item["degree_id"],
            defaults={
                "student_number": item["student_number"],
                "degree_level": item["degree_level"],
                "department": units[item["department_code"]],
                "graduation_date": item["graduation_date"],
            },
        )
    return "inserted" if created else "updated"


def run_import(adapter=None):
    adapter = adapter or get_obs_adapter()
    batch = ObsBatch.objects.create()
    counts = dict.fromkeys(("inserted", "updated", "unchanged", "ignored", "rejected"), 0)
    try:
        for row, record in enumerate(adapter.all_records(), 1):
            try:
                result = import_person(parse_record(record))
                if result == "conflict":
                    raise RecordRejected("aynı zaman damgasıyla farklı değerler geldi")
                counts[result] += 1
            except RecordRejected as exc:
                counts["rejected"] += 1
                ObsIssue.objects.create(batch=batch, row=row, reason=str(exc)[:200])
        batch.status = ObsBatch.Status.DONE
    except ObsUnavailable:
        batch.status = ObsBatch.Status.INTERRUPTED
    for name, value in counts.items():
        setattr(batch, name, value)
    batch.finished_at = timezone.now()
    batch.save()
    return batch


def last_successful_sync():
    batch = ObsBatch.objects.filter(status=ObsBatch.Status.DONE).first()
    return batch.finished_at if batch else None
