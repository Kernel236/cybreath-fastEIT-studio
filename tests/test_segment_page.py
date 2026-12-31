"""The Segment page of a recording: where its phases and exclusions are drawn on the timeline."""

import re

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from cybreath.models import Segment, Study

# A script, a style or an image loaded from another site (a CDN). Not "cdn" anywhere: the random CSRF token can hold
# those letters (it did once, in the CI).
LOADED_FROM_OUTSIDE = re.compile(r'<(?:script|link|img)\b[^>]*\b(?:src|href)="(?:https?:)?//', re.I)

pytestmark = pytest.mark.django_db


def page_url(recording):
    return reverse("cybreath:segment", args=[recording.pk])


def test_the_page_of_a_recording(client, member, study, file_recording):
    recording = file_recording(member, study)
    response = client.get(page_url(recording))

    assert response.status_code == 200
    data = response.context["page_data"]
    assert data["margin"] == 0.5  # from fastEIT
    assert (data["duration"], data["fs"], data["n_frames"]) == (recording.duration, recording.fs, 500)
    assert data["segments"] == []
    assert data["urls"] == {
        "signals": reverse("cybreath:recording_signals", args=[recording.pk]),
        "frame": reverse("cybreath:recording_frame", args=[recording.pk, 0]),
        "save": reverse("cybreath:save_segments", args=[recording.pk]),
        "process": reverse("cybreath:start_processing", args=[recording.pk]),
        "status": reverse("cybreath:recording_status", args=[recording.pk]),
        "review": reverse("cybreath:review", args=[recording.pk]),  # the bar links to it once processed
    }
    content = response.content.decode()
    assert 'id="segment-data"' in content
    assert "cybreath/plotly-3.0.1.min.js" in content
    assert not LOADED_FROM_OUTSIDE.search(content)  # works without the internet


def test_the_saved_segments_and_the_missing_inputs_are_in_the_page(client, member, study, file_recording):
    recording = file_recording(member, study, signals=["flow", "volume"])
    Segment.objects.create(recording=recording, category="phase", label="tidal", start=1.0, end=9.0)
    data = client.get(page_url(recording)).context["page_data"]

    assert [(s["label"], s["start"], s["end"]) for s in data["segments"]] == [("tidal", 1.0, 9.0)]
    assert data["missing"] == ["airway pressure"]  # never the heart rate


def test_a_name_with_a_script_tag_stays_text(client, member, study, file_recording):
    recording = file_recording(member, study)
    Segment.objects.create(recording=recording, category="exclusion", label="</script><b>", start=1.0, end=2.0)
    content = client.get(page_url(recording)).content.decode()

    assert "</script><b>" not in content
    assert "\\u003C/script\\u003E\\u003Cb\\u003E" in content  # json_script writes < and > as \u003C and \u003E


def test_the_header_marks_the_signals_of_the_file(client, member, study, file_recording):
    recording = file_recording(member, study, signals=["airway_pressure", "flow", "heart_rate"])
    marks = client.get(page_url(recording)).context["signal_marks"]

    assert marks == [("global impedance", True), ("pressure", True), ("flow", True), ("volume", False)]


def test_the_process_button_is_off(client, member, study, file_recording):
    content = client.get(page_url(file_recording(member, study))).content.decode()

    assert 'id="process-button" disabled' in content


def test_the_segments_are_saved_with_a_button(client, member, study, file_recording):
    # Saved when the user says so, not at every change: off until something changes.
    content = client.get(page_url(file_recording(member, study))).content.decode()

    assert 'id="save-button" disabled' in content


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"analysable": False}, "This file has no reconstructed images: it cannot be segmented yet."),
        ({"file": ""}, "This recording has no file: it is demo data."),
    ],
)
def test_a_recording_that_cannot_be_segmented_goes_to_its_information(
    client, member, study, file_recording, fields, message
):
    recording = file_recording(member, study, **fields)
    response = client.get(page_url(recording))

    assert response.status_code == 302
    assert response["Location"] == reverse("cybreath:edit_recording", args=[recording.pk])
    assert [str(m) for m in get_messages(response.wsgi_request)] == [message]


def test_the_page_of_another_study_is_not_found(client, member, file_recording, django_user_model):
    stranger = django_user_model.objects.create_user(username="stranger")
    recording = file_recording(stranger, Study.objects.create(name="Other"))

    assert client.get(page_url(recording)).status_code == 404


def test_the_table_opens_the_segment_page_of_a_file_and_the_information_of_demo_data(
    client, member, study, file_recording, make_recording
):
    with_file = file_recording(member, study)
    demo = make_recording(member, study, filename="demo.bin")
    content = client.get(reverse("cybreath:study", args=[study.pk])).content.decode()

    assert f'href="{page_url(with_file)}"' in content
    assert f'href="{reverse("cybreath:edit_recording", args=[demo.pk])}"' in content


def information(recording, back):
    """What the Information tab sends: the form of the recording, unchanged, and the page to come back to; not the
    notes, which are in the header of the page."""
    return {
        "filename": recording.filename,
        "study": recording.study_id,
        "patient": "",
        "label": "",
        "position": "",
        "interface": "",
        "tidal_volume_ml": "",
        "heart_rate_bpm": "72",
        "new_patient": "",
        "back": back,
    }


def test_the_information_tab_has_no_notes_and_its_save_keeps_them(client, member, study, file_recording):
    recording = file_recording(member, study)
    recording.notes = "Cuff leak"
    recording.save()
    page = client.get(page_url(recording)).content.decode()
    tab = page[page.index('id="information-tab"') :]
    assert 'name="notes"' not in tab[: tab.index("</form>")]  # the notes are in the header: one place only

    client.post(reverse("cybreath:edit_recording", args=[recording.pk]), information(recording, page_url(recording)))

    recording.refresh_from_db()
    assert recording.notes == "Cuff leak" and recording.heart_rate_bpm == 72


def test_the_information_tab_saves_and_comes_back_here(client, member, study, file_recording):
    recording = file_recording(member, study)
    page = client.get(page_url(recording)).content.decode()
    assert f'action="{reverse("cybreath:edit_recording", args=[recording.pk])}"' in page
    assert f'name="back" value="{page_url(recording)}"' in page

    response = client.post(
        reverse("cybreath:edit_recording", args=[recording.pk]), information(recording, page_url(recording))
    )

    assert response.status_code == 302
    assert response["Location"] == page_url(recording)
    recording.refresh_from_db()
    assert recording.heart_rate_bpm == 72


def test_a_back_to_another_site_is_ignored(client, member, study, file_recording):
    recording = file_recording(member, study)
    response = client.post(
        reverse("cybreath:edit_recording", args=[recording.pk]), information(recording, "https://evil.example/")
    )

    assert response["Location"] == reverse("cybreath:study", args=[study.pk])


def test_after_a_typing_error_the_information_still_comes_back_here(client, member, study, file_recording):
    recording = file_recording(member, study)
    wrong = information(recording, page_url(recording)) | {"filename": ""}  # a required field left empty
    response = client.post(reverse("cybreath:edit_recording", args=[recording.pk]), wrong)

    assert response.status_code == 200  # the edit page, with the error
    assert f'name="back" value="{page_url(recording)}"' in response.content.decode()


def test_a_back_to_another_site_is_not_kept_after_an_error(client, member, study, file_recording):
    recording = file_recording(member, study)
    wrong = information(recording, "https://evil.example/") | {"filename": ""}
    response = client.post(reverse("cybreath:edit_recording", args=[recording.pk]), wrong)

    assert "evil.example" not in response.content.decode()


def test_the_page_knows_its_state_and_the_process_urls(client, member, study, file_recording):
    recording = file_recording(member, study, status="to_process")
    data = client.get(page_url(recording)).context["page_data"]

    assert data["status"] == "to_process"
    assert data["urls"]["process"] == reverse("cybreath:start_processing", args=[recording.pk])
    assert data["urls"]["status"] == reverse("cybreath:recording_status", args=[recording.pk])


WITHDRAWS = 'sends the recording back to "To process"'


@pytest.mark.parametrize(("status", "warned"), [("approved", True), ("to_review", True), ("to_process", False)])
def test_the_information_tab_says_when_a_change_withdraws_the_results(
    client, member, study, make_recording, status, warned
):
    recording = make_recording(member, study, file="recordings/a.bin", status=status)

    assert (WITHDRAWS in client.get(page_url(recording)).content.decode()) is warned


def test_the_bar_offers_the_next_to_segment_while_it_is_processed(client, member, study, make_recording):
    first = make_recording(member, study, file="recordings/a.bin", filename="a.bin", status="processing")
    make_recording(member, study, file="recordings/b.bin", filename="b.bin", status="approved")  # nothing to do here
    later = make_recording(member, study, file="recordings/c.bin", filename="c.bin", status="to_segment")
    client.get(reverse("cybreath:study", args=[study.pk]))  # the table, kept in the session: the bar follows it

    content = client.get(page_url(first)).content.decode()

    assert f'id="bar-next" class="button quiet" href="{page_url(later)}" hidden>Next to segment</a>' in content
