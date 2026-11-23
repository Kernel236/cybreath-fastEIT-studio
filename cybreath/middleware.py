"""The middleware of the app: Django's login for every page, also for the requests of HTMX."""

from django.contrib.auth.middleware import LoginRequiredMiddleware as DjangoLoginRequired
from django.http import HttpResponse


class LoginRequiredMiddleware(DjangoLoginRequired):
    """Every page needs a login, as with Django's own middleware. A request of HTMX (a row of the table, a filter,
    a row that asks for itself) after the session expired, or after a logout in another tab, would follow the
    redirect and put the login page inside the table: it gets "HX-Refresh" instead, and HTMX loads the whole page
    again, which goes to the login and, after it, back to the same page."""

    def handle_no_permission(self, request, view_func):
        if request.headers.get("HX-Request"):
            return HttpResponse(headers={"HX-Refresh": "true"})
        return super().handle_no_permission(request, view_func)
