"""Smoke tests: the Django project starts and answers requests."""

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_system_check_passes():
    # Raises SystemCheckError if the settings, the URLs or the models are broken.
    # It needs the database: the check of a JSONField asks SQLite if it supports JSON.
    call_command("check")


def test_admin_sends_anonymous_user_to_login(client):
    # The request goes through the middleware, the URLconf and the admin view,
    # which redirects a user who is not logged in to the login page.
    response = client.get("/admin/")

    assert response.status_code == 302
    assert response.url == "/admin/login/?next=/admin/"
