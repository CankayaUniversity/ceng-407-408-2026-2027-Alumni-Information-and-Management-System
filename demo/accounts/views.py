import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_POST

from catalogue.models import PortalSettings
from config.errors import RuleError

from . import audit, services
from .forms import CodeForm, LookupForm, PhoneForm
from .identity import get_identity_provider
from .models import IdentityFlow, User


def client_key(request):
    return request.META.get("REMOTE_ADDR", "")


def home(request):
    return render(request, "public/anasayfa.html", {
        "ayar": PortalSettings.load(),
    })


def privacy(request):
    return render(request, "public/gizlilik.html")


def robots(request):
    lines = ["User-agent: *", "Allow: /$", "Allow: /giris/$", "Allow: /gizlilik/$", "Allow: /static/", "Disallow: /",
             f"Sitemap: {settings.SITE_URL}{reverse('sitemap')}"]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def sitemap(request):
    urls = "".join(f"<url><loc>{settings.SITE_URL}{reverse(n)}</loc></url>" for n in ("anasayfa", "giris", "gizlilik"))
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    return HttpResponse(xml, content_type="application/xml")


# --- Giriş ---


def sign_in(request):
    if request.graduate:
        return redirect("portal")
    if request.staff:
        return redirect("ofis")
    return render(request, "public/giris.html", {"form": LookupForm()})


@require_POST
def start_identity(request):
    """Kimlik sağlayıcıya yönlendirir. state, dönüşün bu tarayıcıya ait olduğunu kanıtlar."""
    kind = request.POST.get("tur")
    pending = {
        "state": secrets.token_urlsafe(24), "staff": kind == "personel",
        "purpose": IdentityFlow.RECOVERY if kind == "kurtarma" else IdentityFlow.LOGIN,
    }
    request.session["pending_identity"] = pending
    return redirect(get_identity_provider().authorize_url(pending["state"], staff=pending["staff"]))


def identity_callback(request):
    pending = request.session.pop("pending_identity", None)
    if not pending or not constant_time_compare(request.GET.get("state", ""), pending["state"]):
        return _refuse(request, "Giriş isteği eşleşmedi. Lütfen yeniden deneyin.")
    identity = get_identity_provider().exchange(request.GET.get("code", ""))
    if identity is None or identity.is_staff != pending["staff"]:
        return _refuse(request, "Kimlik doğrulanamadı. Lütfen yeniden deneyin.")
    try:
        if identity.is_staff:
            return _staff_session(request, identity.subject)
        graduate = services.graduate_for_identity(identity.subject)
    except RuleError as exc:
        return _refuse(request, str(exc))
    return _after_ownership(request, graduate, pending["purpose"])


def _refuse(request, text):
    messages.error(request, text)
    return redirect("giris")


def _staff_session(request, subject):
    user = User.objects.filter(external_id=subject, is_active=True).first()
    if user is None or not user.assignments.current().exists():
        raise RuleError("Geçerli bir görev atamanız bulunmuyor. Mezun birimi yöneticisine başvurun.")
    request.session.flush()
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    audit.record(user, "staff.login")
    return redirect("ofis")


def _after_ownership(request, graduate, purpose):
    """Sahiplik kanıtlandı: giriş oturumu açar ya da yalnızca telefon kurtarmayı başlatır."""
    logout(request)
    if purpose == IdentityFlow.RECOVERY:
        request.session["recovery_id"] = services.start_recovery(graduate).pk
        return redirect("kurtarma-telefon")
    request.session["graduate_id"] = graduate.pk
    return redirect("portal")


def lookup(request, purpose=IdentityFlow.LOGIN):
    """Kişisel bilgiyle arama. Yanıt, kayıt bulunsa da bulunmasa da aynıdır."""
    form = LookupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.start_lookup(**form.cleaned_data, purpose=purpose, client=client_key(request))
        return redirect("baglanti-gonderildi")
    return render(request, "public/kayit_bul.html", {"form": form, "kurtarma": purpose == IdentityFlow.RECOVERY})


def link_sent(request):
    return render(request, "public/baglanti_gonderildi.html")


def open_link(request, token):
    """GET yalnızca onay düğmesini gösterir ki posta tarayıcıları bağlantıyı tüketmesin."""
    if request.method == "POST":
        try:
            link = services.consume_link(token)
        except RuleError as exc:
            return _refuse(request, str(exc))
        return _after_ownership(request, link.graduate, link.purpose)
    link = services.peek_link(token)
    if link is None:
        raise RuleError("Bağlantı geçersiz, süresi dolmuş veya daha önce kullanılmış.")
    return render(request, "public/baglanti.html", {"kurtarma": link.purpose == IdentityFlow.RECOVERY})


def verify_email(request, graduate_id, token):
    if request.method == "POST":
        services.verify_email(graduate_id, token)
        messages.success(request, "E-posta adresiniz doğrulandı.")
        return redirect("portal" if request.graduate else "giris")
    return render(request, "public/eposta_dogrula.html")


# --- Telefon kurtarma ---


def recovery(request):
    return render(request, "public/kurtarma.html")


def _current_recovery(request):
    row = services.open_recovery(request.session.get("recovery_id"))
    if row is None:
        raise RuleError("Kurtarma talebinin süresi doldu veya tamamlandı. Lütfen baştan başlayın.")
    return row


def recovery_phone(request):
    row = _current_recovery(request)
    form = PhoneForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.send_recovery_code(row, form.cleaned_data["phone"])
        return redirect("kurtarma-kod")
    return render(request, "public/kurtarma_telefon.html", {"form": form})


def recovery_code(request):
    row = _current_recovery(request)
    if not row.code_hash:
        return redirect("kurtarma-telefon")
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.confirm_recovery(row.pk, form.cleaned_data["code"])
        request.session.flush()
        messages.success(request, "Yeni telefon numaranız kaydedildi. Şimdi giriş yapabilirsiniz.")
        return redirect("giris")
    return render(request, "public/kurtarma_kod.html", {"form": form, "telefon": row.new_phone})


# --- Oturum ---


@require_POST
def sign_out(request):
    logout(request)
    return redirect("anasayfa")


@require_POST
def switch_role(request):
    if request.staff is None or request.POST.get("rol") not in request.staff.roles:
        raise Http404
    request.session["active_role"] = request.POST["rol"]
    return redirect("ofis")
