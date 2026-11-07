"""The login: the presentation page is open, every other page needs a login."""

import pytest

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

    assert 'href="/recordings/"' in response.text
    assert "Log out" in response.text


def test_a_visitor_who_is_not_logged_in_is_sent_to_the_login_page(client):
    response = client.get("/recordings/")

    assert response.status_code == 302
    assert response.url == "/login/?next=/recordings/"


def test_the_login_page_opens_without_a_login(client):
    response = client.get("/login/")

    assert response.status_code == 200
    assert "Research use only" in response.text


def test_the_right_password_logs_in_and_opens_the_studies(client, user):
    response = client.post("/login/", {"username": "riccardo", "password": "test-password"})

    assert response.status_code == 302
    assert response.url == "/recordings/"
    assert client.get("/recordings/").status_code == 200


def test_a_wrong_password_stays_on_the_login_page(client, user):
    response = client.post("/login/", {"username": "riccardo", "password": "wrong-password"})

    assert response.status_code == 200  # the form again, with the error
    assert response.context["form"].errors
    assert client.get("/recordings/").status_code == 302  # still not logged in


def test_the_logout_closes_the_session(client, user):
    client.force_login(user)

    response = client.post("/logout/")

    assert response.url == "/"  # back to the presentation page
    assert client.get("/recordings/").status_code == 302


def test_the_presentation_page_names_no_statistics_software(client):
    # The tables suit any statistics software: R or SPSS are examples, not what the app is made for.
    response = client.get("/")

    assert "ready for statistical analysis" in response.text
    assert "SPSS" not in response.text
    assert " R " not in response.text and " R." not in response.text


def test_the_first_screen_says_what_the_app_is(client):
    page = client.get("/").content.decode()

    first = page[page.index('class="intro"') : page.index('id="organize"')]
    assert "CyBreath" in first and "fastEIT Studio" in first
    assert "EIT recordings of a clinical study" in first
    assert 'href="#organize"' in first  # "See how it works" goes down to the first step
    # Then the steps of the pipeline, each with its page: organize, segment, review; then the summary.
    assert (
        page.index('id="organize"')
        < page.index('id="segment-view"')
        < page.index('id="review"')
        < page.index("How a recording goes")
    )


def test_organizing_the_recordings_is_shown_with_a_picture_of_demo_data(client):
    page = client.get("/").content.decode()
    part = page[page.index('id="organize"') : page.index('id="segment-view"')]

    assert 'src="/static/cybreath/landing-recordings.webp"' in part
    assert 'alt="The Recordings page' in part


def test_the_link_to_the_methods_follows_the_installed_fastEIT(client):
    # The methods are those of fastEIT: the page links to the documentation of the version the app uses.
    import fasteit

    major_minor = ".".join(fasteit.__version__.split(".")[:2])
    assert f'href="https://kernel236.github.io/fastEIT/{major_minor}/"' in client.get("/").text


def test_the_segment_page_is_shown_with_a_picture_of_synthetic_data(client):
    page = client.get("/").content.decode()
    part = page[page.index('id="segment-view"') : page.index('id="review"')]

    assert 'src="/static/cybreath/landing-segment.webp"' in part
    assert 'alt="The Segment page' in part


def test_research_use_only_is_said_once(client, user):
    for url in ("/", "/login/"):
        page = client.get(url).text
        assert page.count("Research use only") == 1, url  # in the footer of every page
        assert "medical device" not in page, url


def test_log_in_and_log_out_not_sign_in(client, user):
    page = client.get("/").text
    login = client.get("/login/").text

    assert "Sign in" not in page and "Sign in" not in login
    assert "<h1>Log in</h1>" in login
    assert 'type="submit">Log in</button>' in login


def test_the_logo_is_one_file_used_everywhere(client):
    page = client.get("/").text
    login = client.get("/login/").text

    assert 'rel="icon" href="/static/cybreath/logo.svg"' in page  # the icon of the browser tab
    assert page.count("/static/cybreath/logo.svg") >= 3  # tab, top bar, first screen
    assert "/static/cybreath/logo.svg" in login.split("</header>")[1]  # on the login card too
