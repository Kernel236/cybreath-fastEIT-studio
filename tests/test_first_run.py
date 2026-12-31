"""The first opening of an installation (lesson 12): without any user, a setup code (in the log of the server) lets
the person who installed it create the administrator at /setup/; once there is a user, the page does not exist."""

import io

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from cybreath.first_run import code_file

pytestmark = pytest.mark.django_db

SETUP = "/setup/"


def setup_code():
    """Run the command of the start of the container and read the code it prints."""
    out = io.StringIO()
    call_command("first_run", stdout=out)
    return next(line.strip() for line in out.getvalue().splitlines() if line.strip().count("-") == 2)


def administrator(code, username="riccardo", password="a-long-password-2026"):
    return {"code": code, "username": username, "password1": password, "password2": password}


def test_without_users_the_start_prints_a_code_and_keeps_only_its_hash():
    code = setup_code()

    assert len(code) == 14 and code.count("-") == 2  # three groups of four: easy to type
    assert code.replace("-", "") not in code_file().read_text()  # the file has the hash, never the code


def test_with_a_user_the_start_prints_no_code(django_user_model):
    django_user_model.objects.create_user(username="someone")
    out = io.StringIO()

    call_command("first_run", stdout=out)

    assert "setup" not in out.getvalue().lower() and not code_file().exists()


def test_the_page_is_open_without_login_while_there_is_no_user(client):
    setup_code()

    content = client.get(SETUP).content.decode()

    assert "Create the administrator" in content and 'name="code"' in content


def test_a_wrong_code_creates_nobody(client):
    setup_code()

    response = client.post(SETUP, administrator("AAAA-BBBB-CCCC"))

    assert response.status_code == 200 and "This is not the setup code" in response.content.decode()
    assert not get_user_model().objects.exists()


def test_the_right_code_creates_the_administrator_once(client):
    code = setup_code().lower().replace("-", " ")  # typed in small letters, with spaces: the same code

    response = client.post(SETUP, administrator(code))

    user = get_user_model().objects.get()
    assert (user.username, user.is_staff, user.is_superuser) == ("riccardo", True, True)
    assert response.status_code == 302 and response.url == "/recordings/"
    assert client.get("/recordings/").status_code == 200  # logged in
    assert not code_file().exists()  # spent
    assert client.get(SETUP).status_code == 404  # and the page is gone


def test_without_a_code_made_at_the_start_nobody_is_created(client):
    response = client.post(SETUP, administrator("AAAA-BBBB-CCCC"))

    assert "This is not the setup code" in response.content.decode() and not get_user_model().objects.exists()


def test_the_rules_of_the_passwords_apply(client):
    response = client.post(SETUP, administrator(setup_code(), password="1234"))

    assert response.status_code == 200 and not get_user_model().objects.exists()


def test_the_landing_says_where_to_start_on_a_new_installation(client):
    assert f'href="{SETUP}"' in client.get("/").content.decode()
