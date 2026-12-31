"""The page Review the breaths, its JSON, and Rerun with its changes."""

import json

from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from ..fasteit_bridge import (
    EXCLUSION_MARGIN,
    STEP_PARAMETERS,
)
from ..forms import (
    SegmentForm,
    StepForm,
)
from ..models import Analysis, Recording, Segment
from ..review import review_data
from .common import analysable_recordings, page_context
from .process import start_work


def review_page(request, pk):
    """The page "Review the breaths": the breaths fastEIT found and used in each phase, the steps of a trial, the log
    and the tidal image. The page is HTML; its data come from JSON views (the signals of the Segment page and
    recording_review). Before Process, or after the segments changed, it sends back to the Segment page.
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = Analysis.objects.filter(recording=recording).first()
    if analysis is None or recording.status in (Recording.Status.TO_SEGMENT, Recording.Status.TO_PROCESS):
        messages.info(request, "Process the recording first: then review its breaths.")
        return redirect("cybreath:segment", pk=recording.pk)
    context = page_context(request, recording, "review")
    steps = recording.segments.filter(category=Segment.Category.PEEP_STEP)
    context["page_data"] |= {
        "margin": EXCLUSION_MARGIN,
        "steps": [{"start": step.start, "end": step.end, **step.parameters} for step in steps],  # placed by hand
        "peep_levels": recording.study.analysis_settings.get("peep_levels", []) if recording.study else [],
    }
    context["page_data"]["urls"] |= {
        "data": reverse("cybreath:review_data", args=[recording.pk]),
        "apply": reverse("cybreath:apply_review", args=[recording.pk]),
        "breath_image": reverse("cybreath:breath_image", args=[recording.pk, 0]),
    }
    context["analysis"] = analysis
    context["old_analysis"] = "signal" not in analysis.review  # made before this page: Rerun to see the breaths
    return render(request, "cybreath/review.html", context)


def breath_image(request, pk, breath_id):
    """The TIV image of one breath, as JSON, for the review page: {"breath", "tiv_map": 32 rows of 32 values, None
    outside the lung mask}. Saved by Process (fastEIT's breath_tiv_map); 404 for a breath without it, or for an
    analysis made before fastEIT 0.7.0a2."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = get_object_or_404(Analysis, recording=recording)
    saved = analysis.review.get("breath_maps") or {}
    values = saved.get("maps", {}).get(str(breath_id))
    if values is None:
        return JsonResponse({"error": "No image for this breath."}, status=404)
    image = [None] * 1024  # 32 x 32, row by row
    for index, value in zip(saved["pixels"], values, strict=True):
        image[index] = value
    return JsonResponse({"breath": breath_id, "tiv_map": [image[row * 32 : row * 32 + 32] for row in range(32)]})


def recording_review(request, pk):
    """The data of the review page, as JSON: the breaths, steps and log of each phase, the signal of the breaths, the
    tidal image and the shares of the regions (cybreath.review)."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = get_object_or_404(Analysis, recording=recording)
    return JsonResponse(review_data(analysis))


NOT_CHANGES = "The page sent something that is not a list of changes."


@require_POST
def apply_review(request, pk):
    """Rerun from the review page with its changes: the breaths excluded and the PEEP steps placed by hand. Any member.

    The body is {"exclusions": [{"start", "end", "label"}], "steps": null or [{"start", "end", "peep", and if known
    "plateau", "driving_pressure", "tidal_volume"}], and optionally "restore": [id]}: the exclusions made by an
    earlier review to take away, breaths brought back (only those: an exclusion drawn on the Segment page is changed
    there). Everything is checked first (SegmentForm, StepForm, the ids): with a single error nothing changes. Then,
    in one transaction, the new exclusions, the ones taken away, the steps (a list replaces all the steps placed by
    hand; null leaves them) and the new state; then the work starts as with the Process button.
    Without changes it is a plain Rerun. Not while the recording is processed, nor once it is approved (409).
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if recording.status == Recording.Status.APPROVED or recording.is_being_processed():
        return JsonResponse({"errors": ["It is being processed, or approved: nothing changed."]}, status=409)
    if not recording.segments.filter(category=Segment.Category.PHASE).exists():  # deleted on the Segment page
        return JsonResponse({"errors": ["Add a phase and save first."]}, status=400)
    try:
        body = json.loads(request.body)
        exclusions, steps = body["exclusions"], body["steps"]
    except (ValueError, KeyError, TypeError):  # not JSON, not a dictionary, or without its two keys
        return JsonResponse({"errors": [NOT_CHANGES]}, status=400)
    restore = body.get("restore", [])
    lists = isinstance(exclusions, list) and isinstance(steps, list | None)  # steps null: leave them as they are
    if not lists or not all(isinstance(item, dict) for item in exclusions + (steps or [])):
        return JsonResponse({"errors": [NOT_CHANGES]}, status=400)
    if not isinstance(restore, list) or not all(type(item) is int for item in restore):
        return JsonResponse({"errors": [NOT_CHANGES]}, status=400)
    # Only the exclusions an earlier review made on this recording come back from the review page.
    brought_back = recording.segments.filter(pk__in=restore, category=Segment.Category.EXCLUSION, source="review")
    if brought_back.count() != len(set(restore)):
        return JsonResponse(
            {"errors": ["A breath to bring back was not excluded by a review: reload the page."]}, status=400
        )

    duration = recording.duration
    exclusion_forms = [SegmentForm(item | {"category": "exclusion"}, duration=duration) for item in exclusions]
    step_forms = [StepForm(item, duration=duration) for item in steps or []]
    errors = []
    for kind, forms in (("Exclusion", exclusion_forms), ("Step", step_forms)):
        for number, form in enumerate(forms, start=1):
            if not form.is_valid():
                for name, messages_ in form.errors.items():
                    where = "" if name == "__all__" else f"{name.replace('_', ' ')}: "
                    errors += [f"{kind} {number}: {where}{message}" for message in messages_]
    if errors:
        return JsonResponse({"errors": errors}, status=400)

    if exclusion_forms or steps is not None or restore:
        with transaction.atomic():  # all the changes and the new state, or nothing
            brought_back.delete()
            for form in exclusion_forms:
                segment = form.save(commit=False)
                segment.recording = recording
                segment.source = "review"
                segment.save()
            if steps is not None:  # the whole list of the steps placed by hand
                recording.segments.filter(category=Segment.Category.PEEP_STEP).delete()
                for form in step_forms:
                    values = form.cleaned_data
                    known = {name: values[name] for name in STEP_PARAMETERS if values[name] is not None}
                    Segment.objects.create(
                        recording=recording,
                        category=Segment.Category.PEEP_STEP,
                        start=values["start"],
                        end=values["end"],
                        source="review",
                        parameters=known,
                    )
            recording.segments_changed(has_phase=True)
            recording.save(update_fields=["status", "process_error", "processing_started_at"])
    return start_work(recording)
