"""manage.py restore: a backup put back into a NEW installation (deploy/install.sh, "Restore from backups", runs it in
a container with the folder of the backups and the key). With --summary it only says what the backup holds.
The rules are in cybreath/restore.py."""

from django.core.management.base import BaseCommand, CommandError

from cybreath import restore


class Command(BaseCommand):
    help = "Restore a backup (the database and its recordings) into this new installation."

    def add_arguments(self, parser):
        parser.add_argument("archive", help="The archive of the day, in database/: cybreath-<date>-<time>.tar.age")
        parser.add_argument("--key", required=True, help="The file of the key that opens the backups.")
        parser.add_argument("--summary", action="store_true", help="Only say what the backup holds; change nothing.")

    def handle(self, *args, archive, key, summary=False, **options):
        try:
            if summary:
                text = restore.describe(restore.read_archive(restore.archive_path(archive), key))
                text = text[0].upper() + text[1:]
            else:
                text = restore.run(archive, key)
        except restore.RestoreError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(text)
