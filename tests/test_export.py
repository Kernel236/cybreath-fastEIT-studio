"""What the export of a recording contains (decided on 2026-11-12): three tables at most, the breaths used only."""

import csv
import io
import zipfile
from datetime import date, datetime

import pytest
from django.conf import settings
from django.utils import timezone

from cybreath import processing
from cybreath.export import check_selection, combined_tables, export_tables, readme_text, zip_bytes, zip_name
from cybreath.models import Analysis, Patient, Recording, ResultTable, Segment, Study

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
    assert not columns & {"peep_from", "peep_to", "plateau_from", "plateau_to"}  # where fastEIT read: for the method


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


# ---------------------------------------------------------------------------------------------------------------
# Lesson 11: the export of several recordings, checked first (check_selection), then one zip.


def analysed(make_recording, user, study, code, label, phases=("trial",), status="approved", version="0.7.0a3"):
    """A recording with an analysis of these phases, without Process: what check_selection reads."""
    patient = Patient.objects.get_or_create(study=study, code=code)[0] if code else None
    recording = make_recording(user, study, patient=patient, label=label, status=status, filename=f"{code}_{label}.bin")
    review = {"phases": [{"name": name} for name in phases]}
    Analysis.objects.create(recording=recording, fasteit_version=version, processed_at=timezone.now(), review=review)
    return recording


def test_only_the_approved_recordings_go_in_the_others_are_left_out_with_their_state(member, study, make_recording):
    approved = analysed(make_recording, member, study, "P01", "supine")
    to_review = analysed(make_recording, member, study, "P02", "supine", status="to_review")
    never = make_recording(member, study, label="park bench")

    selection = check_selection([approved, to_review, never])

    assert selection.included == [approved]
    assert selection.left_out == [(to_review, "To review"), (never, "To segment")]
    assert selection.problems == [] and selection.versions == {"0.7.0a3": 1} and selection.n_phases == 1


def test_a_recording_without_patient_or_label_blocks(member, study, make_recording):
    no_patient = analysed(make_recording, member, study, None, "supine")
    no_label = analysed(make_recording, member, study, "P02", "")

    problems = check_selection([no_patient, no_label]).problems

    keys = "The rows of the export are told apart by patient, label and phase."
    assert problems == [(f"None_supine.bin: no patient. {keys}", [no_patient]), (f"P02: no label. {keys}", [no_label])]


def test_the_same_patient_label_and_phase_twice_blocks(member, study, make_recording):
    first = analysed(make_recording, member, study, "P01", "supine", phases=("baseline", "trial"))
    again = analysed(make_recording, member, study, "P01", "supine", phases=("trial",))

    problems = check_selection([first, again]).problems

    message = 'P01 · supine: two recordings with the same patient, label and phase "trial": give one another label.'
    assert problems == [(message, [first, again])]


def test_three_recordings_or_two_shared_phases_are_one_message_each(member, study, make_recording):
    a = analysed(make_recording, member, study, "P01", "supine", phases=("baseline", "trial"))
    b = analysed(make_recording, member, study, "P01", "supine", phases=("baseline", "trial"))
    c = analysed(make_recording, member, study, "P01", "supine", phases=("trial",))

    problems = check_selection([a, b, c]).problems

    assert problems == [
        ('P01 · supine: two recordings with the same patient, label and phase "baseline": give one another label.',
         [a, b]),
        ('P01 · supine: 3 recordings with the same patient, label and phase "trial": give one another label.',
         [a, b, c]),
    ]  # fmt: skip


def test_an_approved_recording_without_analysis_is_left_out_as_such(member, study, make_recording):
    recording = make_recording(member, study, label="supine", status="approved")  # never processed: no analysis

    assert check_selection([recording]).left_out == [(recording, "No analysis")]


def test_two_versions_of_fastEIT_are_counted(member, study, make_recording):
    new = analysed(make_recording, member, study, "P01", "supine")
    old = analysed(make_recording, member, study, "P02", "supine", version="0.7.0a2")

    assert check_selection([new, old]).versions == {"0.7.0a2": 1, "0.7.0a3": 1}


def processed_as(processable, study, code, label, pressure):
    """A recording through Process with its patient and label (the keys of the export rows)."""
    recording = processable(pressure=pressure)
    recording.patient = Patient.objects.create(study=study, code=code)
    recording.label = label
    recording.save()
    processing.run(recording.pk, Recording.claim_for_processing(recording.pk))
    recording.refresh_from_db()
    return recording


def test_the_phases_of_every_recording_in_the_same_tables(processable, study):
    trial = processed_as(processable, study, "P01", "supine", pressure=True)  # baseline and trial
    tidal = processed_as(processable, study, "P02", "supine", pressure=False)  # baseline (the trial needs steps)

    tables = combined_tables([trial.analysis, tidal.analysis])

    keys = [(row["patient_id"], row["phase"]) for row in rows(tables["recordings"])]
    assert keys == [("P01", "baseline"), ("P01", "trial"), ("P02", "baseline")]
    used = sum(phase.get("n_used") or 0 for r in (trial, tidal) for phase in r.analysis.review["phases"])
    assert len(rows(tables["breaths"])) == used
    assert {row["patient_id"] for row in rows(tables["steps"])} == {"P01"}


def test_the_readme_says_what_the_files_are_and_no_name_of_people(member, study, make_recording):
    new = analysed(make_recording, member, study, "P01", "supine")
    old = analysed(make_recording, member, study, "P02", "supine", version="0.7.0a2")

    text = readme_text([new, old], now=datetime(2026, 11, 15, 10, 42))

    lines = text.splitlines()
    assert lines[0] == "CyBreath - fastEIT Studio: the tables of 2 recordings (2 phases)"
    assert lines[1:4] == [
        "Study: SPARK",
        "Exported on 2026-11-15 at 10:42",
        f"Analysed with fastEIT 0.7.0a2 (1 recording), 0.7.0a3 (1 recording); app cybreath-fasteit-studio "
        f"{settings.APP_VERSION}",
    ]
    assert "https://kernel236.github.io/fastEIT/0.7/export/" in text
    assert lines[-1] == "Approved recordings only. Research use only."
    assert member.username not in text


def test_the_readme_says_how_to_cite_fastEIT(member, study, make_recording):
    # Whoever receives the tables knows what to cite: the version above and the DOI of all the versions of fastEIT
    # (Zenodo), which stays right after the next release (fastEIT 1.0.0, 2026-12-29).
    recording = analysed(make_recording, member, study, "P01", "supine")

    lines = readme_text([recording], now=datetime(2026, 11, 15)).splitlines()

    assert lines[3].startswith("Analysed with fastEIT ")
    assert lines[4] == "Cite fastEIT with its version and https://doi.org/10.5281/zenodo.25733369"


def test_the_readme_of_a_recording_not_approved(member, study, make_recording):
    recording = analysed(make_recording, member, study, "P01", "supine", status="to_review")

    assert readme_text([recording], now=datetime(2026, 11, 15)).splitlines()[-1] == (
        "Not approved: To review. Research use only."
    )


def test_the_readme_says_how_the_regions_are_named(member, study, make_recording):
    recording = analysed(make_recording, member, study, "P01", "supine")

    text = readme_text([recording], now=datetime(2026, 11, 15))

    assert "The regions are columns: index__region, e.g. compliance__dorsal, collapse__ventral." in text


def test_the_name_of_the_zip(member, study, make_recording):
    supine = analysed(make_recording, member, study, "P01", "supine")
    park_bench = analysed(make_recording, member, study, "P01", "park bench")
    other = analysed(make_recording, member, Study.objects.create(name="A/B: ü"), "P09", "supine")
    day = date(2026, 11, 15)

    assert zip_name([supine], day) == "P01_supine_2026-11-15.zip"
    assert zip_name([park_bench], day) == "P01_park_bench_2026-11-15.zip"  # a name safe for every system
    assert zip_name([supine, park_bench], day) == "SPARK_2026-11-15.zip"
    assert zip_name([other, other], day) == "AB_ü_2026-11-15.zip"
    assert zip_name([supine, other], day) == "recordings_2026-11-15.zip"  # two studies
    no_patient = make_recording(member, study)
    assert zip_name([no_patient], day) == f"recording-{no_patient.pk}_2026-11-15.zip"


def test_the_zip_has_the_tables_and_the_readme():
    content = zip_bytes({"recordings": "a,b\n1,2\n", "breaths": "a\n3\n"}, "Read me")

    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert archive.namelist() == ["recordings.csv", "breaths.csv", "README.txt"]
        assert archive.read("recordings.csv").decode() == "a,b\n1,2\n"
        assert archive.read("README.txt").decode() == "Read me"


def test_an_old_formula_blocks_the_export(member, study, make_recording):
    # The export writes the tables Process saved: their keys are checked, not the information of today (a code
    # changed in the admin does not send the recording back to Process). Written before the rule of the forms.
    recording = analysed(make_recording, member, study, "P01", "supine", phases=("trial",))
    ResultTable.objects.create(
        analysis=recording.analysis,
        phase="trial",
        name="recordings",
        content="patient_id,label,phase\n@P01,=1+1,+trial\n",
    )

    problems = [message for message, _ in check_selection([recording]).problems]

    assert problems == [
        'P01_supine.bin: the patient code "@P01" cannot start with = + - or @: a spreadsheet would read it as a '
        "formula. Change it, then Process and approve the recording again.",
        'P01_supine.bin: the label "=1+1" cannot start with = + - or @: a spreadsheet would read it as a formula. '
        "Change it, then Process and approve the recording again.",
        'P01_supine.bin: the phase "+trial" cannot start with = + - or @: a spreadsheet would read it as a formula. '
        "Change it, then Process and approve the recording again.",
    ]


def test_a_semicolon_in_a_saved_key_blocks_the_export(member, study, make_recording):
    # Excel in Italian opens a CSV splitting the cells at ";": "a;=1+1" would become a cell "=1+1".
    recording = analysed(make_recording, member, study, "P01", "supine")
    ResultTable.objects.create(
        analysis=recording.analysis,
        phase="trial",
        name="recordings",
        content="patient_id,label,phase\nP01,a;=1+1,trial\n",
    )

    assert [message for message, _ in check_selection([recording]).problems] == [
        'P01_supine.bin: the label "a;=1+1" cannot contain ; or a tab or a new line: a spreadsheet could split the '
        "cell there. Change it, then Process and approve the recording again."
    ]
