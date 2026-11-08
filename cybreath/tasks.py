"""The background work of the app (django.tasks): run by the worker, `manage.py db_worker`, one at a time."""

from django.tasks import task

from . import processing


@task
def process_recording_task(recording_id: int) -> None:
    """Process a recording claimed by the Process button (Recording.claim_for_processing)."""
    processing.run(recording_id)
