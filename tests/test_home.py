"""The recordings pages: all the recordings of the user, the column of the groups (studies, unassigned) with their
counts, the table of a study, the unassigned files."""

import pytest

from cybreath.models import Patient, Recording, Segment, Study, StudyMembership

pytestmark = pytest.mark.django_db


def test_the_recordings_page_lists_every_recording_the_user_can_see(
    client, member, colleague, study, make_recording, django_user_model
):
    in_study = make_recording(colleague, study=study, filename="in_spark.bin")
    mine = make_recording(member, filename="mine.bin")  # unassigned, uploaded by the user
    stranger = django_user_model.objects.create_user(username="stranger")
    make_recording(stranger, filename="theirs.bin")  # unassigned, of someone else
    make_recording(stranger, study=Study.objects.create(name="I-RESP"), filename="other_study.bin")

    response = client.get("/recordings/")

    assert response.status_code == 200
    assert {r.filename for r in response.context["recordings"]} == {in_study.filename, mine.filename}
    assert response.context["all_recordings"] is True
    assert response.context["n_all"] == 2  # not the recordings of others
    assert "<h1>All recordings</h1>" in response.text
    # The study of each recording is a column of the table: a link to the study, or "Unassigned".
    assert f'href="/studies/{study.pk}/" title="SPARK">SPARK</a>' in response.text  # the title: a long name is cut
    assert "Unassigned</span>" in response.text


def test_without_any_study_the_recordings_are_still_there(client, user, make_recording):
    # Someone working alone, without studies: every file is unassigned, and the page is the same.
    client.force_login(user)
    make_recording(user, filename="alone.bin")

    response = client.get("/recordings/")

    assert [r.filename for r in response.context["recordings"]] == ["alone.bin"]
    assert response.context["studies"] == []


def test_the_column_starts_with_all_the_recordings(client, member, study, make_recording):
    make_recording(member, study=study)
    make_recording(member, filename="mine.bin")

    page = client.get(f"/studies/{study.pk}/")

    assert page.context["n_all"] == 2
    column = page.text[page.text.index('class="study-list"') :]
    assert column.index('href="/recordings/"') < column.index(f'href="/studies/{study.pk}/"')


def test_the_top_bar_says_recordings(client, member):
    page = client.get("/recordings/").text

    assert 'aria-current="page">Recordings</a>' in page
    assert ">Studies</a>" not in page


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
    make_recording(member, study=study, patient=p01, signals=["flow", "volume"])  # no pressure: missing data
    make_recording(member, study=study, patient=p02)  # nothing missing: to do

    counted = client.get(f"/studies/{study.pk}/").context["studies"][0]

    assert (counted.n_patients, counted.n_recordings, counted.n_members) == (2, 3, 2)
    assert (counted.n_approved, counted.n_missing, counted.n_to_do) == (1, 1, 1)
    assert counted.missing == [("airway pressure", 1)]


def test_the_table_shows_patient_label_phases_and_missing_data(client, member, study, make_recording):
    patient = Patient.objects.create(study=study, code="P01")
    recording = make_recording(member, study=study, patient=patient, signals=["flow", "volume"])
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
    assert row.missing == ["airway pressure"]
    assert "no airway pressure" in response.text
    assert "heart rate" not in response.text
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


@pytest.mark.parametrize("role", ["member", "lead", "admin", "alone"])
def test_the_counts_of_the_column_match_the_table(client, study, colleague, make_recording, django_user_model, role):
    person = django_user_model.objects.create_user(
        username="person", is_superuser=role == "admin", is_staff=role == "admin"
    )
    if role in ("member", "lead"):
        lead = StudyMembership.Role.LEAD if role == "lead" else StudyMembership.Role.MEMBER
        StudyMembership.objects.create(study=study, user=person, role=lead)
    make_recording(colleague, study=study, filename="in_spark.bin")
    make_recording(person, filename="mine.bin")
    make_recording(colleague, filename="colleague_unassigned.bin")
    make_recording(colleague, study=Study.objects.create(name="I-RESP"), filename="other_study.bin")
    client.force_login(person)

    context = client.get("/recordings/").context

    rows = len(context["recordings"])
    assert context["n_all"] == rows == sum(s.n_recordings for s in context["studies"]) + context["n_unassigned"]


def test_the_text_says_who_sees_an_unassigned_file(client, member):
    assert "the person who uploaded it and the administrator" in client.get("/recordings/").text


def test_the_old_address_of_the_home_still_works(client, member):
    response = client.get("/studies/")

    assert response.status_code in (301, 302)
    assert response["Location"] == "/recordings/"


def test_the_order_is_the_same_on_every_database(client, member, study, make_recording):
    # A recording without a patient comes after those with one (SQLite and PostgreSQL disagree by default).
    patient = Patient.objects.create(study=study, code="P01")
    make_recording(member, study=study, filename="b_without_patient.bin")
    make_recording(member, study=study, patient=patient, filename="a_with_patient.bin")

    rows = client.get("/recordings/").context["recordings"]

    assert [r.filename for r in rows] == ["a_with_patient.bin", "b_without_patient.bin"]
