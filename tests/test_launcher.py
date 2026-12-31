"""The launcher of an installation: one file in the folder of the app, double-clicked to install, open or stop
CyBreath. Its name is the name of the app (Riccardo, 2026-12-06: "CyBreath", not "Install or open CyBreath"), and every
page and script that names it uses that name."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = "CyBreath.command"
OLD = "Install or open"


def test_the_launcher_is_in_the_folder_of_the_app_and_runs_the_launcher_script():
    path = ROOT / LAUNCHER

    assert path.is_file() and os.access(path, os.X_OK)
    assert "deploy/cybreath.sh" in path.read_text()


def test_no_page_or_script_names_the_old_launcher():
    docs = [*(ROOT / "docs").rglob("*.md"), *(ROOT / "docs").rglob("*.svg")]
    files = [ROOT / "README.md", *(ROOT / "deploy").iterdir(), *docs]
    stale = [str(f.relative_to(ROOT)) for f in files if f.is_file() and OLD in f.read_text(errors="ignore")]

    assert stale == []


def test_the_app_of_the_mac_opens_the_launcher_by_its_name():
    lib = (ROOT / "deploy" / "lib.sh").read_text()

    assert f'"$REPO/{LAUNCHER}"' in lib  # the line CyBreath.app runs
    assert f'folder="${{folder%/{LAUNCHER}}}"' in lib  # and where installed_elsewhere reads the folder back
