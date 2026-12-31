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
    assert (
        '<input type="radio" class="visually-hidden" id="state-to_review" name="state" value="to_review" checked>'
        in content
    )
    assert 'hx-push-url="true"' in content  # the filters go into the address: reload and Back keep them


def test_all_recordings_and_unassigned_have_the_filters_too(client, member, three, make_recording):
    lost = make_recording(member, filename="lost_park.bin")

    assert shown(client.get("/recordings/", {"q": "park"}).content.decode(), [*three, lost]) == [
        "b.bin", "c_PARK.bin", "lost_park.bin",
    ]  # fmt: skip
    assert shown(client.get("/studies/unassigned/", {"q": "park"}).content.decode(), [lost]) == ["lost_park.bin"]


# ---------------------------------------------------------------------------------------------------------------
# A row of the table: patient and label, and the notes, changed in the row (HTMX swaps the row with the answer).


def row_url(recording, *parts):
    return "/".join([f"/recordings/{recording.pk}/row", *parts]) + "/"


def test_the_row_opens_its_small_form(client, three):
    to_review = three[1]

    content = client.get(row_url(to_review), {"edit": "info"}, **HTMX).content.decode()

    assert f'id="row-{to_review.pk}"' in content and 'name="patient"' in content and 'value="park bench"' in content
    assert "A change sends it back to To process." in content  # it was processed: said before the save


def test_a_new_patient_code_and_label_from_the_row(client, study, three):
    from cybreath.models import Recording

    to_review = three[1]

    response = client.post(row_url(to_review, "info"), {"patient": "P07", "label": "park bench T1"}, **HTMX)

    to_review.refresh_from_db()
    assert (to_review.patient.code, to_review.patient.study, to_review.label) == ("P07", study, "park bench T1")
    assert to_review.status == Recording.Status.TO_PROCESS  # information fastEIT uses: the analysis is old now
    content = response.content.decode()
    assert content.lstrip().startswith(f'<tr id="row-{to_review.pk}"') and "P07" in content  # only the new row


def test_a_label_or_a_code_cannot_be_a_formula(client, three):
    # A cell of the exported CSV that starts with = + - or @ is a formula for a spreadsheet (Excel, LibreOffice).
    to_review = three[1]

    for values in ({"patient": "P01", "label": "=1+1"}, {"patient": "+39", "label": "supine"}):
        content = client.post(row_url(to_review, "info"), values, **HTMX).content.decode()
        assert "It cannot start with = + - or @: a spreadsheet would read it as a formula." in content
    to_review.refresh_from_db()
    assert (to_review.patient, to_review.label) == (None, "park bench")  # nothing changed

    content = client.post(row_url(to_review, "info"), {"patient": "P01", "label": "a;=1+1"}, **HTMX).content.decode()
    assert "It cannot contain ; or a tab or a new line: a spreadsheet could split the cell there." in content

    client.post(row_url(to_review, "info"), {"patient": "P-01", "label": "PEEP 5"}, **HTMX)  # inside: fine
    to_review.refresh_from_db()
    assert (to_review.patient.code, to_review.label) == ("P-01", "PEEP 5")


def test_the_same_values_change_nothing(client, three):
    approved = three[0]

    client.post(row_url(approved, "info"), {"patient": "P01", "label": "supine"}, **HTMX)

    approved.refresh_from_db()
    assert approved.status == "approved"


def test_an_unassigned_recording_has_no_patient(client, member, make_recording):
    lost = make_recording(member, filename="lost.bin")

    content = client.post(row_url(lost, "info"), {"patient": "P01", "label": ""}, **HTMX).content.decode()

    lost.refresh_from_db()
    assert lost.patient is None
    assert "Assign the recording to a study first: a patient belongs to a study." in content


def test_the_notes_from_the_row_change_no_state(client, three):
    approved = three[0]
    assert 'name="notes"' in client.get(row_url(approved), {"edit": "notes"}, **HTMX).content.decode()

    content = client.post(row_url(approved, "notes"), {"notes": "  check the ΔP of PEEP 8  "}, **HTMX).content.decode()

    approved.refresh_from_db()
    assert approved.notes == "check the ΔP of PEEP 8" and approved.status == "approved"
    assert "check the ΔP of PEEP 8" in content


def test_the_boxes_are_outside_the_small_forms(client, study, three):
    # Enter in the box of the patient sends the small form of the row, never the form of Delete.
    content = client.get(f"/studies/{study.pk}/").content.decode()

    assert f'name="recording" value="{three[0].pk}" form="table-form"' in content


def test_a_stranger_cannot_open_or_change_a_row(client, three, django_user_model):
    from django.test import Client

    client.force_login(django_user_model.objects.create_user(username="stranger"))
    assert client.get(row_url(three[0]), {"edit": "info"}).status_code == 404
    assert client.post(row_url(three[0], "info"), {"patient": "X"}).status_code == 404
    assert client.post(row_url(three[0], "notes"), {"notes": "x"}).status_code == 404

    browser = Client(enforce_csrf_checks=True)
    browser.force_login(three[0].uploaded_by)
    assert browser.post(row_url(three[0], "notes"), {"notes": "x"}).status_code == 403


# ---------------------------------------------------------------------------------------------------------------
# Move the ticked recordings to another study: at once, or after a question if some were processed.

MOVE = "/recordings/move/"


@pytest.fixture
def other_study(member):
    from cybreath.models import Study, StudyMembership

    other = Study.objects.create(name="PEEP study 2")
    StudyMembership.objects.create(study=other, user=member)
    return other


def test_the_bar_offers_move_to_the_other_studies(client, study, three, other_study):
    content = client.get(f"/studies/{study.pk}/").content.decode()

    assert f'formaction="{MOVE}"' in content
    assert f'<option value="{other_study.pk}">PEEP study 2</option>' in content


def test_recordings_not_processed_move_at_once_with_their_patient_code(client, study, three, other_study):
    from django.contrib.messages import get_messages

    approved, to_review, new = three
    response = client.post(MOVE, {"recording": [new.pk], "to_study": other_study.pk, "back": f"/studies/{study.pk}/"})

    assert response.status_code == 302 and response.url == f"/studies/{study.pk}/"
    new.refresh_from_db()
    assert new.study == other_study
    assert [str(m) for m in get_messages(response.wsgi_request)] == ['1 recording moved to "PEEP study 2".']


def test_the_patient_code_follows_the_recording(client, study, three, other_study):
    approved = three[0]  # patient P01 of SPARK

    client.post(MOVE, {"recording": [approved.pk], "to_study": other_study.pk, "confirm": "yes"})

    approved.refresh_from_db()
    assert (approved.study, approved.patient.study, approved.patient.code) == (other_study, other_study, "P01")


def test_processed_recordings_ask_first_then_go_back_to_process(client, study, three, other_study):
    from cybreath.models import Recording

    approved, to_review, new = three
    ticked = {"recording": [approved.pk, to_review.pk, new.pk], "to_study": other_study.pk}

    question = client.post(MOVE, ticked)

    content = question.content.decode()
    assert question.status_code == 200 and "Move 3 recordings to" in content and "go back to To process" in content
    assert Recording.objects.filter(study=other_study).count() == 0  # nothing moved yet
    client.post(MOVE, ticked | {"confirm": "yes"})
    assert Recording.objects.filter(study=other_study).count() == 3
    approved.refresh_from_db()
    assert approved.status == Recording.Status.TO_PROCESS


def test_only_the_recordings_the_user_can_move_are_moved(client, study, colleague, make_recording, other_study):
    theirs = make_recording(colleague, study, filename="theirs.bin")

    response = client.post(MOVE, {"recording": [theirs.pk], "to_study": other_study.pk})

    theirs.refresh_from_db()
    assert theirs.study == study and response.status_code == 302  # "Tick the recordings you can move first."


def test_to_the_unassigned_files_without_patient(client, three):
    approved = three[0]

    client.post(MOVE, {"recording": [approved.pk], "to_study": "", "confirm": "yes"})

    approved.refresh_from_db()
    assert approved.study is None and approved.patient is None


def test_never_to_a_study_the_user_cannot_see(client, three):
    from cybreath.models import Study

    hidden = Study.objects.create(name="Not mine")

    assert client.post(MOVE, {"recording": [three[2].pk], "to_study": hidden.pk}).status_code == 404
    assert client.post(MOVE, {"recording": [three[2].pk], "to_study": "abc"}).status_code == 404


def test_move_needs_a_post_and_the_csrf_token(three):
    from django.test import Client

    browser = Client(enforce_csrf_checks=True)
    browser.force_login(three[0].uploaded_by)
    assert browser.get(MOVE).status_code == 405
    assert browser.post(MOVE, {"recording": [three[2].pk], "to_study": ""}).status_code == 403


# ---------------------------------------------------------------------------------------------------------------
# The "Back" of the other pages: the last table the user saw, with its filters (kept in the session).


def test_the_back_of_a_page_goes_to_the_last_table_with_its_filters(client, member, study, file_recording):
    recording = file_recording(member, study)
    client.get("/recordings/", {"q": "P01", "state": "to_segment"})

    for page in (f"/recordings/{recording.pk}/segment/", f"/recordings/{recording.pk}/"):
        content = client.get(page).content.decode()
        assert 'href="/recordings/?q=P01&amp;state=to_segment"' in content and "Back to the recordings" in content


def test_a_filter_of_htmx_is_the_last_table_too(client, member, study, file_recording):
    recording = file_recording(member, study)
    client.get(f"/studies/{study.pk}/", {"q": "P01"}, **HTMX)

    content = client.get(f"/recordings/{recording.pk}/").content.decode()

    assert f'href="/studies/{study.pk}/?q=P01"' in content


def test_without_a_table_seen_the_back_goes_to_the_study(client, member, study, file_recording):
    recording = file_recording(member, study)

    content = client.get(f"/recordings/{recording.pk}/segment/").content.decode()

    assert f'href="/studies/{study.pk}/"' in content and "Back to SPARK" in content


def test_cancel_of_the_edit_page_goes_back_too(client, member, study, file_recording):
    recording = file_recording(member, study)
    client.get("/recordings/", {"q": "P01"})

    content = client.get(f"/recordings/{recording.pk}/").content.decode()

    assert '<a href="/recordings/?q=P01">Cancel</a>' in content


def test_moving_to_the_same_study_changes_nothing(client, study, three):
    approved = three[0]

    from django.contrib.messages import get_messages

    response = client.post(MOVE, {"recording": [approved.pk], "to_study": study.pk, "confirm": "yes"})

    approved.refresh_from_db()
    assert approved.status == "approved" and approved.study == study  # its approval is not lost for nothing
    assert [str(m) for m in get_messages(response.wsgi_request)] == ['Already in "SPARK": nothing moved.']


def test_a_move_without_a_place_changes_nothing(client, study, three):
    # A select with no option sends no field: never read as "to the unassigned files".
    approved = three[0]

    response = client.post(MOVE, {"recording": [approved.pk], "confirm": "yes", "back": f"/studies/{study.pk}/"})

    approved.refresh_from_db()
    assert response.status_code == 302 and approved.study == study and approved.status == "approved"


def test_the_unassigned_files_without_studies_offer_no_move(client, make_recording, django_user_model):
    alone = django_user_model.objects.create_user(username="alone")  # a member of no study
    make_recording(alone, filename="lost.bin")
    client.force_login(alone)

    content = client.get("/studies/unassigned/").content.decode()

    assert 'formaction="/recordings/move/"' not in content  # nowhere to move them: no Move


def test_an_empty_patient_removes_the_patient(client, three):
    approved = three[0]

    client.post(row_url(approved, "info"), {"patient": "", "label": "supine"}, **HTMX)

    approved.refresh_from_db()
    assert approved.patient is None and approved.status == "to_process"


def test_a_code_the_new_study_already_has_is_reused(client, study, three, other_study):
    from cybreath.models import Patient

    existing = Patient.objects.create(study=other_study, code="P01")

    client.post(MOVE, {"recording": [three[0].pk], "to_study": other_study.pk, "confirm": "yes"})

    three[0].refresh_from_db()
    assert three[0].patient == existing and Patient.objects.filter(study=other_study, code="P01").count() == 1


def row_of(client, recording, edit=None):
    """The row of a recording as HTMX asks for it (with ?edit=, its small form)."""
    from django.urls import reverse

    url = reverse("cybreath:row", args=[recording.pk])
    return client.get(url, {"edit": edit} if edit else {}, **HTMX).content.decode()


POLL = 'hx-trigger="every 5s'


def test_the_table_asks_for_itself_every_5_seconds_while_a_recording_of_it_is_processed(
    client, member, study, make_recording
):
    from django.utils import timezone

    recording = make_recording(member, study, file="recordings/a.bin", status="processing")
    recording.processing_started_at = timezone.now()
    recording.save()

    content = client.get(f"/studies/{study.pk}/", {"state": "approved"}).content.decode()  # not even shown here

    assert f'<div id="recordings" hx-get="/studies/{study.pk}/?state=approved" {POLL}' in content  # with its filters
    assert POLL not in row_of(client, recording)  # the table asks, not each row


def test_a_table_waiting_for_nothing_does_not_poll(client, member, study, make_recording):
    make_recording(member, study, file="recordings/a.bin", status="to_review")
    make_recording(member, study, file="recordings/b.bin", status="processing")  # taken for dead: no start

    assert POLL not in client.get(f"/studies/{study.pk}/").content.decode()


def test_the_table_never_redraws_while_a_row_is_ticked(client, member, study, make_recording):
    # A redraw would bring back the first study in Move to (and empty the box "select all"): the table waits, as it
    # waits while a small form is open.
    from django.utils import timezone

    make_recording(member, study, file="recordings/a.bin", status="processing", processing_started_at=timezone.now())

    content = client.get(f"/studies/{study.pk}/").content.decode()

    waits = "[!document.querySelector('#recordings .editing, #recordings input[name=recording]:checked')]"
    assert f'hx-trigger="every 5s {waits}"' in content


def test_htmx_after_the_session_expired_reloads_the_whole_page(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin")
    client.logout()
    url = f"/recordings/{recording.pk}/row/"

    answer = client.get(url, **HTMX)

    assert answer.status_code == 200 and answer["HX-Refresh"] == "true"  # not the login page inside the table
    assert client.get(url).status_code == 302  # a page, not HTMX: Django's redirect to the login, as before


@pytest.mark.parametrize(
    ("status", "page"),
    [("to_segment", "segment"), ("to_process", "segment"), ("to_review", "review"), ("approved", "results")],
)
def test_the_state_chip_always_links_to_the_right_step(client, member, study, make_recording, status, page):
    from django.urls import reverse

    recording = make_recording(member, study, file="recordings/a.bin", status=status)
    url = reverse(f"cybreath:{page}", args=[recording.pk])

    assert f'<a class="state {status}" href="{url}"' in row_of(client, recording)


def test_patient_and_label_link_to_the_right_step(client, member, study, make_recording):
    from cybreath.models import Patient

    patient = Patient.objects.create(study=study, code="P07")
    recording = make_recording(member, study, patient=patient, label="supine", file="recordings/a.bin")
    content = row_of(client, recording)

    assert f'<a href="/recordings/{recording.pk}/segment/">P07</a>' in content
    assert f'<a href="/recordings/{recording.pk}/segment/">supine</a>' in content


def test_patient_label_and_notes_are_changed_with_buttons(client, member, study, make_recording):
    recording = make_recording(member, study, file="recordings/a.bin", notes="damped line")
    content = row_of(client, recording)

    assert 'aria-label="Change the patient or the label"' in content
    assert 'aria-label="Change the notes"' in content
    assert '<td class="editable"' not in content and 'class="notes editable"' not in content  # buttons, not cells
    empty = make_recording(member, study, file="recordings/b.bin", filename="b.bin")
    assert '<button type="button" class="add-note"' in row_of(client, empty)


def analysed(recording, *statuses):
    """An analysis of the recording, with one phase for each status fastEIT gave ("done", "needs_steps", "failed")."""
    from django.utils import timezone

    from cybreath.models import Analysis

    phases = [{"name": f"phase {i}", "status": status} for i, status in enumerate(statuses)]
    Analysis.objects.create(
        recording=recording, fasteit_version="0.7.0a6", processed_at=timezone.now(), review={"phases": phases}
    )
    return recording


@pytest.mark.parametrize(
    ("statuses", "chip"),
    [(("done", "needs_steps"), "needs steps"), (("failed", "done"), "phase not analysed"), (("done",), None)],
)
def test_the_table_says_what_stops_an_approval(client, member, study, make_recording, statuses, chip):
    recording = analysed(make_recording(member, study, file="recordings/a.bin", status="to_review"), *statuses)
    content = row_of(client, recording)

    assert ('class="missing blocked"' in content) is (chip is not None)
    if chip:
        assert f">{chip}</span>" in content


def test_the_table_reads_the_phases_of_every_row_at_once(client, member, study, make_recording):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    def queries():
        with CaptureQueriesContext(connection) as captured:
            client.get(f"/studies/{study.pk}/", **HTMX)
        return len(captured)

    analysed(make_recording(member, study, file="recordings/a.bin", filename="a.bin", status="to_review"), "done")
    one = queries()
    for name in "bcd":
        recording = make_recording(member, study, file=f"recordings/{name}.bin", filename=f"{name}.bin")
        analysed(made_to_review(recording), "needs_steps")

    assert queries() == one  # not one query per row


def made_to_review(recording):
    recording.status = "to_review"
    recording.save()
    return recording


def test_the_state_filters_show_their_counts_after_the_search(client, study, three):
    content = client.get(f"/studies/{study.pk}/", {"q": "park"}).content.decode()

    # "park" finds b.bin (to review) and c_PARK.bin (to segment); the counts are of those two, before the state.
    for state, n in [("all", 2), ("to_review", 1), ("to_segment", 1), ("approved", 0), ("processing", 0)]:
        assert f'id="n-{state}" class="n">{n}<' in content
    assert '<input type="radio" class="visually-hidden" id="state-all" name="state" value="" checked>' in content


def test_htmx_updates_the_counts_with_the_rows(client, study, three):
    content = client.get(f"/studies/{study.pk}/", {"q": "damped"}, **HTMX).content.decode()

    assert '<span id="n-all" class="n" hx-swap-oob="true">1</span>' in content  # outside the rows: out of band
    assert '<span id="n-to_review" class="n" hx-swap-oob="true">1</span>' in content
    assert "hx-swap-oob" not in client.get(f"/studies/{study.pk}/").content.decode()  # the whole page: in place
