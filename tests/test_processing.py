"""Process: what the app prepares for fastEIT, the work in the background, and what it saves."""

from pathlib import Path

import fasteit
import pytest
from django.utils import timezone

from cybreath.fasteit_bridge import read_header
from cybreath.models import Analysis, Recording, ResultTable, Segment
from cybreath.processing import outside_phase_exclusions, phase_inputs, run, same_results
from cybreath.tasks import process_recording_task


def test_outside_the_phases_is_excluded_up_to_the_margin():
    # Before the first phase, the gap of 2 s between the two, after the last; each 0.5 s away from the phases:
    # fastEIT widens every exclusion by 0.5 s, so after that they end exactly on the edges of the phases.
    assert outside_phase_exclusions([(30, 150), (10, 28)], 180, 0.5) == [(0, 9.5), (28.5, 29.5), (150.5, 180)]


def test_a_gap_shorter_than_one_second_is_kept():
    assert outside_phase_exclusions([(10, 28), (28.6, 150)], 180, 0.5) == [(0, 9.5), (150.5, 180)]


def test_no_phase_means_nothing_is_excluded():
    assert outside_phase_exclusions([], 180, 0.5) == []


def test_a_phase_from_the_start_to_the_end_excludes_nothing():
    assert outside_phase_exclusions([(0, 180)], 180, 0.5) == []


def test_the_breathing_file_is_read_by_fastEIT(breathing_bin):
    header = read_header(breathing_bin())

    assert (header["fs"], header["duration"]) == (20.0, 180.0)
    assert "airway_pressure" in header["signals"]
    assert "airway_pressure" not in read_header(breathing_bin("no_pressure.bin", pressure=False))["signals"]


pytestmark = pytest.mark.django_db


# The work: from the segments in the database to the saved analysis.


def process(recording):
    """What the button and the worker do: claim the recording, then run the work with the ticket of the claim."""
    claimed_at = Recording.claim_for_processing(recording.pk)
    assert claimed_at is not None
    run(recording.pk, claimed_at)
    recording.refresh_from_db()


def test_processing_saves_the_analysis_and_its_tables(processable):
    recording = processable()
    process(recording)

    assert recording.status == Recording.Status.TO_REVIEW
    analysis = recording.analysis
    assert analysis.fasteit_version == fasteit.__version__
    assert [p["status"] for p in analysis.review["phases"]] == ["done", "done"]
    assert set(analysis.tables.filter(phase="trial").values_list("name", flat=True)) == {
        "recordings",
        "breaths",
        "steps",
        "settings",
        "log",
    }
    assert set(analysis.tables.filter(phase="baseline").values_list("name", flat=True)) == {
        "recordings",
        "breaths",
        "settings",
        "log",
    }
    assert (analysis.approved_by, analysis.approved_at) == (None, None)


def test_the_inputs_used_are_saved(processable):
    recording = processable()
    recording.study.analysis_settings |= {"ri_levels": [12, 6]}
    recording.study.save()
    process(recording)

    used = recording.analysis.settings_used
    assert used["peep_levels"] == [12, 10, 8, 6] and used["ri_levels"] == [12, 6]
    assert [p["name"] for p in used["phases"]] == ["baseline", "trial"]
    assert ["outside_phases"] * 3 == [label for *_, label in used["exclusions"]]  # before, between, after
    assert used["heart_rate_bpm"] is None


def test_a_recording_with_a_trial_that_needs_steps_is_to_review(processable):
    recording = processable(pressure=False)
    process(recording)

    assert recording.status == Recording.Status.TO_REVIEW
    assert [p["status"] for p in recording.analysis.review["phases"]] == ["done", "needs_steps"]
    assert not recording.analysis.tables.filter(phase="trial").exists()


def test_steps_placed_by_hand_are_used(processable):
    recording = processable(pressure=False)
    for i, level in enumerate((12, 10, 8, 6)):
        start = 30 + 30 * i + 14
        Segment.objects.create(
            recording=recording, category="peep_step", start=start, end=start + 15, parameters={"peep": level}
        )
    process(recording)

    assert [p["status"] for p in recording.analysis.review["phases"]] == ["done", "done"]


def test_two_phases_with_the_same_name_get_a_number(user, make_recording):
    recording = make_recording(user)
    Segment.objects.create(recording=recording, category="phase", label="tidal", start=100, end=200)
    Segment.objects.create(recording=recording, category="phase", label="tidal", start=10, end=90)
    Segment.objects.create(recording=recording, category="exclusion", label="cough", start=20, end=22)

    assert [(p["name"], p["start"]) for p in phase_inputs(recording)] == [("tidal", 10), ("tidal 2", 100)]


def test_a_deleted_recording_is_skipped():
    run(987654, timezone.now())  # no recording with this id: nothing to do, no error


def test_a_file_gone_from_the_disk_fails_with_a_message(processable, media_root):
    recording = processable()
    Path(recording.file.path).unlink()
    process(recording)

    assert recording.status == Recording.Status.TO_PROCESS
    assert recording.process_error == "The file of this recording cannot be read."
    assert str(media_root) not in recording.process_error


def test_the_task_runs_the_processing(processable):
    recording = processable()
    claimed_at = Recording.claim_for_processing(recording.pk)

    process_recording_task.enqueue(recording.pk, claimed_at.isoformat())  # the immediate backend runs it at once
    recording.refresh_from_db()

    assert recording.status == Recording.Status.TO_REVIEW


def test_running_again_replaces_the_analysis_and_its_tables(processable):
    recording = processable()
    process(recording)
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.TO_PROCESS)
    process(recording)

    assert Analysis.objects.filter(recording=recording).count() == 1
    assert ResultTable.objects.filter(analysis__recording=recording).count() == 9  # 4 of the baseline, 5 of the trial


def test_results_of_old_segments_are_not_kept(processable, monkeypatch):
    # The segments change while the work runs: its results belong to the old ones, so nothing is saved.
    import cybreath.processing as processing

    recording = processable()
    real = processing.process_recording

    def meanwhile(*args, **kwargs):
        result = real(*args, **kwargs)
        Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.TO_PROCESS)  # the user saved again
        return result

    monkeypatch.setattr(processing, "process_recording", meanwhile)
    process(recording)

    assert recording.status == Recording.Status.TO_PROCESS
    assert not Analysis.objects.filter(recording=recording).exists()


def test_a_run_whose_claim_was_taken_again_analyses_nothing(processable, monkeypatch):
    # The recording waited in the queue, was taken for dead and claimed again: the old work must not cost minutes.
    import cybreath.processing as processing

    recording = processable()
    first = Recording.claim_for_processing(recording.pk)
    Recording.objects.filter(pk=recording.pk).update(processing_started_at=timezone.now())  # claimed again

    analysed = []
    monkeypatch.setattr(processing, "process_recording", lambda *args, **kwargs: analysed.append(args))
    run(recording.pk, first)

    recording.refresh_from_db()
    assert analysed == []  # run returned before fastEIT
    assert recording.status == Recording.Status.PROCESSING and recording.process_error == ""


def test_a_work_found_again_after_the_worker_was_off_is_analysed(processable):
    # Stop and open again in the middle of a queue: the work waiting in it, claimed long ago, is still its own.
    recording = processable()
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=10)
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.PROCESSING, processing_started_at=long_ago)

    run(recording.pk, long_ago)

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and Analysis.objects.filter(recording=recording).exists()


def test_names_never_collide_even_with_a_typed_name(user, make_recording):
    recording = make_recording(user)
    Segment.objects.create(recording=recording, category="phase", label="tidal", start=10, end=20)
    Segment.objects.create(recording=recording, category="phase", label="tidal", phase_name="tidal 2", start=30, end=40)
    Segment.objects.create(recording=recording, category="phase", label="tidal", start=50, end=60)
    long_name = "x" * 50
    Segment.objects.create(recording=recording, category="phase", label="tidal", phase_name=long_name, start=70, end=80)
    Segment.objects.create(
        recording=recording, category="phase", label="tidal", phase_name=long_name, start=90, end=100
    )

    names = [p["name"] for p in phase_inputs(recording)]
    assert names[:3] == ["tidal", "tidal 2", "tidal 3"]
    assert len(set(names)) == 5 and all(len(name) <= 50 for name in names)  # the phase of a ResultTable: 50 at most


def test_a_phase_fastEIT_cannot_analyse_is_marked_and_the_others_are_kept(processable):
    recording = processable()
    Segment.objects.create(recording=recording, category="phase", label="tidal", phase_name="tiny", start=160, end=161)
    process(recording)

    assert recording.status == Recording.Status.TO_REVIEW
    phases = {p["name"]: p for p in recording.analysis.review["phases"]}
    assert phases["tiny"]["status"] == "failed" and phases["tiny"]["message"]  # the words of fastEIT
    assert (phases["baseline"]["status"], phases["trial"]["status"]) == ("done", "done")


def test_an_error_while_saving_goes_back_with_a_message(processable, monkeypatch):
    from django.db import OperationalError

    def locked(*args, **kwargs):
        raise OperationalError("database is locked")

    recording = processable()
    monkeypatch.setattr(ResultTable.objects, "bulk_create", locked)
    process(recording)

    assert recording.status == Recording.Status.TO_PROCESS
    assert recording.process_error == "Processing failed: OperationalError."


def test_wrong_settings_of_the_study_go_back_with_a_message(processable):
    recording = processable()
    recording.study.analysis_settings = [12, 10]  # typed wrong in the admin: a list, not {"peep_levels": [...]}
    recording.study.save()
    process(recording)

    assert recording.status == Recording.Status.TO_PROCESS
    assert recording.process_error.startswith("Processing failed:")


def test_run_keeps_what_the_review_needs(processable):
    recording = processable()
    process(recording)

    review = recording.analysis.review
    assert len(review["signal"]) == recording.n_frames  # one value per image
    assert len(review["image"]["regions"]) == 8
    assert all("shares" in phase for phase in review["phases"])


def test_admin_does_not_show_the_review(admin_client, processable):
    recording = processable()
    process(recording)

    response = admin_client.get(f"/admin/cybreath/analysis/{recording.analysis.pk}/change/")

    assert response.status_code == 200
    assert b"&quot;signal&quot;" not in response.content  # hundreds of KB of numbers: not a page to read


# The results of two analyses: the same, or not (a Rerun of an approved recording keeps its approval if the same)

RECORDINGS = "patient_id,label,phase,n_breaths,fasteit_version\nP01,T0,baseline,12,{version}\n"
BREATHS = "patient_id,label,phase,breath_id,tiv\nP01,T0,baseline,1,0.25\nP01,T0,baseline,2,0.26\n"


def tables(version="0.7.0a8", breaths=BREATHS, **more):
    return {"baseline": {"recordings": RECORDINGS.format(version=version), "breaths": breaths, **more}}


def test_the_same_results_with_another_version_of_fastEIT():
    assert same_results(tables("0.7.0a6"), tables("0.7.0a8"))


def test_the_settings_and_the_log_are_not_results():
    old = tables(settings="layer,parameter,value\nfasteit,version,0.7.0a6\n", log="level,message\nok,old words\n")
    new = tables(settings="layer,parameter,value\nfasteit,version,0.7.0a8\n", log="level,message\nok,new words\n")

    assert same_results(old, new)


def test_nothing_to_compare_is_not_the_same_results():
    assert not same_results({}, {})
    settings_only = {"baseline": {"settings": "layer,parameter,value\n"}}
    assert not same_results(settings_only, settings_only)


@pytest.mark.parametrize(
    "new",
    [
        tables(breaths=BREATHS.replace("0.26", "0.27")),  # one cell
        tables(breaths=BREATHS.replace("tiv", "tiv,share").replace("0.25", "0.25,0.5").replace("0.26", "0.26,0.5")),
        tables(steps="step,peep\n0,12\n"),  # a table more
        {"baseline": {"recordings": RECORDINGS.format(version="0.7.0a8")}},  # a table less
        {**tables(), "trial": {"recordings": RECORDINGS.format(version="0.7.0a8")}},  # a phase more
    ],
    ids=["a-cell", "a-column-more", "a-table-more", "a-table-less", "a-phase-more"],
)
def test_results_that_differ_in_anything(new):
    assert not same_results(tables(), new)


def test_approve_writes_the_version_of_the_results_approved(member, processed):
    recording = processed()

    assert recording.approve(member, recording.analysis.processed_at)

    assert Analysis.objects.get(recording=recording).approved_version == fasteit.__version__


def test_an_information_changed_drops_an_approval_in_any_state(member, processed):
    # A Rerun of an approved recording that failed: "To process", the approval still on the analysis.
    recording = processed()
    assert recording.approve(member, recording.analysis.processed_at)
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.TO_PROCESS)
    recording.refresh_from_db()

    recording.information_changed()

    assert Analysis.objects.get(recording=recording).approved_by is None
