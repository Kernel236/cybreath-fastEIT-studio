"""What the export of a recording contains (decided on 2026-11-12): three tables at most, the breaths used only."""

import csv
import io

import pytest

from cybreath import processing
from cybreath.export import export_tables
from cybreath.models import Patient, Recording, Segment

pytestmark = pytest.mark.django_db

QUALITY = {"excluded", "exclusion_label", "is_valid", "used"}


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def test_three_tables_at_most_no_settings_and_no_log(processed):
    assert list(export_tables(processed().analysis)) == ["recordings", "breaths", "steps"]


def test_one_row_per_phase_in_recordings(processed):
    recordings = rows(export_tables(processed().analysis)["recordings"])

    assert [row["phase"] for row in recordings] == ["baseline", "trial"]
    assert recordings[0]["crossing_peep__global"] == ""  # the results of a trial: empty in a tidal row
    assert recordings[0]["label"] == recordings[1]["label"]  # the keys of the same recording


def test_only_the_breaths_used_without_the_columns_of_quality(processed):
    recording = processed()

    breaths = rows(export_tables(recording.analysis)["breaths"])

    assert len(breaths) == sum(phase["n_used"] for phase in recording.analysis.review["phases"])
    assert {row["phase"] for row in breaths} == {"baseline", "trial"}
    columns = set(breaths[0])
    assert not columns & QUALITY and not [name for name in columns if name.startswith("flag_")]


def test_the_steps_of_the_trial(processed):
    steps = rows(export_tables(processed().analysis)["steps"])

    assert [float(step["peep_set"]) for step in steps] == [12, 10, 8, 6]


def test_a_phase_fastEIT_did_not_analyse_is_not_exported(processed):
    tables = export_tables(processed(pressure=False).analysis)  # the trial needs its steps: no tables

    assert list(tables) == ["recordings", "breaths"]
    assert [row["phase"] for row in rows(tables["recordings"])] == ["baseline"]


def test_a_patient_code_with_leading_zeros_stays_text(processable, study):
    recording = processable()
    recording.patient = Patient.objects.create(study=study, code="007")
    recording.save()
    processing.run(recording.pk, Recording.claim_for_processing(recording.pk))
    recording.refresh_from_db()

    assert rows(export_tables(recording.analysis)["recordings"])[0]["patient_id"] == "007"  # not the number 7


def test_two_tidal_phases_and_a_trial(processable):
    recording = processable()
    Segment.objects.create(recording=recording, category="phase", label="tidal", phase_name="after", start=152, end=178)
    processing.run(recording.pk, Recording.claim_for_processing(recording.pk))
    recording.refresh_from_db()

    tables = export_tables(recording.analysis)

    assert [row["phase"] for row in rows(tables["recordings"])] == ["baseline", "trial", "after"]
    assert {row["phase"] for row in rows(tables["breaths"])} == {"baseline", "trial", "after"}
    assert {row["phase"] for row in rows(tables["steps"])} == {"trial"}
