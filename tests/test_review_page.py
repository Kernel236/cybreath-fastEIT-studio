"""The page "Review the breaths" and its data: what Process produced, for the members of the study only."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from cybreath.models import Recording

pytestmark = pytest.mark.django_db


def page_url(recording):
    return reverse("cybreath:review", args=[recording.pk])


def data_url(recording):
    return reverse("cybreath:review_data", args=[recording.pk])


def test_review_page_shows_a_processed_recording(client, processed):
    recording = processed()

    response = client.get(page_url(recording))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Review the breaths" in content and "baseline" in content
    assert reverse("cybreath:segment", args=[recording.pk]) in content  # back to the step before


def test_review_page_sends_back_to_segment_before_process(client, member, study, file_recording):
    recording = file_recording(member, study)  # To segment: nothing processed yet

    response = client.get(page_url(recording))

    assert response.status_code == 302
    assert response.url == reverse("cybreath:segment", args=[recording.pk])
    assert "Process the recording first" in [str(m) for m in get_messages(response.wsgi_request)][0]


def test_review_data_is_json(client, processed):
    recording = processed()

    response = client.get(data_url(recording))

    assert response.status_code == 200
    data = response.json()
    assert data["phases"][0]["breaths"] and len(data["signal"]) == recording.n_frames


def test_review_data_before_process_is_404(client, member, study, file_recording):
    assert client.get(data_url(file_recording(member, study))).status_code == 404


def test_review_is_404_for_a_stranger(client, processed, django_user_model):
    recording = processed()
    client.force_login(django_user_model.objects.create_user(username="stranger"))  # not a member of the study

    assert client.get(page_url(recording)).status_code == 404
    assert client.get(data_url(recording)).status_code == 404


def test_rerun_from_review(client, processed):
    recording = processed()
    before = recording.analysis.processed_at

    response = client.post(reverse("cybreath:start_processing", args=[recording.pk]))

    assert response.status_code == 202
    recording.refresh_from_db()
    assert recording.status == Recording.Status.TO_REVIEW  # the immediate backend of the tests ran the work at once
    assert recording.analysis.processed_at > before


def test_rerun_an_approved_recording_is_409(client, processed):
    recording = processed()
    Recording.objects.filter(pk=recording.pk).update(status=Recording.Status.APPROVED)

    response = client.post(reverse("cybreath:start_processing", args=[recording.pk]))

    assert response.status_code == 409


def test_review_page_of_an_old_analysis_says_rerun(client, processed):
    recording = processed()
    analysis = recording.analysis
    analysis.review = {"phases": analysis.review["phases"]}  # as Process saved it before lesson 10a
    analysis.save()

    content = client.get(page_url(recording)).content.decode()

    assert "made before the review page" in content and "Rerun" in content


def test_the_table_links_a_processed_recording_to_its_review(client, processed, study):
    recording = processed()

    content = client.get(reverse("cybreath:study", args=[study.pk])).content.decode()

    assert f'href="{page_url(recording)}"' in content


def test_the_segment_page_links_to_the_review_once_processed(client, processed):
    recording = processed()

    content = client.get(reverse("cybreath:segment", args=[recording.pk])).content.decode()

    assert f'<li><a href="{page_url(recording)}">2 Review the breaths</a></li>' in content  # the steps of the page
    assert f'id="review-link" class="button" href="{page_url(recording)}">' in content  # the bar, not hidden


def test_the_segment_page_has_no_review_link_before_process(client, member, study, file_recording):
    recording = file_recording(member, study, status=Recording.Status.TO_PROCESS)

    content = client.get(reverse("cybreath:segment", args=[recording.pk])).content.decode()

    assert "2 Review the breaths</a>" not in content
    assert f'id="review-link" class="button" href="{page_url(recording)}" hidden>' in content


def test_review_page_sends_back_to_segment_after_the_segments_changed(client, processed):
    recording = processed()
    recording.segments_changed(has_phase=True)  # Save on the Segment page: To process, the old analysis is kept
    recording.save()

    response = client.get(page_url(recording))

    assert response.status_code == 302
    assert response.url == reverse("cybreath:segment", args=[recording.pk])


def breath_image_url(recording, breath_id):
    return reverse("cybreath:breath_image", args=[recording.pk, breath_id])


def test_the_tiv_image_of_one_breath(client, processed):
    recording = processed()
    breath_id = int(next(iter(recording.analysis.review["breath_maps"]["maps"])))

    data = client.get(breath_image_url(recording, breath_id)).json()

    assert data["breath"] == breath_id
    assert len(data["tiv_map"]) == 32 and all(len(row) == 32 for row in data["tiv_map"])
    lung = len(recording.analysis.review["breath_maps"]["pixels"])
    assert sum(value is not None for row in data["tiv_map"] for value in row) == lung  # None outside the lung


def test_a_breath_without_an_image_is_404(client, processed):
    recording = processed()

    assert client.get(breath_image_url(recording, 9999)).status_code == 404
    analysis = recording.analysis
    analysis.review.pop("breath_maps")  # processed before fastEIT 0.7.0a2
    analysis.save()
    breath_id = 1
    assert client.get(breath_image_url(recording, breath_id)).status_code == 404


def test_the_image_of_a_breath_is_404_for_a_stranger(client, processed, django_user_model):
    recording = processed()
    breath_id = int(next(iter(recording.analysis.review["breath_maps"]["maps"])))
    client.force_login(django_user_model.objects.create_user(username="stranger"))

    assert client.get(breath_image_url(recording, breath_id)).status_code == 404
