"""Analiz paneli, raporlar ve dosyalar."""
from datetime import date, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts import audit
from accounts.access import staff_required
from accounts.models import Role
from cards.models import DeliveryMethod, Status
from config.errors import RuleError
from graduates.obs import last_successful_sync
from shipping.models import ShipmentClass
from shipping.services import classify, first_fee

from .datasets import Filters, dataset, table
from .exports import create_export, still_authorized
from .metrics import dashboard
from .models import ExportJob

reporters = staff_required(Role.MANAGER, Role.COORDINATOR)
card_staff = staff_required(Role.CARD)
KINDS = ["applications", "decisions", "shipments", "returns", "degrees"]
ONLY = {
    "applications": {"printed": "Basılan kartlar"},
    "decisions": {"approved": "Onaylananlar", "rejected": "Reddedilenler"},
    "shipments": dict(ShipmentClass.choices),
}


def parse_filters(data):
    def day(name):
        if not data.get(name):
            return None
        try:
            return date.fromisoformat(data[name])
        except ValueError as exc:
            raise RuleError("Tarih geçersiz.") from exc

    def number(name):
        value = data.get(name) or ""
        if value and not value.isdigit():
            raise RuleError("Süzgeç geçersiz.")
        return int(value) if value else None

    f = Filters(day("start"), day("end"), number("faculty"), number("department"), data.get("status", ""),
                data.get("delivery", ""), data.get("only", ""))
    if f.start and f.end and f.start > f.end:
        raise RuleError("Başlangıç tarihi bitişten sonra olamaz.")
    if f.status and f.status not in Status.values or f.delivery and f.delivery not in DeliveryMethod.values:
        raise RuleError("Süzgeç geçersiz.")
    return f


def presets(f):
    """Hazır tarih aralıkları. “Son 30 gün” bugün dahil tam 30 gündür."""
    today = timezone.localdate()
    ranges = [
        ("Son 30 gün", today - timedelta(days=29), today), ("Bu yıl", date(today.year, 1, 1), today),
        ("Geçen yıl", date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)), ("Tüm zamanlar", None, None),
    ]
    rest = {k: v for k, v in f.query().items() if k not in ("start", "end")}
    return [
        (label, urlencode(rest | ({"start": a, "end": b} if a else {})), (f.start, f.end) == (a, b))
        for label, a, b in ranges
    ]


def filter_context(request, f):
    departments = list(request.staff.departments())
    faculties = {d.faculty_id: d.faculty for d in departments}
    if f.faculty:
        departments = [d for d in departments if d.faculty_id == f.faculty]
    return {
        "f": f, "fakulteler": list(faculties.values()), "bolumler": departments, "durumlar": Status.choices[1:],
        "teslimatlar": DeliveryMethod.choices, "sorgu": urlencode(f.query()), "araliklar": presets(f),
        "obs_son": last_successful_sync(),
    }


@reporters
def dashboard_view(request):
    f = parse_filters(request.GET)
    f.only = ""
    dataset("applications", request.staff, f)  # Yetki dışı süzgeci sayı üretmeden reddeder.
    return render(request, "ofis/panel.html", {"p": dashboard(request.staff, f), **filter_context(request, f)})


@reporters
def report(request, kind="applications"):
    if kind not in KINDS:
        raise Http404
    f = parse_filters(request.GET)
    if f.only not in ONLY.get(kind, {}):
        f.only = ""
    rows = dataset(kind, request.staff, f)
    page = Paginator(rows, 50).get_page(request.GET.get("sayfa"))
    header, body = table(kind, request.staff, page.object_list)
    labels = dict(ExportJob.Kind.choices)
    return render(request, "ofis/rapor.html", {
        "tur": kind, "tur_adi": labels[kind], "turler": [(k, labels[k]) for k in KINDS], "sayfa": page,
        "basliklar": header, "satirlar": body, "alt_kume": ONLY.get(kind, {}).get(f.only, ""),
        "kisi": rows.order_by().values("graduate_id").distinct().count() if kind == "degrees" else None,
        "sorgusuz": urlencode({k: v for k, v in f.query().items() if k != "only"}), **filter_context(request, f),
    })


@staff_required()
@require_POST
def export(request, kind):
    if kind not in ExportJob.Kind.values:
        raise Http404
    job = create_export(request.staff, kind, request.POST.get("bicim", ""), parse_filters(request.POST))
    if job.status == ExportJob.Status.DONE and kind != "photos":
        return redirect("dosya-indir", pk=job.pk)
    if job.status == ExportJob.Status.PENDING:
        messages.info(request, "Dosya hazırlanıyor. Hazır olunca bu sayfadan indirebilirsiniz.")
    return redirect("dosyalar")


@staff_required()
def files(request):
    jobs = list(ExportJob.objects.filter(requester=request.user)[:30])
    return render(request, "ofis/dosyalar.html", {
        "dosyalar": jobs, "bekleyen": any(j.status in ("PENDING", "RUNNING") for j in jobs),
    })


@staff_required()
def download(request, pk):
    """Yetki, bağlantıya sahip olmaktan değil güncel atamadan gelir."""
    job = get_object_or_404(ExportJob, pk=pk, requester=request.user)
    if job.status != ExportJob.Status.DONE:
        raise Http404
    if still_authorized(job) is None:
        audit.record(request.user, "export.denied", f"{job.kind}:{job.pk}")
        raise PermissionDenied
    audit.record(request.user, "export.download", f"{job.kind}:{job.pk}")
    name = f"{job.get_kind_display().lower().replace(' ', '-')}-{job.created_at:%Y%m%d}-{job.pk}.{job.fmt}"
    return FileResponse(job.file.open("rb"), as_attachment=True, filename=name)


@card_staff
def cargo_page(request):
    f = Filters()
    rows = list(dataset("cargo", request.staff, f))
    for row in rows:
        row.sinif, row.ucret, row.adres = classify(row), first_fee(row), row.delivery_address
    ships = dataset_recent(request.staff)
    return render(request, "ofis/kargo.html", {"kartlar": rows, "gonderimler": ships})


def dataset_recent(access):
    from shipping.models import Shipment

    return (
        Shipment.objects.filter(access.scope("application__degree__"))
        .select_related("application__graduate").order_by("-dispatched_at")[:25]
    )


@card_staff
def photo_pack(request):
    f = parse_filters(request.GET)
    rows = dataset("photos", request.staff, f)
    return render(request, "ofis/foto_paketi.html", {
        "adet": rows.count(), "ornek": rows[:24], **filter_context(request, f),
    })
