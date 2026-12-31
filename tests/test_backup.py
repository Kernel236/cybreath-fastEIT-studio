"""The backups (lesson 13), in the folder of the backups (an external disk), encrypted with the padlock of the
installation: each recording once (they never change), the database every day (the last 7 days kept); the app warns when
they stop.

pg_dump and age live in the image of the app, not on this computer: here the dump of the database is a stand-in file
and the encryption a plain copy. What is tested is everything around them: what goes in the archive, the folder that
is not there, each recording once, the last 7 days, a failure that leaves nothing half written, when one is due, when
the app warns. The real
pg_dump and age are tried in the container (Task 8 of piano_deploy).
"""

import io
import json
import tarfile
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from cybreath import backup
from cybreath.models import BackupRun, Study

pytestmark = pytest.mark.django_db


def archives(folder):
    """The daily archives of the database."""
    return sorted(path.name for path in (folder / "database").glob("cybreath-*.tar.age"))


def old_backups(folder, n):
    """n archives of the database of earlier days, the oldest first."""
    (folder / "database").mkdir(exist_ok=True)
    names = [f"cybreath-2026-10-{day:02d}-020000.tar.age" for day in range(1, n + 1)]
    for name in names:
        (folder / "database" / name).write_bytes(b"an old backup")
    return names


def ran(hours_ago, ok=True, message=""):
    started = timezone.now() - timedelta(hours=hours_ago)
    return BackupRun.objects.create(started_at=started, finished_at=started, ok=ok, message=message)


def test_a_backup_holds_the_database_the_recordings_and_a_summary(backups, member, file_recording, media_root):
    recording = file_recording(member)
    (media_root / "tmp").mkdir(exist_ok=True)
    (media_root / "tmp" / "upload-in-progress.part").write_bytes(b"half a file")  # never in a backup
    (media_root / ".setup_code").write_text("a hash")

    run = backup.run()

    assert run.ok and run.finished_at and run.message == "" and run.files_added == 1
    database = backups / "database" / run.file
    assert archives(backups) == [run.file] and run.size == database.stat().st_size
    with tarfile.open(database) as archive:
        assert sorted(archive.getnames()) == ["backup.json", "database.dump"]
        summary = json.load(archive.extractfile("backup.json"))
        assert archive.extractfile("database.dump").read() == b"the database"
    copy = backups / "files" / f"{recording.file.name}.age"
    assert copy.read_bytes() == recording.file.read()  # "encrypted" by the stand-in: a plain copy
    assert [path.name for path in (backups / "files").rglob("*") if path.is_file()] == [copy.name]
    assert summary["files"] == [recording.file.name]  # what the restore must find in files/
    assert summary["counts"]["recordings"] == 1 and summary["counts"]["users"] == 1
    assert {"created", "app", "fasteit"} <= summary.keys()


def test_each_recording_is_copied_once(backups, member, file_recording, synthetic_bin):
    first = file_recording(member)
    backup.run()
    copy = backups / "files" / f"{first.file.name}.age"
    marker = b"x" * copy.stat().st_size  # as long as the copy: if it were copied again, this would change
    copy.write_bytes(marker)

    again = backup.run()
    second = file_recording(member, source=synthetic_bin(name="other.bin", n_frames=600))  # another file
    later = backup.run()

    assert again.ok and again.files_added == 0 and copy.read_bytes() == marker
    assert later.files_added == 1 and (backups / "files" / f"{second.file.name}.age").exists()
    assert all(run.ok and run.file in archives(backups) for run in (again, later))  # the database every time


def test_two_backups_never_run_together(backups):
    with backup.running():  # another backup holds the lock (the one of the hour, while deploy/backup.sh is asked)
        run = backup.run()

    assert not run.ok and "already running" in run.message
    assert archives(backups) == []


def test_a_change_during_the_dump_makes_the_dump_again(backups, monkeypatch):
    dumps = []

    def dump(path):
        dumps.append(path)
        if len(dumps) == 1:
            Study.objects.create(name="Created while pg_dump runs")
        path.write_bytes(b"the database")

    monkeypatch.setattr(backup, "dump_database", dump)

    run = backup.run()

    with tarfile.open(backups / "database" / run.file) as archive:
        summary = json.load(archive.extractfile("backup.json"))
    assert run.ok and len(dumps) == 2
    assert summary["counts"]["studies"] == Study.objects.count()  # the counts of the dump that is in the archive


def test_a_recording_uploaded_during_the_dump_has_its_file_in_the_backups(backups, member, file_recording, monkeypatch):
    uploaded = []

    def dump(path):
        if not uploaded:
            uploaded.append(file_recording(member))  # in the database of the dump
        path.write_bytes(b"the database")

    monkeypatch.setattr(backup, "dump_database", dump)

    assert backup.run().ok
    assert (backups / "files" / f"{uploaded[0].file.name}.age").exists()  # so the restore finds it


def test_a_backup_stopped_while_copying_the_files_leaves_no_archive_with_a_good_name(
    backups, member, file_recording, monkeypatch
):
    file_recording(member)

    def encrypt(
        path, recipient
    ):  # the database closes; the copy of the files fails (a disk pulled out, CyBreath stopped)
        return ["sh", "-c", "cat > /dev/null; exit 1"] if "files" in str(path) else ["sh", "-c", f'cat > "{path}"']

    monkeypatch.setattr(backup, "encrypt_into", encrypt)

    run = backup.run()

    assert not run.ok
    assert archives(backups) == []  # an archive that names files not in files/ would not restore


def test_a_copy_smaller_than_its_recording_is_made_again(backups, member, file_recording, media_root):
    recording = file_recording(member)
    backup.run()
    copy = backups / "files" / f"{recording.file.name}.age"
    copy.write_bytes(copy.read_bytes()[:100])  # the disk pulled out before the system had written it

    run = backup.run()

    assert run.files_added == 1
    assert copy.read_bytes() == (media_root / recording.file.name).read_bytes()


def test_the_first_backup_writes_the_fingerprint_of_its_padlock_in_the_mark(backups):
    backup.run()

    written = (backups / backup.MARK).read_text().strip()
    assert written == backup.fingerprint("age1padlock")  # one folder, one key
    assert "age1padlock" not in written  # the padlock itself never on the disk: nobody can forge a backup with it


def test_the_folder_of_another_installation_is_never_written(backups):
    (backups / backup.MARK).write_text(backup.fingerprint("age1another") + "\n")

    run = backup.run()

    assert not run.ok and "another installation" in run.message
    assert archives(backups) == []


def test_the_backup_being_made_is_not_in_its_own_database(backups, monkeypatch):
    seen = []
    monkeypatch.setattr(backup, "dump_database", lambda path: seen.append(BackupRun.objects.count()) or path.touch())

    backup.run()

    assert seen == [0] and BackupRun.objects.count() == 1  # saved once it is over


def test_without_its_mark_the_folder_is_not_the_disk_of_the_backups(backups):
    (backups / backup.MARK).unlink()  # the disk is not connected: an empty folder, or nothing

    run = backup.run()

    assert not run.ok and "is its disk connected" in run.message
    assert archives(backups) == []


def test_the_last_7_databases_are_kept_and_nothing_else_is_touched(backups, member, file_recording):
    recording = file_recording(member)
    names = old_backups(backups, 15)
    (backups / "database" / "notes.txt").write_text("a file of Riccardo")

    run = backup.run()

    kept = archives(backups)
    # 7 days, not 14 (Riccardo, 2026-12-29): two weeks of copies of the whole database took too much space.
    assert len(kept) == backup.KEEP == 7 and run.file in kept
    assert names[0] not in kept and names[7] not in kept  # the oldest made room
    assert (backups / "database" / "notes.txt").exists()
    assert (backups / "files" / f"{recording.file.name}.age").exists()  # the recordings are never rotated


def test_several_backups_a_day_never_shorten_the_7_days(backups):
    (backups / "database").mkdir()
    for day in range(1, 16):  # 15 days of October, three backups each
        for hour in ("020000", "100000", "180000"):
            (backups / "database" / f"cybreath-2026-10-{day:02d}-{hour}.tar.age").write_bytes(b"old")
    now = timezone.localtime()
    recent = [f"cybreath-{now - timedelta(hours=hours):%Y-%m-%d-%H%M%S}.tar.age" for hours in (3, 2, 1)]
    for name in recent:
        (backups / "database" / name).write_bytes(b"a backup by hand")

    run = backup.run()

    kept = archives(backups)
    assert set(recent) | {run.file} <= set(kept)  # every backup of the last 24 hours stays
    older = [name for name in kept if name.startswith("cybreath-2026-10-")]
    assert all(name.endswith("-180000.tar.age") for name in older)  # of an older day, its last backup
    assert len({name[9:19] for name in kept}) == backup.KEEP  # 7 days to go back, however many backups a day


def test_a_failed_backup_leaves_nothing_half_written(backups, member, file_recording, monkeypatch):
    file_recording(member)
    names = old_backups(backups, 15)
    monkeypatch.setattr(backup, "encrypt_into", lambda path, recipient: ["sh", "-c", f'cat > "{path}"; exit 1'])

    run = backup.run()

    assert not run.ok and "could not encrypt" in run.message
    assert archives(backups) == names  # none deleted
    left = [path.name for path in backups.rglob("*") if path.is_file() and path.parent.name != "database"]
    assert left == [backup.MARK]  # no half-encrypted recording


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

    out = io.StringIO()
    call_command("backup", stdout=out)  # by hand: always
    assert BackupRun.objects.filter(ok=True).count() == 2
    message = "Backup done: the database (10 KB) and no new recordings, in /run/media/riccardo/SSD/backups."
    assert out.getvalue().strip() == message  # 10 KB: tar writes in blocks of 10 KB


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


# --- What the app shows: only to the administrator, who can do something about it ---------------------------------


@pytest.fixture
def administrator(client, django_user_model):
    admin = django_user_model.objects.create_superuser(username="admin", password="a-long-password-2026")
    client.force_login(admin)
    return admin


def test_the_administrator_reads_the_last_backup_on_the_recordings_page(backups, administrator, client):
    ran(hours_ago=1)

    content = client.get("/recordings/").content.decode()

    assert "Last backup:" in content and "to /run/media/riccardo/SSD/backups" in content
    assert "No backup yet" not in content


def test_when_the_backups_stopped_every_page_says_so(backups, administrator, client):
    ran(hours_ago=80, ok=True)
    ran(hours_ago=1, ok=False, message=backup.NOT_THERE)

    for page in ["/recordings/", "/upload/"]:
        content = client.get(page).content.decode()
        assert "The last backup is 3 days old" in content and "is its disk connected" in content
        assert 'href="/admin/cybreath/backuprun/"' in content  # the list of the attempts


def test_who_is_not_the_administrator_reads_nothing_of_the_backups(backups, member, client):
    content = client.get("/recordings/").content.decode()

    assert "Last backup" not in content and "No backup yet" not in content


def test_in_development_the_pages_say_nothing_of_backups(settings, administrator, client):
    settings.BACKUPS = ""  # run.sh

    content = client.get("/recordings/").content.decode()

    assert "Last backup" not in content and "No backup yet" not in content
