"""Process and Rerun of the recordings ticked in the table, and the missing tidal volume typed from its badge."""

import csv
import io

import fasteit
import pytest
from django.contrib.messages import get_messages

from cybreath import processing
from cybreath.models import Analysis, Recording

pytestmark = pytest.mark.django_db

PROCESS = "/recordings/process/"


def messages_of(response):
    return [str(message) for message in get_messages(response.wsgi_request)]


def test_the_bar_offers_process(client, member, study, make_recording):
    make_recording(member, study)

    assert f'formaction="{PROCESS}"' in client.get(f"/studies/{study.pk}/").content.decode()


def test_the_ticked_recordings_ready_go_in_the_queue(client, study, processable):
    first, second = processable(pressure=True), processable(pressure=False)  # segmented: To process

    response = client.post(PROCESS, {"recording": [first.pk, second.pk], "back": f"/studies/{study.pk}/"})

    assert response.status_code == 302 and response.url == f"/studies/{study.pk}/"
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.status == second.status == Recording.Status.TO_REVIEW  # the tests run the queue at once
    assert messages_of(response) == ["2 recordings in the queue of Process: the worker does one at a time."]


def test_a_recording_to_review_is_processed_again(client, processed):
    recording = processed()
    before = recording.analysis.processed_at

    client.post(PROCESS, {"recording": [recording.pk]})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and recording.analysis.processed_at > before


def test_the_others_are_left_out_and_said(client, member, study, file_recording, processable):
    ready = processable(pressure=True)
    never = file_recording(member, study)  # To segment: no phase

    response = client.post(PROCESS, {"recording": [ready.pk, never.pk]})

    never.refresh_from_db()
    assert never.status == Recording.Status.TO_SEGMENT
    assert messages_of(response)[-1] == "Left out (no phase, no file or already processing): P01_T0.bin."


def test_nothing_ready_changes_nothing(client, member, study, file_recording):
    never = file_recording(member, study)

    response = client.post(PROCESS, {"recording": [never.pk]})

    assert messages_of(response) == ["Nothing to process: segment the recordings first (their phases)."]


def approved(recording, member):
    """The recording approved by the member; its analysis as saved."""
    assert recording.approve(member, recording.analysis.processed_at)
    return Analysis.objects.get(recording=recording)


def as_made_with(analysis, version):
    """The analysis as if fastEIT `version` had made it (its version, and the column fasteit_version of its tables),
    approved before 2026-11-28: without approved_version, as the approvals made before that day."""
    Analysis.objects.filter(pk=analysis.pk).update(fasteit_version=version, approved_version="")
    for table in analysis.tables.all():
        rows = list(csv.reader(io.StringIO(table.content)))
        if "fasteit_version" in rows[0]:
            column = rows[0].index("fasteit_version")
            for row in rows[1:]:
                row[column] = version
            out = io.StringIO()
            csv.writer(out, lineterminator="\n").writerows(rows)
            table.content = out.getvalue()
            table.save()


def test_approved_recordings_ask_first_then_keep_their_approval_if_the_results_are_identical(client, member, processed):
    recording = processed()
    before = approved(recording, member)

    question = client.post(PROCESS, {"recording": [recording.pk]})

    recording.refresh_from_db()
    content = question.content.decode()
    assert question.status_code == 200 and "keeps its approval only if its results are identical" in content
    assert recording.status == Recording.Status.APPROVED  # nothing yet
    client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})  # the worker runs at once in the tests
    recording.refresh_from_db()
    after = recording.analysis
    assert recording.status == Recording.Status.APPROVED
    assert (after.approved_by, after.approved_at) == (member, before.approved_at)  # who and when: the same
    assert after.processed_at > before.processed_at  # a new analysis


def test_a_new_version_of_fastEIT_with_identical_results_keeps_the_approval_and_says_it(client, member, processed):
    recording = processed()
    as_made_with(approved(recording, member), "0.7.0a6")

    client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.APPROVED
    assert recording.analysis.fasteit_version == fasteit.__version__
    assert recording.analysis.approved_version == "0.7.0a6"
    page = client.get(f"/recordings/{recording.pk}/results/").content.decode()
    assert "results identical to those approved with fastEIT 0.7.0a6" in page


def test_the_version_approved_stays_through_more_identical_reruns(client, member, processed):
    recording = processed()
    as_made_with(approved(recording, member), "0.7.0a6")

    for _ in range(2):
        client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.APPROVED and recording.analysis.approved_version == "0.7.0a6"


def test_a_rerun_that_fails_drops_the_approval(client, member, processed, monkeypatch):
    recording = processed()
    approved(recording, member)

    def broken(*args, **kwargs):
        raise RuntimeError("the disk is full")

    monkeypatch.setattr(processing, "process_recording", broken)
    client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS and recording.analysis.approved_by is None
    monkeypatch.undo()
    client.post(PROCESS, {"recording": [recording.pk]})  # To process: no question, and no approval to keep
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW


def test_a_phase_fastEIT_did_not_finish_never_keeps_the_approval(client, member, processed, monkeypatch):
    recording = processed()
    approved(recording, member)
    real = processing.process_recording

    def with_a_phase_not_finished(*args, **kwargs):
        result = real(*args, **kwargs)
        result["phases"][0]["status"] = "needs_steps"  # the same tables, but a phase fastEIT did not finish
        return result

    monkeypatch.setattr(processing, "process_recording", with_a_phase_not_finished)
    client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and recording.analysis.approved_by is None


def test_a_rerun_whose_claim_is_lost_writes_no_approval(member, processed):
    recording = processed()
    approved(recording, member)
    recording.open_for_rerun()
    recording.save(update_fields=["status"])
    claimed_at = Recording.claim_for_processing(recording.pk)
    recording.refresh_from_db()
    recording.segments_changed(True)  # someone saves the segments during the run
    recording.save()

    processing.run(recording.pk, claimed_at)

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS and recording.analysis.approved_by is None


def test_results_that_change_lose_the_approval(client, member, processed):
    recording = processed()
    before = approved(recording, member)
    breaths = before.tables.get(phase="baseline", name="breaths")
    breaths.content += breaths.content.splitlines()[-1] + "\n"  # an older analysis that found one breath more
    breaths.save()

    client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW
    assert recording.analysis.approved_by is None and recording.analysis.approved_version == ""


def test_after_withdraw_an_identical_rerun_does_not_approve(client, member, processed):
    recording = processed()
    approved(recording, member)
    client.post(f"/recordings/{recording.pk}/results/withdraw/")

    client.post(PROCESS, {"recording": [recording.pk]})  # To review: no question

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW and recording.analysis.approved_by is None


def test_process_needs_a_post_the_csrf_token_and_visible_recordings(processable, django_user_model, client):
    from django.test import Client

    recording = processable(pressure=True)
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(recording.uploaded_by)
    assert browser.get(PROCESS).status_code == 405
    assert browser.post(PROCESS, {"recording": [recording.pk]}).status_code == 403

    client.force_login(django_user_model.objects.create_user(username="stranger"))
    client.post(PROCESS, {"recording": [recording.pk]})
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS  # not visible to the stranger: untouched


# ---------------------------------------------------------------------------------------------------------------
# The yellow badge "no tidal volume": a click opens the box of the tidal volume in the row.


def row_url(recording, *parts):
    return "/".join([f"/recordings/{recording.pk}/row", *parts]) + "/"


@pytest.fixture
def without_vt(member, study, make_recording):
    """A recording processed, whose file has no volume or flow curve: fastEIT needs a tidal volume typed."""
    return make_recording(member, study, label="supine", status="to_review", signals=["airway_pressure"])


def test_the_badge_opens_the_box_of_the_tidal_volume(client, study, without_vt):
    table = client.get(f"/studies/{study.pk}/").content.decode()
    assert f'hx-get="{row_url(without_vt)}?edit=vt"' in table and "no tidal volume" in table

    row = client.get(row_url(without_vt), {"edit": "vt"}, HTTP_HX_REQUEST="true").content.decode()

    assert 'name="tidal_volume_ml"' in row and "A change sends it back to To process." in row


def test_the_tidal_volume_typed_from_the_row(client, without_vt):
    row = client.post(row_url(without_vt, "vt"), {"tidal_volume_ml": "450"}, HTTP_HX_REQUEST="true").content.decode()

    without_vt.refresh_from_db()
    assert without_vt.tidal_volume_ml == 450 and without_vt.status == Recording.Status.TO_PROCESS
    assert "no tidal volume" not in row  # the badge is gone


@pytest.mark.parametrize("typed", ["-5", "0", "abc", ""])
def test_a_wrong_tidal_volume_is_refused(client, without_vt, typed):
    row = client.post(row_url(without_vt, "vt"), {"tidal_volume_ml": typed}, HTTP_HX_REQUEST="true")

    without_vt.refresh_from_db()
    assert without_vt.tidal_volume_ml is None and without_vt.status == Recording.Status.TO_REVIEW
    assert 'class="row-error"' in row.content.decode()


def test_no_airway_pressure_says_where_to_type_the_pressures(client, member, study, make_recording):
    make_recording(member, study, signals=["volume"])

    table = client.get(f"/studies/{study.pk}/").content.decode()

    assert "Type the PEEP and ΔP of each step on the Review page." in table


def test_a_queue_that_refuses_is_said(client, processable, monkeypatch):
    class Refusing:  # a queue that cannot take the work
        def enqueue(self, *args):
            raise RuntimeError("the queue is down")

    monkeypatch.setattr("cybreath.views.process.process_recording_task", Refusing())
    recording = processable(pressure=True)

    response = client.post(PROCESS, {"recording": [recording.pk]})

    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_PROCESS  # the claim given back
    assert messages_of(response) == [
        "1 recording could not be queued (already processing, or the queue refused it): try again."
    ]


def test_sending_an_approved_one_to_process_saves_only_the_state(client, member, processed, monkeypatch):
    # Between reading the ticked recordings and saving them, a colleague writes a note: it stays.
    recording = processed()
    assert recording.approve(member, recording.analysis.processed_at)
    open_for_rerun = Recording.open_for_rerun

    def open_while_a_colleague_writes(self):
        open_for_rerun(self)
        Recording.objects.filter(pk=self.pk).update(notes="written meanwhile")

    monkeypatch.setattr(Recording, "open_for_rerun", open_while_a_colleague_writes)

    client.post(PROCESS, {"recording": [recording.pk], "confirm": "yes"})

    recording.refresh_from_db()
    assert recording.notes == "written meanwhile"
