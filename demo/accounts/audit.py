from .models import AuditEntry


def record(actor, action, target=""):
    AuditEntry.objects.create(actor=actor, action=action, target=str(target)[:120])
