"""manage.py import_folder: import the EIT files of a folder already on the server, without the browser.

    .venv/bin/python manage.py import_folder /path/to/folder --user kernel236 --study SPARK
    .venv/bin/python manage.py import_folder /path/to/folder --user kernel236 --with-eit

The same rules as the upload page (cybreath/importing.py): a copy of each file goes into the app, the same content
never twice, fastEIT reads the header. Subfolders are included. One file at a time: a refused file does not stop the
others, and running it again imports only what is missing.
"""

from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from cybreath.fasteit_bridge import UnreadableFile
from cybreath.importing import AlreadyUploaded, import_file
from cybreath.models import Study


class Command(BaseCommand):
    help = "Import the .bin files of a folder and of its subfolders (and the .eit files with --with-eit)."

    def add_arguments(self, parser):
        parser.add_argument("folder", type=Path, help="the folder on this computer")
        parser.add_argument("--user", required=True, help="who imports them: the recordings are uploaded by this user")
        parser.add_argument("--study", help="the name of the study they go to; without it, the unassigned files")
        parser.add_argument("--with-eit", action="store_true", help="also the .eit files (kept, not analysable)")

    def handle(self, *args, **options):
        folder = options["folder"]
        if not folder.is_dir():
            raise CommandError(f"{folder} is not a folder.")
        User = get_user_model()
        try:
            user = User.objects.get(username=options["user"])
        except User.DoesNotExist:
            raise CommandError(f'No user "{options["user"]}".') from None
        study = None
        if options["study"]:
            study = Study.objects.visible_to(user).filter(name=options["study"]).first()
            if study is None:
                raise CommandError(f'No study "{options["study"]}" that {user.username} can see.')

        extensions = {".bin", ".eit"} if options["with_eit"] else {".bin"}
        paths = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in extensions)
        if not paths:
            self.stdout.write("No files to import.")
            return

        imported = 0
        for path in paths:
            shown = path.relative_to(folder)
            try:
                with path.open("rb") as handle:
                    import_file(File(handle), path.name, user, study)
            except (AlreadyUploaded, UnreadableFile) as reason:
                self.stdout.write(self.style.WARNING(f"✕ {shown}: {reason}"))
            else:
                imported += 1
                self.stdout.write(f"✓ {shown}")
        where = study.name if study else "the unassigned files"
        self.stdout.write(self.style.SUCCESS(f"{imported} of {len(paths)} files imported into {where}."))
