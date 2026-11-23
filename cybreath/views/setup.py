"""The landing, and the first opening of a new installation."""

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_not_required
from django.http import Http404
from django.shortcuts import redirect, render

from ..fasteit_bridge import (
    FASTEIT_DOCS,
)
from ..first_run import spend_code
from ..forms import (
    FirstRunForm,
)


@login_not_required
def landing(request):
    """The presentation page: open to everyone, the only page besides the login (and /setup/ on a new installation)."""
    first_run = not get_user_model().objects.exists()  # a new installation: where to start
    return render(request, "cybreath/landing.html", {"fasteit_docs": FASTEIT_DOCS, "first_run": first_run})


@login_not_required
def first_run_page(request):
    """The first opening: while the installation has no user, the setup code (in the log of the server) creates the
    administrator, who is then logged in. With any user the page does not exist."""
    if get_user_model().objects.exists():
        raise Http404("This installation already has its administrator.")
    form = FirstRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if spend_code():  # once only: of two people at the same instant, one goes on
            user = form.save()
            login(request, user)
            welcome = "Welcome. You are the administrator: create the accounts of your colleagues in Admin."
            messages.success(request, welcome)
            return redirect("cybreath:home")
        form.add_error("code", "The code was just used: restart the server (deploy/start.sh) for a new one.")
    return render(request, "cybreath/first_run.html", {"form": form})
