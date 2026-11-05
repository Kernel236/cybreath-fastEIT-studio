"""Delete the recordings ticked in a table: ask first, then only the ones the user can delete."""

import pytest
from django.core.files.base import ContentFile

from cybreath.models import Recording, StudyMembership

pytestmark = pytest.mark.django_db

URL = "/recordings/delete/"


@pytest.fixture
def member(client, user, study):
    StudyMembership.objects.create(study=study, user=user)
    client.force_login(user)
    return user


@pytest.fixture
def colleague(django_user_model, study):
    other = django_user_model.objects.create_user(username="colleague", password="test-password")
    StudyMembership.objects.create(study=study, user=other)
    return other


def test_the_table_has_a_box_only_for_the_recordings_the_user_can_delete(
    client, member, colleague, study, make_recording
):
    mine = make_recording(member, study=study, filename="mine.bin")
    theirs = make_recording(colleague, study=study, filename="theirs.bin")

    response = client.get(f"/studies/{study.pk}/")

    assert f'name="recording" value="{mine.pk}"' in response.text
    assert f'name="recording" value="{theirs.pk}"' not in response.text


def test_the_first_post_asks_and_deletes_nothing(client, member, study, make_recording):
    one = make_recording(member, study=study, filename="one.bin")
    two = make_recording(member, study=study, filename="two.bin")

    response = client.post(URL, {"recording": [one.pk, two.pk], "back": f"/studies/{study.pk}/"})

    assert response.status_code == 200
    assert "Delete 2 recordings?" in response.text
    assert Recording.objects.count() == 2


def test_the_confirmation_deletes_them_and_their_files(
    client, member, study, make_recording, media_root, django_capture_on_commit_callbacks
):
    one = make_recording(member, study=study, filename="one.bin")
    one.file.save("one.bin", ContentFile(b"synthetic"))
    two = make_recording(member, study=study, filename="two.bin")
    saved = media_root / one.file.name

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(URL, {"recording": [one.pk, two.pk], "back": f"/studies/{study.pk}/", "confirm": "yes"})

    assert response.url == f"/studies/{study.pk}/"
    assert not Recording.objects.exists()
    assert not saved.exists()


def test_the_recording_of_a_colleague_is_kept(client, member, colleague, study, make_recording):
    mine = make_recording(member, study=study, filename="mine.bin")
    theirs = make_recording(colleague, study=study, filename="theirs.bin")
    data = {"recording": [mine.pk, theirs.pk], "back": f"/studies/{study.pk}/"}

    asked = client.post(URL, data)
    client.post(URL, data | {"confirm": "yes"})  # even if someone sends the id of the colleague's recording

    assert "Kept, because" in asked.text
    assert list(Recording.objects.values_list("filename", flat=True)) == ["theirs.bin"]


def test_nothing_ticked_goes_back_with_a_message(client, member, study):
    response = client.post(URL, {"back": f"/studies/{study.pk}/"}, follow=True)

    assert "Tick the recordings you can delete first." in response.text


def test_the_way_back_never_leads_to_another_site(client, member, study, make_recording):
    recording = make_recording(member, study=study)

    response = client.post(URL, {"recording": [recording.pk], "back": "https://example.com/", "confirm": "yes"})

    assert response.url == "/studies/"


def test_an_id_that_is_not_a_number_is_ignored(client, member, study):
    response = client.post(URL, {"recording": ["abc"], "back": f"/studies/{study.pk}/"}, follow=True)

    assert response.status_code == 200  # not an error 500
    assert "Tick the recordings you can delete first." in response.text
