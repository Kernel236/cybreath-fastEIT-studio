"""The page Results: what fastEIT found for each phase, the tables to export, Approve and Withdraw."""

import html

import pytest
from django.contrib.messages import get_messages
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from cybreath.models import Recording
from cybreath.templatetags.cybreath_extras import cell

pytestmark = pytest.mark.django_db


def url(name, recording):
    return reverse(f"cybreath:{name}", args=[recording.pk])


def messages_of(response):
    return [str(message) for message in get_messages(response.wsgi_request)]


def test_the_results_of_a_processed_recording(client, processed):
    recording = processed()

    response = client.get(url("results", recording))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Tables to export" in content and "Approve" in content
    assert "breath_id" in content and "crossing_peep__global" in content  # the tables of fastEIT, drawn here
    assert "exclusion_label" not in content and "fasteit,version" not in content  # no quality columns, no settings


def test_before_process_the_results_send_to_segment(client, member, study, file_recording):
    recording = file_recording(member, study)

    response = client.get(url("results", recording))

    assert response.status_code == 302 and response.url == url("segment", recording)


def test_while_processing_the_results_send_to_the_review(client, processed):
    recording = processed()
    Recording.objects.filter(pk=recording.pk).update(status="processing", processing_started_at=timezone.now())

    response = client.get(url("results", recording))

    assert response.status_code == 302 and response.url == url("review", recording)


def test_the_data_of_the_results_page_has_no_signal(client, processed):
    data = client.get(url("results_data", processed())).json()

    assert data["signal"] is None and data["phases"][1]["results"] is not None


def approve(client, recording):
    """The Approve button: the form sends the time of the analysis the page showed (its ticket)."""
    seen = recording.analysis.processed_at.isoformat()
    return client.post(url("approve", recording), {"processed_at": seen})


def test_approve(client, processed, member):
    recording = processed()

    response = approve(client, recording)

    assert response.status_code == 302 and response.url == url("results", recording)
    recording.refresh_from_db()
    assert recording.status == Recording.Status.APPROVED and recording.analysis.approved_by == member
    assert messages_of(response) == ["Approved: these are now the results of the study."]


def test_approving_again_changes_nothing(client, processed):
    recording = processed()
    approve(client, recording)

    response = approve(client, recording)

    # The message of the first approval is still there (no page showed it): the last is this one.
    assert messages_of(response)[-1] == "Not approved: the recording is not to review any more (reload the page)."


def test_withdraw_the_approval(client, processed):
    recording = processed()
    approve(client, recording)

    response = client.post(url("withdraw_approval", recording))

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and recording.analysis.approved_by is None
    assert messages_of(response)[-1] == "Approval withdrawn: the recording is to review again."


def test_withdraw_a_recording_not_approved_changes_nothing(client, processed):
    recording = processed()

    client.post(url("withdraw_approval", recording))

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW


def test_the_bar_of_an_approved_recording_says_who_and_when(client, processed):
    recording = processed()
    approve(client, recording)

    content = client.get(url("results", recording)).content.decode()

    assert "Approved by" in content and "Withdraw the approval" in content


def test_approve_and_withdraw_need_a_post_and_the_csrf_token(processed, member):
    recording = processed()
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(member)

    assert browser.get(url("approve", recording)).status_code == 405
    assert browser.post(url("approve", recording)).status_code == 403
    assert browser.post(url("withdraw_approval", recording)).status_code == 403


def test_a_stranger_finds_nothing(client, processed, django_user_model):
    recording = processed()
    client.force_login(django_user_model.objects.create_user(username="stranger"))

    for name in ("results", "results_data", "approve", "withdraw_approval"):
        response = (
            client.post(url(name, recording))
            if name in ("approve", "withdraw_approval")
            else client.get(url(name, recording))
        )
        assert response.status_code == 404, name


def test_the_review_and_the_table_link_to_the_results(client, processed, study):
    recording = processed()
    results = url("results", recording)

    assert f'href="{results}"' in client.get(url("review", recording)).content.decode()
    approve(client, recording)
    assert f'href="{results}"' in client.get(reverse("cybreath:study", args=[study.pk])).content.decode()


def test_the_cell_filter_writes_the_numbers_of_fastEIT_for_reading():
    assert cell("63.959999999999994", "start_time") == "63.96"
    assert cell("450.0", "tidal_volume") == "450"
    assert cell("007", "patient_id") == "007"  # a key stays as it was typed
    assert cell("draeger", "vendor") == "draeger"
    assert cell("", "plateau") == ""


def test_approve_from_a_page_older_than_the_analysis_is_refused(client, processed):
    recording = processed()
    seen = recording.analysis.processed_at.isoformat()
    client.post(url("start_processing", recording))  # a Rerun from another window: a new analysis

    response = client.post(url("approve", recording), {"processed_at": seen})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW
    assert (
        messages_of(response)[-1] == "Not approved: the results changed since this page was opened (reload the page)."
    )


def test_an_impossible_date_is_not_approved(client, processed):
    # A form made by hand: a date written well but impossible (30 February) is a refusal, never the page of error.
    recording = processed()

    response = client.post(url("approve", recording), {"processed_at": "2026-02-30T10:00:00"})

    assert response.status_code == 302 and response.url == url("results", recording)
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW
    assert messages_of(response)[-1].startswith("Not approved")


def test_the_download_of_one_recording_refuses_a_formula(client, processed):
    # The button of the Results page writes the same tables as the export of the table: the same check.
    import csv
    import io

    recording = processed()
    table = recording.analysis.tables.filter(name="recordings").first()
    rows = list(csv.DictReader(io.StringIO(table.content)))
    rows[0]["label"] = "=1+1"  # saved by an older version, before the rule
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    table.content = out.getvalue()
    table.save()

    response = client.get(url("results_download", recording))

    assert response.status_code == 302 and response.url == url("results", recording)
    assert messages_of(response)[-1].startswith('Not downloaded: the label "=1+1" cannot start with = + - or @')
    assert messages_of(response)[-1].endswith("Change it, then Process and approve the recording again.")


def test_a_trial_that_needs_its_steps_cannot_be_approved(client, processed):
    recording = processed(pressure=False)

    content = html.unescape(client.get(url("results", recording)).content.decode())
    response = approve(client, recording)

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW
    assert 'The phase "trial" needs its steps' in content  # said next to the button, before any click
    assert messages_of(response)[-1].startswith('Not approved: the phase "trial" needs its steps')
