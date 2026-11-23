"""The URLs of the project: the admin, the login and logout pages, the change of a password, and the pages of the
cybreath app."""

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.contrib.staticfiles.views import serve
from django.urls import include, path
from django.views.decorators.cache import cache_control

from cybreath.forms import LoginForm

urlpatterns = [
    path("admin/", admin.site.urls),
    # Ready-made views of Django; the login page uses our template registration/login.html.
    path("login/", auth_views.LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    # A user changes their own password (a link on their name, at the top of every page). Our templates: the admin
    # has its own with the names Django gives by default, and it comes first in INSTALLED_APPS.
    path(
        "password/",
        auth_views.PasswordChangeView.as_view(template_name="cybreath/password_change.html"),
        name="password_change",
    ),
    path(
        "password/done/",
        auth_views.PasswordChangeDoneView.as_view(template_name="cybreath/password_change_done.html"),
        name="password_change_done",
    ),
    path("", include("cybreath.urls")),
    # In development (runserver --nostatic, as run.sh starts it) the static files come from here, with "ask again
    # every time": after a change the browser never keeps an old segment.js (an unchanged file answers 304, fast).
    # With DEBUG off, serve answers 404: in production a web server serves them (lesson 12).
    path("static/<path:path>", login_not_required(cache_control(no_cache=True)(serve))),
]
