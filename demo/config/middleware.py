from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .errors import RuleError


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'",
        )
        # Kişisel veri içeren sayfalar tarayıcı önbelleğinde kalmasın.
        if getattr(request, "graduate", None) or getattr(request, "staff", None):
            response.setdefault("Cache-Control", "no-store, private")
        return response


class RuleErrorMiddleware:
    """İş kuralı hatasını kullanıcıya gösterir. Form gönderiminde önceki sayfaya döner."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exc):
        if not isinstance(exc, RuleError):
            return None
        if request.method != "POST":
            return render(request, "hata.html", {"baslik": "İşlem yapılamadı", "metin": str(exc)}, status=400)
        messages.error(request, str(exc))
        back = request.META.get("HTTP_REFERER", "")
        safe = url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=False)
        return redirect(back if safe else "anasayfa")
