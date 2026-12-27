class RuleError(Exception):
    """Kullanıcıya gösterilebilecek iş kuralı hatası."""


class StaleDecision(RuleError):
    """Karar, artık güncel olmayan bir kayda verilmek istendi."""
