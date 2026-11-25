"""A recording on its own: the upload, its information, its notes, its deletion."""

import logging

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from ..fasteit_bridge import (
    USED_SIGNALS,
    UnreadableFile,
    missing_inputs,
)
from ..forms import (
    EIT_EXTENSIONS,
    RecordingForm,
    UploadForm,
)
from ..importing import AlreadyUploaded, import_file
from ..models import Recording, Study
from .common import VENDORS, last_table

logger = logging.getLogger(__name__)


def signals_text(signals):
    """The signals of a file as the page shows them: those fastEIT uses, in words, then how many others."""
    if not signals:
        return "none from the ventilator"
    used = [name.replace("_", " ") for name in signals if name in USED_SIGNALS]
    others = len(signals) - len(used)
    text = ", ".join(used) or "none that fastEIT uses"
    return f"{text}, and {others} more" if others else text


def edit_recording(request, pk):
    """The information of a recording: name, study, patient, label and the rest. Any member of its study."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    # Decided on the recording as it is saved, before the form changes it: moving it to another study, or to the
    # unassigned files, needs the same rights as deleting it.
    can_delete = recording.can_be_deleted_by(request.user)
    # The form gets its own copy: when it is not valid, the page still shows the recording as it is saved.
    editable = Recording.objects.get(pk=recording.pk)
    # The Information tab of Segment sends no notes (they are in the header of the page): then they stay as they are.
    with_notes = request.method != "POST" or "notes" in request.POST
    form = RecordingForm(
        request.POST or None, instance=editable, user=request.user, can_move=can_delete, with_notes=with_notes
    )
    # The page the form was sent from (the Segment page), if it is a page of this site: after Save, back there.
    return_to = request.POST.get("back", "")
    if not url_has_allowed_host_and_scheme(return_to, allowed_hosts={request.get_host()}):
        return_to = ""
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():  # the recording and, if it changes the analysis, its approval together
            form.save()
        messages.success(request, f"{editable.filename} saved.")
        return redirect(return_to or last_table(request, editable)[0])
    context = {
        "recording": recording,
        "form": form,
        "return_to": return_to,  # kept in the form after an error, so the next Save still goes back there
        "back": last_table(request, recording),
        "vendor": VENDORS.get(recording.vendor, recording.vendor),
        "signals": signals_text(recording.signals),
        "missing": missing_inputs(recording),
        "can_delete": can_delete,
    }
    return render(request, "cybreath/edit_recording.html", context)


@require_http_methods(["GET", "POST"])
def recording_notes(request, pk):
    """The notes in the header of the pages of a recording (Segment, Review the breaths, Results), for HTMX: GET the
    notes (with ?edit=1 their small form), POST saves them. The same notes as in the table: they change no state."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    if request.method == "POST":
        recording.notes = request.POST.get("notes", "").strip()
        recording.save(update_fields=["notes"])
    editing = request.method == "GET" and request.GET.get("edit") == "1"
    return render(request, "cybreath/recording_header.html#notes", {"recording": recording, "editing_notes": editing})


def delete_recording(request, pk):
    """Delete a recording, with its file, segments and results: GET asks, POST deletes."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    if not recording.can_be_deleted_by(request.user):
        raise PermissionDenied("Only the person who uploaded it, the study lead and the administrator can delete it.")
    if request.method == "POST":
        back = last_table(request, recording)[0]
        recording.delete()  # the file goes too, once the deletion is saved (models.delete_the_file)
        messages.success(request, f"{recording.filename} deleted.")
        return redirect(back)
    return render(request, "cybreath/delete_recording.html", {"recording": recording})


def upload_page(request):
    """The upload page: choose files or a folder and where they go; its JavaScript sends them one by one."""
    studies = Study.objects.visible_to(request.user)
    chosen = request.GET.get("study", "")
    if not (chosen.isdigit() and studies.filter(pk=chosen).exists()):
        chosen = ""  # an unknown study, or none: the unassigned files
    context = {"studies": studies, "chosen": chosen, "accept": ",".join(sorted(EIT_EXTENSIONS))}
    return render(request, "cybreath/upload.html", context)


@require_POST
def upload(request):
    """Receive one file (the upload page sends them one by one) and create its recording.

    Answers in JSON, for the JavaScript of the upload page: 201 with the new recording, otherwise the reason:
    400 not a valid upload, 409 already uploaded, 422 fastEIT cannot read the file.
    """
    form = UploadForm(request.POST, request.FILES, user=request.user)
    if not form.is_valid():
        reasons = [reason for field_errors in form.errors.values() for reason in field_errors]
        return JsonResponse({"error": " ".join(reasons)}, status=400)
    uploaded = form.cleaned_data["file"]

    try:
        recording = import_file(uploaded, uploaded.name, request.user, form.cleaned_data["study"])
    except AlreadyUploaded as refused:
        return JsonResponse({"error": str(refused)}, status=409)
    except UnreadableFile as error:
        logger.info("Upload refused, fastEIT cannot read %s: %s", uploaded.name, error)
        return JsonResponse({"error": f"fastEIT cannot read this file: {error}"}, status=422)

    return JsonResponse(
        {
            "id": recording.pk,
            "filename": recording.filename,
            "analysable": recording.analysable,
            "missing": missing_inputs(recording),
        },
        status=201,
    )
