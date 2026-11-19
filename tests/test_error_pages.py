"""The pages of the errors (lesson 12): with DEBUG off (the deploy, and the tests) they are what a user sees."""

import pytest
from django.test import RequestFactory
from django.views.defaults import server_error

pytestmark = pytest.mark.django_db


def test_a_page_that_does_not_exist(client, member):
    response = client.get("/no-such-page/")

    content = response.content.decode()
    assert response.status_code == 404
    assert "Page not found" in content and "Back to your recordings" in content
    assert "Research use only." in content  # the page of the app, with its header and footer


def test_a_recording_of_someone_else_is_not_found_either(client, member, make_recording, django_user_model):
    theirs = make_recording(django_user_model.objects.create_user(username="stranger"), filename="theirs.bin")

    response = client.get(f"/recordings/{theirs.pk}/segment/")

    assert response.status_code == 404 and "Page not found" in response.content.decode()


def test_an_action_that_is_not_allowed(client, member, colleague, study, make_recording):
    theirs = make_recording(colleague, study, filename="theirs.bin")  # a member sees it, only its uploader deletes it

    response = client.post(f"/recordings/{theirs.pk}/delete/")

    content = response.content.decode()
    assert response.status_code == 403
    assert "Not allowed" in content and "Only the person who uploaded it" in content  # why, from the view


def test_an_error_of_the_server_shows_a_plain_page():
    # Django renders 500.html without the context of the request (it may be what failed): no header, no user.
    response = server_error(RequestFactory().get("/"))

    content = response.content.decode()
    assert response.status_code == 500
    assert "Something went wrong" in content and "written in the log of the server" in content
