"""Personel yetkisi. Rol ve atama her istekte veritabanından okunur."""
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import redirect

from .models import Role


class StaffAccess:
    def __init__(self, user, role=None):
        self.user = user
        current = list(user.assignments.current().select_related("faculty", "department")) if user.is_active else []
        self.roles = sorted({a.role for a in current}, key=Role.values.index)
        self.role = role if role in self.roles else (self.roles[0] if self.roles else None)
        self.assignments = [a for a in current if a.role == self.role]

    @property
    def role_label(self):
        return Role(self.role).label if self.role else "Geçerli ataması yok"

    @property
    def other_roles(self):
        return [(r, Role(r).label) for r in self.roles if r != self.role]

    @property
    def is_manager(self):
        return self.role == Role.MANAGER

    @property
    def is_card(self):
        return self.role == Role.CARD

    @property
    def is_coordinator(self):
        return self.role == Role.COORDINATOR

    @property
    def can_report(self):
        return self.is_manager or self.is_coordinator

    @property
    def scope_label(self):
        return ", ".join(dict.fromkeys(a.scope_label for a in self.assignments))

    def scope(self, prefix=""):
        """Diplomanın bölümüne göre satır sınırı. prefix, diplomaya giden yoldur (ör. "degree__")."""
        q = Q(pk__in=[])
        for a in self.assignments:
            if a.all_units:
                return Q()
            if a.faculty_id:
                q |= Q(**{f"{prefix}department__faculty_id": a.faculty_id})
            else:
                q |= Q(**{f"{prefix}department_id": a.department_id})
        return q

    def departments(self):
        from graduates.models import Department

        q = Q(pk__in=[])
        for a in self.assignments:
            if a.all_units:
                q = Q()
                break
            q |= Q(faculty_id=a.faculty_id) if a.faculty_id else Q(pk=a.department_id)
        return Department.objects.filter(q).select_related("faculty")


def staff_required(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.staff is None:
                return redirect("giris")
            if request.staff.role not in (roles or Role.values):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapped

    return decorate


def graduate_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.graduate is None:
            return redirect("giris")
        contact = getattr(request.graduate, "contact", None)
        # İlk girişte telefon ve e-posta tamamlanmadan başka sayfa açılmaz.
        if not (contact and contact.is_complete) and request.resolver_match.url_name != "iletisim":
            return redirect("iletisim")
        return view(request, *args, **kwargs)

    return wrapped
