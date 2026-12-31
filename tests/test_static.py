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


def test_no_plotly_toolbar_over_the_timeline(client, member, study, make_recording):
    """The toolbar of Plotly covered the end of the band of the segments, and a click there zoomed or downloaded an
    image: the timeline has none, and a "Whole file" button of the page gives back the whole recording."""
    from pathlib import Path

    from django.urls import reverse

    timeline = (Path(__file__).parent.parent / "cybreath/static/cybreath/timeline.js").read_text()
    assert "modeBarButtonsToRemove" not in timeline and timeline.count("displayModeBar: false") == 2
    recording = make_recording(member, study, file="recordings/a.bin")
    content = client.get(reverse("cybreath:segment", args=[recording.pk])).content.decode()
    assert 'id="whole-file"' in content
