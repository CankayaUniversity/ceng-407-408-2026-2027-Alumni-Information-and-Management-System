"""Gönderim, teslim, iade ve adres kontrolü."""
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from cards.models import CardApplication, DeliveryMethod, Status
from cards.services import change_delivery, lock, move, sync_work
from catalogue.models import PortalSettings
from config.errors import RuleError
from graduates.models import Address

from .geo import resolve_district, resolve_province
from .models import RESHIP_FEES, FeeOption, ReturnReason, Shipment, ShipmentClass


def address_problem(app):
    """Kargo adresindeki ilk eksik. Adres uygunsa None döner."""
    if not app.is_cargo:
        return None
    address = Address.objects.filter(
        graduate_id=app.graduate_id,
        kind=Address.Kind.WORK if app.delivery_method == DeliveryMethod.WORK else Address.Kind.HOME,
    ).first()
    if address is None:
        return "adres girilmemiş"
    if not (province := resolve_province(address.province)):
        return "il belirsiz"
    if not resolve_district(province, address.district):
        return "ilçe belirsiz"
    if not address.line.strip():
        return "açık adres eksik"
    if address.kind == Address.Kind.WORK:
        for field, label in (("employer", "kurum adı"), ("recipient", "alıcı"), ("phone", "alıcı telefonu")):
            if not getattr(address, field).strip():
                return f"{label} eksik"
    return None


def classify(app):
    """Şehir sınıfı, seçilen teslimat adresinin ilinden hesaplanır. Belirsizse None döner."""
    if not app.is_cargo:
        return ShipmentClass.PICKUP
    address = app.delivery_address
    province = resolve_province(address.province) if address else None
    if province is None:
        return None
    return ShipmentClass.LOCAL if is_local(province) else ShipmentClass.NONLOCAL


def is_local(province):
    province = resolve_province(province)
    return province is not None and province == resolve_province(PortalSettings.load().local_province)


def first_fee(app):
    """İlk gönderimin ücreti. Şehir içi kargo alıcı ödemelidir, şehir dışı ve elden teslim ücretsizdir."""
    kind = classify(app)
    if kind is None:
        return None
    return FeeOption.RECIPIENT if kind == ShipmentClass.LOCAL else FeeOption.FREE


@transaction.atomic
def save_address(graduate, kind, **fields):
    province = resolve_province(fields.get("province", ""))
    if province:
        fields["province"] = province
        fields["district"] = resolve_district(province, fields.get("district", "")) or fields.get("district", "")
    address, _ = Address.objects.update_or_create(graduate=graduate, kind=kind, defaults=fields)
    for pk in CardApplication.objects.filter(graduate=graduate).values_list("pk", flat=True):
        sync_work(lock(pk))
    return address


@transaction.atomic
def dispatch(app_id, actor, fee="", tracking_no="", detail="", notify=True, at=None):
    """Kargoya verir ya da elden teslime hazırlar. Her çağrı yeni bir gönderim kaydı açar.

    `fee` yalnızca iade gelen kartta seçilir. İlk gönderimin ücretini `first_fee` belirler.
    """
    app = lock(app_id)
    if app.status not in (Status.PRINTED, Status.RETURNED):
        raise RuleError(f"“{app.get_status_display()}” durumundaki kart gönderilemez.")
    if problem := address_problem(app):
        raise RuleError(f"Adres kontrol edilmeli: {problem}")
    if app.status != Status.RETURNED or not app.is_cargo:
        fee = first_fee(app)
    elif fee not in dict(RESHIP_FEES):
        raise RuleError("İade gelen kart ücretsiz kargoya verilmez. Ücretli kargo seçin veya kartı okuldan teslim edin.")
    address = app.delivery_address
    contact = getattr(app.graduate, "contact", None)
    snapshot = {}
    if address:
        snapshot = {
            "recipient": address.recipient or app.graduate.full_name,
            "employer": address.employer if address.kind == Address.Kind.WORK else "",
            "phone": address.phone or (contact.phone if contact else ""),
            "address_line": address.line,
            "district": address.district,
            "province": address.province,
        }
    number = (app.shipments.aggregate(n=Max("number"))["n"] or 0) + 1
    shipment = Shipment.objects.create(
        application=app, number=number, shipment_class=classify(app), fee=fee, tracking_no=tracking_no.strip()[:60],
        dispatched_at=at or timezone.now(), dispatched_by=actor, **snapshot,
    )
    text = shipment.get_shipment_class_display()
    if number > 1:
        text += f", {number}. gönderim"
    if fee != FeeOption.FREE:
        text += f", {shipment.get_fee_display().lower()}"
    move(app, Status.SHIPPED if app.is_cargo else Status.READY_FOR_PICKUP, actor, detail or text, notify, at)
    app.return_preference = ""
    app.save(update_fields=["return_preference"])
    return shipment


@transaction.atomic
def hold_for_pickup(app_id, actor):
    """İade gelen kartı kargo yerine okuldan teslime ayırır."""
    if lock(app_id).status != Status.RETURNED:
        raise RuleError("Yalnızca iade gelen kart okuldan teslime ayrılır.")
    change_delivery(app_id, DeliveryMethod.PICKUP)
    return dispatch(app_id, actor)


@transaction.atomic
def deliver(app_id, actor, notify=True, at=None):
    app = lock(app_id)
    move(app, Status.DELIVERED, actor, notify=notify, at=at)
    app.shipments.filter(delivered_at=None, returned_at=None).update(delivered_at=at or timezone.now())
    return app


@transaction.atomic
def register_return(app_id, actor, reason, notify=True):
    app = lock(app_id)
    if reason not in ReturnReason.values:
        raise RuleError("İade nedeni seçin.")
    move(app, Status.RETURNED, actor, ReturnReason(reason).label, notify)
    app.shipments.filter(delivered_at=None, returned_at=None).update(
        returned_at=timezone.now(), return_reason=reason
    )
    return app
