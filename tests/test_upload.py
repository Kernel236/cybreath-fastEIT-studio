"""The upload of one file: saved with a generated name, read by fastEIT, refused when it should be."""

import pytest

from cybreath.models import Recording, Study, StudyMembership

pytestmark = pytest.mark.django_db

URL = "/recordings/upload/"


@pytest.fixture
def member(client, user, study):
    """The user, member of the study SPARK and logged in."""
    StudyMembership.objects.create(study=study, user=user)
    client.force_login(user)
    return user


def upload(client, path, study=None):
    with open(path, "rb") as file:
        data = {"file": file} if study is None else {"file": file, "study": study.pk}
        return client.post(URL, data)


def test_a_file_becomes_a_recording_of_the_study(client, member, study, synthetic_bin, media_root):
    response = upload(client, synthetic_bin("P01_T0.bin"), study)

    assert response.status_code == 201
    recording = Recording.objects.get(pk=response.json()["id"])
    assert recording.study == study
    assert recording.uploaded_by == member
    assert recording.filename == "P01_T0.bin"  # the name shown, as it was
    assert recording.status == Recording.Status.TO_SEGMENT
    assert (recording.vendor, recording.file_format, recording.fs, recording.n_frames) == ("draeger", "bin", 50.0, 500)
    assert "airway_pressure" in recording.signals
    assert recording.file.name.startswith("recordings/")
    assert "P01" not in recording.file.name  # the name on disk is generated
    assert (media_root / recording.file.name).exists()


def test_without_a_study_the_file_is_unassigned(client, member, synthetic_bin):
    response = upload(client, synthetic_bin())

    assert response.status_code == 201
    assert Recording.objects.get(pk=response.json()["id"]).study is None


def test_the_answer_says_what_is_missing(client, member, study, synthetic_bin):
    response = upload(client, synthetic_bin(ventilator=False), study)

    assert response.json()["missing"] == ["tidal volume", "heart rate", "airway pressure"]


def test_the_same_file_twice_is_refused(client, member, study, synthetic_bin):
    path = synthetic_bin("P01_T0.bin")
    upload(client, path, study)

    response = upload(client, path, study)

    assert response.status_code == 409
    assert "Already uploaded, as P01_T0.bin" in response.json()["error"]
    assert Recording.objects.count() == 1


def test_a_file_fasteit_cannot_read_is_refused_and_not_kept(client, member, study, tmp_path, media_root):
    broken = tmp_path / "broken.bin"
    broken.write_bytes(b"not an EIT file")

    response = upload(client, broken, study)

    assert response.status_code == 422
    assert "fastEIT cannot read this file" in response.json()["error"]
    assert str(media_root) not in response.json()["error"]  # never the path of the file on the server
    assert Recording.objects.count() == 0
    assert not any((media_root / "recordings").glob("*"))  # no file left behind


def test_a_file_that_is_not_eit_is_refused(client, member, study, tmp_path):
    document = tmp_path / "notes.pdf"
    document.write_bytes(b"%PDF")

    response = upload(client, document, study)

    assert response.status_code == 400
    assert "Not an EIT file" in response.json()["error"]


def test_the_study_of_someone_else_is_refused(client, member, synthetic_bin):
    other_study = Study.objects.create(name="I-RESP")

    response = upload(client, synthetic_bin(), other_study)

    assert response.status_code == 400
    assert Recording.objects.count() == 0


def test_a_visitor_who_is_not_logged_in_cannot_upload(client, synthetic_bin):
    response = upload(client, synthetic_bin())

    assert response.status_code == 302
    assert Recording.objects.count() == 0


def test_the_upload_accepts_only_post(client, member):
    assert client.get(URL).status_code == 405


def test_the_upload_page_offers_only_the_studies_of_the_user(client, member, study):
    Study.objects.create(name="I-RESP")

    response = client.get("/upload/")

    assert response.status_code == 200
    assert list(response.context["studies"]) == [study]
    assert "I-RESP" not in response.text


def test_the_upload_page_can_open_on_a_study(client, member, study):
    response = client.get(f"/upload/?study={study.pk}")

    assert response.context["chosen"] == str(study.pk)
    assert f'<option value="{study.pk}" selected>' in response.text


def test_the_upload_page_ignores_the_study_of_someone_else(client, member):
    other_study = Study.objects.create(name="I-RESP")

    response = client.get(f"/upload/?study={other_study.pk}")

    assert response.context["chosen"] == ""  # the unassigned files
