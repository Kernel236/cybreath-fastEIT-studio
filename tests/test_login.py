"""The login: the presentation page is open, every other page needs a login, and the home shows only your studies."""

import pytest

from cybreath.models import Study, StudyMembership

pytestmark = pytest.mark.django_db


def test_the_presentation_page_opens_without_a_login(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "Research use only" in response.text
    assert 'href="https://github.com/Kernel236"' in response.text  # the author
    assert 'href="/login/"' in response.text


def test_the_presentation_page_opens_the_studies_of_a_logged_in_user(client, user):
    client.force_login(user)

    response = client.get("/")

    assert 'href="/studies/"' in response.text
    assert "Sign out" in response.text


def test_a_visitor_who_is_not_logged_in_is_sent_to_the_login_page(client):
    response = client.get("/studies/")

    assert response.status_code == 302
    assert response.url == "/login/?next=/studies/"


def test_the_login_page_opens_without_a_login(client):
    response = client.get("/login/")

    assert response.status_code == 200
    assert "Research use only" in response.text


def test_the_right_password_logs_in_and_opens_the_studies(client, user):
    response = client.post("/login/", {"username": "riccardo", "password": "test-password"})

    assert response.status_code == 302
    assert response.url == "/studies/"
    assert client.get("/studies/").status_code == 200


def test_a_wrong_password_stays_on_the_login_page(client, user):
    response = client.post("/login/", {"username": "riccardo", "password": "wrong-password"})

    assert response.status_code == 200  # the form again, with the error
    assert response.context["form"].errors
    assert client.get("/studies/").status_code == 302  # still not logged in


def test_the_logout_closes_the_session(client, user):
    client.force_login(user)

    response = client.post("/logout/")

    assert response.url == "/"  # back to the presentation page
    assert client.get("/studies/").status_code == 302


def test_the_home_shows_only_the_studies_of_the_user(client, user, study):
    StudyMembership.objects.create(study=study, user=user)
    Study.objects.create(name="I-RESP")
    client.force_login(user)

    response = client.get("/studies/")

    assert list(response.context["studies"]) == [study]
    assert "SPARK" in response.text
    assert "I-RESP" not in response.text
