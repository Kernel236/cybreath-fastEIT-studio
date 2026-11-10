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
