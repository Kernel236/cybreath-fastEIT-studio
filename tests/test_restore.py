"""The restore (lesson 13): a backup put back into a NEW installation with the key that only its owner has; then the
counts compared with the backup, and every recording compared with the one uploaded (its sha256).

As in test_backup.py, age and pg_restore are stand-ins (conftest.py, the fixture backups): the "encryption" is a
plain copy, and pg_restore only receives the dump. The real ones are tried in the container (Task 8 of piano_deploy).
"""

import io
import json
import tarfile

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from cybreath import backup, restore
from cybreath.models import Study

pytestmark = pytest.mark.django_db

KEY = "/restore/key.txt"


@pytest.fixture
def new_installation(backups, monkeypatch):
    """The installation to restore into: its database is empty, and pg_restore (its stand-in) receives the dump.
    The database of the tests stays as it is, so the counts after the "restore" are those of the backup."""
    restored = []
    monkeypatch.setattr(restore, "database_is_empty", lambda: True)
    monkeypatch.setattr(restore, "restore_database", lambda dump: restored.append(dump.read_bytes()))
    return restored


def backed_up(member, file_recording, media_root):
    """A recording uploaded and backed up, then its file gone (the new installation has none). Returns the recording,
    its content, and the backup."""
    recording = file_recording(member)
    path = media_root / recording.file.name
    content = path.read_bytes()
    made = backup.run()
    path.unlink()
    return recording, content, made


def test_a_restore_puts_back_the_database_and_every_recording(
    backups, member, file_recording, media_root, new_installation
):
    recording, content, made = backed_up(member, file_recording, media_root)
    out = io.StringIO()

    call_command("restore", made.file, "--key", KEY, stdout=out)

    assert new_installation == [b"the database"]  # pg_restore received the dump
    assert (media_root / recording.file.name).read_bytes() == content
    text = out.getvalue()
    assert text.startswith("Restored the backup of ") and "1 user, 1 study" in text and "1 recording" in text
    assert "Every recording is identical to the one uploaded." in text


def test_the_summary_says_what_a_backup_holds_and_changes_nothing(backups, member, file_recording, media_root):
    recording, _, made = backed_up(member, file_recording, media_root)
    out = io.StringIO()

    call_command("restore", made.file, "--key", KEY, "--summary", stdout=out)

    text = out.getvalue()
    assert text.startswith("The backup of ") and "1 user, 1 study, 0 patients, 1 recording" in text
    assert "fastEIT" in text
    assert not (media_root / recording.file.name).exists()  # nothing restored


def test_a_key_that_does_not_open_the_backups(backups, monkeypatch):
    made = backup.run()
    no = ["sh", "-c", "echo 'age: error: no identity matched any of the recipients' >&2; exit 1"]
    monkeypatch.setattr(restore, "decrypt_from", lambda path, key: no)

    with pytest.raises(CommandError, match="This key does not open these backups"):
        call_command("restore", made.file, "--key", KEY, "--summary")


def test_a_recording_that_is_not_the_same_is_said(backups, member, file_recording, media_root, new_installation):
    recording, _, made = backed_up(member, file_recording, media_root)
    (backups / "files" / f"{recording.file.name}.age").write_bytes(b"something else")

    with pytest.raises(CommandError, match="is not the same as the one uploaded"):
        call_command("restore", made.file, "--key", KEY)


def test_a_recording_missing_from_the_backups_is_said(backups, member, file_recording, media_root, new_installation):
    recording, _, made = backed_up(member, file_recording, media_root)
    (backups / "files" / f"{recording.file.name}.age").unlink()

    with pytest.raises(CommandError, match="is missing from the backups"):
        call_command("restore", made.file, "--key", KEY)


def test_counts_that_differ_from_the_backup_are_said(backups, member, file_recording, media_root, new_installation):
    _, _, made = backed_up(member, file_recording, media_root)
    Study.objects.create(name="Not in the backup")

    with pytest.raises(CommandError, match="studies: 1 in the backup, 2 now"):
        call_command("restore", made.file, "--key", KEY)


def test_an_installation_that_has_a_database_is_never_overwritten(backups):
    made = backup.run()  # the database of the tests has its tables: like an installation already started

    with pytest.raises(CommandError, match="already has a database"):
        call_command("restore", made.file, "--key", KEY)


def test_a_backup_that_is_not_there(backups):
    with pytest.raises(CommandError, match="No backup cybreath-2020-01-01-000000.tar.age"):
        call_command("restore", "cybreath-2020-01-01-000000.tar.age", "--key", KEY, "--summary")


def test_a_name_that_leads_out_of_the_data_is_never_written(
    backups, member, make_recording, media_root, new_installation
):
    # The database restored comes from the disk of the backups: a recording named ../x must never write outside the
    # data (here the "restored" database is the one of the tests, as the stand-in of pg_restore leaves it).
    recording = make_recording(member)
    type(recording).objects.filter(pk=recording.pk).update(file="../outside.bin")
    (backups / "outside.bin.age").write_bytes(b"not a recording")  # files/../outside.bin.age
    summary = {"created": "2026-11-18T00:00:00+01:00", "app": "0.1.0", "fasteit": "0.7.0a6"}
    summary |= {"counts": backup.counts(), "files": []}
    (backups / "database").mkdir()
    name = "cybreath-2026-11-18-000000.tar.age"
    with tarfile.open(backups / "database" / name, "w") as archive:
        for member, data in [("backup.json", json.dumps(summary).encode()), ("database.dump", b"the database")]:
            info = tarfile.TarInfo(member)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))

    with pytest.raises(CommandError, match="is not the name of a recording"):
        call_command("restore", name, "--key", KEY)

    assert not (media_root.parent / "outside.bin").exists()


def test_the_recordings_restored_are_those_of_the_database(
    backups, member, file_recording, media_root, new_installation
):
    # backup.json lists the files of its moment; the database restored decides which recordings must come back.
    recording, content, _ = backed_up(member, file_recording, media_root)
    summary = {"created": "2026-11-18T00:00:00+01:00", "app": "0.1.0", "fasteit": "0.7.0a6"}
    summary |= {"counts": backup.counts(), "files": []}
    name = "cybreath-2026-11-18-000000.tar.age"
    with tarfile.open(backups / "database" / name, "w") as archive:
        for member_name, data in [("backup.json", json.dumps(summary).encode()), ("database.dump", b"the database")]:
            info = tarfile.TarInfo(member_name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))

    call_command("restore", name, "--key", KEY, stdout=io.StringIO())

    assert (media_root / recording.file.name).read_bytes() == content


def test_the_database_restored_is_brought_to_the_version_of_the_app_before_it_is_read(
    backups, member, file_recording, media_root, monkeypatch
):
    # A backup made by an older version: its tables must get the migrations of this one before the app reads them.
    recording, content, made = backed_up(member, file_recording, media_root)
    steps = []
    monkeypatch.setattr(restore, "database_is_empty", lambda: True)
    monkeypatch.setattr(restore, "restore_database", lambda dump: steps.append("restored"))
    monkeypatch.setattr(restore, "bring_up_to_date", lambda: steps.append("migrated"))

    call_command("restore", made.file, "--key", KEY, stdout=io.StringIO())

    assert steps == ["restored", "migrated"]
    assert (media_root / recording.file.name).read_bytes() == content
