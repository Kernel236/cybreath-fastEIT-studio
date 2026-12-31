"""Smoke tests: the Django project starts and answers requests."""

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_system_check_passes():
    # Raises SystemCheckError if the settings, the URLs or the models are broken.
    # It needs the database: the check of a JSONField asks SQLite if it supports JSON.
    call_command("check")


def test_admin_sends_anonymous_user_to_login(client):
    # LoginRequiredMiddleware stops the request before the admin view. The admin gives its views
    # their own login_url, so the visitor goes to the admin login page; the session is the same.
    response = client.get("/admin/")

    assert response.status_code == 302
    assert response.url == "/admin/login/?next=/admin/"


def test_the_tasks_go_to_the_database_queue():
    # The settings module itself: what runs outside the tests, with the worker (manage.py db_worker).
    import config.settings as config_settings

    assert config_settings.TASKS["default"]["BACKEND"] == "django_tasks_db.DatabaseBackend"
    assert "django_tasks_db" in config_settings.INSTALLED_APPS


def test_in_the_tests_the_tasks_run_at_once(settings):
    # No worker in the tests: the immediate backend runs a task as soon as it is enqueued.
    assert settings.TASKS["default"]["BACKEND"] == "django.tasks.backends.immediate.ImmediateBackend"


def test_the_lock_pins_every_dependency():
    # requirements.lock is what the image installs (Dockerfile) and the CI tests: every library at one version, with
    # its hashes. Each dependency of pyproject.toml must be there, at a version its rule accepts.
    import re
    import tomllib
    from pathlib import Path

    from packaging.requirements import Requirement

    root = Path(__file__).resolve().parent.parent
    project = tomllib.loads((root / "pyproject.toml").read_text())
    wanted = [Requirement(line) for line in project["project"]["dependencies"] + project["dependency-groups"]["deploy"]]
    lock = (root / "requirements.lock").read_text()
    pinned = {name.lower(): version for name, version in re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)", lock, re.M)}

    for requirement in wanted:
        version = pinned.get(requirement.name.lower())
        assert version is not None and requirement.specifier.contains(version), requirement
    assert tuple(int(n) for n in pinned["django"].split(".")) >= (6, 1, 4)  # the fixes of security of 6.1.4
    assert "--hash=sha256:" in lock


def test_the_image_installs_the_lock():
    # The image installs the lock with its hashes, not the looser rules of pyproject.toml; .dockerignore lets it in.
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    dockerfile = (root / "Dockerfile").read_text()

    assert "--require-hashes -r requirements.lock" in dockerfile
    assert "-r pyproject.toml" not in dockerfile
    assert "!requirements.lock" in (root / ".dockerignore").read_text().splitlines()


def test_nginx_hides_its_version_and_slows_down_the_login():
    # The pentest of 1.0: nginx told its version, and nothing slowed down someone guessing the passwords.
    import re
    from pathlib import Path

    conf = (Path(__file__).resolve().parent.parent / "docker/nginx.conf").read_text()

    def lines_of(location):
        # The lines of a location block, without their comments.
        found = re.search(re.escape(location) + r" \{\n(.*?)\n    \}", conf, re.S)
        assert found, location
        return [line.split("#")[0].strip() for line in found.group(1).splitlines()]

    login = lines_of("location ~ ^/(admin/)?login/$")
    proxy = [line for line in lines_of("location /") if line.startswith("proxy_")]

    assert "server_tokens off;" in conf
    assert "limit_req zone=login burst=5 nodelay;" in login
    assert all(line in login for line in proxy)  # the same way to the app as every other page
    assert 'return 429 "Too many attempts: wait a minute, then try again.\\n";' in conf
