"""The rules that the models and the database enforce."""

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.utils import timezone

from studies.models import Analysis, Patient, Recording, ResultTable, Segment, Study, StudyMembership

# Every test here reads or writes the database.
pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user(username="riccardo", password="test-password")


@pytest.fixture
def study():
    return Study.objects.create(name="SPARK")


def make_recording(user, study=None, patient=None):
    # A synthetic Dräger .bin of 5 minutes at 50 Hz: what fastEIT would read from its header.
    return Recording.objects.create(
        study=study,
        patient=patient,
        uploaded_by=user,
        filename="P01_T0.bin",
        vendor="draeger",
        file_format="bin",
        analysable=True,
        fs=50.0,
        n_frames=15000,
        duration=300.0,
        signals=["pressure", "flow", "volume"],
    )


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


def test_a_new_recording_is_to_segment(user):
    recording = make_recording(user)

    assert recording.status == Recording.Status.TO_SEGMENT
    assert recording.study is None  # an unassigned file


def test_the_patient_of_a_recording_comes_from_its_study(user, study):
    patient = Patient.objects.create(study=study, code="P01")

    make_recording(user, study=study, patient=patient).full_clean()  # no error


def test_a_patient_from_another_study_is_refused(user, study):
    other_study = Study.objects.create(name="Other study")
    patient = Patient.objects.create(study=other_study, code="P01")
    recording = make_recording(user, study=study, patient=patient)

    with pytest.raises(ValidationError) as error:
        recording.full_clean()
    assert "patient" in error.value.message_dict


def test_the_segments_of_a_recording_come_in_time_order(user):
    recording = make_recording(user)
    trial = Segment.objects.create(
        recording=recording, category=Segment.Category.PHASE, start=300, end=1500, label="peep_trial"
    )
    baseline = Segment.objects.create(
        recording=recording, category=Segment.Category.PHASE, start=0, end=290, label="tidal", phase_name="baseline"
    )

    assert list(recording.segments.all()) == [baseline, trial]


def test_a_segment_ends_after_it_starts(user):
    recording = make_recording(user)

    with pytest.raises(IntegrityError):
        Segment.objects.create(recording=recording, category=Segment.Category.EXCLUSION, start=10, end=5)


def test_a_recording_has_one_analysis(user):
    recording = make_recording(user)
    Analysis.objects.create(recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now())

    with pytest.raises(IntegrityError):
        Analysis.objects.create(recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now())


def test_a_result_table_is_once_per_phase_and_name(user):
    analysis = Analysis.objects.create(
        recording=make_recording(user), fasteit_version="0.6.0a1", processed_at=timezone.now()
    )
    ResultTable.objects.create(analysis=analysis, phase="baseline", name="breaths", content="patient_id,label\n")
    ResultTable.objects.create(analysis=analysis, phase="trial", name="breaths", content="patient_id,label\n")

    with pytest.raises(IntegrityError):
        ResultTable.objects.create(analysis=analysis, phase="trial", name="breaths", content="patient_id,label\n")


def test_an_approval_has_both_who_and_when(user):
    recording = make_recording(user)

    with pytest.raises(IntegrityError):
        Analysis.objects.create(
            recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now(), approved_by=user
        )


def test_a_study_with_patients_cannot_be_deleted(study):
    Patient.objects.create(study=study, code="P01")

    with pytest.raises(ProtectedError):
        study.delete()


def test_a_user_who_uploaded_files_cannot_be_deleted(user):
    make_recording(user)

    with pytest.raises(ProtectedError):
        user.delete()


def test_deleting_a_recording_deletes_its_segments_and_results(user):
    recording = make_recording(user)
    Segment.objects.create(recording=recording, category=Segment.Category.EXCLUSION, start=10, end=12)
    analysis = Analysis.objects.create(recording=recording, fasteit_version="0.6.0a1", processed_at=timezone.now())
    ResultTable.objects.create(analysis=analysis, name="breaths", content="patient_id,label\n")

    recording.delete()

    assert Segment.objects.count() == 0
    assert Analysis.objects.count() == 0
    assert ResultTable.objects.count() == 0


def test_a_patient_without_a_study_is_refused(user, study):
    patient = Patient.objects.create(study=study, code="P01")
    recording = make_recording(user, study=None, patient=patient)

    with pytest.raises(ValidationError) as error:
        recording.full_clean()
    assert "patient" in error.value.message_dict


def test_a_segment_cannot_be_empty(user):
    recording = make_recording(user)

    with pytest.raises(IntegrityError):
        Segment.objects.create(recording=recording, category=Segment.Category.EXCLUSION, start=10, end=10)
