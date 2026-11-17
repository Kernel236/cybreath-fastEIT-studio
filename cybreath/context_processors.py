"""What every page knows without each view passing it (lesson 13).

A context processor is a function of the request that Django calls for every template rendered with its request
(settings.TEMPLATES, "context_processors"); what it returns joins the context of that template. Django's own give
`user` (auth) and `messages`; this one gives the state of the backups.
https://docs.djangoproject.com/en/6.1/ref/templates/api/#writing-your-own-context-processors
"""

from django.conf import settings

from . import backup
from .models import BackupRun


def backups(request):
    """The backups, for the administrator only: the others could not do anything about them. In development
    (settings.BACKUPS empty) nothing. The values are functions: a template calls them, and reads the database, only on
    the pages that show them (not on the pieces of HTMX, for example)."""
    user = getattr(request, "user", None)
    if not settings.BACKUPS or user is None or not user.is_staff:
        return {}
    return {
        "backup_warning": backup.warning,
        "last_backup": lambda: BackupRun.objects.filter(ok=True).first(),
        "backup_place": settings.BACKUPS,
    }
