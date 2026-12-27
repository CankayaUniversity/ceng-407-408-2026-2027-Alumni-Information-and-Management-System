"""Test ortamı ekranları. Canlı ortamda adresleri bile tanımlanmaz."""
import secrets
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import Assignment, User
from notifications.models import EmailJob

from .models import TestAuthCode, TestPerson, TestSms, TestSwitch


def identity_page(request):
    """Kurgusal e-Devlet. Kişi seçilince portala tek kullanımlık kodla döner."""
    staff = request.GET.get("tur") == "personel"
    if request.method == "POST":
        subject = request.POST.get("kimlik", "").strip()
        code = secrets.token_urlsafe(24)
        TestAuthCode.objects.create(code=code, subject=subject, is_staff=staff)
        return redirect(reverse("giris-donus") + "?" + urlencode({"code": code, "state": request.GET.get("state", "")}))
    people = TestPerson.objects.all()
    context = {"personel": staff, "one_cikan": people.filter(featured=True), "digerleri": people.filter(featured=False)}
    if staff:
        current = Assignment.objects.current().select_related("faculty", "department")
        rows = User.objects.exclude(external_id=None).order_by("id")
        context["calisanlar"] = [(u, [a for a in current if a.user_id == u.pk]) for u in rows]
    return render(request, "test/edevlet.html", context)


def inbox(request):
    jobs = EmailJob.objects.select_related("graduate")
    if chosen := request.GET.get("ileti"):
        selected = jobs.filter(pk=chosen).first() if chosen.isdigit() else None
        if selected is None:
            raise Http404
    else:
        selected = None
    return render(request, "test/gelen_kutusu.html", {
        "iletiler": jobs[:60], "secili": selected, "smsler": TestSms.objects.all()[:10], "anahtar": TestSwitch.load(),
    })


@require_POST
def switches(request):
    row = TestSwitch.load()
    name = request.POST.get("anahtar")
    if name not in ("obs_down", "mail_down"):
        raise Http404
    setattr(row, name, not getattr(row, name))
    row.save()
    messages.info(request, "Test kesintisi " + ("açıldı." if getattr(row, name) else "kapatıldı."))
    return redirect("test-kutu")


@require_POST
def run_worker(request):
    from notifications.worker import run_once

    result = run_once()
    messages.info(request, f"{result['eposta']} ileti gönderildi, {result['hatirlatma']} hatırlatma hazırlandı.")
    return redirect("test-kutu")
