"""The data of the review page: read from the tables fastEIT wrote and from Analysis.review."""

import csv
import io

import pytest

from cybreath import processing
from cybreath.models import Recording, Segment
from cybreath.review import breath_mark, review_data

pytestmark = pytest.mark.django_db


def test_review_data_reads_the_breaths_of_each_phase(processed):
    baseline, trial = review_data(processed().analysis)["phases"]

    assert baseline["breaths"]
    assert {b["mark"] for b in baseline["breaths"]} <= {"used", "valid", "flagged", "excluded"}
    assert all(baseline["start"] <= b["peak"] <= baseline["end"] for b in baseline["breaths"])
    assert sum(b["mark"] == "used" for b in trial["breaths"]) == trial["n_used"]


def test_review_data_reads_the_steps_of_a_trial(processed):
    baseline, trial = review_data(processed().analysis)["phases"]

    assert baseline["steps"] == []
    assert [s["peep_set"] for s in trial["steps"]] == [12, 10, 8, 6]
    assert {b["step"] for b in trial["breaths"] if b["mark"] == "used"} <= {0, 1, 2, 3}


def test_review_data_reads_the_log_with_its_levels(processed):
    phase = review_data(processed().analysis)["phases"][0]

    assert phase["log"]
    assert {line["level"] for line in phase["log"]} <= {"ok", "info", "warning"}


def test_breath_mark_follows_plot_breaths():
    row = {"excluded": "0", "is_valid": "1", "used": "1"}

    assert breath_mark(row) == "used"
    assert breath_mark(row | {"used": "0"}) == "valid"
    assert breath_mark(row | {"is_valid": "0", "used": "0"}) == "flagged"
    assert breath_mark(row | {"excluded": "1", "is_valid": "0", "used": "0"}) == "excluded"


def test_a_phase_that_needs_steps_has_its_message_and_no_breaths(processed):
    phase = review_data(processed(pressure=False).analysis)["phases"][-1]

    assert phase["status"] == "needs_steps" and phase["message"]
    assert phase["steps"] == [] and phase["log"] == []  # its breaths: the next test


def test_an_analysis_made_before_the_review_has_no_signal(processed):
    analysis = processed().analysis
    analysis.review = {"phases": analysis.review["phases"]}  # as Process saved it before lesson 10a

    data = review_data(analysis)

    assert data["signal"] is None and data["image"] is None
    assert data["phases"][0]["breaths"]


def test_review_data_reads_the_exclusions_and_the_pressures_of_fastEIT(processable):
    # The columns of the CSV of fastEIT that the page shows: excluded with its label, the PEEP of each breath.
    recording = processable()
    Segment.objects.create(recording=recording, category="exclusion", label="cough", start=15, end=16)
    processing.run(recording.pk, Recording.claim_for_processing(recording.pk))
    recording.refresh_from_db()

    baseline = review_data(recording.analysis)["phases"][0]

    coughs = [b for b in baseline["breaths"] if b["mark"] == "excluded"]
    assert coughs and all(b["exclusion"] == "cough" for b in coughs)
    used = [b for b in baseline["breaths"] if b["mark"] == "used"]
    assert used and all(b["peep"] is not None and b["driving_pressure"] is not None for b in used)


def test_review_data_shows_the_breaths_of_a_trial_that_needs_steps(processed):
    trial = review_data(processed(pressure=False).analysis)["phases"][-1]

    assert trial["status"] == "needs_steps" and trial["breaths"]
    assert {b["mark"] for b in trial["breaths"]} <= {"valid", "flagged", "excluded"}  # nothing used without steps
    assert all(trial["start"] <= b["start"] and b["end"] <= trial["end"] for b in trial["breaths"])
    assert "breaths_csv" not in trial  # read once, not sent twice


def test_the_times_of_the_breaths_are_exactly_those_of_fastEIT(processed):
    # The steps placed by hand are snapped to these times, and fastEIT compares them with its own: no rounding.
    recording = processed()
    rows = list(csv.DictReader(io.StringIO(recording.analysis.tables.get(phase="trial", name="breaths").content)))

    breaths = review_data(recording.analysis)["phases"][1]["breaths"]

    assert [(b["start"], b["end"]) for b in breaths] == [(float(r["start_time"]), float(r["end_time"])) for r in rows]
