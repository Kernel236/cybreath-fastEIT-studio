"""manage.py first_run: run when the container starts. Without any user, a setup code for /setup/, printed in the log
of the server (deploy/start.sh shows it); with users, nothing (and an old code is deleted)."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from cybreath.first_run import code_file, new_code


class Command(BaseCommand):
    help = "Without any user: a setup code to create the administrator at /setup/, printed here."

    def handle(self, *args, **options):
        if get_user_model().objects.exists():
            code_file().unlink(missing_ok=True)
            return
        code = new_code()
        line = "=" * 72
        self.stdout.write(
            f"{line}\nCyBreath has no administrator yet. Open the address of the server at /setup/ and type this "
            f"setup code:\n\n    {code}\n\nA new code at every start, until the administrator exists.\n{line}"
        )
