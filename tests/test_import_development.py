"""The data of development (run.sh: SQLite and media/) into a new installation (lesson 13, Task 9 of piano_deploy).

deploy/import_development.sh runs `manage.py import_development --dump` on the side of development (Django's dumpdata:
the database as JSON, whatever the database), copies the recordings, then runs `manage.py import_development <json>`
in the installation: the recordings checked first (each one there, identical to the one uploaded), then loaddata, then
every object counted. Here both sides are the database of the tests: dumped, emptied (a new installation), loaded.
"""

import io
import json

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from cybreath.first_run import code_file, new_code
from cybreath.models import Recording, StudyMembership

pytestmark = pytest.mark.django_db


def dump(tmp_path):
    """The side of development: its database as JSON."""
    path = tmp_path / "development.json"
    out = io.StringIO()
    call_command("import_development", "--dump", str(path), stdout=out)
    return path, out.getvalue()


def new_installation():
    """The other side: a new installation, its tables made by the migrations and nothing in them. The files stay
    (flush deletes rows with SQL, without the signal that deletes the file of a recording)."""
    call_command("flush", interactive=False, verbosity=0)


def test_the_development_data_come_back_in_a_new_installation(member, study, file_recording, tmp_path):
    recording = file_recording(member, study)
    path, said = dump(tmp_path)
    new_installation()
    assert not get_user_model().objects.exists() and recording.file.storage.exists(recording.file.name)

    out = io.StringIO()
    call_command("import_development", str(path), stdout=out)

    again = Recording.objects.get(pk=recording.pk)  # the same identifiers
    assert again.file.name == recording.file.name and again.sha256 == recording.sha256
    assert StudyMembership.objects.filter(user__username="riccardo", study__name="SPARK").exists()
    assert get_user_model().objects.get(username="riccardo").check_password("test-password")  # the same login
    assert "1 user, 1 study" in said and "1 recording" in said
    text = out.getvalue()
    assert text.startswith("Imported: 1 user, 1 study") and "Every recording is identical to the one uploaded." in text


def test_an_installation_that_is_not_new_is_refused(member, tmp_path):
    path, _ = dump(tmp_path)  # the users are still there: as an installation where the administrator was created

    with pytest.raises(CommandError, match="not a new installation"):
        call_command("import_development", str(path))


def test_a_recording_not_copied_stops_everything_before_loading(member, study, file_recording, tmp_path):
    recording = file_recording(member, study)
    path, _ = dump(tmp_path)
    new_installation()
    recording.file.storage.delete(recording.file.name)

    with pytest.raises(CommandError, match="is missing"):
        call_command("import_development", str(path))

    assert not get_user_model().objects.exists()  # nothing loaded: copy the files, then run it again


def test_a_recording_that_is_not_the_same_stops_everything(member, study, file_recording, media_root, tmp_path):
    recording = file_recording(member, study)
    path, _ = dump(tmp_path)
    new_installation()
    (media_root / recording.file.name).write_bytes(b"something else")

    with pytest.raises(CommandError, match="is not the same as the one uploaded"):
        call_command("import_development", str(path))


def test_the_setup_code_is_no_longer_needed(member, tmp_path):
    path, _ = dump(tmp_path)
    new_installation()
    new_code()  # the new installation printed one; the administrator now comes from development

    call_command("import_development", str(path), stdout=io.StringIO())

    assert not code_file().exists()


def test_the_dump_holds_the_data_not_the_machinery(member, tmp_path):
    path, _ = dump(tmp_path)

    models = {item["model"] for item in json.loads(path.read_text())}

    assert "auth.user" in models and "cybreath.study" in models
    assert not models & {"sessions.session", "contenttypes.contenttype", "auth.permission", "admin.logentry"}


def test_the_check_before_copying_the_recordings(member, tmp_path):
    with pytest.raises(CommandError, match="not a new installation"):
        call_command("import_development", "-", "--check")

    new_installation()
    out = io.StringIO()
    call_command("import_development", "-", "--check", stdout=out)
    assert "This installation is new" in out.getvalue()
