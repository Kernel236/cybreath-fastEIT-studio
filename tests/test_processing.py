"""Process: what the app prepares for fastEIT, the work in the background, and what it saves."""

from pathlib import Path

import fasteit
import pytest

from cybreath.fasteit_bridge import read_header
from cybreath.models import Analysis, Recording, ResultTable, Segment
from cybreath.processing import outside_phase_exclusions, phase_inputs, run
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

    assert (header["fs"], header["duration"]) == (50.0, 180.0)
    assert "airway_pressure" in header["signals"]
    assert "airway_pressure" not in read_header(breathing_bin("no_pressure.bin", pressure=False))["signals"]


pytestmark = pytest.mark.django_db


# The work: from the segments in the database to the saved analysis.


@pytest.fixture
def processable(member, study, file_recording, breathing_bin):
    """A recording of the synthetic breathing file, segmented and saved: a tidal baseline and a PEEP trial."""

    def make(pressure=True):
        study.analysis_settings = {"peep_levels": [12, 10, 8, 6]}
        study.save()
        recording = file_recording(
            member,
            study,
            source=breathing_bin(f"breathing_{pressure}.bin", pressure=pressure),
            status=Recording.Status.TO_PROCESS,
        )
        Segment.objects.create(
            recording=recording, category="phase", label="tidal", phase_name="baseline", start=10, end=28
        )
        Segment.objects.create(
            recording=recording, category="phase", label="peep_trial", phase_name="trial", start=30, end=150
        )
        return recording

    return make


def process(recording):
    """What the button and the worker do: claim the recording, then run the work."""
    assert Recording.claim_for_processing(recording.pk)
    run(recording.pk)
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
    process(recording)

    used = recording.analysis.settings_used
    assert used["peep_levels"] == [12, 10, 8, 6]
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
    run(987654)  # no recording with this id: nothing to do, no error


def test_a_file_gone_from_the_disk_fails_with_a_message(processable, media_root):
    recording = processable()
    Path(recording.file.path).unlink()
    process(recording)

    assert recording.status == Recording.Status.TO_PROCESS
    assert recording.process_error == "The file of this recording cannot be read."
    assert str(media_root) not in recording.process_error


def test_the_task_runs_the_processing(processable):
    recording = processable()
    assert Recording.claim_for_processing(recording.pk)

    process_recording_task.enqueue(recording.pk)  # in the tests the immediate backend runs it at once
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
