"""Mezun portalı."""
from django.contrib import messages
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.access import graduate_required
from accounts.forms import AddressForm, ContactForm
from accounts.services import queue_email_verification, save_contact
from cards import services as cards
from cards.models import CardApplication, DeliveryMethod, PhotoVersion, Status
from catalogue.models import PortalSettings
from notifications.models import EmailJob
from shipping.geo import provinces
from shipping.models import FeeOption
from shipping.services import address_problem, is_local, save_address

from .models import Address


def current_application(graduate):
    return (
        CardApplication.objects.filter(graduate=graduate)
        .select_related("degree__department__faculty", "current_photo")
        .prefetch_related("graduate__addresses")
        .first()
    )


@graduate_required
def overview(request):
    app = current_application(request.graduate)
    return render(request, "portal/genel.html", {
        "app": app, "diplomalar": request.graduate.degrees.select_related("department__faculty"),
        "son_olay": app.events.last() if app else None, "ayar": PortalSettings.load(),
    })


@graduate_required
def contact(request):
    saved = getattr(request.graduate, "contact", None)
    first = not (saved and saved.is_complete)
    if request.method == "POST" and request.POST.get("islem") == "dogrula" and saved and saved.email:
        queue_email_verification(saved)
        messages.success(request, "Doğrulama iletisi yeniden gönderildi.")
        return redirect("iletisim")
    form = ContactForm(request.POST or None, initial={"phone": saved.phone, "email": saved.email} if saved else None)
    if request.method == "POST" and form.is_valid():
        save_contact(request.graduate, **form.cleaned_data)
        messages.success(request, "İletişim bilgileriniz kaydedildi.")
        return redirect("portal" if first else "iletisim")
    return render(request, "portal/iletisim.html", {"form": form, "kayit": saved, "ilk": first})


@graduate_required
def addresses(request):
    saved = {a.kind: a for a in request.graduate.addresses.all()}
    posted = request.POST.get("tur") if request.method == "POST" else None
    forms = {}
    for kind in Address.Kind.values:
        initial = {} if saved.get(kind) or kind == Address.Kind.HOME else {
            "recipient": request.graduate.full_name, "phone": request.graduate.contact.phone,
        }
        forms[kind] = AddressForm(
            request.POST if posted == kind else None, instance=saved.get(kind), kind=kind, initial=initial, prefix=kind,
        )
    if posted in forms and forms[posted].is_valid():
        save_address(request.graduate, posted, **forms[posted].cleaned_data)
        messages.success(request, "Adresiniz kaydedildi.")
        return redirect("kartim" if request.GET.get("don") == "kart" else "adresler")
    return render(request, "portal/adresler.html", {"ev": forms["HOME"], "is_yeri": forms["WORK"], "iller": provinces()})


def districts(request):
    return JsonResponse({"ilceler": provinces().get(request.GET.get("il", ""), [])})


@graduate_required
def my_card(request):
    app = current_application(request.graduate)
    degrees = list(request.graduate.degrees.select_related("department__faculty"))
    if request.method == "POST":
        action, upload = request.POST.get("islem"), request.FILES.get("foto")
        if action in ("gonder", "taslak"):
            degree = next((d for d in degrees if str(d.pk) == request.POST.get("diploma")), None)
            if degree is None:
                raise Http404
            method = request.POST.get("teslimat", "")
            if action == "gonder":
                cards.submit(request.graduate, degree, method, upload)
                messages.success(request, "Başvurunuz alındı.")
            else:
                cards.save_draft(request.graduate, degree, method)
                messages.success(request, "Taslak kaydedildi. Fotoğraf yükleyene kadar başvurunuz ofise ulaşmaz.")
        elif app and action == "yeni-foto":
            cards.resubmit(app.pk, upload)
            messages.success(request, "Yeni fotoğrafınız alındı.")
        elif app and action == "teslimat":
            cards.change_delivery(app.pk, request.POST.get("teslimat", ""))
            messages.success(request, "Teslimat tercihiniz kaydedildi.")
        return redirect("kartim")
    saved = {a.kind: a for a in request.graduate.addresses.all()}
    conf = PortalSettings.load()
    returned = bool(app and app.status == Status.RETURNED)

    def fee(address):
        if returned:
            return FeeOption.PAID.label
        return FeeOption.RECIPIENT.label if address and is_local(address.province) else ""

    methods = [
        (value, label, saved.get(value), fee(saved.get(value)) if value != "PICKUP" else None)
        for value, label in DeliveryMethod.choices
        if value != "PICKUP" or conf.pickup_enabled
    ]
    context = {"app": app, "diplomalar": degrees, "teslimatlar": methods, "sehir_ici": conf.local_province}
    if app and app.status != Status.DRAFT:
        context |= {
            "olaylar": app.events.all(), "fotolar": app.photos.select_related("decision__reason"),
            "gonderimler": app.shipments.all(), "adres_sorunu": address_problem(app),
            "karar": app.current_photo.decision_or_none if app.current_photo else None,
            "degisebilir": app.status in cards.BEFORE_DISPATCH, "adimlar": steps(app),
        }
        return render(request, "portal/kart_durum.html", context)
    return render(request, "portal/kart_basvuru.html", context)


def steps(app):
    """Başvurunun hangi aşamada olduğunu gösteren beş adım."""
    order = {
        "IN_REVIEW": 1, "CORRECTION": 1, "RESUBMITTED": 1, "READY_TO_PRINT": 2, "PRINTING": 2, "PRINTED": 3,
        "SHIPPED": 3, "READY_FOR_PICKUP": 3, "RETURNED": 3, "DELIVERED": 5,
    }[app.status]
    names = ["Başvuru", "Fotoğraf onayı", "Basım", "Gönderim" if app.is_cargo else "Teslime hazır", "Teslim"]
    return [{"ad": n, "hal": "tamam" if i < order else "simdi" if i == order else ""} for i, n in enumerate(names)]


@graduate_required
@require_POST
def decline(request):
    cards.decline_card(request.graduate, consent=request.POST.get("izin") == "1")
    messages.success(request, "Tercihiniz kaydedildi. İstediğiniz zaman yeniden başvurabilirsiniz.")
    return redirect("portal")


@graduate_required
def messages_view(request):
    jobs = EmailJob.objects.filter(graduate=request.graduate, private=False).exclude(status=EmailJob.Status.CANCELLED)
    return render(request, "portal/iletiler.html", {"iletiler": jobs[:50]})


def photo(request, pk):
    """Fotoğraf yalnızca sahibine ve kapsamı uyan kart personeline açılır."""
    rows = PhotoVersion.objects.all()
    if request.graduate:
        rows = rows.filter(application__graduate=request.graduate)
    elif request.staff and request.staff.is_card:
        rows = rows.filter(request.staff.scope("application__degree__"))
    else:
        raise Http404
    item = get_object_or_404(rows, pk=pk)
    try:
        return FileResponse(item.file.open("rb"), content_type="image/jpeg")
    except FileNotFoundError as exc:
        raise Http404 from exc
