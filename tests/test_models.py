"""The rules that the models and the database enforce."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.utils import timezone

from cybreath.models import Analysis, Patient, Recording, ResultTable, Segment, Study, StudyMembership

# Every test here reads or writes the database.
pytestmark = pytest.mark.django_db


def test_a_person_is_once_in_a_study(user, study):
    StudyMembership.objects.create(study=study, user=user)

    with pytest.raises(IntegrityError):
        StudyMembership.objects.create(study=study, user=user, role=StudyMembership.Role.LEAD)


def test_the_studies_of_a_user_go_through_the_membership(user, study):
    StudyMembership.objects.create(study=study, user=user, role=StudyMembership.Role.LEAD)

    assert list(user.studies.all()) == [study]


def test_a_patient_code_is_once_in_a_study(study):
    Patient.objects.create(study=study, code="P01")

    with pytest.raises(IntegrityError):
        Patient.objects.create(study=study, code="P01")


def test_the_same_code_can_be_in_two_studies(study):
    other_study = Study.objects.create(name="Other study")
    Patient.objects.create(study=study, code="P01")
    Patient.objects.create(study=other_study, code="P01")

    assert Patient.objects.filter(code="P01").count() == 2


def test_a_new_recording_is_to_segment(user, make_recording):
    recording = make_recording(user)

    assert recording.status == Recording.Status.TO_SEGMENT
    assert recording.study is None  # an unassigned file


def test_the_patient_of_a_recording_comes_from_its_study(user, study, make_recording):
    patient = Patient.objects.create(study=study, code="P01")

    make_recording(user, study=study, patient=patient).full_clean()  # no error


def test_a_patient_from_another_study_is_refused(user, study, make_recording):
    other_study = Study.objects.create(name="Other study")
    patient = Patient.objects.create(study=other_study, code="P01")
    recording = make_recording(user, study=study, patient=patient)

    with pytest.raises(ValidationError) as error:
        recording.full_clean()
    assert "patient" in error.value.message_dict


def test_the_segments_of_a_recording_come_in_time_order(user, make_recording):
    recording = make_recording(user)
    trial = Segment.objects.create(
        recording=recording, category=Segment.Category.PHASE, start=300, end=1500, label="peep_trial"
    )
    baseline = Segment.objects.create(
        recording=recording, category=Segment.Category.PHASE, start=0, end=290, label="tidal", phase_name="baseline"
    )

    assert list(recording.segments.all()) == [baseline, trial]


def test_a_segment_ends_after_it_starts(user, make_recording):
    recording = make_recording(user)

    with pytest.raises(IntegrityError):
        Segment.objects.create(recording=recording, category=Segment.Category.EXCLUSION, start=10, end=5)


def test_a_recording_has_one_analysis(user, make_recording):
    recording = make_recording(user)
    Analysis.objects.create(recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now())

    with pytest.raises(IntegrityError):
        Analysis.objects.create(recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now())


def test_a_result_table_is_once_per_phase_and_name(user, make_recording):
    analysis = Analysis.objects.create(
        recording=make_recording(user), fasteit_version="0.6.0a1", processed_at=timezone.now()
    )
    ResultTable.objects.create(analysis=analysis, phase="baseline", name="breaths", content="patient_id,label\n")
    ResultTable.objects.create(analysis=analysis, phase="trial", name="breaths", content="patient_id,label\n")

    with pytest.raises(IntegrityError):
        ResultTable.objects.create(analysis=analysis, phase="trial", name="breaths", content="patient_id,label\n")


def test_an_approval_has_both_who_and_when(user, make_recording):
    recording = make_recording(user)

    with pytest.raises(IntegrityError):
        Analysis.objects.create(
            recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now(), approved_by=user
        )


def test_a_study_with_patients_cannot_be_deleted(study):
    Patient.objects.create(study=study, code="P01")

    with pytest.raises(ProtectedError):
        study.delete()


def test_a_user_who_uploaded_files_cannot_be_deleted(user, make_recording):
    make_recording(user)

    with pytest.raises(ProtectedError):
        user.delete()


def test_deleting_a_recording_deletes_its_segments_and_results(user, make_recording):
    recording = make_recording(user)
    Segment.objects.create(recording=recording, category=Segment.Category.EXCLUSION, start=10, end=12)
    analysis = Analysis.objects.create(recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now())
    ResultTable.objects.create(analysis=analysis, name="breaths", content="patient_id,label\n")

    recording.delete()

    assert Segment.objects.count() == 0
    assert Analysis.objects.count() == 0
    assert ResultTable.objects.count() == 0


def test_a_patient_without_a_study_is_refused(user, study, make_recording):
    patient = Patient.objects.create(study=study, code="P01")
    recording = make_recording(user, study=None, patient=patient)

    with pytest.raises(ValidationError) as error:
        recording.full_clean()
    assert "patient" in error.value.message_dict


def test_a_segment_cannot_be_empty(user, make_recording):
    recording = make_recording(user)

    with pytest.raises(IntegrityError):
        Segment.objects.create(recording=recording, category=Segment.Category.EXCLUSION, start=10, end=10)


# The states of Process: claimed once, finished only from Processing, a failure goes back with its message.


def test_only_one_claim_wins(user, make_recording):
    # Two clicks, two windows or two people: the database lets only one of them start the work.
    recording = make_recording(user, status=Recording.Status.TO_PROCESS)

    assert Recording.claim_for_processing(recording.pk) is not None  # the time of the claim: the ticket of the run
    assert Recording.claim_for_processing(recording.pk) is None
    recording.refresh_from_db()
    assert recording.status == Recording.Status.PROCESSING
    assert recording.processing_started_at is not None


def test_rerun_claims_a_recording_to_review(user, make_recording):
    # Rerun on the review page: the same work again, with the same segments.
    recording = make_recording(user, status=Recording.Status.TO_REVIEW)

    assert Recording.claim_for_processing(recording.pk) is not None


def test_an_approved_recording_is_not_claimed(user, make_recording):
    recording = make_recording(user, status=Recording.Status.APPROVED)

    assert Recording.claim_for_processing(recording.pk) is None


def test_a_recording_to_segment_cannot_be_processed(user, make_recording):
    recording = make_recording(user)  # To segment: no phase saved yet

    assert Recording.claim_for_processing(recording.pk) is None


def test_a_stale_processing_can_be_claimed_again(user, make_recording):
    # The worker was off, or died: after STALE_AFTER without a sign of it, the work can start again.
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    recording = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=long_ago)

    assert Recording.claim_for_processing(recording.pk) is not None


def test_a_recording_being_processed_is_not_claimed_again(user, make_recording):
    recent = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=timezone.now())

    assert Recording.claim_for_processing(recent.pk) is None


def test_a_long_queue_is_never_taken_for_dead(user, make_recording):
    # Process on twenty ticked recordings: all claimed in the same second, the worker does one at a time. While it
    # works on one, the others only wait, however long ago they were claimed.
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    queued = {"status": Recording.Status.PROCESSING, "processing_started_at": long_ago}
    waiting = [make_recording(user, filename=f"P{n:02}.bin", **queued) for n in range(20)]
    at_work = {"status": Recording.Status.PROCESSING, "processing_started_at": timezone.now(), "processing_begun": True}
    make_recording(user, filename="P99.bin", **at_work)  # begun by the worker (processing.run)

    assert all(recording.is_being_processed() for recording in waiting)
    assert Recording.claim_for_processing(waiting[0].pk) is None


def test_a_claim_by_a_person_is_not_a_sign_of_the_worker(user, make_recording):
    # The worker is off: a click on Process somewhere else must not keep a stuck recording from starting again.
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    stuck = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=long_ago)
    other = make_recording(user, filename="P02.bin", status=Recording.Status.TO_PROCESS)

    assert Recording.claim_for_processing(other.pk) is not None  # only joins the queue
    assert not stuck.is_being_processed()
    assert Recording.claim_for_processing(stuck.pk) is not None


def test_a_work_begun_30_minutes_ago_is_dead_even_while_the_queue_moves(user, make_recording):
    # One worker, one recording at a time: a work begun so long ago and never ended hung (or the worker died on it).
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    hung = make_recording(
        user, status=Recording.Status.PROCESSING, processing_started_at=long_ago, processing_begun=True
    )
    done = make_recording(user, filename="P02.bin", status=Recording.Status.TO_REVIEW)
    Analysis.objects.create(recording=done, fasteit_version="1.0.0", processed_at=timezone.now())  # it moves

    assert not hung.is_being_processed()
    assert Recording.claim_for_processing(hung.pk) is not None
    hung.refresh_from_db()
    assert hung.processing_begun is False  # claimed again: it waits in the queue


def test_between_two_recordings_of_the_queue_the_others_still_wait(user, make_recording):
    # One just finished (its analysis saved), the next not started yet: the worker is alive.
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    waiting = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=long_ago)
    done = make_recording(user, filename="P02.bin", status=Recording.Status.TO_REVIEW)
    Analysis.objects.create(recording=done, fasteit_version="1.0.0", processed_at=timezone.now())

    assert waiting.is_being_processed()
    assert Recording.claim_for_processing(waiting.pk) is None


def test_a_queue_without_a_sign_of_life_for_30_minutes_is_taken_for_dead(user, make_recording):
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    waiting = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=long_ago)
    done = make_recording(user, filename="P02.bin", status=Recording.Status.TO_REVIEW)
    Analysis.objects.create(recording=done, fasteit_version="1.0.0", processed_at=long_ago)

    assert not waiting.is_being_processed()
    assert Recording.claim_for_processing(waiting.pk) is not None


def test_a_run_takes_its_ticket_when_it_starts(user, make_recording):
    # The claim was taken when the recording joined the queue; the run starts later and counts from then.
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    recording = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=long_ago)

    ticket = recording.begin_processing(long_ago)

    recording.refresh_from_db()
    assert ticket is not None and ticket > long_ago and recording.processing_started_at == ticket
    assert recording.processing_begun is True
    assert recording.finish_processing(long_ago) is False  # the old ticket ends nothing any more
    assert recording.finish_processing(ticket) is True


def test_a_run_whose_claim_is_gone_does_not_begin(user, make_recording):
    claimed_at = timezone.now()
    recording = make_recording(user, status=Recording.Status.TO_PROCESS)  # the segments changed meanwhile

    assert recording.begin_processing(claimed_at) is None


def test_finish_only_from_processing(user, make_recording):
    # Segments changed meanwhile (To process again): a work that ends later does not say "To review".
    recording = make_recording(user, status=Recording.Status.TO_PROCESS)

    assert recording.finish_processing(timezone.now()) is False
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS


def test_a_finished_work_is_to_review(user, make_recording):
    recording = make_recording(user, status=Recording.Status.TO_PROCESS)
    claimed_at = Recording.claim_for_processing(recording.pk)

    assert recording.finish_processing(claimed_at) is True
    recording.refresh_from_db()
    assert (recording.status, recording.processing_started_at) == (Recording.Status.TO_REVIEW, None)


def test_a_failure_goes_back_to_process_with_its_message(user, make_recording):
    claimed_at = timezone.now()
    recording = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=claimed_at)

    recording.fail_processing("The file of this recording cannot be read.", claimed_at)
    recording.refresh_from_db()

    assert recording.status == Recording.Status.TO_PROCESS
    assert recording.process_error == "The file of this recording cannot be read."
    assert recording.processing_started_at is None


def test_new_segments_clear_the_error_of_the_last_work(user, make_recording):
    recording = make_recording(user, status=Recording.Status.TO_PROCESS, process_error="old error")

    recording.segments_changed(has_phase=True)

    assert recording.process_error == ""


def test_an_analysis_keeps_a_summary_for_the_review(user, make_recording):
    analysis = Analysis.objects.create(
        recording=make_recording(user), fasteit_version="0.7.0a1", processed_at=timezone.now()
    )

    assert analysis.review == {}


def test_an_old_run_cannot_end_a_newer_claim(user, make_recording):
    # The worker hung; after STALE_AFTER the recording was claimed again. The old run, if it ever ends, must not
    # finish or fail the new one: each run ends only its own claim.
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    recording = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=long_ago)
    new = Recording.claim_for_processing(recording.pk)

    recording.fail_processing("old failure", long_ago)
    assert recording.finish_processing(long_ago) is False
    recording.refresh_from_db()
    assert (recording.status, recording.process_error) == (Recording.Status.PROCESSING, "")
    assert recording.finish_processing(new) is True


def test_a_stale_processing_is_not_being_processed(user, make_recording):
    long_ago = timezone.now() - Recording.STALE_AFTER - timezone.timedelta(minutes=1)
    stale = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=long_ago)

    assert stale.is_being_processed() is False


def test_a_recording_just_claimed_is_being_processed(user, make_recording):
    running = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=timezone.now())

    assert running.is_being_processed() is True


def test_new_information_during_a_run_voids_it(user, make_recording):
    # The run would end with the old tidal volume: it must not say "To review".
    claimed_at = timezone.now()
    recording = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=claimed_at)

    recording.information_changed()
    recording.save()

    assert (recording.status, recording.processing_started_at) == (Recording.Status.TO_PROCESS, None)
    assert recording.finish_processing(claimed_at) is False


# Approve: only a recording "To review" (processed with the segments of today), with who and when.


def processed_recording(user, make_recording, status=Recording.Status.TO_REVIEW):
    recording = make_recording(user, status=status)
    done = {"phases": [{"name": "tidal", "type": "tidal", "status": "done"}]}  # fastEIT analysed its phase
    Analysis.objects.create(recording=recording, fasteit_version="0.7.0a2", processed_at=timezone.now(), review=done)
    return recording


def test_a_recording_to_review_is_approved_with_who_and_when(user, make_recording):
    recording = processed_recording(user, make_recording)

    assert recording.approve(user, recording.analysis.processed_at) is True

    recording.refresh_from_db()
    assert recording.status == Recording.Status.APPROVED
    assert recording.analysis.approved_by == user and recording.analysis.approved_at is not None


@pytest.mark.parametrize("status", ["to_segment", "to_process", "processing", "approved"])
def test_only_a_recording_to_review_is_approved(user, make_recording, status):
    recording = processed_recording(user, make_recording, status=status)

    assert recording.approve(user, recording.analysis.processed_at) is False

    recording.refresh_from_db()
    assert recording.status == status and recording.analysis.approved_by is None


def test_withdrawing_the_approval_goes_back_to_review(user, make_recording):
    recording = processed_recording(user, make_recording)
    recording.approve(user, recording.analysis.processed_at)
    recording.refresh_from_db()

    recording.withdraw_approval()
    recording.save()

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW
    assert (recording.analysis.approved_by, recording.analysis.approved_at) == (None, None)


@pytest.mark.parametrize("status", ["to_review", "approved"])
def test_new_information_makes_the_analysis_old(user, make_recording, status):
    # Patient, label, tidal volume, heart rate or study changed: the tables of fastEIT still have the old ones.
    recording = processed_recording(user, make_recording, status=status)

    recording.information_changed()
    recording.save()

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS
    assert recording.approve(user, recording.analysis.processed_at) is False


def test_an_approval_needs_the_analysis_the_page_showed(user, make_recording):
    # A Rerun from another window made a new analysis: an Approve from the old page must not approve it.
    recording = processed_recording(user, make_recording)
    seen = recording.analysis.processed_at
    Analysis.objects.filter(recording=recording).update(processed_at=seen + timezone.timedelta(seconds=30))

    assert recording.approve(user, seen) is False
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW


def test_a_recording_with_a_phase_not_analysed_is_not_approved(user, make_recording):
    # A trial that needs its steps would disappear from the data of the study without a trace.
    recording = processed_recording(user, make_recording)
    phases = [{"name": "baseline", "status": "done"}, {"name": "trial", "status": "needs_steps"}]
    Analysis.objects.filter(recording=recording).update(review={"phases": phases})
    recording.refresh_from_db()

    assert recording.approval_problem() == (
        'The phase "trial" needs its steps: place them on the Review page and Rerun, or delete the phase on the '
        "Segment page."
    )
    assert recording.approve(user, recording.analysis.processed_at) is False


def test_an_analysis_without_phases_cannot_be_approved(user, make_recording):
    recording = make_recording(user, status=Recording.Status.TO_REVIEW)
    Analysis.objects.create(
        recording=recording, fasteit_version="1.0.0", processed_at=timezone.now(), review={"phases": []}
    )

    assert recording.approval_problem() == "The analysis has no phase: add one on the Segment page and Process again."


def test_a_rerun_never_reopens_a_recording_changed_meanwhile(user, make_recording):
    # Read Approved at the start of the request; a colleague changed its information meanwhile (To process).
    recording = make_recording(user, status=Recording.Status.APPROVED)
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.TO_PROCESS)

    assert recording.open_for_rerun() is False
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS


def test_a_rerun_opens_an_approved_recording(user, make_recording):
    recording = make_recording(user, status=Recording.Status.APPROVED)

    assert recording.open_for_rerun() is True
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW


def test_withdrawing_an_approval_clears_its_version(user, make_recording):
    recording = make_recording(user, status=Recording.Status.APPROVED)
    Analysis.objects.create(
        recording=recording,
        fasteit_version="1.0.0",
        processed_at=timezone.now(),
        approved_by=user,
        approved_at=timezone.now(),
        approved_version="1.0.0",
    )

    recording.withdraw_approval()

    analysis = Analysis.objects.get(recording=recording)
    assert (analysis.approved_by, analysis.approved_at, analysis.approved_version) == (None, None, "")


@pytest.mark.django_db
def test_a_work_running_at_the_update_keeps_the_rule_of_its_own_30_minutes(user, make_recording):
    # Migration 0013: a recording Processing when CyBreath was updated may have lost its task (Stop in the middle of a
    # run). Taken as begun, it is taken for dead 30 minutes after its claim, never kept waiting by the rest of a queue.
    import importlib

    from django.apps import apps

    migration = importlib.import_module("cybreath.migrations.0013_recording_processing_begun")
    running = make_recording(user, status=Recording.Status.PROCESSING, processing_started_at=timezone.now())
    waiting = make_recording(user, filename="P02.bin", status=Recording.Status.TO_PROCESS)

    migration.take_the_running_as_begun(apps, None)

    running.refresh_from_db()
    waiting.refresh_from_db()
    assert running.processing_begun and not waiting.processing_begun
