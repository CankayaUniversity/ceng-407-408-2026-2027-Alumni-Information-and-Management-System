"""Tek kural: önce yetki, sonra süzgeç. Ekran, toplam ve dosya aynı sorgudan üretilir."""
from dataclasses import asdict, dataclass
from datetime import date

from django.core.exceptions import PermissionDenied
from django.db.models import F, Q
from django.utils import timezone

from accounts.models import Role
from cards.models import CardApplication, PhotoVersion, ReviewDecision, Status
from graduates.models import Degree
from shipping.models import Shipment, ShipmentClass


@dataclass
class Filters:
    start: date | None = None
    end: date | None = None
    faculty: int | None = None
    department: int | None = None
    status: str = ""
    delivery: str = ""
    # Göstergeye özgü alt küme: approved, rejected, printed, LOCAL, NONLOCAL, PICKUP
    only: str = ""

    def as_json(self):
        return {k: v.isoformat() if isinstance(v, date) else v for k, v in asdict(self).items()}

    @classmethod
    def from_json(cls, data):
        data = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        for name in ("start", "end"):
            if data.get(name):
                data[name] = date.fromisoformat(data[name])
        return cls(**data)

    def query(self):
        return {k: v for k, v in self.as_json().items() if v}


def check_filters(access, f):
    """Yetki dışı fakülte veya bölüm açıkça istenirse veri döndürmeden reddeder."""
    allowed = access.departments()
    if f.department and not allowed.filter(pk=f.department).exists():
        raise PermissionDenied
    if f.faculty and not allowed.filter(faculty_id=f.faculty).exists():
        raise PermissionDenied


def _between(field, f):
    q = Q()
    if f.start:
        q &= Q(**{f"{field}__gte": f.start})
    if f.end:
        q &= Q(**{f"{field}__lte": f.end})
    return q


def _units(prefix, f):
    q = Q()
    if f.faculty:
        q &= Q(**{f"{prefix}department__faculty_id": f.faculty})
    if f.department:
        q &= Q(**{f"{prefix}department_id": f.department})
    return q


def _card(prefix, f):
    q = Q()
    if f.status:
        q &= Q(**{f"{prefix}status": f.status})
    if f.delivery:
        q &= Q(**{f"{prefix}delivery_method": f.delivery})
    return q


def applications(access, f):
    qs = (
        CardApplication.objects.filter(access.scope("degree__"))
        .exclude(status=Status.DRAFT)
        .filter(_between("applied_at__date", f), _units("degree__", f), _card("", f))
        .select_related("graduate", "degree__department__faculty", "current_photo")
    )
    if f.only == "printed":
        qs = qs.filter(printed_at__isnull=False)
    return qs.order_by("applied_at", "id")


def decisions(access, f):
    """Kararlar, başvurunun tarihine göre süzülür."""
    qs = (
        ReviewDecision.objects.filter(access.scope("photo__application__degree__"))
        .filter(
            _between("photo__application__applied_at__date", f),
            _units("photo__application__degree__", f),
            _card("photo__application__", f),
        )
        .select_related("photo__application__graduate", "photo__application__degree__department__faculty", "reason")
    )
    if f.only in ("approved", "rejected"):
        qs = qs.filter(approved=f.only == "approved")
    return qs.order_by("decided_at", "id")


def shipments(access, f):
    """Her gönderim, kendi çıkış tarihinde sayılır."""
    qs = (
        Shipment.objects.filter(access.scope("application__degree__"))
        .filter(_between("dispatched_at__date", f), _units("application__degree__", f), _card("application__", f))
        .select_related("application__graduate", "application__degree__department__faculty")
    )
    if f.only in ShipmentClass.values:
        qs = qs.filter(shipment_class=f.only)
    return qs.order_by("dispatched_at", "id")


def returns(access, f):
    return shipments(access, f).filter(returned_at__isnull=False)


def degrees(access, f):
    """Mezuniyet raporu. Yetki kişiye değil, her diplomaya ayrı uygulanır."""
    qs = (
        Degree.objects.filter(access.scope())
        .filter(_between("graduation_date", f), _units("", f))
        .filter(graduate__academic_status="GRADUATED")
        .select_related("graduate__contact", "department__faculty")
    )
    if f.status or f.delivery:
        qs = qs.filter(pk__in=CardApplication.objects.filter(_card("", f)).values("degree_id"))
    return qs.order_by("graduation_date", "id")


def cargo(access, f):
    """Basılmış ve kargoya verilmeyi bekleyen kartlar."""
    return (
        CardApplication.objects.filter(access.scope("degree__"), status=Status.PRINTED)
        .exclude(delivery_method="PICKUP")
        .filter(_between("printed_at__date", f), _units("degree__", f))
        .select_related("graduate__contact", "degree__department__faculty")
        .prefetch_related("graduate__addresses")
        .order_by("printed_at", "id")
    )


def approved_photos(access, f):
    """Onaylı güncel fotoğraflar. Reddedilen veya eski sürüm pakete girmez."""
    return (
        PhotoVersion.objects.filter(access.scope("application__degree__"))
        .filter(decision__approved=True, application__current_photo=F("pk"))
        .filter(_between("decision__decided_at__date", f), _units("application__degree__", f))
        .select_related("application__degree", "decision")
        .order_by("decision__decided_at", "id")
    )


DATASETS = {
    "applications": applications, "decisions": decisions, "shipments": shipments, "returns": returns,
    "degrees": degrees, "cargo": cargo, "photos": approved_photos,
}
_REPORTS = {"applications", "decisions", "shipments", "returns", "degrees"}
ALLOWED_KINDS = {Role.MANAGER: _REPORTS, Role.COORDINATOR: _REPORTS, Role.CARD: {"cargo", "photos"}}


def dataset(kind, access, f):
    if access.role is None or kind not in ALLOWED_KINDS[access.role]:
        raise PermissionDenied
    check_filters(access, f)
    return DATASETS[kind](access, f)


# --- Sütunlar ---


def _day(value):
    if value is None:
        return None
    return timezone.localtime(value).date() if hasattr(value, "hour") else value


def _base(degree):
    return [
        ("Öğrenci no", degree.student_number), ("Ad soyad", degree.graduate.full_name),
        ("Fakülte", degree.department.faculty.name), ("Bölüm", degree.department.name),
    ]


def _application_row(a, access):
    return [
        ("Başvuru", a.pk), *_base(a.degree), ("Başvuru tarihi", _day(a.applied_at)), ("Durum", a.get_status_display()),
        ("Teslimat", a.get_delivery_method_display()), ("Basım tarihi", _day(a.printed_at)),
        ("Fotoğraf sürümü", a.current_photo.number if a.current_photo else None),
    ]


def _decision_row(d, access):
    a = d.photo.application
    return [
        ("Başvuru", a.pk), *_base(a.degree), ("Başvuru tarihi", _day(a.applied_at)), ("Fotoğraf sürümü", d.photo.number),
        ("Karar", "Onay" if d.approved else "Ret"), ("Gerekçe", d.reason.text if d.reason else ""),
        ("Karar tarihi", _day(d.decided_at)),
    ]


def _shipment_row(s, access):
    return [
        ("Başvuru", s.application_id), *_base(s.application.degree), ("Gönderim no", s.number),
        ("Gönderim tarihi", _day(s.dispatched_at)), ("Sınıf", s.get_shipment_class_display()), ("İl", s.province),
        ("İlçe", s.district), ("Teslimat", s.application.get_delivery_method_display()), ("Ücret", s.get_fee_display()),
        ("Teslim tarihi", _day(s.delivered_at)), ("İade tarihi", _day(s.returned_at)),
        ("İade nedeni", s.get_return_reason_display()),
    ]


def _degree_row(d, access):
    row = [
        *_base(d), ("Düzey", d.get_degree_level_display()), ("Mezuniyet tarihi", d.graduation_date),
        ("Mezuniyet yılı", d.graduation_date.year), ("Kişi", d.graduate.obs_person_id),
    ]
    # İletişim bilgisi yalnızca mezun birimi yöneticisinin dosyasında yer alır.
    if access.is_manager:
        contact = getattr(d.graduate, "contact", None)
        row += [("E-posta", contact.email if contact else ""), ("Telefon", contact.phone if contact else "")]
    return row


def _cargo_row(a, access):
    from shipping.services import classify, first_fee

    address, contact, cls = a.delivery_address, getattr(a.graduate, "contact", None), classify(a)
    fee = first_fee(a)
    return [
        ("Başvuru", a.pk), ("Alıcı", (address.recipient if address else "") or a.graduate.full_name),
        ("Kurum", address.employer if address and address.kind == "WORK" else ""),
        ("Telefon", (address.phone if address else "") or (contact.phone if contact else "")),
        ("Adres", address.line if address else ""), ("İlçe", address.district if address else ""),
        ("İl", address.province if address else ""), ("Şehir içi", "X" if cls == "LOCAL" else ""),
        ("Şehir dışı", "X" if cls == "NONLOCAL" else ""), ("Ücret", fee.label if fee else ""), ("Adres kontrolü", "" if cls else "Gerekli"),
    ]


ROWS = {
    "applications": _application_row, "decisions": _decision_row, "shipments": _shipment_row, "returns": _shipment_row,
    "degrees": _degree_row, "cargo": _cargo_row,
}


def table(kind, access, records):
    """Başlık ve satırlar. Ekrandaki tablo da dosya da bunu kullanır."""
    rows = [ROWS[kind](r, access) for r in records]
    return [name for name, _ in rows[0]] if rows else [], [[value for _, value in row] for row in rows]
