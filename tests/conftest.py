"""Fixtures shared by every test file: a user, a study and synthetic recordings, never patient files."""

import numpy as np
import pytest
from django.core.files import File
from fasteit.parsers.draeger.bin.draeger_dtypes import FRAME_BASE_DTYPE

from cybreath.importing import import_file
from cybreath.models import Recording, Study, StudyMembership


@pytest.fixture(autouse=True)
def tasks_at_once(settings):
    """No worker in the tests: a task runs as soon as it is enqueued."""
    settings.TASKS = {"default": {"BACKEND": "django.tasks.backends.immediate.ImmediateBackend"}}


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    """Every test saves its files in a temporary folder, never in the media/ of the project."""
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture
def synthetic_bin(tmp_path):
    """Write a synthetic Dräger .bin (how fastEIT makes its test files): 500 frames at 50 Hz, no patient data.

    Call it with ventilator=False for a file recorded without a ventilator: its Medibus values are the
    Dräger "no data" value (-1000), as in the example file of the ventilator software.
    With pixel_values=True every pixel of image i is worth i, so the expected values are known.
    """

    def write(name="synthetic.bin", ventilator=True, n_frames=500, pixel_values=False):
        frames = np.zeros(n_frames, dtype=FRAME_BASE_DTYPE)
        frames["ts"] = np.arange(n_frames) / (50.0 * 86400.0)  # Dräger time: a fraction of a day
        if not ventilator:
            frames["medibus_data"] = -1000.0
        if pixel_values:
            frames["pixels"] = np.arange(n_frames, dtype=np.float32)[:, None, None]
        path = tmp_path / name
        frames.tofile(path)
        return path

    return write


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(username="riccardo", password="test-password")


@pytest.fixture
def study():
    return Study.objects.create(name="SPARK")


@pytest.fixture
def member(client, user, study):
    """The user, member of the study SPARK and logged in."""
    StudyMembership.objects.create(study=study, user=user)
    client.force_login(user)
    return user


@pytest.fixture
def colleague(django_user_model, study):
    """Another member of SPARK."""
    other = django_user_model.objects.create_user(username="colleague", password="test-password")
    StudyMembership.objects.create(study=study, user=other)
    return other


@pytest.fixture
def make_recording():
    def make(user, study=None, patient=None, filename="P01_T0.bin", **fields):
        # A synthetic Dräger .bin of 5 minutes at 50 Hz: what fastEIT would read from its header.
        # Other fields (status, heart_rate_bpm, analysable...) can be given by name.
        values = {
            "vendor": "draeger",
            "file_format": "bin",
            "analysable": True,
            "fs": 50.0,
            "n_frames": 15000,
            "duration": 300.0,
            "signals": ["airway_pressure", "flow", "volume"],
        }
        return Recording.objects.create(
            study=study, patient=patient, uploaded_by=user, filename=filename, **(values | fields)
        )

    return make


@pytest.fixture
def file_recording(synthetic_bin):
    """A recording with its file in the app, imported as the upload page does: 10 s at 50 Hz, image i worth i.

    Other fields (duration, analysable, status...) are written over it by name, after the import.
    """

    def make(user, study=None, **fields):
        with open(synthetic_bin(pixel_values=True), "rb") as content:
            recording = import_file(File(content), "P01_T0.bin", user, study)
        if fields:
            Recording.objects.filter(pk=recording.pk).update(**fields)
            recording.refresh_from_db()
        return recording

    return make
