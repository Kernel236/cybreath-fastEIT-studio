"""The URLs of the cybreath app."""

from django.urls import path

from . import views

app_name = "cybreath"
urlpatterns = [
    path("", views.home, name="home"),
]
