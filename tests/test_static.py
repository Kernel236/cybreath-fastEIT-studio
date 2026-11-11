"""The static files in development: the browser asks again every time, so it never keeps an old segment.js."""

import pytest

pytestmark = pytest.mark.django_db


def test_static_files_are_checked_again_in_development(client, settings):
    settings.DEBUG = True

    response = client.get("/static/cybreath/review.js")  # not logged in: the login page needs its CSS too

    assert response.status_code == 200
    assert "no-cache" in response["Cache-Control"]


def test_django_does_not_serve_static_files_in_production(client):
    assert client.get("/static/cybreath/review.js").status_code == 404  # DEBUG is off: a web server serves them
