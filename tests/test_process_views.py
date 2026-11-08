"""Start Process from the page, and ask how it is going: two JSON views."""

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from cybreath.models import Recording, Segment, Study

pytestmark = pytest.mark.django_db


def start(client, recording):
    return client.post(reverse("cybreath:start_processing", args=[recording.pk]))


def status_of(client, recording):
    return client.get(reverse("cybreath:recording_status", args=[recording.pk])).json()


def test_a_member_starts_the_processing(client, processable, django_capture_on_commit_callbacks):
    recording = processable()
    with django_capture_on_commit_callbacks(execute=True):  # the work is enqueued when the state is saved
        response = start(client, recording)

    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW  # the immediate backend of the tests ran the work


def test_without_a_phase_it_does_not_start(client, member, study, file_recording):
    recording = file_recording(member, study, status=Recording.Status.TO_PROCESS)
    response = start(client, recording)

    assert response.status_code == 400
    assert response.json() == {"error": "Add a phase and save first."}
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS


def test_twice_is_refused(client, processable):
    recording = processable()
    Recording.objects.filter(pk=recording.pk).update(
        status=Recording.Status.PROCESSING, processing_started_at=timezone.now()
    )

    response = start(client, recording)

    assert response.status_code == 409
    assert response.json() == {"error": "It is already being processed, or it is not ready."}


def test_another_study_cannot_start(client, member, file_recording, django_user_model):
    stranger = django_user_model.objects.create_user(username="stranger")
    other = file_recording(stranger, Study.objects.create(name="Other"), status=Recording.Status.TO_PROCESS)

    assert start(client, other).status_code == 404


def test_starting_needs_the_csrf_token(processable, member):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(member)

    assert start(browser, processable()).status_code == 403


def test_get_is_not_allowed(client, processable):
    assert client.get(reverse("cybreath:start_processing", args=[processable().pk])).status_code == 405


def test_the_status_while_processing(client, processable):
    recording = processable()
    five_seconds_ago = timezone.now() - timezone.timedelta(seconds=5)
    Recording.objects.filter(pk=recording.pk).update(
        status=Recording.Status.PROCESSING, processing_started_at=five_seconds_ago
    )

    status = status_of(client, recording)

    assert (status["status"], status["status_display"], status["error"]) == ("processing", "Processing", "")
    assert status["seconds"] >= 5
    assert status["started_at"].startswith(str(five_seconds_ago.year))


def test_the_status_after_a_failure(client, processable):
    recording = processable()
    Recording.objects.filter(pk=recording.pk).update(process_error="The file of this recording cannot be read.")

    status = status_of(client, recording)

    assert status["status"] == "to_process"
    assert status["error"] == "The file of this recording cannot be read."
    assert (status["started_at"], status["seconds"]) == (None, None)


def test_saving_segments_while_processing_is_refused(client, processable):
    recording = processable()
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.PROCESSING)

    response = client.post(
        reverse("cybreath:save_segments", args=[recording.pk]), data={"segments": []}, content_type="application/json"
    )

    assert response.status_code == 409
    assert response.json() == {"errors": ["Wait: the recording is being processed."]}
    assert recording.segments.filter(category=Segment.Category.PHASE).count() == 2
