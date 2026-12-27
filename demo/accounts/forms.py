import re

from django import forms
from django.conf import settings
from django.utils import timezone

from graduates.models import Address
from shipping.geo import resolve_district, resolve_province


def normalize_phone(value):
    text = re.sub(r"[\s()\-.]", "", value or "")
    if match := re.fullmatch(r"(?:\+90|0090|90|0)?(5\d{9})", text):
        return "+90" + match[1]
    if re.fullmatch(r"\+(?!90)\d{8,15}", text):
        return text
    if settings.LENIENT_INPUT:
        return value.strip()[:20]
    raise forms.ValidationError("Geçerli bir cep telefonu yazın. Örnek: 0532 123 45 67")


class PhoneField(forms.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("label", "Cep telefonu")
        super().__init__(max_length=25, widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}), **kwargs)

    def clean(self, value):
        value = super().clean(value)
        return normalize_phone(value) if value else ""


class LookupForm(forms.Form):
    national_id = forms.CharField(
        label="T.C. kimlik no", max_length=11,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
    )
    birth_date = forms.DateField(label="Doğum tarihi", widget=forms.DateInput(attrs={"type": "date"}))
    graduation_year = forms.IntegerField(label="Mezuniyet yılı", min_value=1990)

    def clean_national_id(self):
        value = self.cleaned_data["national_id"].strip()
        if settings.LENIENT_INPUT and value.isdigit():
            value = value.zfill(11)  # Demo kimlikleri sıfırla başlar, "42" yazmak yeterlidir.
        if not re.fullmatch(r"\d{11}", value):
            raise forms.ValidationError("Kimlik no 11 haneli olmalıdır.")
        return value

    def clean_graduation_year(self):
        if (year := self.cleaned_data["graduation_year"]) > timezone.localdate().year:
            raise forms.ValidationError("Geçerli bir yıl yazın.")
        return year


class ContactForm(forms.Form):
    phone = PhoneField()
    email = forms.EmailField(label="E-posta", widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if settings.LENIENT_INPUT:
            self.fields["email"] = forms.CharField(
                label="E-posta", max_length=254, widget=forms.TextInput(attrs={"autocomplete": "email"})
            )


class PhoneForm(forms.Form):
    phone = PhoneField(label="Yeni cep telefonu")


class CodeForm(forms.Form):
    code = forms.RegexField(
        r"^\s*\d{6}\s*$", label="6 haneli kod", error_messages={"invalid": "Kod 6 rakamdan oluşur."},
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "maxlength": 6}),
    )


class AddressForm(forms.ModelForm):
    phone = PhoneField(label="Alıcı telefonu", required=False)

    class Meta:
        model = Address
        fields = ["employer", "recipient", "phone", "province", "district", "line"]
        labels = {
            "employer": "Kurum adı", "recipient": "Alıcı", "province": "İl", "district": "İlçe", "line": "Açık adres",
        }
        widgets = {
            "province": forms.TextInput(attrs={"list": "iller", "data-il": "", "autocomplete": "off"}),
            "district": forms.TextInput(attrs={"list": "ilceler", "data-ilce": "", "autocomplete": "off"}),
            "line": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, kind, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("province", "district", "line"):
            self.fields[name].required = True
        if kind == Address.Kind.WORK:
            for name in ("employer", "recipient", "phone"):
                self.fields[name].required = True
        else:
            for name in ("employer", "recipient", "phone"):
                del self.fields[name]
        if settings.LENIENT_INPUT:
            for name, field in self.fields.items():
                field.required = name == "line"

    def clean(self):
        data = super().clean()
        if settings.LENIENT_INPUT:
            return data  # Tanınmayan il veya ilçe, personelin adres kontrolü listesine düşer.
        province = resolve_province(data.get("province", ""))
        if data.get("province") and not province:
            self.add_error("province", "İl adını listeden seçin.")
        elif province and data.get("district"):
            data["province"] = province
            data["district"] = resolve_district(province, data["district"]) or ""
            if not data["district"]:
                self.add_error("district", f"{province} iline bağlı bir ilçe seçin.")
        return data
