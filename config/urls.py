"""The URLs of the project: the admin, the login and logout pages, and the pages of the cybreath app."""

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from cybreath.forms import LoginForm

urlpatterns = [
    path("admin/", admin.site.urls),
    # Ready-made views of Django; the login page uses our template registration/login.html.
    path("login/", auth_views.LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("cybreath.urls")),
]
