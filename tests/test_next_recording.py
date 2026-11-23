"""The page of a recording for its state (step_url), and "Next": the recording after it in the last table the user
saw, and the next one to review."""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from cybreath.models import Recording
from cybreath.views.common import next_recordings, step_url

pytestmark = pytest.mark.django_db


def page(name, recording):
    return reverse(f"cybreath:{name}", args=[recording.pk])


@pytest.mark.parametrize(
    ("status", "name"),
    [
        ("to_segment", "segment"),
        ("to_process", "segment"),
        ("processing", "segment"),  # Segment follows the work; Review needs an analysis, a first Process has none
        ("to_review", "review"),
        ("approved", "results"),
    ],
)
def test_step_url_follows_the_state(member, study, make_recording, status, name):
    recording = make_recording(member, study, file="recordings/a.bin", status=status)

    assert step_url(recording) == page(name, recording)


def test_step_url_of_a_recording_without_file_or_not_analysable_is_its_information(member, study, make_recording):
    demo = make_recording(member, study, status="to_review")  # demo data: no file
    raw = make_recording(member, study, file="recordings/b.eit", analysable=False, filename="b.eit")

    assert step_url(demo) == page("edit_recording", demo)
    assert step_url(raw) == page("edit_recording", raw)


@pytest.fixture
def table(member, study, make_recording):
    """Four recordings of SPARK, in the order of the table (by file name here: no patient, no label)."""
    states = ["to_review", "approved", "to_segment", "to_review"]
    return [
        make_recording(member, study, file=f"recordings/{n}.bin", filename=f"{n}.bin", status=state)
        for n, state in zip("abcd", states, strict=True)
    ]


def seen_table(client, study, **filters):
    """The user opens the table of the study (with its filters): the session keeps it."""
    client.get(reverse("cybreath:study", args=[study.pk]), filters)
    return client.session


def after(client, member, recording):
    """next_recordings for the request of this client (its session), from this recording."""
    request = RequestFactory().get("/")
    request.user, request.session = member, client.session
    return next_recordings(request, recording)


def test_the_table_keeps_its_rows_in_the_session(client, study, table):
    assert seen_table(client, study)["table_ids"] == [r.pk for r in table]
    assert seen_table(client, study, state="to_review")["table_ids"] == [table[0].pk, table[3].pk]


def test_next_is_the_following_row_of_the_last_table(client, member, study, table):
    seen_table(client, study)

    assert after(client, member, table[0])["next"] == table[1]
    assert after(client, member, table[3])["next"] is None  # the end of the table


def test_next_to_review_skips_the_other_states(client, member, study, table):
    seen_table(client, study)

    assert after(client, member, table[0])["next_to_review"] == table[3]
    assert after(client, member, table[3])["next_to_review"] is None


def test_next_follows_the_filters_of_the_table(client, member, study, table):
    seen_table(client, study, state="to_review")

    assert after(client, member, table[0])["next"] == table[3]


def test_next_skips_a_recording_deleted_or_out_of_sight(client, member, colleague, study, table):
    seen_table(client, study)
    table[1].delete()
    # Unassigned, uploaded by someone else: the user no longer sees it.
    Recording.objects.filter(pk=table[2].pk).update(study=None, uploaded_by=colleague)

    assert after(client, member, table[0])["next"] == table[3]


def test_next_without_a_table_or_from_outside_it_is_none(client, member, study, table, make_recording):
    assert after(client, member, table[0]) == {"next": None, "next_to_review": None}  # no table seen yet
    seen_table(client, study, state="approved")

    assert after(client, member, table[0]) == {"next": None, "next_to_review": None}  # not in that table


def test_the_header_links_the_next_recording_at_its_step(client, study, table):
    seen_table(client, study)

    content = client.get(page("segment", table[2])).content.decode()

    assert f'href="{page("review", table[3])}"' in content and "Next:" in content
    assert "Next to review" not in content  # the next one is the one to review: one link


def test_after_approve_the_results_offer_the_next_to_review(client, member, study, processed, make_recording):
    recording = processed()
    later = make_recording(member, study, file="recordings/z.bin", filename="z.bin", status="to_review")
    seen_table(client, study)
    seen = recording.analysis.processed_at.isoformat()

    response = client.post(page("approve", recording), {"processed_at": seen}, follow=True)

    content = response.content.decode()
    assert 'class="button next-to-review"' in content and f'href="{page("review", later)}"' in content
