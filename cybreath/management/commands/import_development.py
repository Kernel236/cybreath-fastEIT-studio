"""manage.py import_development: the data of development (run.sh: SQLite and media/) into a new installation
(lesson 13). deploy/import_development.sh runs it on both sides:

    development    manage.py import_development --dump FILE   the database as JSON (Django's dumpdata)
    installation   manage.py import_development FILE          the recordings checked, loaddata, every object counted

Serialization: dumpdata writes every object of the models named here as JSON, with its fields and its id, whatever the
database (SQLite here, PostgreSQL there); loaddata writes them into the other database with the same ids, so every
link between them (a segment to its recording, a recording to who uploaded it) stays as it was.
https://docs.djangoproject.com/en/6.1/topics/serialization/
"""

import hashlib
import json
from collections import Counter
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from cybreath.first_run import code_file
from cybreath.models import Recording
from cybreath.restore import NAMES, inside

# The data, not the machinery: users and groups, and the tables of the app. Not the sessions, the log of the admin,
# the queue of Process, the backups, the content types and the permissions (the migrations make those).
WHAT = ["auth.user", "auth.group", "cybreath"]
LEFT_OUT = ["cybreath.backuprun"]
SHOWN = {
    "auth.user": "users",
    "cybreath.study": "studies",
    "cybreath.patient": "patients",
    "cybreath.recording": "recordings",
    "cybreath.segment": "segments",
    "cybreath.analysis": "analyses",
    "cybreath.resulttable": "tables",
}


class Command(BaseCommand):
    help = "The data of development into a new installation: --dump FILE in development, then FILE in the installation."

    def add_arguments(self, parser):
        parser.add_argument("file", help="The JSON of the data.")
        parser.add_argument("--dump", action="store_true", help="Write the data of this database into the file.")
        parser.add_argument("--check", action="store_true", help="Only say whether this installation is new.")

    def handle(self, *args, file, dump=False, check=False, **options):
        path = Path(file)
        if dump:
            call_command("dumpdata", *WHAT, exclude=LEFT_OUT, natural_foreign=True, output=str(path), verbosity=0)
            self.stdout.write(f"Written: {describe(Counter(item['model'] for item in json.loads(path.read_text())))}.")
            return

        if get_user_model().objects.exists() or Recording.objects.exists():
            raise CommandError(
                "This is not a new installation (it has users or recordings): import only into a new installation, "
                "before creating its administrator."
            )
        if check:
            self.stdout.write("This installation is new: ready for the data of development.")
            return
        objects = json.loads(path.read_text())
        problems = check_files(objects)
        if problems:
            raise CommandError("Nothing imported:\n- " + "\n- ".join(problems))

        call_command("loaddata", str(path), verbosity=0)  # one transaction: all or nothing

        expected = Counter(item["model"] for item in objects)
        for label, n in expected.items():
            now = apps.get_model(label).objects.count()
            if now != n:
                problems.append(f"{label}: {n} in the file, {now} now.")
        if problems:
            raise CommandError("The import is not complete:\n- " + "\n- ".join(problems))
        code_file().unlink(missing_ok=True)  # the administrator comes from development: no setup page
        self.stdout.write(f"Imported: {describe(expected)}. Every recording is identical to the one uploaded.")


def check_files(objects):
    """Every recording of the data is in the folder of the files and identical to the one uploaded (its sha256),
    before anything is loaded."""
    root = Path(settings.MEDIA_ROOT)
    problems = []
    for item in objects:
        name = item["fields"].get("file") if item["model"] == "cybreath.recording" else None
        if not name:
            continue
        if not inside(name):
            problems.append(f"{name} is not the name of a recording.")
        elif not (root / name).is_file():
            problems.append(f"{name} is missing: copy the recordings of development first.")
        elif item["fields"].get("sha256") and sha256(root / name) != item["fields"]["sha256"]:
            problems.append(f"{name} is not the same as the one uploaded.")
    return problems


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as content:
        while chunk := content.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def describe(counts):
    """1 user, 2 studies, ...: the models a person knows, in the order of the app."""
    return ", ".join(f"{counts[label]} {NAMES[name][counts[label] != 1]}" for label, name in SHOWN.items())
