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
    end = response.text[response.text.index('id="start"') :]
    assert 'href="/recordings/">Open your recordings</a>' in end  # the button, not only the top bar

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

    first = page[page.index('class="intro"') : page.index('id="how"')]
    assert "CyBreath" in first and "fastEIT Studio" in first
    assert "EIT recordings of a clinical study" in first
    assert "tables ready for statistical analysis.\n" in first  # the sentence ends there (Riccardo, 2026-12-03)
    assert 'href="#how"' in first  # "See how it works" goes down to the path in one line


# The path in one line, its steps each with a picture of its page, in order; then the button to start.
SECTIONS = [
    ("organize", "landing-recordings.webp", "The Recordings page"),
    ("segment-view", "landing-segment.webp", "The Segment page"),
    ("review", "landing-review.webp", "The page Review the breaths"),
    ("results", "landing-results.webp", "The Results page"),
    ("export", "landing-export.webp", "The summary of an export"),
]
# The breaths are reviewed in both kinds of phase: a second picture, of a PEEP trial (Riccardo, 2026-12-03).
REVIEW_TRIAL = ("landing-review-trial.webp", "The page Review the breaths of a PEEP trial")


def test_each_step_of_the_pipeline_is_shown_with_a_picture_of_its_page(client):
    page = client.get("/").content.decode()
    starts = [page.index(f'id="{section}"') for section, _, _ in SECTIONS] + [page.index('id="start"')]

    assert page.index('id="how"') < starts[0]  # the path first, then its steps one by one
    assert starts == sorted(starts)
    for (_, image, alt), start, end in zip(SECTIONS, starts[:-1], starts[1:], strict=True):
        assert f'src="/static/cybreath/{image}"' in page[start:end]
        assert f'alt="{alt}' in page[start:end]


def test_the_breaths_are_shown_in_a_tidal_phase_and_in_a_peep_trial(client):
    page = client.get("/").content.decode()
    review = page[page.index('id="review"') : page.index('id="results"')]
    image, alt = REVIEW_TRIAL

    assert review.index("landing-review.webp") < review.index(f'src="/static/cybreath/{image}"')
    assert f'alt="{alt}' in review


def test_every_picture_of_the_landing_is_a_real_file(client):
    from django.contrib.staticfiles import finders

    for image in [image for _, image, _ in SECTIONS] + [REVIEW_TRIAL[0]]:
        assert finders.find(f"cybreath/{image}"), image


def test_each_step_of_the_path_opens_its_section(client):
    page = client.get("/").content.decode()
    path = page[page.index('id="how"') : page.index('id="organize"')]

    assert [f'href="#{section}"' in path for section, _, _ in SECTIONS] == [True] * len(SECTIONS)


def test_the_log_in_comes_after_the_whole_tour(client):
    # The visitor scrolls the whole path first: the button is at the end (the top bar has its own link).
    page = client.get("/").content.decode()

    assert page.index('class="button" href="/login/"') > page.index('id="export"')


def test_the_link_to_the_methods_follows_the_installed_fastEIT(client):
    # The methods are those of fastEIT: the page links to the documentation of the version the app uses.
    from cybreath.fasteit_bridge import FASTEIT_DOCS

    assert f'href="{FASTEIT_DOCS}"' in client.get("/").text


@pytest.mark.parametrize(
    ("version", "address"),
    [("0.7.0a1", "0.7"), ("0.8.0", "0.8"), ("1.0rc1", "1.0"), ("1.12.3", "1.12")],
)
def test_the_address_of_the_documentation_of_a_version(version, address):
    from cybreath.fasteit_bridge import docs_url

    assert docs_url(version) == f"https://kernel236.github.io/fastEIT/{address}/"


def test_the_login_goes_back_to_the_page_asked_first(client, user):
    data = {"username": "riccardo", "password": "test-password", "next": "/studies/unassigned/"}

    assert client.post("/login/", data).url == "/studies/unassigned/"


def test_the_arrow_of_the_first_screen_is_drawn_not_a_character(client):
    # A rare character (U+2304) can be an empty box with the fonts of Windows.
    page = client.get("/").text

    assert "\u2304" not in page and "⌄" not in page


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


def test_a_user_changes_the_password(client, member):
    form = {
        "old_password": "test-password",
        "new_password1": "a-new-long-pass-2026",
        "new_password2": "a-new-long-pass-2026",
    }

    response = client.post("/password/", form, follow=True)

    assert response.redirect_chain[-1][0] == "/password/done/"
    assert "Your password was changed" in response.content.decode()
    client.logout()
    assert client.login(username="riccardo", password="a-new-long-pass-2026")


def test_a_wrong_old_password_changes_nothing(client, member):
    form = {"old_password": "wrong", "new_password1": "a-new-long-pass-2026", "new_password2": "a-new-long-pass-2026"}

    response = client.post("/password/", form)

    assert response.status_code == 200 and "old password was entered incorrectly" in response.content.decode()
    client.logout()
    assert client.login(username="riccardo", password="test-password")


def test_the_name_in_the_bar_opens_the_password_page(client, member):
    content = client.get("/recordings/").content.decode()

    assert '<a class="who" href="/password/" title="Change your password">riccardo</a>' in content
    assert "Change your password" in client.get("/password/").content.decode()  # our page, not the admin's


def test_the_password_page_needs_a_login(client):
    assert client.get("/password/").status_code == 302
