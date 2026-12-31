"""The backups of an installation (lesson 13), in the folder of the backups (an external disk):

    .cybreath-backups                       the mark, with the fingerprint of the padlock: without it the disk
                                            is not connected
    files/recordings/<uuid>.bin.age         each recording ONCE: they never change after the upload
    database/cybreath-<date>-<time>.tar.age the database every time (pg_dump + backup.json); 7 days kept

Once a day (the backup service asks every hour: is one due?), and whenever deploy/backup.sh asks, one at a time:
  1. a dump of the database (pg_dump, again if the counts changed meanwhile) and backup.json (versions, counts, the
     recordings of the moment) in one tar, which goes straight through age (the padlock, an age public key):
     nothing unencrypted reaches the disk of the backups;
  2. the recordings not yet in files/, each encrypted with the same padlock;
  3. only then the archive gets its name; every one of the last 24 hours kept, then the last of each day for 7 days;
     the result recorded in BackupRun.
Opening them needs the key that only its owner has (cybreath/restore.py). One folder, one key: the mark holds the
fingerprint of the padlock, and an installation with another padlock never writes there. Never the padlock itself:
age does not write it in its files either, so whoever finds the disk cannot make a false backup that the key would
open.
"""

import fcntl
import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from .fasteit_bridge import FASTEIT_VERSION
from .models import Analysis, BackupRun, Patient, Recording, ResultTable, Segment, Study

MARK = ".cybreath-backups"
KEEP = 7  # days to go back (see remove_old): each archive is the whole database
DUE_AFTER = timedelta(hours=24)
LATE_AFTER = timedelta(days=2)  # older than this, the app warns
NOT_THERE = "The folder of the backups is not there: is its disk connected?"
ANOTHER = "This folder holds the backups of another installation (another padlock): choose a new folder in the .env."
BUSY = "A backup is already running: try again in a few minutes."
# The backup of the hour and deploy/backup.sh run in the same container: this lock lets one at a time.
LOCK = Path(tempfile.gettempdir()) / "cybreath-backup.lock"


class BackupError(Exception):
    pass


def run():
    """Make a backup now and record how it went. It never raises: a failure is a BackupRun with its message."""
    record = BackupRun()  # saved when it is over: the backup being made is not inside its own database
    folder = Path(settings.BACKUP_DIR)
    partial = None
    try:
        with running():
            if not connected(folder):
                raise BackupError(NOT_THERE)
            recipient = settings.BACKUP_RECIPIENT
            if not recipient:
                raise BackupError("The .env has no CYBREATH_BACKUP_RECIPIENT: no padlock to close the backups.")
            claim(folder, recipient)
            name = f"cybreath-{timezone.localtime(record.started_at):%Y-%m-%d-%H%M%S}.tar.age"
            (folder / "database").mkdir(exist_ok=True)
            partial = folder / "database" / f"{name}.partial"  # the real name only when the archive is whole
            # The database first, then the files: every recording of the dump has its file in files/ (a file newer
            # than the dump is only a copy more). The archive gets its name only at the end: a backup stopped while
            # copying the files leaves no archive that would name files not there.
            write_database(partial, recipient)
            record.files_added = copy_new_files(folder / "files", recipient)
            durable(partial)
            partial.rename(folder / "database" / name)
            partial = None
            record.ok, record.file, record.size = True, name, (folder / "database" / name).stat().st_size
            remove_old(folder)
    except Exception as error:  # noqa: BLE001 - every failure is recorded and shown; none stops the next backups
        record.message = str(error) or type(error).__name__
        if partial is not None:
            partial.unlink(missing_ok=True)
    record.finished_at = timezone.now()
    record.save()
    return record


def connected(folder):
    """The folder of the backups is there, with its mark (a disk that is not connected leaves an empty folder)."""
    try:
        return (folder / MARK).is_file()
    except OSError:  # a disk pulled out while the app runs
        return False


@contextmanager
def running():
    """One backup at a time: a second one raises BackupError (BUSY) instead of writing the same files."""
    with open(LOCK, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BackupError(BUSY) from None
        yield  # the lock goes with the file, when the backup ends


def durable(path):
    """Written on the disk, not only in the memory of the system: a disk unplugged after "Backup done" keeps it."""
    with open(path, "rb") as written:
        os.fsync(written.fileno())


def claim(folder, recipient):
    """The mark holds the fingerprint of the padlock of the folder. An empty mark (a new folder) gets this one; another
    one means the backups of another installation, which this one must never mix with its own."""
    written = (folder / MARK).read_text().strip()
    if not written:
        (folder / MARK).write_text(f"{fingerprint(recipient)}\n")
    elif written != fingerprint(recipient):
        raise BackupError(ANOTHER)


def fingerprint(recipient):
    """The sha256 of the padlock: it tells two padlocks apart, and nobody can encrypt with it."""
    return "sha256:" + hashlib.sha256(recipient.encode()).hexdigest()


def copy_new_files(files, recipient):
    """Encrypt into files/ the recordings that are not there yet (or whose copy is shorter than them: an encrypted copy
    is always longer, so a shorter one was cut by a disk unplugged too early). Returns how many were copied."""
    root = Path(settings.MEDIA_ROOT)
    added = 0
    for source in media_files(root):
        name = source.relative_to(root).as_posix()
        target = files / f"{name}.age"
        if target.exists() and target.stat().st_size >= source.stat().st_size:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f"{target.name}.partial")
        try:
            with open(source, "rb") as content:
                done = subprocess.run(encrypt_into(partial, recipient), stdin=content, capture_output=True)
            if done.returncode != 0:
                raise BackupError(f"age could not encrypt {name} (exit {done.returncode}): {done.stderr.decode()}")
            durable(partial)
            partial.rename(target)
        finally:
            partial.unlink(missing_ok=True)
        added += 1
    return added


def write_database(path, recipient):
    """The archive of the database (the dump and backup.json), written straight into age."""
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "database.dump"
        counted = consistent_dump(dump)
        root = Path(settings.MEDIA_ROOT)
        names = [source.relative_to(root).as_posix() for source in media_files(root)]
        age = subprocess.Popen(encrypt_into(path, recipient), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            try:
                with tarfile.open(fileobj=age.stdin, mode="w|") as archive:
                    # backup.json first: the restore reads what an archive holds without opening the whole dump.
                    add_bytes(archive, "backup.json", json.dumps(summary(names, counted), indent=2).encode())
                    archive.add(dump, arcname="database.dump")
            except BrokenPipeError:
                pass  # age stopped reading: what it says below is why
            _, error = age.communicate()
        finally:
            if age.poll() is None:  # something else failed while writing: age must not stay waiting
                age.kill()
                age.wait()
        if age.returncode != 0:
            raise BackupError(f"age could not encrypt the database (exit {age.returncode}): {error.decode().strip()}")


def consistent_dump(dump):
    """pg_dump while people may be working: the counts before and after it the same, or the dump again (three times at
    most). Returns the counts of the dump, which the restore compares."""
    for _ in range(3):
        before = counts()
        dump_database(dump)
        if counts() == before:
            return before
    raise BackupError("The database kept changing during the backup: the next one is in an hour.")


def dump_database(path):
    """The whole database in pg_dump's own format; pg_restore puts it back into an empty PostgreSQL."""
    db = settings.DATABASES["default"]
    if "postgresql" not in db["ENGINE"]:
        raise BackupError("The backups need PostgreSQL: only an installation has them, development does not.")
    command = ["pg_dump", "--format=custom", "--no-owner", f"--file={path}"]
    command += [f"--host={db['HOST']}", f"--port={db['PORT']}", f"--username={db['USER']}", db["NAME"]]
    done = subprocess.run(command, env={**os.environ, "PGPASSWORD": db["PASSWORD"]}, capture_output=True, text=True)
    if done.returncode != 0:
        raise BackupError(f"pg_dump could not read the database: {done.stderr.strip()}")


def encrypt_into(path, recipient):
    """The command that encrypts what it reads with the padlock (an age public key) into path."""
    return ["age", "--recipient", recipient, "--output", str(path)]


def media_files(root):
    """The files of the app (the recordings), without the uploads still arriving (tmp/) and the setup code."""
    for file in sorted(root.rglob("*")):
        if file.is_file() and file.relative_to(root).parts[0] != "tmp" and file.name != ".setup_code":
            yield file


def summary(names, counted):
    """backup.json: when, which versions, how many of each thing (after a restore the counts must be the same), and the
    recordings of the moment."""
    return {
        "created": timezone.localtime().isoformat(timespec="seconds"),
        "app": settings.APP_VERSION,
        "fasteit": FASTEIT_VERSION,
        "counts": counted,
        "files": names,
    }


def counts():
    """How many of each thing the database holds (the restore compares them with backup.json)."""
    counted = {"users": get_user_model(), "studies": Study, "patients": Patient, "recordings": Recording}
    counted |= {"segments": Segment, "analyses": Analysis, "tables": ResultTable}
    return {name: model.objects.count() for name, model in counted.items()}


def add_bytes(archive, name, data):
    info = tarfile.TarInfo(name)
    info.size, info.mtime = len(data), int(time.time())
    archive.addfile(info, io.BytesIO(data))


def remove_old(folder):
    """Of the archives of the database keep every one of the last 24 hours (a backup before a mistake and one after:
    both stay), and of the older ones the last of each day, for the last KEEP days that have one: 7 days to go back,
    however many backups a day (and a laptop off for a month keeps the backups from before). The recordings are never
    rotated. Only CyBreath's archives: other files on the disk stay."""
    recent = timezone.localtime() - DUE_AFTER
    days = []
    for archive in sorted((folder / "database").glob("cybreath-*.tar.age"), reverse=True):  # the newest first
        made = made_at(archive)
        if made is None:
            continue  # not a name of ours: left alone
        if made.date() not in days and len(days) < KEEP:
            days.append(made.date())  # the newest backup of a day: kept
        elif made < recent:
            archive.unlink()
    for stale in folder.rglob("*.partial"):  # a backup stopped halfway (a restart, the disk pulled out)
        if time.time() - stale.stat().st_mtime > DUE_AFTER.total_seconds():
            stale.unlink()


def made_at(archive):
    """When an archive was made, from its name (cybreath-2026-11-18-001616.tar.age), in the local time of its name."""
    try:
        return timezone.make_aware(datetime.strptime(archive.name[9:26], "%Y-%m-%d-%H%M%S"))
    except ValueError:
        return None


def is_due():
    """A backup is due a day after the last good one (or when there is none)."""
    good = BackupRun.objects.filter(ok=True).first()
    return good is None or timezone.now() - good.started_at >= DUE_AFTER


def warning():
    """What the app says about the backups: None when they are fine, and in development, where there are none."""
    if not settings.BACKUPS:
        return None
    good = BackupRun.objects.filter(ok=True).first()
    if good and timezone.now() - good.started_at <= LATE_AFTER:
        return None
    text = f"The last backup is {(timezone.now() - good.started_at).days} days old." if good else "No backup yet."
    last = BackupRun.objects.first()
    if last and not last.ok:
        text += f" The last attempt: {last.message}"
    return (
        f"{text} The backups go to {settings.BACKUPS}. If its disk was not connected: connect it, then stop CyBreath "
        "and open it again."
    )
