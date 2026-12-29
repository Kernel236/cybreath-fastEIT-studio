"""The questions of the installation (deploy/install.sh), answered in the terminal (CYBREATH_UI=text) with folders of
pytest: where the backups go, where their key goes, and, for a restore, where the backups and the key are found. Only
the questions run: nothing of Docker, nothing of the real installation."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def answer(home, *answers):
    """Run the questions of install.sh with these answers, one per line: (backups, key, day) as they decided."""
    script = (ROOT / "deploy" / "install.sh").read_text()
    questions = script[script.index('restoring=""') : script.index("# The settings go in a .env.tmp")]
    run = subprocess.run(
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
    return run.stdout.strip().splitlines()[-1].split("|")[1:]


def test_on_the_disk_chosen_the_installation_makes_its_folder_and_the_key_goes_home(tmp_path):
    disk = tmp_path / "SSD"
    disk.mkdir()
    (disk / "photos").mkdir()  # a disk in use: not empty

    backups, key, _ = answer(tmp_path, "1", "1", "1", str(disk))  # new installation, this computer, choose the disk

    assert backups == str(disk / "CyBreath backups")
    assert key == str(tmp_path / "cybreath-backup-key.txt")  # on the computer, never on the disk of the backups


def test_an_empty_folder_chosen_is_used_as_it_is_and_an_older_key_is_never_overwritten(tmp_path):
    empty = tmp_path / "my backups"
    empty.mkdir()
    (tmp_path / "cybreath-backup-key.txt").write_text("the key of older backups")

    backups, key, _ = answer(tmp_path, "1", "1", "1", str(empty))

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
