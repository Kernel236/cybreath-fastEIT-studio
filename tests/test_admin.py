"""The admin site: its pages open for the administrator, and nobody adds recordings or results by hand."""

import pytest

# admin_client (from pytest-django) is a test browser already logged in as a superuser.
pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "url",
    [
        "/admin/",
        "/admin/auth/user/",
        "/admin/studies/study/",
        "/admin/studies/study/add/",
        "/admin/studies/patient/",
        "/admin/studies/recording/",
        "/admin/studies/analysis/",
    ],
)
def test_the_admin_pages_open(admin_client, url):
    assert admin_client.get(url).status_code == 200


def test_recordings_are_not_added_by_hand(admin_client):
    assert admin_client.get("/admin/studies/recording/add/").status_code == 403


def test_analyses_are_not_added_by_hand(admin_client):
    assert admin_client.get("/admin/studies/analysis/add/").status_code == 403
