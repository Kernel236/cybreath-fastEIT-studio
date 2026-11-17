"""The backups of an installation (lesson 13).

Once a day (the backup service asks every hour: is one due?), and whenever deploy/backup.sh asks:
  1. a dump of the database (pg_dump), in a temporary folder of the container;
  2. one tar with the dump, the files of the app (the recordings) and backup.json (versions and counts);
  3. the tar goes straight through age, closed with the padlock of the installation: on the disk of the backups only
     the encrypted archive arrives, cybreath-<date>-<time>.tar.age;
  4. the last 14 kept; the result recorded in BackupRun, which the app reads to warn when backups stop.
Opening an archive needs the key that only its owner has (deploy/restore.sh).
"""

import io
import json
import os
import subprocess
import tarfile
import tempfile
import time
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from .fasteit_bridge import FASTEIT_VERSION
from .models import Analysis, BackupRun, Patient, Recording, ResultTable, Segment, Study

MARK = ".cybreath-backups"  # install.sh writes it in the folder of the backups: without it, its disk is not connected
KEEP = 14
DUE_AFTER = timedelta(hours=24)
LATE_AFTER = timedelta(days=2)  # older than this, the app warns
NOT_THERE = "The folder of the backups is not there: is its disk connected?"


class BackupError(Exception):
    pass


def run():
    """Make a backup now and record how it went. It never raises: a failure is a BackupRun with its message."""
    record = BackupRun.objects.create()
    folder = Path(settings.BACKUP_DIR)
    partial = None
    try:
        if not connected(folder):
            raise BackupError(NOT_THERE)
        if not settings.BACKUP_RECIPIENT:
            raise BackupError("The .env has no CYBREATH_BACKUP_RECIPIENT: there is no padlock to close the backups.")
        name = f"cybreath-{timezone.localtime(record.started_at):%Y-%m-%d-%H%M%S}.tar.age"
        partial = folder / f"{name}.partial"  # the name of a finished archive only when it is whole
        write_archive(partial, settings.BACKUP_RECIPIENT)
        partial.rename(folder / name)
        partial = None
        record.ok, record.file, record.size = True, name, (folder / name).stat().st_size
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


def write_archive(path, recipient):
    """The tar of the backup, written straight into age: nothing unencrypted reaches the disk of the backups."""
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "database.dump"
        dump_database(dump)
        age = subprocess.Popen(encrypt_into(path, recipient), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            try:
                with tarfile.open(fileobj=age.stdin, mode="w|") as archive:
                    archive.add(dump, arcname="database.dump")
                    add_bytes(archive, "backup.json", json.dumps(summary(), indent=2).encode())
                    root = Path(settings.MEDIA_ROOT)
                    for file in media_files(root):
                        archive.add(file, arcname=f"media/{file.relative_to(root)}")
            except BrokenPipeError:
                pass  # age stopped reading: what it says below is why
            _, error = age.communicate()
        finally:
            if age.poll() is None:  # something else failed while writing: age must not stay waiting
                age.kill()
                age.wait()
        if age.returncode != 0:
            raise BackupError(f"age could not encrypt the backup (exit {age.returncode}): {error.decode().strip()}")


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


def summary():
    """backup.json: when, which versions, how many of each thing. After a restore the counts must be the same."""
    counted = {"users": get_user_model(), "studies": Study, "patients": Patient, "recordings": Recording}
    counted |= {"segments": Segment, "analyses": Analysis, "tables": ResultTable}
    return {
        "created": timezone.localtime().isoformat(timespec="seconds"),
        "app": settings.APP_VERSION,
        "fasteit": FASTEIT_VERSION,
        "counts": {name: model.objects.count() for name, model in counted.items()},
    }


def add_bytes(archive, name, data):
    info = tarfile.TarInfo(name)
    info.size, info.mtime = len(data), int(time.time())
    archive.addfile(info, io.BytesIO(data))


def remove_old(folder):
    """Keep the newest KEEP archives (their names sort by date). Only CyBreath's: other files on the disk stay."""
    for old in sorted(folder.glob("cybreath-*.tar.age"))[:-KEEP]:
        old.unlink()
    for stale in folder.glob("cybreath-*.partial"):  # a backup stopped halfway (a restart, the disk pulled out)
        if time.time() - stale.stat().st_mtime > DUE_AFTER.total_seconds():
            stale.unlink()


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
