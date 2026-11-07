"""The data of the Segment page as JSON: every sample of the signals, and one image."""

from pathlib import Path

import pytest
from django.urls import reverse

from cybreath.models import Study

pytestmark = pytest.mark.django_db


def signals_url(recording):
    return reverse("cybreath:recording_signals", args=[recording.pk])


def test_a_member_gets_the_signals(client, member, study, file_recording):
    recording = file_recording(member, study)
    response = client.get(signals_url(recording))

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert len(response.json()["time"]) == 500
    # The file of a recording never changes: the browser may keep the signals for a day.
    assert "private" in response["Cache-Control"]
    assert "max-age=86400" in response["Cache-Control"]


def test_the_signals_of_another_study_are_not_found(client, member, file_recording, django_user_model):
    stranger = django_user_model.objects.create_user(username="stranger")
    recording = file_recording(stranger, Study.objects.create(name="Other"))

    assert client.get(signals_url(recording)).status_code == 404


def test_a_file_that_cannot_be_analysed_has_no_signals(client, member, study, file_recording):
    recording = file_recording(member, study, analysable=False)

    assert client.get(signals_url(recording)).status_code == 404


def test_a_recording_without_a_file_has_no_signals(client, member, study, make_recording):
    recording = make_recording(member, study)  # demo data: no file

    assert client.get(signals_url(recording)).status_code == 404


def test_a_file_gone_from_the_disk_gives_a_message(client, member, study, file_recording):
    recording = file_recording(member, study)
    Path(recording.file.path).unlink()
    response = client.get(signals_url(recording))

    assert response.status_code == 404
    assert response.json() == {"error": "The file of this recording cannot be read."}
    assert "max-age" not in response.get("Cache-Control", "")  # an error is not kept by the browser


def test_one_frame(client, member, study, file_recording):
    recording = file_recording(member, study)
    response = client.get(reverse("cybreath:recording_frame", args=[recording.pk, 7]))

    assert response.status_code == 200
    assert response.json()["pixels"][0][0] == 7.0


def test_a_frame_outside_the_file(client, member, study, file_recording):
    recording = file_recording(member, study)
    response = client.get(reverse("cybreath:recording_frame", args=[recording.pk, 500]))

    assert response.status_code == 404
    assert response.json() == {"error": "No such frame."}


def test_a_visitor_who_is_not_logged_in_is_sent_to_the_login(client, user, study, file_recording):
    recording = file_recording(user, study)
    response = client.get(signals_url(recording))

    assert response.status_code == 302
    assert response["Location"].startswith("/login/")
