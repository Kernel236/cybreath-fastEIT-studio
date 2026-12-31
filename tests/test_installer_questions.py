"""The questions of the installation (deploy/install.sh), answered in the terminal (CYBREATH_UI=text) with folders of
pytest: where the backups go, where their key goes, and, for a restore, where the backups and the key are found. Only
the questions run: nothing of Docker, nothing of the real installation."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def ask_questions(home, *answers):
    """Run the questions of install.sh with these answers, one per line: what the terminal showed."""
    script = (ROOT / "deploy" / "install.sh").read_text()
    questions = script[script.index('restoring=""') : script.index("# The settings go in a .env.tmp")]
    return subprocess.run(
        [
            "bash",
            "-c",
            f'. deploy/lib.sh; data="{home / "data"}"; cancelled=cancelled\n{questions}\n'
            'printf "RESULT|%s|%s|%s\\n" "$backups" "$key" "${day:-}"',
        ],
        input="\n".join(answers) + "\n",
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={**os.environ, "CYBREATH_UI": "text", "HOME": str(home)},
        check=True,
    )


def answer(home, *answers):
    """The questions of install.sh with these answers: (backups, key, day) as they decided."""
    return ask_questions(home, *answers).stdout.strip().splitlines()[-1].split("|")[1:]


def test_on_the_disk_chosen_the_installation_makes_its_folder_and_the_key_goes_home(tmp_path):
    disk = tmp_path / "SSD"
    disk.mkdir()
    (disk / "photos").mkdir()  # a disk in use: not empty

    # New installation, this computer, choose the disk, keep it (in the tests every folder is on the disk of the data).
    backups, key, _ = answer(tmp_path, "1", "1", "1", str(disk), "1")

    assert backups == str(disk / "CyBreath backups")
    assert key == str(tmp_path / "cybreath-backup-key.txt")  # on the computer, never on the disk of the backups


def test_an_empty_folder_chosen_is_used_as_it_is_and_an_older_key_is_never_overwritten(tmp_path):
    empty = tmp_path / "my backups"
    empty.mkdir()
    (tmp_path / "cybreath-backup-key.txt").write_text("the key of older backups")

    backups, key, _ = answer(tmp_path, "1", "1", "1", str(empty), "1")

    assert backups == str(empty)
    assert key != str(tmp_path / "cybreath-backup-key.txt") and key.startswith(str(tmp_path / "cybreath-backup-key-"))


def test_a_restore_finds_the_backups_inside_the_disk_and_the_key_in_the_home_folder(tmp_path):
    folder = tmp_path / "SSD" / "backups of the ward"  # any name: the mark tells it
    (folder / "database").mkdir(parents=True)
    (folder / ".cybreath-backups").touch()
    for name in ("cybreath-2026-12-27-030001.tar.age", "cybreath-2026-12-28-030012.tar.age"):
        (folder / "database" / name).write_bytes(b"an archive")
    (tmp_path / "cybreath-backup-key.txt").write_text("AGE-SECRET-KEY-1ABC\n")

    # Restore from backups, this computer, choose the folder (the disk is chosen), restore the last one.
    backups, key, day = answer(tmp_path, "2", "1", "1", str(tmp_path / "SSD"), "1")

    assert backups == str(folder)
    assert day == "2026-12-28 03:00:12"  # the last one, without a list to read
    assert key == str(tmp_path / "cybreath-backup-key.txt")  # no window: the copy in the home folder


def test_the_restore_question_names_the_folder_of_the_backups(tmp_path):
    disk = tmp_path / "SSD"
    for name in ("a ward", "b ward"):  # two folders of backups on one disk: the question says which one
        (disk / name / "database").mkdir(parents=True)
        (disk / name / ".cybreath-backups").touch()
        (disk / name / "database" / "cybreath-2026-12-28-030012.tar.age").write_bytes(b"an archive")
    (tmp_path / "cybreath-backup-key.txt").write_text("AGE-SECRET-KEY-1ABC\n")

    shown = ask_questions(tmp_path, "2", "1", "1", str(disk), "1").stdout

    assert f"From: {disk / 'a ward'}" in shown


def test_backups_on_the_disk_of_the_data_are_said(tmp_path):
    # The window opens on the home folder: OK there puts the backups on the disk of the data.
    shown = ask_questions(tmp_path, "1", "1", "1", str(tmp_path), "1").stdout

    assert "the same disk as the data" in shown
    assert shown.strip().splitlines()[-1].split("|")[1] == str(tmp_path)  # kept: the installation goes on


def test_a_folder_with_a_quote_is_refused_while_choosing(tmp_path):
    anna = tmp_path / "Anna's SSD"
    (anna / "photos").mkdir(parents=True)
    good = tmp_path / "SSD"
    good.mkdir()

    run = ask_questions(tmp_path, "1", "1", "1", str(anna), str(good), "1")

    assert "a quote" in run.stdout
    assert run.stdout.strip().splitlines()[-1].split("|")[1] == str(good)


def test_a_relative_path_typed_becomes_absolute(tmp_path):
    run = subprocess.run(
        ["bash", "-c", f'. "{ROOT}/deploy/lib.sh"; choose_path folder "The folder" /somewhere'],
        input="backups/ward\n",
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={**os.environ, "CYBREATH_UI": "text"},
        check=True,
    )

    assert run.stdout.strip() == f"{tmp_path}/backups/ward"


def test_env_get_drops_double_quotes(tmp_path):
    (tmp_path / ".env").write_text('CYBREATH_BACKUPS="/media/anna/SSD/CyBreath backups"\n')

    run = subprocess.run(
        ["bash", "-c", ". deploy/lib.sh; env_get CYBREATH_BACKUPS"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={**os.environ, "CYBREATH_ENV": str(tmp_path / ".env")},
        check=True,
    )

    assert run.stdout == "/media/anna/SSD/CyBreath backups"


# ---------------------------------------------------------------------------------------------------------------
# A restore that stops before the database: from the .env.tmp to the padlock of install.sh, with a docker that builds
# nothing and answers the summary of the backup with a problem of manage.py restore. Nothing may stay behind: the
# next double click must find no data folder of an installation that never was (Fable, I4).

RESTORE_DOCKER = """#!/bin/sh
case "$*" in
    *--summary*)
        [ -z "$PROBLEM" ] || { echo "CommandError: $PROBLEM" >&2; exit 1; }
        echo "2 studies, 3 recordings."
        ;;
esac
exit 0
"""


def restore_until_the_padlock(tmp_path, problem, *answers):
    script = (ROOT / "deploy" / "install.sh").read_text()
    part = script[script.index("# The settings go in a .env.tmp") : script.index("# The same padlock")]
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "docker").write_text(RESTORE_DOCKER)
    (folder / "docker").chmod(0o755)
    key = tmp_path / "cybreath-backup-key.txt"
    key.write_text("AGE-SECRET-KEY-1ABC\n")
    start = (
        f'set -euo pipefail; . deploy/lib.sh; data="{tmp_path / "data"}"; backups="{tmp_path / "backups"}"; '
        f'key="{key}"; archive=cybreath-2026-12-28-030012.tar.age; restoring=1; listen=127.0.0.1; '
        'cancelled="Installation cancelled: nothing was changed."\n'
    )
    return subprocess.run(
        ["bash", "-c", start + part + "fi\n"],  # the part ends inside the if of the restore
        input="".join(line + "\n" for line in answers),  # no answer: the window closed
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={
            **os.environ,
            "CYBREATH_UI": "text",
            "CYBREATH_ENV": str(tmp_path / ".env"),
            "HOME": str(tmp_path),
            "PATH": f"{folder}:{os.environ['PATH']}",
            "PROBLEM": problem,
        },
    )


def nothing_left(tmp_path):
    return not (tmp_path / "data").exists() and not (tmp_path / ".env.tmp").exists()


def test_a_restore_cancelled_at_the_key_leaves_nothing(tmp_path):
    run = restore_until_the_padlock(tmp_path, "This key does not open these backups (no identity matched).")

    assert run.returncode == 1
    assert "This key does not open these backups" in run.stdout and "nothing was changed" in run.stderr
    assert nothing_left(tmp_path)


def test_a_damaged_backup_stops_with_its_message(tmp_path):
    run = restore_until_the_padlock(tmp_path, "This backup is damaged: it has no backup.json or no database.")

    assert run.returncode == 1
    assert "This backup is damaged" in run.stderr and "earlier day" in run.stderr
    assert "the key of the backups" not in run.stderr  # no key opens it: never asked
    assert nothing_left(tmp_path)


def test_a_restore_cancelled_at_its_summary_leaves_nothing(tmp_path):
    run = restore_until_the_padlock(tmp_path, "", "2")  # the key opens it; Cancel at "Restore this backup?"

    assert run.returncode == 1 and "2 studies, 3 recordings." in run.stdout
    assert nothing_left(tmp_path)


# ---------------------------------------------------------------------------------------------------------------
# What the terminal shows while CyBreath installs and starts: its own lines ("Starting CyBreath..."), never the emoji
# of mkcert or the icons of the progress of Docker (Riccardo, 2026-12-29). A failure still shows everything.

FAKE_DOCKER = """#!/bin/sh
echo "COMPOSE_PROGRESS=${COMPOSE_PROGRESS:-}"
echo "Created a new certificate valid for the following names 📜"
exit "${FAIL:-0}"
"""


def with_fake_docker(tmp_path, command, fail=0):
    """Run a function of lib.sh with a docker that only prints, as mkcert and Docker do, and fails if asked."""
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    (folder / "docker").write_text(FAKE_DOCKER)
    (folder / "docker").chmod(0o755)
    path = f"{folder}:{os.environ['PATH']}"
    env = {**os.environ, "CYBREATH_UI": "text", "PATH": path, "FAIL": str(fail)}
    return subprocess.run(
        ["bash", "-c", f". deploy/lib.sh; {command}"], capture_output=True, text=True, cwd=ROOT, env=env
    )


def test_the_certificate_is_made_without_the_emoji_of_mkcert_and_a_failure_shows_them(tmp_path):
    made = with_fake_docker(tmp_path, f'make_certificate "{tmp_path / "data"}" localhost,127.0.0.1')
    failed = with_fake_docker(tmp_path, f'make_certificate "{tmp_path / "data"}" localhost', fail=1)

    assert made.returncode == 0 and made.stdout + made.stderr == ""
    assert failed.returncode == 1 and "📜" in failed.stderr


def test_docker_compose_draws_no_progress(tmp_path):
    assert "COMPOSE_PROGRESS=quiet" in with_fake_docker(tmp_path, "compose ps").stdout
