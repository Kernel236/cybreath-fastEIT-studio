"""The Segment page, and its JSON: the signals, one image at a time, the segments saved."""

import json
import logging

from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import patch_cache_control
from django.views.decorators.http import require_POST

from ..fasteit_bridge import (
    EXCLUSION_MARGIN,
    UnreadableFile,
    frame,
    timeline,
)
from ..forms import (
    DRAWN_CATEGORIES,
    RecordingForm,
    SegmentForm,
    overlapping_phases,
    same_names,
)
from ..models import Recording, Segment
from .common import analysable_recordings, page_context, segments_json

logger = logging.getLogger(__name__)


UNREADABLE = "The file of this recording cannot be read."


def recording_signals(request, pk):
    """Every sample of the signals of a recording, as JSON, for the timeline of the Segment page."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    try:
        data = timeline(recording.file.path)
    except UnreadableFile as error:
        logger.warning("Recording %s: fastEIT cannot read its file: %s", recording.pk, error)
        return JsonResponse({"error": UNREADABLE}, status=404)
    response = JsonResponse(data)
    # The file of a recording never changes: the browser keeps the signals for a day, for this user only (private).
    # Only a good answer: an error must not be kept.
    patch_cache_control(response, private=True, max_age=86400)
    return response


def recording_frame(request, pk, index):
    """One image of a recording, as JSON: the image at the cursor of the Segment page."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    try:
        return JsonResponse(frame(recording.file.path, index))
    except UnreadableFile as error:
        logger.warning("Recording %s: fastEIT cannot read its file: %s", recording.pk, error)
        return JsonResponse({"error": UNREADABLE}, status=404)
    except IndexError:
        return JsonResponse({"error": "No such frame."}, status=404)


NOT_A_LIST = "The page sent something that is not a list of segments."


@require_POST
def save_segments(request, pk):
    """Keep the phases and exclusions sent by the Segment page: the whole list, when Save is pressed. Any member.

    Every segment is checked (SegmentForm), then the phases together (overlapping_phases). With a single error
    nothing changes; otherwise the new list replaces the old one in one transaction. The PEEP steps are not touched.
    While the recording is processed nothing changes: the work would end on segments that are no longer there.
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if recording.is_being_processed():
        return JsonResponse({"errors": ["Wait: the recording is being processed."]}, status=409)
    try:
        items = json.loads(request.body)["segments"]
    except (ValueError, KeyError, TypeError):  # not JSON, not a dictionary, or without "segments"
        return JsonResponse({"errors": [NOT_A_LIST]}, status=400)
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        return JsonResponse({"errors": [NOT_A_LIST]}, status=400)

    forms = [SegmentForm(item, duration=recording.duration) for item in items]
    errors = []
    for number, form in enumerate(forms, start=1):
        if not form.is_valid():
            for field_errors in form.errors.values():
                errors += [f"Segment {number}: {message}" for message in field_errors]
    if not errors:
        drawn = [form.instance for form in forms]
        errors = overlapping_phases(drawn) + same_names(drawn)
    if errors:
        return JsonResponse({"errors": errors}, status=400)

    drawn = recording.segments.filter(category__in=DRAWN_CATEGORIES)  # the PEEP steps stay out
    fields = ("category", "label", "phase_name", "start", "end")
    before = sorted(drawn.values_list(*fields))
    after = sorted(tuple(form.cleaned_data[name] for name in fields) for form in forms)
    # A segment sent back unchanged keeps its source: a breath excluded by a review can still be brought back there.
    sources = {values[:-1]: values[-1] for values in drawn.values_list(*fields, "source")}
    with transaction.atomic():  # all or nothing: the page never finds half a list
        if after != before:  # new segments: the recording waits for Process (or for a phase), not approved
            has_phase = any(form.cleaned_data["category"] == Segment.Category.PHASE for form in forms)
            recording.segments_changed(has_phase)
            recording.save(update_fields=["status", "process_error", "processing_started_at"])
        drawn.delete()
        for form in forms:
            segment = form.save(commit=False)
            segment.recording = recording
            segment.source = sources.get(tuple(form.cleaned_data[name] for name in fields), "manual")
            segment.save()
    # The new state too: the page updates its badge without a reload.
    answer = {"segments": segments_json(recording), "status": recording.status}
    return JsonResponse(answer | {"status_display": recording.get_status_display()})


def segment_page(request, pk):
    """The Segment page: the phases and exclusions of a recording, drawn on the timeline of its signals.

    The page is HTML; its signals, its images and the saving of the segments go through the JSON views above.
    A file without reconstructed images, or a recording without a file (demo data), goes to its information.
    """
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    if not recording.analysable:
        messages.warning(request, "This file has no reconstructed images: it cannot be segmented yet.")
        return redirect("cybreath:edit_recording", pk=recording.pk)
    if not recording.file:
        messages.warning(request, "This recording has no file: it is demo data.")
        return redirect("cybreath:edit_recording", pk=recording.pk)

    context = page_context(request, recording, "segment")
    context["page_data"] |= {"margin": EXCLUSION_MARGIN, "missing": context["missing"]}
    context["page_data"]["urls"] |= {
        "frame": reverse("cybreath:recording_frame", args=[recording.pk, 0]),
        "save": reverse("cybreath:save_segments", args=[recording.pk]),
        "review": reverse("cybreath:review", args=[recording.pk]),
    }
    # The Information tab: the form of the edit page, sent to it, which comes back here; the notes are in the header.
    context["form"] = RecordingForm(
        instance=recording, user=request.user, can_move=recording.can_be_deleted_by(request.user), with_notes=False
    )
    return render(request, "cybreath/segment.html", context)
