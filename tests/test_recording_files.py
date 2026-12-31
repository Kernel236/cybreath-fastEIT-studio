"""Where the file of a recording goes: a generated name inside MEDIA_ROOT, deleted with the recording."""

import pytest
from django.core.files.base import ContentFile

from cybreath.models import recording_path

pytestmark = pytest.mark.django_db


def test_the_saved_name_is_generated_and_keeps_only_the_extension():
    path = recording_path(None, "Rossi_Mario_T0.BIN")

    assert path.startswith("recordings/")
    assert path.endswith(".bin")
    assert "Rossi" not in path  # a patient name in the file name never reaches the disk


def test_the_file_is_saved_inside_media_root(user, make_recording, media_root):
    recording = make_recording(user)

    recording.file.save("P01_T0.bin", ContentFile(b"synthetic content"))

    saved = media_root / recording.file.name
    assert saved.exists()
    assert saved.read_bytes() == b"synthetic content"


def test_deleting_a_recording_deletes_its_file(user, make_recording, media_root, django_capture_on_commit_callbacks):
    recording = make_recording(user)
    recording.file.save("P01_T0.bin", ContentFile(b"synthetic content"))
    saved = media_root / recording.file.name

    with django_capture_on_commit_callbacks(execute=True):  # what happens when the transaction is saved
        recording.delete()

    assert not saved.exists()
