"""Fixtures shared by every test file: a user, a study and synthetic recordings, never patient files."""

import pytest

from cybreath.models import Recording, Study


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    """Every test saves its files in a temporary folder, never in the media/ of the project."""
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(username="riccardo", password="test-password")


@pytest.fixture
def study():
    return Study.objects.create(name="SPARK")


@pytest.fixture
def make_recording():
    def make(user, study=None, patient=None, filename="P01_T0.bin"):
        # A synthetic Dräger .bin of 5 minutes at 50 Hz: what fastEIT would read from its header.
        return Recording.objects.create(
            study=study,
            patient=patient,
            uploaded_by=user,
            filename=filename,
            vendor="draeger",
            file_format="bin",
            analysable=True,
            fs=50.0,
            n_frames=15000,
            duration=300.0,
            signals=["airway_pressure", "flow", "volume"],
        )

    return make
