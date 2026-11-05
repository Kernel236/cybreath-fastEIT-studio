"""The URLs of the cybreath app."""

from django.urls import path

from . import views

app_name = "cybreath"
urlpatterns = [
    path("", views.landing, name="landing"),
    path("studies/", views.home, name="home"),
    path("studies/<int:pk>/", views.study, name="study"),
    path("studies/unassigned/", views.unassigned, name="unassigned"),
    path("recordings/upload/", views.upload, name="upload"),
]
