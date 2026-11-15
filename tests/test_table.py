"""The table of the recordings with HTMX (lesson 7): filters, patient and label in the row, notes, move."""

import pytest

pytestmark = pytest.mark.django_db

HTMX = {"HTTP_HX_REQUEST": "true"}  # the header HTMX adds to its requests


def test_every_page_loads_htmx_from_the_app_with_the_csrf_header(client, member):
    content = client.get("/recordings/").content.decode()

    assert "/static/cybreath/htmx-2.0.4.min.js" in content  # a file of the app: no CDN, it works without network
    assert 'hx-headers=\'{"X-CSRFToken": "' in content  # every HTMX request carries the token


@pytest.fixture
def three(member, study, make_recording):
    """Three recordings of the study SPARK: a patient, a label, notes and states to filter by."""
    from cybreath.models import Patient

    p01 = Patient.objects.create(study=study, code="P01")
    return [
        make_recording(member, study, patient=p01, label="supine", filename="a.bin", status="approved"),
        make_recording(member, study, label="park bench", filename="b.bin", status="to_review", notes="damped line"),
        make_recording(member, study, filename="c_PARK.bin", status="to_segment"),
    ]


def shown(content, recordings):
    """Which of the recordings have a row (their box) in the page."""
    return [r.filename for r in recordings if f'name="recording" value="{r.pk}"' in content]


def test_the_search_looks_in_patient_label_file_and_notes(client, study, three):
    url = f"/studies/{study.pk}/"

    assert shown(client.get(url, {"q": "p01"}).content.decode(), three) == ["a.bin"]
    assert shown(client.get(url, {"q": "park"}).content.decode(), three) == ["b.bin", "c_PARK.bin"]
    assert shown(client.get(url, {"q": "DAMPED"}).content.decode(), three) == ["b.bin"]


def test_the_state_filter_and_the_count(client, study, three):
    content = client.get(f"/studies/{study.pk}/", {"state": "to_review"}).content.decode()

    assert shown(content, three) == ["b.bin"]
    assert "1 of 3 recordings" in content
    assert shown(client.get(f"/studies/{study.pk}/", {"state": "nonsense"}).content.decode(), three) == [
        "a.bin", "b.bin", "c_PARK.bin",
    ]  # fmt: skip


def test_an_htmx_request_gets_only_the_rows(client, study, three):
    content = client.get(f"/studies/{study.pk}/", {"q": "park"}, **HTMX).content.decode()

    assert "<html" not in content and 'id="recordings"' in content  # the piece HTMX puts in place of the old one
    assert shown(content, three) == ["b.bin", "c_PARK.bin"]


def test_the_filters_are_a_form_of_the_page_that_works_without_javascript(client, study, three):
    content = client.get(f"/studies/{study.pk}/", {"q": "park", "state": "to_review"}).content.decode()

    assert 'method="get"' in content and 'value="park"' in content
    assert '<option value="to_review" selected>' in content
    assert 'hx-push-url="true"' in content  # the filters go into the address: reload and Back keep them


def test_all_recordings_and_unassigned_have_the_filters_too(client, member, three, make_recording):
    lost = make_recording(member, filename="lost_park.bin")

    assert shown(client.get("/recordings/", {"q": "park"}).content.decode(), [*three, lost]) == [
        "b.bin", "c_PARK.bin", "lost_park.bin",
    ]  # fmt: skip
    assert shown(client.get("/studies/unassigned/", {"q": "park"}).content.decode(), [lost]) == ["lost_park.bin"]
