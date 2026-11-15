"""The table of the recordings with HTMX (lesson 7): filters, patient and label in the row, notes, move."""

import pytest

pytestmark = pytest.mark.django_db

HTMX = {"HTTP_HX_REQUEST": "true"}  # the header HTMX adds to its requests


def test_every_page_loads_htmx_from_the_app_with_the_csrf_header(client, member):
    content = client.get("/recordings/").content.decode()

    assert "/static/cybreath/htmx-2.0.4.min.js" in content  # a file of the app: no CDN, it works without network
    assert "hx-headers='{\"X-CSRFToken\": \"" in content  # every HTMX request carries the token
