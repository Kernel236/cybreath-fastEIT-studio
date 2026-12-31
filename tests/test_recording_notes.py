"""The notes of a recording in the header of its pages (Segment, Review the breaths, Results): the same notes as in
the table, written in place with HTMX; they change no state."""

import pytest
from django.urls import reverse

from cybreath.models import Recording

pytestmark = pytest.mark.django_db


def notes_url(recording, edit=False):
    return reverse("cybreath:recording_notes", args=[recording.pk]) + ("?edit=1" if edit else "")


def test_the_small_form_of_the_notes(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin", notes="Plateau unreliable")

    content = client.get(notes_url(recording, edit=True)).content.decode()

    assert 'id="recording-notes"' in content
    assert f'hx-post="{notes_url(recording)}"' in content
    assert ">Plateau unreliable</textarea>" in content
    assert "data-cancel" in content  # Cancel, and Esc


def test_saving_the_notes_changes_no_state(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin", status="approved")

    response = client.post(notes_url(recording), {"notes": "  Leak after 3 min \n"})

    recording.refresh_from_db()
    assert recording.notes == "Leak after 3 min"
    assert recording.status == "approved"  # an approval stays: the notes are not data of the analysis
    content = response.content.decode()
    assert "Leak after 3 min" in content and "<textarea" not in content


def test_the_notes_can_be_emptied(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin", notes="Old note")

    content = client.post(notes_url(recording), {"notes": ""}).content.decode()

    recording.refresh_from_db()
    assert recording.notes == ""
    assert "add a note" in content


def test_the_notes_of_a_recording_out_of_sight_are_not_found(client, member, colleague, make_recording):
    hidden = make_recording(colleague, notes="Theirs")  # unassigned, uploaded by someone else

    assert client.get(notes_url(hidden, edit=True)).status_code == 404
    assert client.post(notes_url(hidden), {"notes": "Mine"}).status_code == 404
    hidden.refresh_from_db()
    assert hidden.notes == "Theirs"


def test_the_notes_stay_text(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin")

    content = client.post(notes_url(recording), {"notes": "<b>bold</b>"}).content.decode()

    assert "&lt;b&gt;bold&lt;/b&gt;" in content and "<b>bold</b>" not in content


def test_the_header_of_review_shows_the_notes_with_their_pencil(client, processed):
    recording = processed()
    Recording.objects.filter(pk=recording.pk).update(notes="Leak after 3 min")

    content = client.get(reverse("cybreath:review", args=[recording.pk])).content.decode()

    assert 'id="recording-notes"' in content and "Leak after 3 min" in content
    assert f'hx-get="{notes_url(recording, edit=True)}"' in content and 'aria-label="Change the notes"' in content


@pytest.mark.parametrize("name", ["segment", "results"])
def test_the_other_pages_offer_to_add_a_note(client, member, study, processed, name):
    recording = processed()

    content = client.get(reverse(f"cybreath:{name}", args=[recording.pk])).content.decode()

    assert 'id="recording-notes"' in content and "add a note" in content


def test_a_note_written_in_the_header_is_the_note_of_the_table(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin")
    client.post(notes_url(recording), {"notes": "Cuff leak"})

    content = client.get(reverse("cybreath:study", args=[study.pk])).content.decode()

    assert "Cuff leak" in content


def test_every_page_loads_esc_for_the_small_forms(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin")

    for url in (reverse("cybreath:study", args=[study.pk]), reverse("cybreath:segment", args=[recording.pk])):
        assert "cybreath/small_forms.js" in client.get(url).content.decode()  # Esc = Cancel, from base.html
