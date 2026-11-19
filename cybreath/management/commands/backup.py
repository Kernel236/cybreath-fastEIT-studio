"""manage.py backup: a backup of the installation now (deploy/backup.sh calls it). With --if-due only when the last
good one is a day old: the backup service asks every hour, so a laptop that is off at night still gets its backup.
The rules are in cybreath/backup.py."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from cybreath import backup


class Command(BaseCommand):
    help = "A backup now: the database and the files, encrypted, in the folder of the backups (the last 14 kept)."

    def add_arguments(self, parser):
        parser.add_argument("--if-due", action="store_true", help="Only if the last good backup is a day old.")

    def handle(self, *args, if_due=False, **options):
        if if_due and not backup.is_due():
            return
        run = backup.run()
        if not run.ok:
            raise CommandError(f"No backup: {run.message}")
        new = {0: "no new recordings", 1: "1 new recording"}.get(run.files_added, f"{run.files_added} new recordings")
        where = settings.BACKUPS or settings.BACKUP_DIR
        self.stdout.write(f"Backup done: the database ({readable(run.size)}) and {new}, in {where}.")


def readable(size):
    """A size as a person reads it: 54 KB, 3 MB, 2 GB."""
    for unit in ("bytes", "KB", "MB"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1000
    return f"{size:.1f} GB"
