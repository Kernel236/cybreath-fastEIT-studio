"""Process and Rerun of the recordings ticked in the table, and the missing tidal volume typed from its badge."""

import pytest
from django.contrib.messages import get_messages

from cybreath.models import Recording

pytestmark = pytest.mark.django_db

PROCESS = "/recordings/process/"


def messages_of(response):
    return [str(message) for message in get_messages(response.wsgi_request)]


def test_the_bar_offers_process(client, member, study, make_recording):
    make_recording(member, study)

    assert f'formaction="{PROCESS}"' in client.get(f"/studies/{study.pk}/").content.decode()


def test_the_ticked_recordings_ready_go_in_the_queue(client, study, processable):
    first, second = processable(pressure=True), processable(pressure=False)  # segmented: To process

    response = client.post(PROCESS, {"recording": [first.pk, second.pk], "back": f"/studies/{study.pk}/"})

    assert response.status_code == 302 and response.url == f"/studies/{study.pk}/"
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.status == second.status == Recording.Status.TO_REVIEW  # the tests run the queue at once
    assert messages_of(response) == ["2 recordings in the queue of Process: the worker does one at a time."]


def test_a_recording_to_review_is_processed_again(client, processed):
    recording = processed()
    before = recording.analysis.processed_at

    client.post(PROCESS, {"recording": [recording.pk]})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and recording.analysis.processed_at > before


def test_the_others_are_left_out_and_said(client, member, study, file_recording, processable):
    ready = processable(pressure=True)
    never = file_recording(member, study)  # To segment: no phase

    response = client.post(PROCESS, {"recording": [ready.pk, never.pk]})

    never.refresh_from_db()
    assert never.status == Recording.Status.TO_SEGMENT
    assert messages_of(response)[-1] == "Left out (no phase, no file or already processing): P01_T0.bin."


def test_nothing_ready_changes_nothing(client, member, study, file_recording):
    never = file_recording(member, study)

    response = client.post(PROCESS, {"recording": [never.pk]})

    assert messages_of(response) == ["Nothing to process: segment the recordings first (their phases)."]


def test_approved_recordings_ask_first_then_lose_their_approval(client, member, processed):
    recording = processed()
    assert recording.approve(member, recording.analysis.processed_at)

    question = client.post(PROCESS, {"recording": [recording.pk]})

    recording.refresh_from_db()
    assert question.status_code == 200 and "lose their approval" in question.content.decode()
    assert recording.status == Recording.Status.APPROVED  # nothing yet
    client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and recording.analysis.approved_by is None


def test_process_needs_a_post_the_csrf_token_and_visible_recordings(processable, django_user_model, client):
    from django.test import Client

    recording = processable(pressure=True)
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(recording.uploaded_by)
    assert browser.get(PROCESS).status_code == 405
    assert browser.post(PROCESS, {"recording": [recording.pk]}).status_code == 403

    client.force_login(django_user_model.objects.create_user(username="stranger"))
    client.post(PROCESS, {"recording": [recording.pk]})
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS  # not visible to the stranger: untouched
