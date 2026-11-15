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
    from cybreath.views import export_view

    [view] = export_view({"breaths": "a,b\n1,\n2,\n3,4\n"}, limit=2)

    assert view["name"] == "breaths" and view["n_rows"] == 3 and view["more"] == 1
    assert [[value for value, _ in row] for row in view["rows"]] == [["1", ""], ["2", ""]]
    assert view["empty"] == {"b": 2}  # counted on every row, not only on those shown
