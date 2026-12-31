"""The URLs of the cybreath app: each view named by the module of its page (cybreath/views/)."""

from django.urls import path
from django.views.generic import RedirectView

from .views import export, process, recording, results, review, segment, setup, table

app_name = "cybreath"
urlpatterns = [
    path("", setup.landing, name="landing"),
    path("setup/", setup.first_run_page, name="first_run"),
    path("recordings/", table.home, name="home"),
    path("studies/", RedirectView.as_view(pattern_name="cybreath:home")),  # the old address of the home
    path("studies/<int:pk>/", table.study, name="study"),
    path("studies/unassigned/", table.unassigned, name="unassigned"),
    path("upload/", recording.upload_page, name="upload_page"),
    path("recordings/upload/", recording.upload, name="upload"),
    path("recordings/<int:pk>/", recording.edit_recording, name="edit_recording"),
    path("recordings/<int:pk>/delete/", recording.delete_recording, name="delete_recording"),
    path("recordings/<int:pk>/notes/", recording.recording_notes, name="recording_notes"),
    path("recordings/delete/", table.delete_recordings, name="delete_recordings"),
    path("recordings/move/", table.move_recordings, name="move_recordings"),
    path("recordings/process/", table.process_recordings, name="process_recordings"),
    path("recordings/<int:pk>/row/", table.recording_row, name="row"),
    path("recordings/<int:pk>/row/info/", table.save_row_info, name="row_info"),
    path("recordings/<int:pk>/row/notes/", table.save_row_notes, name="row_notes"),
    path("recordings/<int:pk>/row/vt/", table.save_row_vt, name="row_vt"),
    path("export/", export.export_summary, name="export_summary"),
    path("export/download/", export.export_download, name="export_download"),
    path("recordings/<int:pk>/segment/", segment.segment_page, name="segment"),
    path("recordings/<int:pk>/signals/", segment.recording_signals, name="recording_signals"),
    path("recordings/<int:pk>/frames/<int:index>/", segment.recording_frame, name="recording_frame"),
    path("recordings/<int:pk>/segments/", segment.save_segments, name="save_segments"),
    path("recordings/<int:pk>/process/", process.start_processing, name="start_processing"),
    path("recordings/<int:pk>/status/", process.recording_status, name="recording_status"),
    path("recordings/<int:pk>/review/", review.review_page, name="review"),
    path("recordings/<int:pk>/review/data/", review.recording_review, name="review_data"),
    path("recordings/<int:pk>/review/apply/", review.apply_review, name="apply_review"),
    path("recordings/<int:pk>/review/breaths/<int:breath_id>/image/", review.breath_image, name="breath_image"),
    path("recordings/<int:pk>/results/", results.results_page, name="results"),
    path("recordings/<int:pk>/results/data/", results.recording_results, name="results_data"),
    path("recordings/<int:pk>/results/approve/", results.approve_recording, name="approve"),
    path("recordings/<int:pk>/results/withdraw/", results.withdraw_approval, name="withdraw_approval"),
    path("recordings/<int:pk>/results/download/", results.results_download, name="results_download"),
]
