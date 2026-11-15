"""Delete the recordings ticked in a table: ask first, then only the ones the user can delete."""

import pytest
from django.core.files.base import ContentFile

from cybreath.models import Recording, Study, StudyMembership

pytestmark = pytest.mark.django_db

URL = "/recordings/delete/"


def test_the_table_has_a_box_for_every_recording_the_user_can_see(client, member, colleague, study, make_recording):
    # A box to export (lesson 11) for every recording; Delete still deletes only the user's (the others are kept).
    mine = make_recording(member, study=study, filename="mine.bin")
    theirs = make_recording(colleague, study=study, filename="theirs.bin")

    response = client.get(f"/studies/{study.pk}/")

    assert f'name="recording" value="{mine.pk}"' in response.text
    assert f'name="recording" value="{theirs.pk}"' in response.text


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

    assert response.url == "/recordings/"


def test_an_id_that_is_not_a_number_is_ignored(client, member, study):
    response = client.post(URL, {"recording": ["abc"], "back": f"/studies/{study.pk}/"}, follow=True)

    assert response.status_code == 200  # not an error 500
    assert "Tick the recordings you can delete first." in response.text


def test_the_confirmation_names_the_study_of_each_file(client, member, study, make_recording):
    # The same file name in two studies (patient and label are often the name): the last page before an
    # irreversible delete must say which is which.
    other = Study.objects.create(name="I-RESP")
    StudyMembership.objects.create(study=other, user=member)
    one = make_recording(member, study=study, filename="P01_T0.bin")
    two = make_recording(member, study=other, filename="P01_T0.bin")
    three = make_recording(member, filename="P01_T0.bin")  # unassigned

    page = client.post(URL, {"recording": [one.pk, two.pk, three.pk], "back": "/recordings/"}).content.decode()

    assert "P01_T0.bin (I-RESP)" in page
    assert "P01_T0.bin (SPARK)" in page
    assert "P01_T0.bin (Unassigned)" in page


def test_all_recordings_has_no_select_all(client, member, study, make_recording):
    # One click must not tick the recordings of every study at once: that box stays on the page of one group.
    make_recording(member, study=study)

    assert 'id="pick-all"' not in client.get("/recordings/").text
    assert 'id="pick-all"' in client.get(f"/studies/{study.pk}/").text
