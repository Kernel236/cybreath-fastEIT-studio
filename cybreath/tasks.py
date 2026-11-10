"""The background work of the app (django.tasks): run by the worker, `manage.py db_worker`, one at a time."""

from datetime import datetime

from django.tasks import task

from . import processing


@task
def process_recording_task(recording_id: int, claimed_at: str) -> None:
    """Process a recording claimed by the Process button (Recording.claim_for_processing).

    claimed_at is the time of the claim as ISO text (the arguments of a task are stored as JSON): the ticket that
    lets this run, and only this one, end the claim.
    """
    processing.run(recording_id, datetime.fromisoformat(claimed_at))
