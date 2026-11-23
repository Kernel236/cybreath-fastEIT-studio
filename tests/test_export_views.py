"""The downloads of lesson 11: the zip of one recording (Results), the summary and the zip of the ticked ones."""

import io
import zipfile

import pytest
from django.urls import reverse
from django.utils import timezone

pytestmark = pytest.mark.django_db


def unzip(response):
    """The files of a zip sent by the app: {name: text}."""
    with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


def test_download_the_tables_of_one_recording(client, processed):
    recording = processed()

    response = client.get(reverse("cybreath:results_download", args=[recording.pk]))

    assert response.status_code == 200 and response["Content-Type"] == "application/zip"
    day = timezone.localdate().isoformat()
    assert response["Content-Disposition"] == f'attachment; filename="recording-{recording.pk}_{day}.zip"'
    files = unzip(response)
    assert list(files) == ["recordings.csv", "breaths.csv", "steps.csv", "README.txt"]
    assert files["README.txt"].splitlines()[-1] == "Not approved: To review. Research use only."


def test_the_results_page_links_to_the_download(client, processed):
    recording = processed()

    content = client.get(reverse("cybreath:results", args=[recording.pk])).content.decode()

    assert f'href="{reverse("cybreath:results_download", args=[recording.pk])}"' in content


def test_nothing_to_download_before_process_or_for_a_stranger(
    client, member, study, file_recording, processed, django_user_model
):
    never = file_recording(member, study)
    assert client.get(reverse("cybreath:results_download", args=[never.pk])).status_code == 404

    recording = processed()
    client.force_login(django_user_model.objects.create_user(username="stranger"))
    assert client.get(reverse("cybreath:results_download", args=[recording.pk])).status_code == 404


def test_the_download_of_one_recording_is_a_get(client, processed):
    recording = processed()

    assert client.post(reverse("cybreath:results_download", args=[recording.pk])).status_code == 405


def test_the_preview_shows_the_first_rows_and_counts_every_empty_cell():
    from cybreath.views.export import export_view

    [view] = export_view({"breaths": "a,b\n1,\n2,\n3,4\n"}, limit=2)

    assert view["name"] == "breaths" and view["n_rows"] == 3 and view["more"] == 1
    assert [[value for value, _ in row] for row in view["rows"]] == [["1", ""], ["2", ""]]
    assert view["empty"] == {"b": 2}  # counted on every row, not only on those shown


# ---------------------------------------------------------------------------------------------------------------
# From the table: "Export selected" posts the ticked recordings to a summary, whose form posts them to the download.

SUMMARY = "/export/"
DOWNLOAD = "/export/download/"


def approved_as(processable, study, member, code, label, pressure):
    """A recording through Process with its patient and label, then approved."""
    from cybreath import processing
    from cybreath.models import Patient, Recording

    recording = processable(pressure=pressure)
    recording.patient = Patient.objects.create(study=study, code=code)
    recording.label = label
    recording.save()
    processing.run(recording.pk, Recording.claim_for_processing(recording.pk))
    recording.refresh_from_db()
    if pressure:  # without pressure the trial needs its steps: it cannot be approved, it stays "To review"
        assert recording.approve(member, recording.analysis.processed_at)
    return recording


def test_the_table_offers_export_selected(client, member, study, make_recording):
    make_recording(member, study=study)

    content = client.get(f"/studies/{study.pk}/").content.decode()

    assert f'formaction="{SUMMARY}"' in content and ">Export</button>" in content


def test_the_summary_says_what_goes_in_and_what_stays_out(client, member, study, processable):
    approved = approved_as(processable, study, member, "P01", "supine", pressure=True)
    to_review = approved_as(processable, study, member, "P02", "supine", pressure=False)

    response = client.post(SUMMARY, {"recording": [approved.pk, to_review.pk], "back": f"/studies/{study.pk}/"})

    content = response.content.decode()
    assert response.status_code == 200
    assert "Export 1 recording" in content and "Left out" in content and "To review" in content
    assert "recordings.csv · 2 rows" in content and "README.txt" in content  # the preview, one button per file
    assert "Approved recordings only." in content
    assert f"P01_supine_{timezone.localdate().isoformat()}.zip" in content  # one recording: patient and label
    assert f'name="recording" value="{approved.pk}"' in content  # the download posts the recordings shown
    assert f'name="recording" value="{to_review.pk}"' not in content


def test_download_the_zip_of_the_ticked_recordings(client, member, study, processable):
    approved = approved_as(processable, study, member, "P01", "supine", pressure=True)

    response = client.post(DOWNLOAD, {"recording": [approved.pk]})

    day = timezone.localdate().isoformat()
    assert response["Content-Disposition"] == f'attachment; filename="P01_supine_{day}.zip"'
    files = unzip(response)
    assert list(files) == ["recordings.csv", "breaths.csv", "steps.csv", "README.txt"]
    assert files["README.txt"].splitlines()[0] == "CyBreath - fastEIT Studio: the tables of 1 recording (2 phases)"


def fake_analysis(make_recording, member, study, code, label, version="0.7.0a3"):
    """An approved recording with an analysis but no tables, without Process: enough for the checks."""
    from cybreath.models import Analysis, Patient

    patient = Patient.objects.get_or_create(study=study, code=code)[0] if code else None
    recording = make_recording(member, study, patient=patient, label=label, status="approved", filename=f"{code}.bin")
    review = {"phases": [{"name": "trial"}]}
    Analysis.objects.create(recording=recording, fasteit_version=version, processed_at=timezone.now(), review=review)
    return recording


def test_a_problem_blocks_the_download(client, member, study, make_recording):
    no_patient = fake_analysis(make_recording, member, study, None, "supine")

    summary = client.post(SUMMARY, {"recording": [no_patient.pk]}).content.decode()
    download = client.post(DOWNLOAD, {"recording": [no_patient.pk]})

    assert "To fix before the export" in summary and "no patient" in summary
    assert 'type="submit" disabled' in summary
    assert download.status_code == 409 and download["Content-Type"].startswith("text/html")  # no zip


def test_two_versions_of_fastEIT_are_said(client, member, study, make_recording):
    new = fake_analysis(make_recording, member, study, "P01", "supine")
    old = fake_analysis(make_recording, member, study, "P02", "supine", version="0.7.0a2")

    content = client.post(SUMMARY, {"recording": [new.pk, old.pk]}).content.decode()

    assert "Two versions of fastEIT" in content


def test_nothing_ticked_or_only_others_recordings_go_back_with_a_message(
    client, member, study, make_recording, django_user_model
):
    from cybreath.models import Study

    stranger = django_user_model.objects.create_user(username="stranger")
    theirs = make_recording(stranger, Study.objects.create(name="Theirs"), filename="theirs.bin")

    for ticked in ([], [theirs.pk], ["abc"]):
        response = client.post(SUMMARY, {"recording": ticked, "back": f"/studies/{study.pk}/"})
        assert response.status_code == 302 and response.url == f"/studies/{study.pk}/"
    assert client.post(DOWNLOAD, {"recording": [theirs.pk]}).status_code == 409  # never in a zip


def test_the_summary_and_the_download_need_a_post_and_the_csrf_token(processed, member):
    from django.test import Client

    browser = Client(enforce_csrf_checks=True)
    browser.force_login(member)
    for url in (SUMMARY, DOWNLOAD):
        assert browser.get(url).status_code == 405
        assert browser.post(url, {"recording": [processed().pk]} if url == SUMMARY else {}).status_code == 403


def test_recordings_without_tables_give_nothing_to_download(client, member, study, make_recording):
    # The demo analyses (manage.py demo_data) only give a state: fastEIT made no tables for them.
    demo = fake_analysis(make_recording, member, study, "P01", "supine", version="demo")

    content = client.post(SUMMARY, {"recording": [demo.pk]}).content.decode()

    assert "No tables to export" in content and 'type="submit" disabled' in content


def test_a_selection_changed_since_the_summary_is_not_downloaded(client, member, study, processable):
    from cybreath.models import Recording

    first = approved_as(processable, study, member, "P01", "supine", pressure=True)
    second = approved_as(processable, study, member, "P02", "supine", pressure=False)
    Recording.objects.filter(pk=second.pk).update(status="approved")  # its baseline is exported
    assert client.post(DOWNLOAD, {"recording": [first.pk, second.pk]}).status_code == 200
    second.refresh_from_db()
    second.withdraw_approval()  # a colleague, after the summary was opened
    second.save()

    response = client.post(DOWNLOAD, {"recording": [first.pk, second.pk]})

    assert response.status_code == 409  # not a zip with one recording less than the summary showed
    assert "The recordings changed since the summary" in response.content.decode()


def test_a_refusal_of_fastEIT_blocks_the_export(client, member, study, make_recording, monkeypatch):
    def refuse(analyses):
        raise ValueError("Two analyses with patient_id='P01', label='supine', phase='trial'.")

    monkeypatch.setattr("cybreath.views.export.combined_tables", refuse)
    recording = fake_analysis(make_recording, member, study, "P01", "supine")

    content = client.post(SUMMARY, {"recording": [recording.pk]}).content.decode()

    assert "Two analyses with patient_id=" in content and 'type="submit" disabled' in content


def test_the_file_column_has_no_path(client, member, study, processable):
    # Privacy: the file of a recording is the name the app gave it, never a path (it would show the home folder).
    import csv
    import re

    approved = approved_as(processable, study, member, "P01", "supine", pressure=True)

    files = unzip(client.post(DOWNLOAD, {"recording": [approved.pk]}))

    names = {row["file"] for row in csv.DictReader(io.StringIO(files["recordings.csv"]))}
    assert all(re.fullmatch(r"[0-9a-f]{32}\.bin", name) for name in names), names
