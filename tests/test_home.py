"""The studies pages: the column with its counts, the table of a study, the unassigned files."""

import pytest

from cybreath.models import Patient, Recording, Segment, Study, StudyMembership

pytestmark = pytest.mark.django_db


@pytest.fixture
def member(client, user, study):
    """The user, member of the study SPARK and logged in."""
    StudyMembership.objects.create(study=study, user=user)
    client.force_login(user)
    return user


def test_the_studies_open_the_first_study_of_the_user(client, member, study):
    response = client.get("/studies/")

    assert response.status_code == 302
    assert response.url == f"/studies/{study.pk}/"


def test_without_studies_the_page_says_so(client, user):
    client.force_login(user)

    response = client.get("/studies/")

    assert response.status_code == 200
    assert "No studies yet" in response.text


def test_the_column_shows_only_the_studies_of_the_user(client, member, study):
    Study.objects.create(name="I-RESP")

    response = client.get(f"/studies/{study.pk}/")

    assert [s.name for s in response.context["studies"]] == ["SPARK"]
    assert "I-RESP" not in response.text


def test_the_study_of_someone_else_is_not_found(client, member):
    other_study = Study.objects.create(name="I-RESP")

    assert client.get(f"/studies/{other_study.pk}/").status_code == 404


def test_the_column_counts_patients_recordings_people_and_states(
    client, member, study, make_recording, django_user_model
):
    colleague = django_user_model.objects.create_user(username="colleague", password="test-password")
    StudyMembership.objects.create(study=study, user=colleague)
    p01 = Patient.objects.create(study=study, code="P01")
    p02 = Patient.objects.create(study=study, code="P02")
    approved = make_recording(member, study=study, patient=p01)
    approved.status = Recording.Status.APPROVED
    approved.save()
    make_recording(member, study=study, patient=p01)  # no heart rate: missing data
    ready = make_recording(member, study=study, patient=p02)
    ready.heart_rate_bpm = 70  # nothing missing: to do
    ready.save()

    counted = client.get(f"/studies/{study.pk}/").context["studies"][0]

    assert (counted.n_patients, counted.n_recordings, counted.n_members) == (2, 3, 2)
    assert (counted.n_approved, counted.n_missing, counted.n_to_do) == (1, 1, 1)
    assert counted.missing == [("heart rate", 1)]


def test_the_table_shows_patient_label_phases_and_missing_data(client, member, study, make_recording):
    patient = Patient.objects.create(study=study, code="P01")
    recording = make_recording(member, study=study, patient=patient)
    recording.label = "T0"
    recording.save()
    Segment.objects.create(
        recording=recording, category=Segment.Category.PHASE, start=0, end=100, label="tidal", phase_name="baseline"
    )
    Segment.objects.create(
        recording=recording, category=Segment.Category.PHASE, start=110, end=900, label="peep_trial", phase_name="trial"
    )
    Segment.objects.create(recording=recording, category=Segment.Category.EXCLUSION, start=50, end=52)

    response = client.get(f"/studies/{study.pk}/")

    row = response.context["recordings"][0]
    assert row.phases == "baseline (tidal) + trial (PEEP trial)"  # the exclusion is not a phase
    assert row.missing == ["heart rate"]
    assert "no heart rate" in response.text
    assert "P01" in response.text


def test_the_unassigned_files_are_only_those_of_the_user(client, member, make_recording, django_user_model):
    other_user = django_user_model.objects.create_user(username="other", password="test-password")
    make_recording(member, filename="mine.bin")
    make_recording(other_user, filename="theirs.bin")

    response = client.get("/studies/unassigned/")

    assert [r.filename for r in response.context["recordings"]] == ["mine.bin"]
    assert response.context["n_unassigned"] == 1


def test_a_file_that_cannot_be_analysed_says_so(client, member, make_recording):
    recording = make_recording(member, filename="raw.eit")
    recording.analysable = False
    recording.save()

    assert "cannot be analysed" in client.get("/studies/unassigned/").text
