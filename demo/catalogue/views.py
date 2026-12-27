"""Mezun birimi yöneticisinin yönetim ekranları."""
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts import audit
from accounts.access import staff_required
from accounts.models import Assignment, AuditEntry, OfficeReview, Role, User
from cards.models import RejectionReason
from config.errors import RuleError
from graduates.models import Degree, ObsBatch, ObsIssue
from graduates.obs import run_import
from notifications.models import EmailJob
from notifications.services import retry
from notifications.worker import problem_jobs

from .forms import AssignmentForm, ReasonForm, SettingsForm
from .models import PortalSettings

manager = staff_required(Role.MANAGER)
office_staff = staff_required(Role.MANAGER, Role.CARD)


@manager
def settings_page(request):
    form = SettingsForm(request.POST if "ayar" in request.POST else None, instance=PortalSettings.load())
    reason = ReasonForm(request.POST if "gerekce" in request.POST else None)
    if request.method == "POST":
        if pk := request.POST.get("degistir"):
            row = get_object_or_404(RejectionReason, pk=pk)
            row.active = not row.active
            row.save(update_fields=["active"])
            return redirect("ayarlar")
        current = form if "ayar" in request.POST else reason
        if current.is_valid():
            current.save()
            audit.record(request.user, "settings.update")
            messages.success(request, "Kaydedildi.")
            return redirect("ayarlar")
    return render(request, "ofis/ayarlar.html", {
        "form": form, "gerekce_form": reason, "gerekceler": RejectionReason.objects.all(),
    })


@manager
def assignments(request):
    scope = Q()
    if not any(a.all_units for a in request.staff.assignments):
        units = request.staff.departments()
        scope = Q(department__in=units) | Q(faculty__in=[a.faculty_id for a in request.staff.assignments if a.faculty_id])
    rows = Assignment.objects.filter(scope).select_related("user", "faculty", "department")
    form = AssignmentForm(request.POST if "ata" in request.POST else None, access=request.staff)
    if request.method == "POST":
        if pk := request.POST.get("bitir"):
            row = get_object_or_404(rows, pk=pk)
            if row.user_id == request.user.pk and row.role == Role.MANAGER:
                raise RuleError("Kendi yöneticilik atamanızı bitiremezsiniz.")
            row.ends_on = timezone.localdate() - timedelta(days=1)
            row.save(update_fields=["ends_on"])
            audit.record(request.user, "assignment.end", f"assignment:{row.pk}")
            messages.success(request, "Atama bitirildi. Kişinin erişimi hemen kapandı.")
            return redirect("atamalar")
        if "personel" in request.POST:
            code, first, last = (request.POST.get(k, "").strip() for k in ("kod", "ad", "soyad"))
            if not (code and first and last):
                raise RuleError("Kurum kullanıcı adı, ad ve soyad gerekli.")
            if User.objects.filter(Q(username=code) | Q(external_id=code)).exists():
                raise RuleError("Bu kurum kullanıcı adı zaten kayıtlı.")
            user = User(username=code[:64], external_id=code[:64], first_name=first[:150], last_name=last[:150])
            user.set_unusable_password()
            user.save()
            audit.record(request.user, "staff.create", f"user:{user.pk}")
            messages.success(request, "Personel eklendi. Giriş yapabilmesi için atama verin.")
            return redirect("atamalar")
        if form.is_valid():
            form.save()
            audit.record(request.user, "assignment.create", f"assignment:{form.instance.pk}")
            messages.success(request, "Atama kaydedildi.")
            return redirect("atamalar")
    current = set(rows.current().values_list("pk", flat=True))
    return render(request, "ofis/atamalar.html", {"form": form, "atamalar": rows, "gecerli": current})


@manager
def obs_page(request):
    if request.method == "POST":
        batch = run_import()
        audit.record(request.user, "obs.import", f"batch:{batch.pk}")
        if batch.status == ObsBatch.Status.INTERRUPTED:
            messages.error(request, "OBS yanıt vermedi. Kayıtlı veriler değişmedi, daha sonra yeniden deneyin.")
        else:
            messages.success(request, "OBS aktarımı tamamlandı.")
        return redirect("obs")
    return render(request, "ofis/obs.html", {
        "aktarimlar": ObsBatch.objects.all()[:15],
        "sorunlar": ObsIssue.objects.filter(batch=ObsBatch.objects.first()) if ObsBatch.objects.exists() else [],
    })


@manager
def audit_page(request):
    page = Paginator(AuditEntry.objects.select_related("actor"), 50).get_page(request.GET.get("sayfa"))
    return render(request, "ofis/denetim.html", {"sayfa": page})


def _in_scope(access):
    """Kapsamdaki diplomalara sahip kişiler."""
    return Degree.objects.filter(access.scope()).values("graduate_id")


@office_staff
def mail_problems(request):
    jobs = problem_jobs().filter(graduate__in=_in_scope(request.staff)).select_related("graduate__contact")
    reviews = OfficeReview.objects.filter(graduate__in=_in_scope(request.staff), closed_at=None).select_related("graduate")
    if request.method == "POST":
        if pk := request.POST.get("kapat"):
            row = get_object_or_404(reviews, pk=pk)
            row.closed_at, row.closed_by, row.note = timezone.now(), request.user, request.POST.get("not", "")[:300]
            row.save()
            audit.record(request.user, "recovery.review.close", f"review:{row.pk}")
            return redirect("iletisorun")
        chosen = jobs if request.POST.get("hepsi") else jobs.filter(pk=request.POST.get("ileti") or None)
        done = sum(retry(job) for job in chosen)
        if done:
            messages.success(request, f"{done} ileti yeniden sıraya alındı.")
        else:
            messages.error(request, "İleti sıraya alınamadı. Mezunun e-posta adresi eksik olabilir.")
        return redirect("iletisorun")
    return render(request, "ofis/ileti_sorunlari.html", {
        "sorunlar": jobs[:100], "talepler": reviews, "bekleyen": EmailJob.objects.filter(status="PENDING").count(),
    })


