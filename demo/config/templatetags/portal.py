from django import template
from django.utils import timezone
from django.utils.html import format_html

from cards.models import STATUS_TONE, Status

register = template.Library()


@register.filter
def durum(status):
    """Kart durumunu renk ve metinle birlikte gösterir."""
    if not status:
        return ""
    return format_html('<span class="pill {}">{}</span>', STATUS_TONE[status], Status(status).label)


@register.filter
def gun(value):
    """Verilen andan bugüne geçen gün."""
    return (timezone.localdate() - timezone.localtime(value).date()).days


@register.filter
def telefon(value):
    """+905321234567 değerini okunur yazar."""
    if value and value.startswith("+90") and len(value) == 13:
        return f"0{value[3:6]} {value[6:9]} {value[9:11]} {value[11:]}"
    return value


@register.simple_tag
def alan(field, css=""):
    """Form alanını etiketi, açıklaması ve hatasıyla çizer."""
    kind = field.field.widget.input_type if hasattr(field.field.widget, "input_type") else ""
    if kind == "checkbox":
        control = field.as_widget(attrs={"class": "form-check-input"})
        return format_html(
            '<div class="form-check {}">{}<label class="form-check-label" for="{}">{}</label>{}</div>',
            css, control, field.id_for_label, field.label, _errors(field),
        )
    attrs = {"class": ("form-select" if kind == "select" else "form-control") + (" is-invalid" if field.errors else "")}
    help_text = format_html('<div class="form-text">{}</div>', field.help_text) if field.help_text else ""
    return format_html(
        '<div class="{}"><label class="form-label" for="{}">{}</label>{}{}{}</div>',
        css, field.id_for_label, field.label, field.as_widget(attrs=attrs), help_text, _errors(field),
    )


def _errors(field):
    return format_html('<div class="invalid-feedback d-block">{}</div>', " ".join(field.errors)) if field.errors else ""


@register.simple_tag(takes_context=True)
def querystring_sayfa(context, number):
    """Süzgeçleri koruyarak sayfa numarasını değiştirir."""
    params = context["request"].GET.copy()
    params["sayfa"] = number
    return params.urlencode()
