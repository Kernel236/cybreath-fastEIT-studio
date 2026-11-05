"""The URLs of the studies app."""

from django.urls import path

from . import views

app_name = "studies"
urlpatterns = [
    path("", views.home, name="home"),
]
