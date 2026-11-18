"""The restore of a backup (lesson 13) into a NEW installation: deploy/install.sh asks for it ("Restore from backups").

It runs in a container of the app, with the folder of the backups and the key mounted read-only:
  1. the archive of the chosen day is opened with the key: backup.json (what it holds) and the dump of the database;
  2. pg_restore puts the database into the empty PostgreSQL of the new installation, then its migrations bring it to
     the version of this app (a backup of an older version has older tables);
  3. each recording of that database is decrypted from files/ into the folder of the data, its fingerprint (sha256)
     computed on the way;
  4. the check: the counts as in backup.json, and every recording identical to the one uploaded (Recording.sha256).
The key is only read, never copied. Afterwards the installation keeps the same folder and the same padlock: one folder
of backups, one key.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.core.management import call_command
from django.db import connection

from . import backup
from .models import Recording

# How backup.json counts things, as a person reads them.
NAMES = {
    "users": ("user", "users"),
    "studies": ("study", "studies"),
    "patients": ("patient", "patients"),
    "recordings": ("recording", "recordings"),
    "segments": ("segment", "segments"),
    "analyses": ("analysis", "analyses"),
    "tables": ("table of results", "tables of results"),
}


class RestoreError(Exception):
    pass


def run(name, key):
    """Restore the archive `name` (in database/) into this new installation. Returns what was restored; raises
    RestoreError when it must not (the installation has a database already) or when something is not as backed up."""
    path = archive_path(name)
    if not database_is_empty():
        raise RestoreError(
            "This installation already has a database: a backup is restored only into a new installation "
            "(move its data folder away, delete its .env, then install again and choose Restore)."
        )
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "database.dump"
        summary = read_archive(path, key, dump_to=dump)
        restore_database(dump)
    bring_up_to_date()
    # The recordings to bring back are those of the database restored (backup.json lists the files of its moment).
    names = [recording.file.name for recording in Recording.objects.exclude(file="")]
    digests, problems = restore_files(names, key)
    problems += check(summary, digests)
    if problems:
        raise RestoreError("The restore is not complete:\n- " + "\n- ".join(problems))
    return f"Restored {describe(summary)} Every recording is identical to the one uploaded."


def archive_path(name):
    path = Path(settings.BACKUP_DIR) / "database" / Path(name).name
    if not path.is_file():
        raise RestoreError(f"No backup {Path(name).name} in the folder of the backups.")
    return path


def read_archive(path, key, dump_to=None):
    """Open an archive of the database with the key: its backup.json, and (with dump_to) its dump saved there."""
    age = subprocess.Popen(decrypt_from(path, key), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    summary, dumped = None, False
    try:
        with tarfile.open(fileobj=age.stdout, mode="r|") as archive:
            for member in archive:
                if member.name == "backup.json":
                    summary = json.load(archive.extractfile(member))
                    if dump_to is None:
                        break  # only what it holds: the dump is not needed
                elif member.name == "database.dump" and dump_to is not None:
                    with open(dump_to, "wb") as out:
                        shutil.copyfileobj(archive.extractfile(member), out)
                    dumped = True
    except tarfile.TarError:
        pass  # nothing readable: what age says below tells why
    finally:
        if age.poll() is None:  # stopped after backup.json: age is still writing the dump
            age.kill()
        _, error = age.communicate()
    if summary is None or (dump_to is not None and not dumped):
        if age.returncode != 0:
            raise RestoreError(f"This key does not open these backups ({error.decode().strip()}).")
        raise RestoreError("This backup is damaged: it has no backup.json or no database.")
    return summary


def database_is_empty():
    """A new installation: its PostgreSQL has no tables yet (the web server has not started)."""
    return not connection.introspection.table_names()


def restore_database(dump):
    """The dump into the empty database, in one transaction: if anything fails, the database stays empty."""
    db = settings.DATABASES["default"]
    if "postgresql" not in db["ENGINE"]:
        raise RestoreError("A restore needs PostgreSQL: only an installation has it, development does not.")
    command = ["pg_restore", "--no-owner", "--single-transaction", f"--host={db['HOST']}", f"--port={db['PORT']}"]
    command += [f"--username={db['USER']}", f"--dbname={db['NAME']}", str(dump)]
    done = subprocess.run(command, env={**os.environ, "PGPASSWORD": db["PASSWORD"]}, capture_output=True, text=True)
    if done.returncode != 0:
        raise RestoreError(f"pg_restore could not put the database back: {done.stderr.strip()}")


def bring_up_to_date():
    """The migrations of this app on the database just restored, before anything reads it: a backup made by an older
    version has older tables. A migration neither makes nor removes recordings, so the counts stay comparable."""
    call_command("migrate", interactive=False, verbosity=0)


def restore_files(names, key):
    """Decrypt each recording from files/ into the folder of the data, computing its sha256 on the way.
    Returns the fingerprints, and what could not be restored."""
    root, files = Path(settings.MEDIA_ROOT), Path(settings.BACKUP_DIR) / "files"
    digests, problems = {}, []
    for name in names:
        if not inside(name):
            problems.append(f"{name} is not the name of a recording: nothing written.")
            continue
        source = files / f"{name}.age"
        if not source.is_file():
            problems.append(f"{name} is missing from the backups.")
            continue
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        age = subprocess.Popen(decrypt_from(source, key), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with open(target, "wb") as out:
            while chunk := age.stdout.read(1 << 20):  # 1 MB at a time: a recording of 2 GB never fills the memory
                out.write(chunk)
                digest.update(chunk)
        _, error = age.communicate()
        if age.returncode != 0:
            target.unlink(missing_ok=True)
            problems.append(f"{name} could not be opened: {error.decode().strip()}")
            continue
        digests[name] = digest.hexdigest()
    return digests, problems


def inside(name):
    """The name of a recording of the database restored (it comes from the disk of the backups) leads only inside the
    data and inside files/: a relative path, never ../ nor an absolute one."""
    path = PurePosixPath(name)
    return bool(path.parts) and not path.is_absolute() and ".." not in path.parts


def check(summary, digests):
    """The counts as in backup.json, and every recording as uploaded (its sha256, kept since the upload)."""
    problems = []
    now = backup.counts()
    for name, expected in summary["counts"].items():
        if now.get(name) != expected:
            problems.append(f"{name}: {expected} in the backup, {now.get(name)} now.")
    for recording in Recording.objects.exclude(file=""):  # a recording not restored was already said by restore_files
        got = digests.get(recording.file.name)
        if got and recording.sha256 and got != recording.sha256:
            problems.append(f"{recording.file.name} is not the same as the one uploaded.")
    return problems


def decrypt_from(path, key):
    """The command that opens a file closed with the padlock, using the key, and writes it out."""
    return ["age", "--decrypt", "--identity", str(key), str(path)]


def describe(summary):
    """the backup of 18 Nov 2026, 00:16: 1 user, 2 studies, ... (CyBreath 0.1.0, fastEIT 0.7.0a5)."""
    created = datetime.fromisoformat(summary["created"])
    parts = [f"{n} {NAMES[name][n != 1]}" for name, n in summary["counts"].items() if name in NAMES]
    return (
        f"the backup of {created.day} {created:%b %Y, %H:%M}: {', '.join(parts)} "
        f"(CyBreath {summary['app']}, fastEIT {summary['fasteit']})."
    )
