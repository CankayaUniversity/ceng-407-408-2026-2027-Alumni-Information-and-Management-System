"""Kart ve gönderim personelinin ekranları."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts import audit
from accounts.access import staff_required
from accounts.forms import AddressForm
from accounts.models import Role, User
from config.context import queue_counts
from config.errors import RuleError
from graduates.models import Address
from shipping import services as shipping
from shipping.geo import provinces
from shipping.models import RESHIP_FEES, ReturnReason

from . import imports, services
from .models import CardApplication, CardImport, ManualTask, RejectionReason, Status, WorkItem, WorkKind

card_staff = staff_required(Role.CARD)


def scoped(access):
    return CardApplication.objects.filter(access.scope("degree__"))


def back(request, default):
    target = request.POST.get("don", "")
    return redirect(target if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}) else default)


def office(request):
    if request.staff is None:
        return redirect("giris")
    if request.staff.role is None:
        return render(request, "ofis/atama_yok.html", status=403)
    return redirect("kuyruk" if request.staff.is_card else "rapor")


def colleagues(access):
    return User.objects.filter(assignments__in=_card_assignments()).distinct()


def _card_assignments():
    from accounts.models import Assignment

    return Assignment.objects.current().filter(role=Role.CARD)


@card_staff
def queue(request):
    counts = queue_counts(request.staff)
    kinds = [(k, label, counts.get(k, 0)) for k, label in WorkKind.choices]
    kind = request.GET.get("tur") or next((k for k, _, n in kinds if n), WorkKind.REVIEW)
    if kind not in WorkKind.values:
        raise Http404
    mine = request.GET.get("benim") == "1"
    items = (
        WorkItem.objects.filter(request.staff.scope("application__degree__"), closed_at=None, kind=kind)
        .select_related(
            "application__graduate", "application__degree__department", "application__current_photo", "assignee"
        )
        .prefetch_related("application__graduate__addresses")
    )
    if mine:
        items = items.filter(assignee=request.user)
    page = Paginator(items, 50).get_page(request.GET.get("sayfa"))
    for item in page:
        item.sorun = shipping.address_problem(item.application) if kind == WorkKind.ADDRESS else None
        item.sinif = shipping.classify(item.application) if kind == WorkKind.SHIP else None
        item.ucret = shipping.first_fee(item.application) if kind == WorkKind.SHIP else None
    return render(request, "ofis/kuyruk.html", {
        "turler": kinds, "tur": kind, "tur_adi": WorkKind(kind).label, "sayfa": page, "benim": mine,
        "isler": ManualTask.objects.filter(Q(done_at=None) | Q(done_at__date=timezone.localdate())).select_related(
            "assignee", "created_by"
        ),
        "calisanlar": colleagues(request.staff), "simdi_url": request.get_full_path(),
    })


@card_staff
@require_POST
def assign(request, pk):
    item = get_object_or_404(WorkItem.objects.filter(request.staff.scope("application__degree__"), closed_at=None), pk=pk)
    person = request.POST.get("kisi")
    item.assignee = get_object_or_404(colleagues(request.staff), pk=person) if person else None
    item.save(update_fields=["assignee"])
    return back(request, "kuyruk")


@card_staff
@require_POST
def manual_task(request):
    if pk := request.POST.get("bitir"):
        ManualTask.objects.filter(pk=pk, done_at=None).update(done_at=timezone.now())
    elif text := request.POST.get("is", "").strip():
        person = request.POST.get("kisi")
        ManualTask.objects.create(
            text=text[:200], created_by=request.user,
            assignee=get_object_or_404(colleagues(request.staff), pk=person) if person else None,
        )
    return back(request, "kuyruk")


BULK = {
    "onayla": lambda pk, r: services.decide(pk, r.user, approved=True),
    "basima-al": lambda pk, r: services.start_printing(pk, r.user),
    "basildi": lambda pk, r: services.mark_printed(pk, r.user),
    "gonder": lambda pk, r: shipping.dispatch(pk, r.user, r.POST.get("ucret", "")),
    "teslim": lambda pk, r: shipping.deliver(pk, r.user),
}


@card_staff
@require_POST
def bulk(request):
    """Seçilen kayıtlara tek tek uygular. Bir kaydın hatası diğerlerini durdurmaz."""
    action = request.POST.get("islem")
    if action not in BULK:
        raise Http404
    chosen = [int(v) for v in request.POST.getlist("secim") if v.isdigit()]
    if not chosen:
        raise RuleError("Önce kayıt seçin.")
    lookup = "current_photo__in" if action == "onayla" else "pk__in"
    field = "current_photo_id" if action == "onayla" else "pk"
    allowed = dict(scoped(request.staff).filter(**{lookup: chosen}).values_list(field, "graduate__full_name"))
    done, failed = 0, []
    for pk in chosen:
        if pk not in allowed:
            failed.append("Bir kayıt bu arada değişti veya yetkiniz dışında")
            continue
        try:
            BULK[action](pk, request)
            done += 1
        except RuleError as exc:
            failed.append(f"{allowed[pk]}: {exc}")
    audit.record(request.user, f"bulk.{action}", f"{done}/{len(chosen)}")
    if done:
        messages.success(request, f"{done} kayıt işlendi.")
    if failed:
        rest = f" ve {len(failed) - 5} kayıt daha" if len(failed) > 5 else ""
        messages.error(request, f"{len(failed)} kayıt işlenemedi. " + "; ".join(failed[:5]) + rest)
    return back(request, "kuyruk")


@card_staff
def applications(request):
    rows = scoped(request.staff).select_related("graduate", "degree__department", "current_photo")
    text, status = request.GET.get("ara", "").strip(), request.GET.get("durum", "")
    if text:
        match = Q(graduate__full_name__icontains=text) | Q(degree__student_number__startswith=text)
        rows = rows.filter(match | Q(pk=int(text)) if text.isdigit() and len(text) < 10 else match)
    if status in Status.values:
        rows = rows.filter(status=status)
    return render(request, "ofis/basvurular.html", {
        "sayfa": Paginator(rows, 50).get_page(request.GET.get("sayfa")), "ara": text, "durum": status,
        "durumlar": Status.choices, "simdi_url": request.get_full_path(),
    })


@card_staff
def application(request, pk):
    app = get_object_or_404(
        scoped(request.staff).select_related("graduate__contact", "degree__department__faculty", "current_photo")
        .prefetch_related("graduate__addresses"), pk=pk,
    )
    kind = Address.Kind.WORK if app.delivery_method == "WORK" else Address.Kind.HOME
    form = AddressForm(
        request.POST if request.POST.get("islem") == "adres" else None, instance=app.delivery_address, kind=kind,
        prefix="adres",
    ) if app.is_cargo and app.status not in ("SHIPPED", "DELIVERED") else None
    if request.method == "POST":
        action = request.POST.get("islem")
        if action != "adres":
            return _act(request, app, action)
        if form and form.is_valid():
            shipping.save_address(app.graduate, kind, **form.cleaned_data)
            audit.record(request.user, "address.update", f"application:{app.pk}")
            messages.success(request, "Adres güncellendi.")
            return redirect("basvuru", pk=app.pk)
    decision = app.current_photo.decision_or_none if app.current_photo else None
    return render(request, "ofis/basvuru.html", {
        "app": app, "karar_bekliyor": app.status in services.REVIEWABLE, "karar": decision,
        "fotolar": app.photos.select_related("decision__reason", "decision__reviewer"),
        "olaylar": app.events.select_related("actor"), "gonderimler": app.shipments.all(),
        "gerekceler": RejectionReason.objects.filter(active=True), "adres_form": form, "adres": app.delivery_address,
        "adres_sorunu": shipping.address_problem(app), "sinif": shipping.classify(app), "ilk_ucret": shipping.first_fee(app), "iller": provinces(),
        "ucretler": RESHIP_FEES, "iade_nedenleri": ReturnReason.choices,
        "sira": _review_queue(request).exclude(application=app).count() if app.status in services.REVIEWABLE else 0,
    })


def _review_queue(request):
    return WorkItem.objects.filter(
        request.staff.scope("application__degree__"), closed_at=None, kind__in=(WorkKind.REVIEW, WorkKind.RESUBMITTED)
    )


def _act(request, app, action):
    user, post = request.user, request.POST
    if action in ("onayla", "reddet"):
        photo_id = post.get("foto", "")
        if not photo_id.isdigit() or not app.photos.filter(pk=photo_id).exists():
            raise Http404
        reason = RejectionReason.objects.filter(pk=post.get("gerekce") or None, active=True).first()
        services.decide(int(photo_id), user, action == "onayla", reason, post.get("not", "").strip())
        messages.success(request, "Başvuru onaylandı." if action == "onayla" else "Fotoğraf reddedildi, mezuna bildirildi.")
        # Karardan sonra sıradaki başvuru açılır.
        following = _review_queue(request).first()
        return redirect("basvuru", pk=following.application_id) if following else redirect("kuyruk")
    if action == "basima-al":
        services.start_printing(app.pk, user)
    elif action == "basildi":
        services.mark_printed(app.pk, user)
    elif action == "gonder":
        shipping.dispatch(app.pk, user, post.get("ucret", ""), post.get("takip", ""))
    elif action == "okuldan-teslim":
        shipping.hold_for_pickup(app.pk, user)
    elif action == "teslim":
        shipping.deliver(app.pk, user)
    elif action == "iade":
        shipping.register_return(app.pk, user, post.get("neden", ""))
    else:
        raise Http404
    messages.success(request, "Kaydedildi.")
    return redirect("basvuru", pk=app.pk)


# --- Excel ile içe aktarma ---

importers = staff_required(Role.CARD, Role.MANAGER)


@importers
def import_page(request):
    if request.method == "POST":
        if not request.FILES.get("dosya"):
            raise RuleError("Dosya seçin.")
        batch = imports.preview(request.FILES["dosya"], request.staff)
        return redirect("ice-aktar-onizle", pk=batch.pk)
    return render(request, "ofis/ice_aktar.html", {"gecmis": CardImport.objects.filter(created_by=request.user)[:10]})


@importers
def import_template(request):
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="kart-aktarim-sablonu.xlsx"'
    imports.template_workbook().save(response)
    return response


@importers
def import_preview(request, pk):
    batch = get_object_or_404(CardImport, pk=pk, created_by=request.user)
    if request.method == "POST":
        batch = imports.apply_import(batch.pk, request.staff)
        audit.record(request.user, "import.apply", f"{batch.pk}:{len(batch.ok_rows)}/{len(batch.rows)}")
        messages.success(request, f"{len(batch.ok_rows)} satır aktarıldı, {len(batch.error_rows)} satır aktarılmadı.")
        return redirect("ice-aktar-onizle", pk=pk)
    return render(request, "ofis/ice_aktar_onizle.html", {"dosya": batch})


