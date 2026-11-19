"""The URLs of the cybreath app."""

from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "cybreath"
urlpatterns = [
    path("", views.landing, name="landing"),
    path("setup/", views.first_run_page, name="first_run"),
    path("recordings/", views.home, name="home"),
    path("studies/", RedirectView.as_view(pattern_name="cybreath:home")),  # the old address of the home
    path("studies/<int:pk>/", views.study, name="study"),
    path("studies/unassigned/", views.unassigned, name="unassigned"),
    path("upload/", views.upload_page, name="upload_page"),
    path("recordings/upload/", views.upload, name="upload"),
    path("recordings/<int:pk>/", views.edit_recording, name="edit_recording"),
    path("recordings/<int:pk>/delete/", views.delete_recording, name="delete_recording"),
    path("recordings/delete/", views.delete_recordings, name="delete_recordings"),
    path("recordings/move/", views.move_recordings, name="move_recordings"),
    path("recordings/process/", views.process_recordings, name="process_recordings"),
    path("recordings/<int:pk>/row/", views.recording_row, name="row"),
    path("recordings/<int:pk>/row/info/", views.save_row_info, name="row_info"),
    path("recordings/<int:pk>/row/notes/", views.save_row_notes, name="row_notes"),
    path("recordings/<int:pk>/row/vt/", views.save_row_vt, name="row_vt"),
    path("export/", views.export_summary, name="export_summary"),
    path("export/download/", views.export_download, name="export_download"),
    path("recordings/<int:pk>/segment/", views.segment_page, name="segment"),
    path("recordings/<int:pk>/signals/", views.recording_signals, name="recording_signals"),
    path("recordings/<int:pk>/frames/<int:index>/", views.recording_frame, name="recording_frame"),
    path("recordings/<int:pk>/segments/", views.save_segments, name="save_segments"),
    path("recordings/<int:pk>/process/", views.start_processing, name="start_processing"),
    path("recordings/<int:pk>/status/", views.recording_status, name="recording_status"),
    path("recordings/<int:pk>/review/", views.review_page, name="review"),
    path("recordings/<int:pk>/review/data/", views.recording_review, name="review_data"),
    path("recordings/<int:pk>/review/apply/", views.apply_review, name="apply_review"),
    path("recordings/<int:pk>/review/breaths/<int:breath_id>/image/", views.breath_image, name="breath_image"),
    path("recordings/<int:pk>/results/", views.results_page, name="results"),
    path("recordings/<int:pk>/results/data/", views.recording_results, name="results_data"),
    path("recordings/<int:pk>/results/approve/", views.approve_recording, name="approve"),
    path("recordings/<int:pk>/results/withdraw/", views.withdraw_approval, name="withdraw_approval"),
    path("recordings/<int:pk>/results/download/", views.results_download, name="results_download"),
]
