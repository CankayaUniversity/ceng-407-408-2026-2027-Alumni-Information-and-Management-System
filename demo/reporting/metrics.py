"""Analiz panelinin göstergeleri. Sayılar, dosyayı üreten sorgulardan gelir."""
from collections import Counter
from dataclasses import replace

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F
from django.db.models.functions import TruncMonth, TruncYear

from cards.models import Status

from .datasets import applications, decisions, degrees, returns, shipments


def _bars(pairs):
    pairs = [(str(k), v) for k, v in pairs if v]
    top = max((v for _, v in pairs), default=1)
    return [{"label": k, "value": v, "pct": round(v / top * 100, 1)} for k, v in pairs]


def _grouped(qs, field, limit=None):
    pairs = list(qs.order_by().values_list(field).annotate(n=Count("pk")).order_by("-n", field))
    return _bars(pairs[:limit] if limit else pairs)


def dashboard(access, f):
    base = replace(f, only="")
    apps, ships = applications(access, base), shipments(access, base)
    verdicts, grads = decisions(access, base), degrees(access, base)
    by_class = Counter(ships.order_by().values_list("shipment_class", flat=True))
    approved, rejected = verdicts.filter(approved=True).count(), verdicts.filter(approved=False).count()
    average = apps.filter(printed_at__isnull=False, imported=False).aggregate(
        v=Avg(ExpressionWrapper(F("printed_at") - F("applied_at"), output_field=DurationField()))
    )["v"]
    statuses = Counter(apps.order_by().values_list("status", flat=True))
    months = list(
        apps.order_by().annotate(m=TruncMonth("applied_at")).values_list("m").annotate(n=Count("pk")).order_by("m")
    )
    years = {}
    for name, qs, field in (("apps", apps, "applied_at"), ("ships", ships, "dispatched_at"), ("grads", grads, "graduation_date")):
        for year, n in qs.order_by().annotate(y=TruncYear(field)).values_list("y").annotate(n=Count("pk")):
            years.setdefault(year.year, {"apps": 0, "ships": 0, "grads": 0})[name] = n
    top = max((n for _, n in months), default=1)
    return {
        "tiles": [
            ("Başvuru", apps.count(), "applications", ""),
            ("Onay", approved, "decisions", "approved"),
            ("Ret", rejected, "decisions", "rejected"),
            ("Basılan kart", apps.filter(printed_at__isnull=False).count(), "applications", "printed"),
            ("Şehir içi gönderim", by_class["LOCAL"], "shipments", "LOCAL"),
            ("Şehir dışı gönderim", by_class["NONLOCAL"], "shipments", "NONLOCAL"),
            ("Elden teslim", by_class["PICKUP"], "shipments", "PICKUP"),
            ("İade", returns(access, base).count(), "returns", ""),
            ("Mezun (kişi)", grads.order_by().values("graduate_id").distinct().count(), "degrees", ""),
            ("Mezuniyet (diploma)", grads.count(), "degrees", ""),
        ],
        "average_days": round(average.total_seconds() / 86400, 1) if average is not None else None,
        "reject_rate": round(rejected / (approved + rejected) * 100) if approved + rejected else None,
        "statuses": _bars([(Status(s).label, statuses[s]) for s in Status.values]),
        "reasons": _grouped(verdicts.filter(approved=False), "reason__text"),
        "faculties": _grouped(apps, "degree__department__faculty__name"),
        "departments": _grouped(apps, "degree__department__name", 10),
        "provinces": _grouped(ships.filter(shipment_class="NONLOCAL"), "province", 6),
        "months": [{"label": m.strftime("%m.%Y"), "value": n, "pct": round(n / top * 100, 1)} for m, n in months],
        "years": sorted(years.items()),
    }
