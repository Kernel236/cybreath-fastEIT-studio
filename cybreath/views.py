"""The pages of the app."""

from django.contrib.auth.decorators import login_not_required
from django.shortcuts import render

from .models import Study


@login_not_required
def landing(request):
    """The presentation page: open to everyone, the only page besides the login."""
    return render(request, "cybreath/landing.html")


def home(request):
    """The studies of the user. For now only their names: the real home comes in lesson 5."""
    studies = Study.objects.visible_to(request.user)
    return render(request, "cybreath/home.html", {"studies": studies})
