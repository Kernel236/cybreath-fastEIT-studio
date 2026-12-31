"""The settings of the two environments (lesson 12): development without a .env, as always; the deploy from the
variables of the .env (CYBREATH_*, POSTGRES_*). Each case runs in its own Python, with only those variables."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DEPLOY = {
    "CYBREATH_DEBUG": "0",
    "CYBREATH_SECRET_KEY": "a-long-random-key-for-the-tests-only-0123456789-abcdefghijklmnop",
    "CYBREATH_HOSTS": "192.168.1.20, cybreath.local",
    "CYBREATH_MEDIA_ROOT": "/data/media",
}


def run(code, variables):
    """Run Python in the project with only these variables of ours (the others of the system stay)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CYBREATH_", "POSTGRES_", "DJANGO_"))}
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env | variables, capture_output=True, text=True)


def settings_with(variables):
    """The settings module read with these variables: the values the app would use."""
    code = """
import json
import config.settings as s
print(json.dumps({
    "DEBUG": s.DEBUG, "SECRET_KEY": s.SECRET_KEY, "ALLOWED_HOSTS": s.ALLOWED_HOSTS,
    "CSRF_TRUSTED_ORIGINS": s.CSRF_TRUSTED_ORIGINS, "ENGINE": s.DATABASES["default"]["ENGINE"],
    "DATABASE": {k: str(v) for k, v in s.DATABASES["default"].items()}, "MEDIA_ROOT": str(s.MEDIA_ROOT),
    "STATICFILES": s.STORAGES["staticfiles"]["BACKEND"], "SECURE": getattr(s, "SESSION_COOKIE_SECURE", False),
}))
"""
    result = run(code, variables)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_without_a_env_file_development_is_as_always():
    s = settings_with({})

    assert s["DEBUG"] is True and s["SECRET_KEY"].startswith("django-insecure-")
    assert s["ENGINE"] == "django.db.backends.sqlite3" and s["MEDIA_ROOT"] == str(ROOT / "media")
    assert s["STATICFILES"] == "django.contrib.staticfiles.storage.StaticFilesStorage" and s["SECURE"] is False


def test_the_deploy_reads_the_variables_of_the_env_file():
    s = settings_with(DEPLOY)

    assert s["DEBUG"] is False and s["SECRET_KEY"] == DEPLOY["CYBREATH_SECRET_KEY"]
    assert s["ALLOWED_HOSTS"] == ["192.168.1.20", "cybreath.local"]
    assert s["CSRF_TRUSTED_ORIGINS"] == ["https://192.168.1.20", "https://cybreath.local"]
    assert s["MEDIA_ROOT"] == "/data/media" and s["SECURE"] is True
    assert s["STATICFILES"] == "cybreath.storage.StaticFiles"  # names with a hash, also in the imports of modules


def test_postgresql_when_the_env_file_names_its_server():
    database = settings_with(
        DEPLOY | {"POSTGRES_HOST": "db", "POSTGRES_DB": "cybreath", "POSTGRES_USER": "cy", "POSTGRES_PASSWORD": "pw"}
    )["DATABASE"]

    assert database["ENGINE"] == "django.db.backends.postgresql"
    names = (database["HOST"], database["NAME"], database["USER"], database["PASSWORD"])
    assert names == ("db", "cybreath", "cy", "pw")


def test_the_deploy_never_starts_with_the_key_of_development_or_without_its_addresses():
    for missing in ("CYBREATH_SECRET_KEY", "CYBREATH_HOSTS"):
        result = run("import config.settings", {k: v for k, v in DEPLOY.items() if k != missing})
        assert result.returncode != 0 and missing in result.stderr, missing


def test_check_deploy_finds_nothing_to_fix(tmp_path):
    folder = {"CYBREATH_MEDIA_ROOT": str(tmp_path / "media")}  # a folder that exists, as the one of the container
    result = run(
        "from django.core.management import execute_from_command_line; "
        "execute_from_command_line(['manage.py', 'check', '--deploy', '--fail-level', 'WARNING'])",
        DEPLOY | folder | {"DJANGO_SETTINGS_MODULE": "config.settings"},
    )

    assert result.returncode == 0, result.stderr


def test_any_sign_of_a_deploy_turns_debug_off_without_its_variable():
    # A .env of the deploy without CYBREATH_DEBUG: never the debug pages, never the key of development.
    for sign in ({"CYBREATH_HOSTS": "192.168.1.20"}, {"POSTGRES_HOST": "db"}):
        result = run("import config.settings", sign)
        assert result.returncode != 0 and "CYBREATH_SECRET_KEY is missing" in result.stderr, sign
    without_debug = {k: v for k, v in DEPLOY.items() if k != "CYBREATH_DEBUG"}
    assert settings_with(without_debug)["DEBUG"] is False


def test_a_login_lasts_12_hours():
    # A computer of the ward left on does not stay logged in for two weeks (Django's default).
    from django.conf import settings

    assert settings.SESSION_COOKIE_AGE == 12 * 60 * 60


@pytest.mark.django_db
def test_opening_a_recording_renews_the_login(client, member, study, file_recording):
    # The 12 hours run from the last page opened: work on Segment, Review and Results without opening the table again
    # does not end in a Save refused.
    from django.urls import reverse

    recording = file_recording(member, study)

    response = client.get(reverse("cybreath:segment", args=[recording.pk]))

    assert response.status_code == 200
    assert int(response.cookies["sessionid"]["max-age"]) == 12 * 60 * 60
