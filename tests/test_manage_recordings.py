"""Change the information of a recording, and delete it: who can, and what changes with it."""

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone

from cybreath.models import Analysis, Patient, Recording, Study, StudyMembership

pytestmark = pytest.mark.django_db


def form_data(recording, **changes):
    """What the browser sends for the form of a recording, with some fields changed."""
    data = {
        "filename": recording.filename,
        "study": recording.study_id or "",
        "patient": recording.patient_id or "",
        "label": recording.label,
        "position": recording.position,
        "interface": recording.interface,
        "tidal_volume_ml": recording.tidal_volume_ml or "",
        "heart_rate_bpm": recording.heart_rate_bpm or "",
        "notes": recording.notes,
        "new_patient": "",
    }
    return data | changes


# Change the information


def test_the_information_page_still_writes_and_empties_the_notes(client, member, study, make_recording):
    recording = make_recording(member, study=study, notes="Old note")
    assert 'name="notes"' in client.get(f"/recordings/{recording.pk}/").content.decode()

    client.post(f"/recordings/{recording.pk}/", form_data(recording, notes=""))

    recording.refresh_from_db()
    assert recording.notes == ""


def test_a_member_renames_a_recording_and_types_its_label(client, member, study, make_recording):
    recording = make_recording(member, study=study)

    response = client.post(
        f"/recordings/{recording.pk}/", form_data(recording, filename="anonymous_01.bin", label="T0")
    )

    assert response.status_code == 302
    assert response.url == f"/studies/{study.pk}/"
    recording.refresh_from_db()
    assert (recording.filename, recording.label) == ("anonymous_01.bin", "T0")


def test_a_new_patient_cannot_be_a_formula(client, member, study, make_recording):
    recording = make_recording(member, study=study)

    response = client.post(f"/recordings/{recording.pk}/", form_data(recording, new_patient="@x"))

    assert "It cannot start with = + - or @: a spreadsheet would read it as a formula." in response.content.decode()
    assert not Patient.objects.filter(code="@x").exists()


def test_an_unassigned_file_goes_to_a_study_with_a_new_patient(client, member, study, make_recording):
    recording = make_recording(member)  # unassigned

    client.post(f"/recordings/{recording.pk}/", form_data(recording, study=study.pk, new_patient="P07"))

    recording.refresh_from_db()
    assert recording.study == study
    assert recording.patient == Patient.objects.get(study=study, code="P07")


def test_an_existing_code_is_reused_not_written_twice(client, member, study, make_recording):
    existing = Patient.objects.create(study=study, code="P07")
    recording = make_recording(member, study=study)

    client.post(f"/recordings/{recording.pk}/", form_data(recording, new_patient="P07"))

    recording.refresh_from_db()
    assert recording.patient == existing
    assert Patient.objects.filter(code="P07").count() == 1


def test_a_patient_of_another_study_is_refused(client, member, study, make_recording):
    other_study = Study.objects.create(name="I-RESP")
    StudyMembership.objects.create(study=other_study, user=member)
    stranger = Patient.objects.create(study=other_study, code="P01")
    recording = make_recording(member, study=study)

    response = client.post(f"/recordings/{recording.pk}/", form_data(recording, patient=stranger.pk))

    assert response.status_code == 200  # the form again, with the error
    assert "The patient belongs to another study." in response.text
    recording.refresh_from_db()
    assert recording.patient is None


def test_a_new_patient_needs_a_study(client, member, make_recording):
    recording = make_recording(member)  # unassigned

    response = client.post(f"/recordings/{recording.pk}/", form_data(recording, new_patient="P07"))

    assert "Assign the recording to a study first" in response.text
    assert not Patient.objects.exists()


def test_a_new_heart_rate_brings_an_approved_recording_back_to_process(client, member, study, make_recording):
    # The analysis used the old heart rate (the cardiac filter): it is old, it cannot stay approved nor be approved.
    recording = make_recording(member, study=study)
    recording.status = Recording.Status.APPROVED
    recording.save()
    Analysis.objects.create(
        recording=recording,
        fasteit_version="0.7.0a1",
        processed_at=timezone.now(),
        approved_by=member,
        approved_at=timezone.now(),
    )

    client.post(f"/recordings/{recording.pk}/", form_data(recording, heart_rate_bpm=80))

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS
    assert recording.analysis.approved_by is None


def test_a_new_file_name_keeps_the_approval(client, member, study, make_recording):
    recording = make_recording(member, study=study)
    recording.status = Recording.Status.APPROVED
    recording.save()

    client.post(f"/recordings/{recording.pk}/", form_data(recording, filename="renamed.bin"))

    recording.refresh_from_db()
    assert recording.status == Recording.Status.APPROVED


def test_the_recording_of_another_study_is_not_found(client, member, make_recording, django_user_model):
    stranger = django_user_model.objects.create_user(username="stranger", password="test-password")
    other_study = Study.objects.create(name="I-RESP")
    recording = make_recording(stranger, study=other_study)

    assert client.get(f"/recordings/{recording.pk}/").status_code == 404


# Move to another study: the same rule as deleting


def test_a_member_renames_the_recording_of_a_colleague(client, member, colleague, study, make_recording):
    recording = make_recording(colleague, study=study)

    client.post(f"/recordings/{recording.pk}/", form_data(recording, filename="renamed.bin", label="T1"))

    recording.refresh_from_db()
    assert (recording.filename, recording.label) == ("renamed.bin", "T1")


def test_a_member_cannot_move_the_recording_of_a_colleague(client, member, colleague, study, make_recording):
    led_study = Study.objects.create(name="I-RESP")
    StudyMembership.objects.create(study=led_study, user=member, role=StudyMembership.Role.LEAD)
    recording = make_recording(colleague, study=study)

    client.post(f"/recordings/{recording.pk}/", form_data(recording, study=led_study.pk))
    client.post(f"/recordings/{recording.pk}/", form_data(recording, study=""))  # to the unassigned files

    recording.refresh_from_db()
    assert recording.study == study  # the disabled field ignores what was sent


def test_the_lead_moves_the_recording_of_a_colleague(client, member, colleague, study, make_recording):
    StudyMembership.objects.filter(user=member).update(role=StudyMembership.Role.LEAD)
    recording = make_recording(colleague, study=study)

    client.post(f"/recordings/{recording.pk}/", form_data(recording, study=""))

    recording.refresh_from_db()
    assert recording.study is None


def test_who_uploaded_the_file_moves_it(client, member, study, make_recording):
    other_study = Study.objects.create(name="I-RESP")
    StudyMembership.objects.create(study=other_study, user=member)
    recording = make_recording(member, study=study)

    client.post(f"/recordings/{recording.pk}/", form_data(recording, study=other_study.pk))

    recording.refresh_from_db()
    assert recording.study == other_study


# Delete


def test_who_uploaded_the_file_deletes_it_and_its_file(
    client, member, study, make_recording, media_root, django_capture_on_commit_callbacks
):
    recording = make_recording(member, study=study)
    recording.file.save("P01_T0.bin", ContentFile(b"synthetic content"))
    saved = media_root / recording.file.name

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(f"/recordings/{recording.pk}/delete/")

    assert response.url == f"/studies/{study.pk}/"
    assert not Recording.objects.exists()
    assert not saved.exists()


def test_the_delete_page_asks_first(client, member, study, make_recording):
    recording = make_recording(member, study=study)

    response = client.get(f"/recordings/{recording.pk}/delete/")

    assert response.status_code == 200
    assert "cannot be undone" in response.text
    assert Recording.objects.exists()


def test_a_member_cannot_delete_the_recording_of_a_colleague(client, member, colleague, study, make_recording):
    recording = make_recording(colleague, study=study)

    response = client.post(f"/recordings/{recording.pk}/delete/")

    assert response.status_code == 403
    assert Recording.objects.exists()


def test_the_lead_deletes_the_recording_of_a_colleague(client, member, colleague, study, make_recording):
    StudyMembership.objects.filter(user=member).update(role=StudyMembership.Role.LEAD)
    recording = make_recording(colleague, study=study)

    client.post(f"/recordings/{recording.pk}/delete/")

    assert not Recording.objects.exists()


def test_the_administrator_deletes_any_recording(admin_client, colleague, study, make_recording):
    recording = make_recording(colleague, study=study)

    admin_client.post(f"/recordings/{recording.pk}/delete/")

    assert not Recording.objects.exists()


def test_after_an_error_the_page_still_shows_the_saved_recording(client, member, study, make_recording):
    other_study = Study.objects.create(name="I-RESP")
    StudyMembership.objects.create(study=other_study, user=member)
    stranger = Patient.objects.create(study=other_study, code="P01")
    recording = make_recording(member, study=study, filename="saved_name.bin")

    response = client.post(
        f"/recordings/{recording.pk}/", form_data(recording, filename="typed_name.bin", patient=stranger.pk)
    )

    assert "<h1>saved_name.bin</h1>" in response.text  # the title: the saved name, not the one just typed
    assert 'value="typed_name.bin"' in response.text  # the form keeps what was typed
