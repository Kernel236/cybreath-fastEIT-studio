"""Process: start the work in the background (the worker does it), and say how it is going."""

import logging

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..models import Recording, Segment
from ..tasks import process_recording_task
from .common import analysable_recordings

logger = logging.getLogger(__name__)


def status_json(recording):
    """The state of a recording for the page: while Processing, since when and for how many seconds."""
    started = recording.processing_started_at
    return {
        "status": recording.status,
        "status_display": recording.get_status_display(),
        "error": recording.process_error,
        "started_at": started.isoformat() if started else None,
        "seconds": int((timezone.now() - started).total_seconds()) if started else None,
        # Processing, but for longer than STALE_AFTER: the run is taken for dead, Process can start again.
        "stale": recording.status == Recording.Status.PROCESSING and not recording.is_being_processed(),
    }


@require_POST
def start_processing(request, pk):
    """The Process button: claim the recording ("Processing") and put its work in the queue. Any member.

    A second click, or a second person, finds it claimed: 409. The claim is one UPDATE, already saved (each query
    commits on its own here), so the worker never finds a recording that is not Processing yet. If the work cannot
    be queued, the claim is given back with a message: the recording must not stay Processing with nothing to do.
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if not recording.segments.filter(category=Segment.Category.PHASE).exists():
        return JsonResponse({"error": "Add a phase and save first."}, status=400)
    return start_work(recording)


def queue_work(recording):
    """Claim the recording and put its work in the queue: "queued", "busy" (already claimed, or not ready) or
    "failed" (the queue refused it: the claim is given back, the recording never stays Processing for nothing)."""
    claimed_at = Recording.claim_for_processing(recording.pk)
    if claimed_at is None:
        return "busy"
    try:
        process_recording_task.enqueue(recording.pk, claimed_at.isoformat())
    except Exception:
        logger.exception("Recording %s: the work could not be queued.", recording.pk)
        recording.fail_processing("The work could not be queued: try again.", claimed_at)
        return "failed"
    return "queued"


def start_work(recording):
    """The answer of the Process and Rerun buttons of a page: 202 in the queue, 409 busy, 503 not queued."""
    outcome = queue_work(recording)
    if outcome == "busy":
        return JsonResponse({"error": "It is already being processed, or it is not ready."}, status=409)
    recording.refresh_from_db()
    if outcome == "failed":
        return JsonResponse(status_json(recording) | {"error": recording.process_error}, status=503)
    return JsonResponse(status_json(recording), status=202)


def recording_status(request, pk):
    """How Process is going, as JSON: the page asks it every 2 seconds while the recording is Processing."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    return JsonResponse(status_json(recording))
