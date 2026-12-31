"""run.sh, the start of the app in development: one worker of development at a time, whatever runs in Docker."""

import re
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent / "run.sh"


def test_run_sh_looks_only_for_a_worker_of_development():
    found = re.search(r'pgrep -f "([^"]+)"', RUN.read_text())
    pattern = found.group(1)

    assert re.search(pattern, ".venv/bin/python manage.py db_worker --no-reload")  # what run.sh starts
    # The worker of the installation, in its Docker container, is seen from the laptop too: it must not stop run.sh.
    assert not re.search(pattern, "python manage.py db_worker --no-reload")
