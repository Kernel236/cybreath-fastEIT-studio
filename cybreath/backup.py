"""The backups of an installation (lesson 13), in the folder of the backups (an external disk):

    .cybreath-backups                       the mark, with the fingerprint of the padlock: without it the disk
                                            is not connected
    files/recordings/<uuid>.bin.age         each recording ONCE: they never change after the upload
    database/cybreath-<date>-<time>.tar.age the database every time (pg_dump + backup.json); the last 14 kept

Once a day (the backup service asks every hour: is one due?), and whenever deploy/backup.sh asks:
  1. the recordings not yet in files/, each encrypted with the padlock of the installation (an age public key);
  2. a dump of the database (pg_dump) and backup.json (versions, counts, the recordings it needs) in one tar, which
     goes straight through age: nothing unencrypted reaches the disk of the backups;
  3. the last 14 archives of the database kept (14 days to go back); the result recorded in BackupRun.
Opening them needs the key that only its owner has (cybreath/restore.py). One folder, one key: the mark holds the
fingerprint of the padlock, and an installation with another padlock never writes there. Never the padlock itself:
age does not write it in its files either, so whoever finds the disk cannot make a false backup that the key would
open.
"""

import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from .fasteit_bridge import FASTEIT_VERSION
from .models import Analysis, BackupRun, Patient, Recording, ResultTable, Segment, Study

MARK = ".cybreath-backups"
KEEP = 14  # days to go back (see remove_old)
DUE_AFTER = timedelta(hours=24)
LATE_AFTER = timedelta(days=2)  # older than this, the app warns
NOT_THERE = "The folder of the backups is not there: is its disk connected?"
ANOTHER = "This folder holds the backups of another installation (another padlock): choose a new folder in the .env."


class BackupError(Exception):
    pass


def run():
    """Make a backup now and record how it went. It never raises: a failure is a BackupRun with its message."""
    record = BackupRun()  # saved when it is over: the backup being made is not inside its own database
    folder = Path(settings.BACKUP_DIR)
    partial = None
    try:
        if not connected(folder):
            raise BackupError(NOT_THERE)
        recipient = settings.BACKUP_RECIPIENT
        if not recipient:
            raise BackupError("The .env has no CYBREATH_BACKUP_RECIPIENT: there is no padlock to close the backups.")
        claim(folder, recipient)
        names, record.files_added = copy_new_files(folder / "files", recipient)
        name = f"cybreath-{timezone.localtime(record.started_at):%Y-%m-%d-%H%M%S}.tar.age"
        (folder / "database").mkdir(exist_ok=True)
        partial = folder / "database" / f"{name}.partial"  # the real name only when the archive is whole
        write_database(partial, recipient, names)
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
    """Encrypt into files/ the recordings that are not there yet. Returns the names of all of them, and how many new."""
    root = Path(settings.MEDIA_ROOT)
    names, added = [], 0
    for source in media_files(root):
        name = source.relative_to(root).as_posix()
        names.append(name)
        target = files / f"{name}.age"
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f"{target.name}.partial")
        try:
            with open(source, "rb") as content:
                done = subprocess.run(encrypt_into(partial, recipient), stdin=content, capture_output=True)
            if done.returncode != 0:
                raise BackupError(f"age could not encrypt {name} (exit {done.returncode}): {done.stderr.decode()}")
            partial.rename(target)
        finally:
            partial.unlink(missing_ok=True)
        added += 1
    return names, added


def write_database(path, recipient, names):
    """The archive of the database (the dump and backup.json), written straight into age."""
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "database.dump"
        dump_database(dump)
        age = subprocess.Popen(encrypt_into(path, recipient), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            try:
                with tarfile.open(fileobj=age.stdin, mode="w|") as archive:
                    # backup.json first: the restore reads what an archive holds without opening the whole dump.
                    add_bytes(archive, "backup.json", json.dumps(summary(names), indent=2).encode())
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


def summary(names):
    """backup.json: when, which versions, how many of each thing, and the recordings this database needs from files/.
    After a restore the counts must be the same."""
    return {
        "created": timezone.localtime().isoformat(timespec="seconds"),
        "app": settings.APP_VERSION,
        "fasteit": FASTEIT_VERSION,
        "counts": counts(),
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
    both stay), and of the older ones the last of each day, for the last KEEP days that have one: 14 days to go back,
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
