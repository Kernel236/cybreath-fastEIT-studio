"""The Segment page sends the whole list of phases and exclusions at every change: the server checks it and keeps it."""

import json

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from cybreath.forms import clock
from cybreath.models import Analysis, Recording, Segment, Study

pytestmark = pytest.mark.django_db

TRIAL = {"category": "phase", "label": "peep_trial", "phase_name": "trial", "start": 90.0, "end": 280.0}
COUGH = {"category": "exclusion", "label": "cough", "phase_name": "", "start": 150.0, "end": 162.0}


def post(client, recording, segments):
    return client.post(
        reverse("cybreath:save_segments", args=[recording.pk]),
        data=json.dumps({"segments": segments}),
        content_type="application/json",
    )


@pytest.fixture
def recording(member, study, file_recording):
    """A recording of 5 minutes with its file (saving the segments does not read the file)."""
    return file_recording(member, study, duration=300.0)


def saved(recording):
    return list(recording.segments.values_list("category", "label", "start", "end"))


def test_the_segments_are_saved(client, recording):
    response = post(client, recording, [COUGH, TRIAL])

    assert response.status_code == 200
    answer = response.json()["segments"]
    assert [s["label"] for s in answer] == ["peep_trial", "cough"]  # in time order
    assert answer[0]["id"] == recording.segments.get(label="peep_trial").pk
    assert saved(recording) == [("phase", "peep_trial", 90.0, 280.0), ("exclusion", "cough", 150.0, 162.0)]
    assert recording.segments.get(label="peep_trial").source == "manual"


def test_saving_again_replaces_phases_and_exclusions_but_keeps_the_steps(client, recording):
    Segment.objects.create(recording=recording, category="phase", label="tidal", start=0.0, end=50.0)
    step = Segment.objects.create(
        recording=recording, category="peep_step", start=100.0, end=150.0, parameters={"peep": 10}
    )

    assert post(client, recording, [TRIAL]).status_code == 200
    assert saved(recording) == [("phase", "peep_trial", 90.0, 280.0), ("peep_step", "", 100.0, 150.0)]
    assert recording.segments.get(pk=step.pk).parameters == {"peep": 10}


def test_an_empty_list_removes_every_phase_and_exclusion(client, recording):
    post(client, recording, [TRIAL, COUGH])

    assert post(client, recording, []).status_code == 200
    assert saved(recording) == []


def test_a_phase_on_the_whole_file_is_accepted(client, recording):
    whole = TRIAL | {"start": 0.0, "end": 300.0}

    assert post(client, recording, [whole]).status_code == 200


@pytest.mark.parametrize(
    "bounds",
    [
        {"start": 90.0, "end": 300.01},  # past the end of the file
        {"start": -1.0, "end": 30.0},  # before its start
        {"start": 90.0, "end": 80.0},  # ends before it starts
        {"start": 90.0, "end": 90.0},  # no length
    ],
)
def test_a_segment_outside_the_file_or_backwards_is_refused_and_nothing_changes(client, recording, bounds):
    post(client, recording, [TRIAL])
    response = post(client, recording, [COUGH | bounds])

    assert response.status_code == 400
    assert response.json()["errors"]
    assert saved(recording) == [("phase", "peep_trial", 90.0, 280.0)]  # the list saved before


def test_the_message_says_where_the_file_ends(client, recording):
    response = post(client, recording, [TRIAL | {"end": 301.0}])

    assert response.json()["errors"] == ["Segment 1: a segment must end within the file (05:00.0)."]


def test_overlapping_phases_are_refused(client, recording):
    tidal = {"category": "phase", "label": "tidal", "phase_name": "", "start": 0.0, "end": 100.0}
    response = post(client, recording, [tidal, TRIAL])

    assert response.status_code == 400
    assert response.json()["errors"] == ["The phases at 00:00.0 and 01:30.0 overlap."]


def test_two_phases_with_the_same_name_are_refused(client, recording):
    # The export tells the phases apart by their name: two "baseline" would mix their rows.
    first = {"category": "phase", "label": "tidal", "phase_name": "baseline", "start": 0.0, "end": 40.0}
    second = first | {"start": 50.0, "end": 80.0}
    response = post(client, recording, [first, second])

    assert response.status_code == 400
    assert response.json()["errors"] == ['Two phases are named "baseline": give them different names.']


def test_phases_without_a_typed_name_are_accepted(client, recording):
    # Process numbers them ("tidal", "tidal 2"): no name typed is not a name used twice.
    first = {"category": "phase", "label": "tidal", "phase_name": "", "start": 0.0, "end": 40.0}

    assert post(client, recording, [first, first | {"start": 50.0, "end": 80.0}]).status_code == 200


def test_phases_that_touch_are_accepted(client, recording):
    tidal = {"category": "phase", "label": "tidal", "phase_name": "", "start": 0.0, "end": 90.0}

    assert post(client, recording, [tidal, TRIAL]).status_code == 200


def test_an_exclusion_may_overlap_a_phase_and_another_exclusion(client, recording):
    other = COUGH | {"start": 155.0, "end": 170.0}

    assert post(client, recording, [TRIAL, COUGH, other]).status_code == 200


def test_a_step_cannot_be_saved_here(client, recording):
    step = {"category": "peep_step", "label": "", "phase_name": "", "start": 100.0, "end": 150.0}

    assert post(client, recording, [step]).status_code == 400


def test_an_unknown_phase_type_is_refused(client, recording):
    assert post(client, recording, [TRIAL | {"label": "recruitment"}]).status_code == 400


@pytest.mark.parametrize(
    "body",
    [
        "nonsense",
        "[1, 2]",
        '{"segments": "abc"}',
        '{"segments": [1]}',
        '{"other": []}',
        '{"segments": [{"category": "exclusion", "label": "", "phase_name": "", "start": NaN, "end": 5}]}',
    ],
)
def test_a_body_that_is_not_a_list_of_segments_is_refused(client, recording, body):
    url = reverse("cybreath:save_segments", args=[recording.pk])
    response = client.post(url, data=body, content_type="application/json")

    assert response.status_code == 400
    assert response.json()["errors"]


def test_a_colleague_can_save(client, recording, colleague):
    client.force_login(colleague)

    assert post(client, recording, [TRIAL]).status_code == 200


def test_another_study_cannot_save(client, member, file_recording, django_user_model):
    stranger = django_user_model.objects.create_user(username="stranger")
    other = file_recording(stranger, Study.objects.create(name="Other"))

    assert post(client, other, [TRIAL]).status_code == 404


def test_saving_needs_the_csrf_token(recording, member):
    browser = Client(enforce_csrf_checks=True)  # as a real browser: the test client skips the check by default
    browser.force_login(member)

    assert post(browser, recording, [TRIAL]).status_code == 403


def test_saving_without_login_redirects_to_the_login(recording):
    response = post(Client(), recording, [TRIAL])

    assert response.status_code == 302
    assert response["Location"].startswith("/login/")


def test_get_is_not_allowed(client, recording):
    assert client.get(reverse("cybreath:save_segments", args=[recording.pk])).status_code == 405


def approve(recording, user):
    """As if the recording had been processed and approved (lessons 9 and 10)."""
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.APPROVED)
    now = timezone.now()
    Analysis.objects.create(
        recording=recording, fasteit_version="0.7.0a1", processed_at=now, approved_by=user, approved_at=now
    )


def test_changing_the_segments_of_an_approved_recording_withdraws_its_approval(client, recording, member):
    post(client, recording, [TRIAL])
    approve(recording, member)

    assert post(client, recording, [TRIAL, COUGH]).status_code == 200
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS  # its analysis no longer matches: Process again
    assert (recording.analysis.approved_by, recording.analysis.approved_at) == (None, None)


def test_saving_the_same_segments_again_keeps_the_approval(client, recording, member):
    post(client, recording, [COUGH, TRIAL])
    approve(recording, member)

    post(client, recording, [TRIAL, COUGH])  # the same list, in another order
    recording.refresh_from_db()
    assert recording.status == Recording.Status.APPROVED
    assert recording.analysis.approved_by == member


def test_saving_a_phase_makes_the_recording_to_process(client, recording):
    answer = post(client, recording, [TRIAL]).json()
    recording.refresh_from_db()

    assert recording.status == Recording.Status.TO_PROCESS
    # The page updates its badge from the answer, without a reload.
    assert (answer["status"], answer["status_display"]) == ("to_process", "To process")


def test_exclusions_without_a_phase_leave_it_to_segment(client, recording):
    post(client, recording, [COUGH])
    recording.refresh_from_db()

    assert recording.status == Recording.Status.TO_SEGMENT


def test_removing_every_phase_brings_it_back_to_segment(client, recording):
    post(client, recording, [TRIAL])
    post(client, recording, [COUGH])
    recording.refresh_from_db()

    assert recording.status == Recording.Status.TO_SEGMENT


def test_a_time_in_a_message_never_has_60_seconds():
    assert clock(90) == "01:30.0"
    assert clock(119.96) == "02:00.0"  # rounded to a tenth before splitting, not "01:60.0"


def test_a_save_keeps_the_exclusions_made_by_a_review(client, recording):
    # A breath excluded on the review page: its exclusion keeps the source "review" through a Save of the Segment page
    # (the page sends back the whole list, without the sources), so it can still be brought back from the review.
    breath = {"category": "exclusion", "label": "breath 00:16.0", "phase_name": "", "start": 115.95, "end": 116.05}
    Segment.objects.create(recording=recording, source="manual", **TRIAL)
    Segment.objects.create(recording=recording, source="review", **breath)

    post(client, recording, [TRIAL | {"end": 270.0}, breath, COUGH])  # the phase changed, a cough drawn

    sources = dict(recording.segments.values_list("label", "source"))
    assert sources == {"peep_trial": "manual", "breath 00:16.0": "review", "cough": "manual"}


def test_a_phase_name_cannot_be_a_formula(client, recording):
    # The name of a phase is the column phase of the export.
    response = post(client, recording, [TRIAL | {"phase_name": "-5"}])

    assert response.status_code == 400
    assert any(
        "It cannot start with = + - or @: a spreadsheet would read it as a formula." in error
        for error in response.json()["errors"]
    )
    assert saved(recording) == []
