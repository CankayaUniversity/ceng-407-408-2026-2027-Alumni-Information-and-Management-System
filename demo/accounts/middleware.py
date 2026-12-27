from graduates.models import AcademicStatus, Graduate

from .access import StaffAccess


class PrincipalMiddleware:
    """request.graduate ve request.staff alanlarını doldurur."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.graduate = request.staff = None
        graduate_id = request.session.get("graduate_id")
        if graduate_id:
            request.graduate = (
                Graduate.objects.select_related("contact")
                .filter(pk=graduate_id, academic_status=AcademicStatus.GRADUATED)
                .first()
            )
            if request.graduate is None:
                request.session.flush()
        elif request.user.is_authenticated:
            request.staff = StaffAccess(request.user, request.session.get("active_role"))
        return self.get_response(request)
