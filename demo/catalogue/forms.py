from django import forms

from accounts.models import Assignment, Role
from cards.models import RejectionReason
from shipping.geo import resolve_province

from .models import PortalSettings

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class SettingsForm(forms.ModelForm):
    class Meta:
        model = PortalSettings
        fields = [
            "partners_url", "newsletter_url", "reminder_days", "reminder_max", "pickup_reminder_days",
            "local_province", "pickup_enabled",
        ]
        help_texts = {
            "partners_url": "Mezunlar kurum listesini bu adreste görür.",
            "newsletter_url": "Boş bırakılırsa e-bülten bağlantısı portalda görünmez.",
            "reminder_days": "Mezun bu süre içinde fotoğraf yüklemezse hatırlatma gider.",
            "local_province": "Kargo listesindeki şehir içi sütunu bu ile göre hesaplanır.",
        }

    def clean_local_province(self):
        province = resolve_province(self.cleaned_data["local_province"])
        if not province:
            raise forms.ValidationError("Geçerli bir il adı yazın.")
        return province


class ReasonForm(forms.ModelForm):
    class Meta:
        model = RejectionReason
        fields = ["text", "advice"]


class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ["user", "role", "all_units", "faculty", "department", "starts_on", "ends_on"]
        labels = {"user": "Personel"}
        widgets = {"starts_on": DATE, "ends_on": DATE}

    def __init__(self, *args, access, **kwargs):
        super().__init__(*args, **kwargs)
        self.access = access
        departments = access.departments()
        for name in ("user", "faculty", "department"):
            self.fields[name].empty_label = "Seçin"
        self.fields["role"].choices = [("", "Seçin"), *Role.choices]
        self.fields["department"].queryset = departments
        self.fields["faculty"].queryset = self.fields["faculty"].queryset.filter(
            pk__in=departments.values("faculty_id")
        )
        if not any(a.all_units for a in access.assignments):
            del self.fields["all_units"]

    def clean(self):
        data = super().clean()
        chosen = [bool(data.get("all_units")), bool(data.get("faculty")), bool(data.get("department"))]
        if sum(chosen) != 1:
            raise forms.ValidationError("Tüm fakülteler, bir fakülte veya bir bölümden yalnızca birini seçin.")
        if data.get("role") == "COORDINATOR" and not data.get("department"):
            raise forms.ValidationError("Bölüm koordinatörü için bölüm seçin.")
        # Yalnızca bir bölümden sorumlu yönetici, fakültenin tamamını atayamaz.
        faculty = data.get("faculty")
        if faculty and not any(a.all_units or a.faculty_id == faculty.pk for a in self.access.assignments):
            raise forms.ValidationError("Bu fakültenin tamamı için yetkiniz yok.")
        if data.get("ends_on") and data.get("starts_on") and data["ends_on"] < data["starts_on"]:
            self.add_error("ends_on", "Bitiş, başlangıçtan önce olamaz.")
        return data
