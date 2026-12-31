"""The page of a recording for its state (step_url), and Previous and Next: the rows around it in the last table the
user saw, opened at the same page (page_url), and the next one with the work of the page ("Next to segment", "Next to
review")."""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from cybreath.models import Recording
from cybreath.views.common import neighbours, page_url, step_url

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


@pytest.mark.parametrize(
    ("status", "where", "name"),
    [
        ("approved", "segment", "segment"),  # Segment: every recording with its file
        ("to_segment", "segment", "segment"),
        ("approved", "review", "review"),  # Review and Results: once processed
        ("to_review", "results", "results"),
        ("to_segment", "review", "segment"),  # not processed yet: the page of its state
        ("to_process", "results", "segment"),
        ("processing", "review", "segment"),
    ],
)
def test_page_url_is_the_same_page_when_the_recording_has_it(member, study, make_recording, status, where, name):
    recording = make_recording(member, study, file="recordings/a.bin", status=status)

    assert page_url(recording, where) == page(name, recording)


def test_page_url_of_a_recording_without_file_or_not_analysable_is_its_information(member, study, make_recording):
    demo = make_recording(member, study, status="approved")  # demo data: no file
    raw = make_recording(member, study, file="recordings/b.eit", analysable=False, filename="b.eit")

    assert page_url(demo, "results") == page("edit_recording", demo)
    assert page_url(raw, "segment") == page("edit_recording", raw)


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


def around(client, member, recording, where="review"):
    """neighbours for the request of this client (its session), from this recording on the page `where`."""
    request = RequestFactory().get("/")
    request.user, request.session = member, client.session
    return neighbours(request, recording, where)


def test_the_table_keeps_its_rows_in_the_session(client, study, table):
    assert seen_table(client, study)["table_ids"] == [r.pk for r in table]
    assert seen_table(client, study, state="to_review")["table_ids"] == [table[0].pk, table[3].pk]


def test_previous_and_next_are_the_rows_around_it(client, member, study, table):
    seen_table(client, study)

    assert around(client, member, table[1])["previous"] == table[0]
    assert around(client, member, table[1])["next"] == table[2]
    assert around(client, member, table[0])["previous"] is None  # the start of the table
    assert around(client, member, table[3])["next"] is None  # the end


def test_previous_does_not_skip_the_one_just_approved(client, member, study, table):
    seen_table(client, study)

    assert around(client, member, table[2])["previous"] == table[1]  # approved: still the row before


def test_previous_and_next_open_at_the_same_page(client, member, study, table):
    seen_table(client, study)

    on_review = around(client, member, table[2], "review")
    assert on_review["previous"].page_url == page("review", table[1])
    assert on_review["next"].page_url == page("review", table[3])
    on_segment = around(client, member, table[2], "segment")
    assert on_segment["previous"].page_url == page("segment", table[1])
    assert around(client, member, table[1], "review")["next"].page_url == page("segment", table[2])  # not processed


@pytest.mark.parametrize(
    ("where", "label", "found"),
    [("segment", "Next to segment", 2), ("review", "Next to review", 3), ("results", "Next to review", 3)],
)
def test_the_work_of_the_page(client, member, study, table, where, label, found):
    seen_table(client, study)

    work = around(client, member, table[0], where)

    assert work["work_label"] == label
    assert work["next_to_work"] == table[found]
    assert work["next_to_work"].step_url == step_url(table[found])


def test_a_recording_to_process_is_still_to_segment(client, member, study, table):
    Recording.objects.filter(pk=table[2].pk).update(status="to_process")
    seen_table(client, study)

    assert around(client, member, table[0], "segment")["next_to_work"] == table[2]


def test_previous_and_next_skip_a_recording_deleted_or_out_of_sight(client, member, colleague, study, table):
    seen_table(client, study)
    table[1].delete()
    # Unassigned, uploaded by someone else: the user no longer sees it.
    Recording.objects.filter(pk=table[2].pk).update(study=None, uploaded_by=colleague)

    assert around(client, member, table[0])["next"] == table[3]
    assert around(client, member, table[3])["previous"] == table[0]


def test_without_a_table_or_from_outside_it_there_is_nothing_around(client, member, study, table):
    nothing = {"previous": None, "next": None, "next_to_work": None}
    assert around(client, member, table[0]).items() >= nothing.items()  # no table seen yet
    seen_table(client, study, state="approved")

    assert around(client, member, table[0]).items() >= nothing.items()  # not in that table


def test_the_header_links_previous_and_next_at_this_page(client, study, table):
    seen_table(client, study)

    content = client.get(page("segment", table[2])).content.decode()

    assert f'href="{page("segment", table[1])}">Previous: ' in content
    assert f'href="{page("segment", table[3])}">Next: ' in content
    assert "Next to segment" not in content  # nothing after it to segment


def test_the_header_offers_the_work_of_the_page_when_it_is_not_next(client, member, study, processed, make_recording):
    recording = processed()
    before = make_recording(member, study, file="recordings/A.bin", filename="A.bin", status="approved")
    later = make_recording(member, study, file="recordings/y.bin", filename="y.bin", status="to_segment")
    to_review = make_recording(member, study, file="recordings/z.bin", filename="z.bin", status="to_review")
    seen_table(client, study)

    content = client.get(page("review", recording)).content.decode()

    assert f'href="{page("review", before)}">Previous: ' in content
    assert f'href="{page("segment", later)}">Next: ' in content
    assert f'href="{page("review", to_review)}">Next to review: ' in content


def test_after_approve_the_results_offer_the_next_to_review(client, member, study, processed, make_recording):
    recording = processed()
    later = make_recording(member, study, file="recordings/z.bin", filename="z.bin", status="to_review")
    seen_table(client, study)
    seen = recording.analysis.processed_at.isoformat()

    response = client.post(page("approve", recording), {"processed_at": seen}, follow=True)

    content = response.content.decode()
    assert 'class="button next-to-review"' in content and f'href="{page("review", later)}"' in content
