"""The backups (lesson 13): the database and the files in one archive, encrypted with the padlock of the installation,
in the folder of the backups (an external disk); one a day, the last 14 kept; the app warns when they stop.

pg_dump and age live in the image of the app, not on this computer: here the dump of the database is a stand-in file
and the encryption a plain copy. What is tested is everything around them: what goes in the archive, the folder that
is not there, the last 14, a failure that leaves nothing half written, when one is due, when the app warns. The real
pg_dump and age are tried in the container (Task 8 of piano_deploy).
"""

import json
import tarfile
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from cybreath import backup
from cybreath.models import BackupRun

pytestmark = pytest.mark.django_db


@pytest.fixture
def backups(settings, tmp_path, monkeypatch):
    """The folder of the backups with its mark (its disk is connected), and the stand-ins of pg_dump and age."""
    folder = tmp_path / "backups"
    folder.mkdir()
    (folder / backup.MARK).touch()
    settings.BACKUPS = "/run/media/riccardo/SSD/backups"  # where it is on the computer: only shown
    settings.BACKUP_DIR = folder  # where the backup service sees it
    settings.BACKUP_RECIPIENT = "age1padlock"
    monkeypatch.setattr(backup, "dump_database", lambda path: path.write_bytes(b"the database"))
    monkeypatch.setattr(backup, "encrypt_into", lambda path, recipient: ["sh", "-c", f'cat > "{path}"'])
    return folder


def archives(folder):
    return sorted(path.name for path in folder.glob("cybreath-*.tar.age"))


def old_backups(folder, n):
    """n archives of earlier days, the oldest first."""
    names = [f"cybreath-2026-10-{day:02d}-020000.tar.age" for day in range(1, n + 1)]
    for name in names:
        (folder / name).write_bytes(b"an old backup")
    return names


def ran(hours_ago, ok=True, message=""):
    started = timezone.now() - timedelta(hours=hours_ago)
    return BackupRun.objects.create(started_at=started, finished_at=started, ok=ok, message=message)


def test_a_backup_holds_the_database_the_files_and_a_summary(backups, member, file_recording, media_root):
    recording = file_recording(member)
    (media_root / "tmp").mkdir(exist_ok=True)
    (media_root / "tmp" / "upload-in-progress.part").write_bytes(b"half a file")  # never in a backup
    (media_root / ".setup_code").write_text("a hash")

    run = backup.run()

    assert run.ok and run.finished_at and run.message == ""
    assert archives(backups) == [run.file] and run.size == (backups / run.file).stat().st_size
    with tarfile.open(backups / run.file) as archive:
        names = archive.getnames()
        summary = json.load(archive.extractfile("backup.json"))
        assert archive.extractfile("database.dump").read() == b"the database"
    assert f"media/{recording.file.name}" in names
    assert not [name for name in names if "tmp/" in name or "setup_code" in name]
    assert summary["counts"]["recordings"] == 1 and summary["counts"]["users"] == 1
    assert {"created", "app", "fasteit"} <= summary.keys()


def test_without_its_mark_the_folder_is_not_the_disk_of_the_backups(backups):
    (backups / backup.MARK).unlink()  # the disk is not connected: an empty folder, or nothing

    run = backup.run()

    assert not run.ok and "is its disk connected" in run.message
    assert archives(backups) == []


def test_the_last_14_are_kept_and_nothing_else_is_touched(backups):
    names = old_backups(backups, 15)
    (backups / "notes.txt").write_text("a file of Riccardo on the same disk")

    run = backup.run()

    kept = archives(backups)
    assert len(kept) == backup.KEEP == 14 and run.file in kept
    assert names[0] not in kept and names[1] not in kept  # the two oldest made room
    assert (backups / "notes.txt").exists()


def test_a_failed_backup_leaves_nothing_half_written_and_keeps_the_old_ones(backups, monkeypatch):
    names = old_backups(backups, 15)
    monkeypatch.setattr(backup, "encrypt_into", lambda path, recipient: ["sh", "-c", "cat > /dev/null; exit 1"])

    run = backup.run()

    assert not run.ok and run.message
    assert archives(backups) == names  # none deleted
    assert not list(backups.glob("*.partial"))


def test_one_is_due_a_day_after_the_last_good_one():
    assert backup.is_due()  # never made
    ran(hours_ago=2)
    assert not backup.is_due()
    ran(hours_ago=1, ok=False, message="disk full")  # a failure does not count
    assert not backup.is_due()
    BackupRun.objects.filter(ok=True).update(started_at=timezone.now() - timedelta(hours=25))
    assert backup.is_due()


def test_the_command_makes_one_now_or_only_when_due(backups):
    call_command("backup", "--if-due")
    call_command("backup", "--if-due")  # the second: the first one is an hour old at most
    assert BackupRun.objects.count() == 1

    call_command("backup")  # by hand: always
    assert BackupRun.objects.filter(ok=True).count() == 2


def test_in_development_there_is_no_warning(settings):
    settings.BACKUPS = ""  # run.sh: no backups at all

    assert backup.warning() is None


def test_the_warning_of_the_app(backups):
    assert "No backup yet" in backup.warning()

    ran(hours_ago=30)
    assert backup.warning() is None

    ran(hours_ago=1, ok=False, message="The folder of the backups is not there: is its disk connected?")
    assert backup.warning() is None  # one failure, but the last good one is recent

    BackupRun.objects.filter(ok=True).update(started_at=timezone.now() - timedelta(days=3))
    text = backup.warning()
    assert "The last backup is 3 days old" in text and "is its disk connected" in text
