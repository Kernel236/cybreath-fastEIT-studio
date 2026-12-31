"""Rerun from the review page with its changes: the breaths excluded and the PEEP steps placed by hand."""

import csv
import io
import json

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from cybreath.models import Recording, Segment
from cybreath.review import review_data

pytestmark = pytest.mark.django_db

# The steps of the synthetic breathing file (trial from 30 to 150 s, 30 s per level), placed by hand.
STEPS = [{"start": 30 + 30 * i + 14, "end": 30 + 30 * i + 29, "peep": level} for i, level in enumerate((12, 10, 8, 6))]


def apply(client, recording, exclusions=(), steps=None, restore=None):
    body = {"exclusions": list(exclusions), "steps": steps} | ({"restore": restore} if restore is not None else {})
    url = reverse("cybreath:apply_review", args=[recording.pk])
    return client.post(url, json.dumps(body), content_type="application/json")


def test_exclude_a_breath_then_rerun(client, processed):
    recording = processed()
    breath = next(b for b in review_data(recording.analysis)["phases"][0]["breaths"] if b["mark"] == "used")
    exclusion = {"start": breath["peak"] - 0.05, "end": breath["peak"] + 0.05, "label": "breath 00:16.0"}

    response = apply(client, recording, exclusions=[exclusion])

    assert response.status_code == 202
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW  # the immediate backend of the tests ran the work at once
    again = next(b for b in review_data(recording.analysis)["phases"][0]["breaths"] if b["peak"] == breath["peak"])
    assert (again["mark"], again["exclusion"]) == ("excluded", "breath 00:16.0")


def test_steps_by_hand_analyse_a_trial_without_pressure(client, processed):
    recording = processed(pressure=False)

    response = apply(client, recording, steps=STEPS)

    assert response.status_code == 202
    recording.refresh_from_db()
    trial = review_data(recording.analysis)["phases"][1]
    assert trial["status"] == "done" and [s["peep_set"] for s in trial["steps"]] == [12, 10, 8, 6]
    saved = recording.segments.filter(category=Segment.Category.PEEP_STEP)
    assert [s.parameters for s in saved] == [{"peep": level} for level in (12, 10, 8, 6)]


def test_the_known_values_of_a_step_are_kept(client, processed):
    recording = processed(pressure=False)
    steps = [STEPS[0] | {"driving_pressure": 13.5, "tidal_volume": 450}, *STEPS[1:]]

    apply(client, recording, steps=steps)

    first = recording.segments.filter(category=Segment.Category.PEEP_STEP).first()
    assert first.parameters == {"peep": 12, "driving_pressure": 13.5, "tidal_volume": 450}


def test_an_empty_list_removes_the_steps_by_hand(client, processed):
    recording = processed(pressure=False)
    apply(client, recording, steps=STEPS)

    apply(client, recording, steps=[])

    assert not recording.segments.filter(category=Segment.Category.PEEP_STEP).exists()


def test_null_steps_leave_the_steps_by_hand(client, processed):
    recording = processed(pressure=False)
    apply(client, recording, steps=STEPS)

    apply(client, recording, steps=None)

    assert recording.segments.filter(category=Segment.Category.PEEP_STEP).count() == 4


def test_nothing_changed_is_a_plain_rerun(client, processed):
    recording = processed()
    before = recording.analysis.processed_at

    assert apply(client, recording).status_code == 202
    recording.refresh_from_db()
    assert recording.analysis.processed_at > before


def test_a_step_without_peep_is_refused_and_nothing_changes(client, processed):
    recording = processed(pressure=False)
    before = recording.analysis.processed_at
    steps = [*STEPS[:3], {"start": 134, "end": 149}]

    response = apply(client, recording, steps=steps)

    assert response.status_code == 400
    assert response.json()["errors"] == ["Step 4: peep: This field is required."]
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and recording.analysis.processed_at == before
    assert not recording.segments.filter(category=Segment.Category.PEEP_STEP).exists()


@pytest.mark.parametrize(
    "exclusion",
    [{"start": 170, "end": 999, "label": "x"}, {"start": 20, "end": 19, "label": "x"}, {"start": "a", "end": 3}],
)
def test_a_wrong_exclusion_is_refused(client, processed, exclusion):
    recording = processed()

    assert apply(client, recording, exclusions=[exclusion]).status_code == 400
    assert not recording.segments.filter(category=Segment.Category.EXCLUSION).exists()


@pytest.mark.parametrize("body", ["not json", "[]", '{"exclusions": 3, "steps": null}', '{"steps": []}'])
def test_something_that_is_not_a_list_of_changes_is_refused(client, processed, body):
    url = reverse("cybreath:apply_review", args=[processed().pk])

    assert client.post(url, body, content_type="application/json").status_code == 400


def test_while_processing_nothing_changes(client, processed):
    recording = processed()
    Recording.objects.filter(pk=recording.pk).update(status="processing", processing_started_at=timezone.now())

    response = apply(client, recording, exclusions=[{"start": 15, "end": 16, "label": "x"}])

    assert response.status_code == 409
    assert not recording.segments.filter(category=Segment.Category.EXCLUSION).exists()


def test_an_approved_recording_is_not_changed_here(client, processed):
    recording = processed()
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.APPROVED)

    assert apply(client, recording, exclusions=[{"start": 15, "end": 16, "label": "x"}]).status_code == 409
    assert not recording.segments.filter(category=Segment.Category.EXCLUSION).exists()


def test_a_stranger_cannot_apply(client, processed, django_user_model):
    recording = processed()
    client.force_login(django_user_model.objects.create_user(username="stranger"))

    assert apply(client, recording).status_code == 404


def test_apply_needs_the_csrf_token(processed, member):
    recording = processed()
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(member)

    assert apply(browser, recording).status_code == 403


def test_the_page_knows_the_steps_the_protocol_and_where_to_apply(client, processed):
    recording = processed(pressure=False)
    Segment.objects.create(recording=recording, category="peep_step", start=44, end=59, parameters={"peep": 12})

    data = client.get(reverse("cybreath:review", args=[recording.pk])).context["page_data"]

    assert data["steps"] == [{"start": 44.0, "end": 59.0, "peep": 12}]
    assert data["peep_levels"] == [12, 10, 8, 6]
    assert data["margin"] == 0.5
    assert data["urls"]["apply"] == reverse("cybreath:apply_review", args=[recording.pk])


def test_steps_snapped_to_the_breaths_of_the_page_keep_all_their_breaths(client, processed):
    # The page snaps a block to the start of its first breath and the end of its last, with the times review_data
    # sends; fastEIT keeps a breath only if it is inside the step. A Dräger time is a fraction of a day: 63.96 s is
    # 63.959999999999994, and rounded it would start after its own breath.
    recording = processed(pressure=False)
    rows = list(csv.DictReader(io.StringIO(recording.analysis.review["phases"][1]["breaths_csv"])))
    long_times = [i for i, row in enumerate(rows) if float(row["start_time"]) != round(float(row["start_time"]), 3)]
    first = next(i for i in long_times if i + 20 <= len(rows))
    breaths = review_data(recording.analysis)["phases"][1]["breaths"]
    blocks = [breaths[first + 5 * k : first + 5 * k + 5] for k in range(4)]
    levels = (12, 10, 8, 6)
    steps = [{"start": b[0]["start"], "end": b[-1]["end"], "peep": p} for b, p in zip(blocks, levels, strict=True)]

    apply(client, recording, steps=steps)

    trial = review_data(recording.analysis)["phases"][1]
    assert [step["n_breaths"] for step in trial["steps"]] == [5, 5, 5, 5]


@pytest.mark.parametrize(
    "step",
    [
        {"start": 170, "end": 999, "peep": 12},  # past the end of the file
        {"start": 60, "end": 50, "peep": 12},  # backwards
        {"start": 44, "end": 59, "peep": "twelve"},  # a PEEP that is not a number
        {"start": 44, "end": 59, "peep": 12, "tidal_volume": -5},  # a negative volume
        {"start": 44, "end": 59, "peep": 12, "driving_pressure": 0},  # fastEIT refuses a ΔP that is not above 0
        {"start": 44, "end": 59, "peep": 12, "plateau": 12},  # a plateau not above the PEEP: the same
    ],
)
def test_a_wrong_step_is_refused_and_nothing_changes(client, processed, step):
    recording = processed(pressure=False)

    assert apply(client, recording, steps=[step]).status_code == 400
    assert not recording.segments.filter(category=Segment.Category.PEEP_STEP).exists()
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW


def excluded_by_the_review(client, recording):
    """Exclude a used breath from the review page and Rerun: the breath and the exclusion that was saved."""
    breath = next(b for b in review_data(recording.analysis)["phases"][0]["breaths"] if b["mark"] == "used")
    exclusion = {"start": breath["peak"] - 0.05, "end": breath["peak"] + 0.05, "label": "breath 00:16.0"}
    apply(client, recording, exclusions=[exclusion])
    recording.refresh_from_db()
    return breath, recording.segments.get(category=Segment.Category.EXCLUSION, source="review")


def test_rerun_brings_back_a_breath_excluded_by_the_review(client, processed):
    recording = processed()
    breath, saved = excluded_by_the_review(client, recording)

    response = apply(client, recording, restore=[saved.pk])

    assert response.status_code == 202
    recording.refresh_from_db()
    assert not recording.segments.filter(pk=saved.pk).exists()
    again = next(b for b in review_data(recording.analysis)["phases"][0]["breaths"] if b["peak"] == breath["peak"])
    assert again["mark"] != "excluded"


@pytest.mark.parametrize("restore", ["drawn", "other recording", "not a list", "not a number"])
def test_restore_takes_only_the_exclusions_of_this_review(client, processed, member, study, make_recording, restore):
    recording = processed()
    drawn = Segment.objects.create(recording=recording, category="exclusion", label="cough", start=12, end=13)
    other = make_recording(member, study, filename="other.bin")
    theirs = Segment.objects.create(recording=other, category="exclusion", label="x", start=1, end=2, source="review")
    sent = {"drawn": [drawn.pk], "other recording": [theirs.pk], "not a list": drawn.pk, "not a number": ["x"]}[restore]

    response = apply(client, recording, restore=sent)

    assert response.status_code == 400
    assert Segment.objects.filter(pk__in=[drawn.pk, theirs.pk]).count() == 2  # nothing deleted
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW  # nothing changed, no work started


def test_the_review_page_knows_which_exclusions_it_made(client, processed):
    recording = processed()
    excluded_by_the_review(client, recording)

    segments = client.get(reverse("cybreath:review", args=[recording.pk])).context["page_data"]["segments"]

    assert [s["source"] for s in segments if s["category"] == "exclusion"] == ["review"]


def test_rerun_with_the_changes_needs_a_phase(client, processed):
    # The Review open in one tab, every phase deleted on the Segment page in another: nothing to analyse.
    recording = processed()
    recording.segments.filter(category=Segment.Category.PHASE).delete()
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.TO_SEGMENT)
    exclusion = {"start": 20.0, "end": 20.5, "label": "cough"}

    response = apply(client, recording, exclusions=[exclusion])

    assert response.status_code == 400 and response.json() == {"errors": ["Add a phase and save first."]}
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_SEGMENT
    assert not recording.segments.filter(label="cough").exists()  # nothing changed
