"""The pages of the app."""

from django.shortcuts import render

from .models import Study


def home(request):
    """The home page. For now only the studies of the user: the real home comes in lesson 5."""
    studies = Study.objects.visible_to(request.user)
    return render(request, "cybreath/home.html", {"studies": studies})
