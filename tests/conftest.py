"""Fixtures shared by every test file: a user, a study and synthetic recordings, never patient files."""

import numpy as np
import pytest
from django.core.files import File
from fasteit.parsers.draeger.bin.draeger_dtypes import FRAME_BASE_DTYPE, MEDIBUS_BASE_INDEX

from cybreath import processing
from cybreath.importing import import_file
from cybreath.models import Recording, Segment, Study, StudyMembership


@pytest.fixture(autouse=True)
def tasks_at_once(settings):
    """No worker in the tests: a task runs as soon as it is enqueued."""
    settings.TASKS = {"default": {"BACKEND": "django.tasks.backends.immediate.ImmediateBackend"}}


@pytest.fixture
def backups(settings, tmp_path, monkeypatch):
    """The folder of the backups (lesson 13) with its mark (its disk is connected), and stand-ins for pg_dump and age,
    which live in the image of the app, not on this computer: the "encryption" is a plain copy."""
    from cybreath import backup, restore

    folder = tmp_path / "backups"
    folder.mkdir()
    (folder / backup.MARK).touch()
    settings.BACKUPS = "/run/media/riccardo/SSD/backups"  # where it is on the computer: only shown
    settings.BACKUP_DIR = folder  # where the backup service sees it
    settings.BACKUP_RECIPIENT = "age1padlock"
    monkeypatch.setattr(backup, "dump_database", lambda path: path.write_bytes(b"the database"))
    monkeypatch.setattr(backup, "encrypt_into", lambda path, recipient: ["sh", "-c", f'cat > "{path}"'])
    monkeypatch.setattr(restore, "decrypt_from", lambda path, key: ["cat", str(path)])
    monkeypatch.setattr(backup, "LOCK", tmp_path / "backup.lock")  # never the lock of a real backup in /tmp
    return folder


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
    With pixel_values=True every pixel of image i is worth i, so the expected values are known. With gap_after=i
    the device lost three frames after image i: the times jump by 0.06 s more there (9 SPARK files of 381 have such
    gaps, up to 3.3 s in recordings of many minutes; fastEIT still finds 50 Hz, its fs is rounded).
    """

    def write(name="synthetic.bin", ventilator=True, n_frames=500, pixel_values=False, gap_after=None):
        frames = np.zeros(n_frames, dtype=FRAME_BASE_DTYPE)
        seconds = np.arange(n_frames) / 50.0
        if gap_after is not None:
            seconds[gap_after + 1 :] += 0.06
        frames["ts"] = seconds / 86400.0  # Dräger time: a fraction of a day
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

    def make(user, study=None, source=None, **fields):
        # source: the file to import (a breathing one for Process); by default the file whose image i is worth i.
        with open(source or synthetic_bin(pixel_values=True), "rb") as content:
            recording = import_file(File(content), "P01_T0.bin", user, study)
        if fields:
            Recording.objects.filter(pk=recording.pk).update(**fields)
            recording.refresh_from_db()
        return recording

    return make


@pytest.fixture
def breathing_bin(tmp_path):
    """Write a synthetic Dräger .bin that breathes, so fastEIT finds breaths and PEEP steps: 180 s at 20 Hz (16 MB).

    One breath every 3 s; PEEP 5, then a PEEP trial from 30 to 150 s at 12, 10, 8 and 6 cmH2O (30 s each), then 5
    again. The pressure is in the Medibus channel airway_pressure; with pressure=False every Medibus value is the
    Dräger "no data" value. At 20 Hz, a real rate of the PulmoVista, the file is 16 MB instead of 39 at 50 Hz.
    """

    def write(name="breathing.bin", pressure=True):
        fs, seconds, period, levels, trial = 20.0, 180, 3.0, (12, 10, 8, 6), (30, 150)
        n = int(fs * seconds)
        t = np.arange(n) / fs
        step = (trial[1] - trial[0]) / len(levels)
        peep = np.full(n, 5.0)
        for i, level in enumerate(levels):
            peep[(t >= trial[0] + i * step) & (t < trial[0] + (i + 1) * step)] = level
        phase = (t % period) / period
        breath = np.where(phase < 0.35, np.sin(np.pi * phase / 0.7), np.exp(-(phase - 0.35) * 7))
        rows, cols = np.mgrid[0:32, 0:32]
        right = ((cols - 10) / 6) ** 2 + ((rows - 16) / 9) ** 2 < 1  # the image left is the patient right
        left = ((cols - 22) / 6) ** 2 + ((rows - 16) / 9) ** 2 < 1
        lungs = right | left
        noise = 0.002 * np.random.default_rng(1).standard_normal((n, 32, 32))
        level = 0.02 * peep + 0.10 * breath
        frames = np.zeros(n, dtype=FRAME_BASE_DTYPE)
        frames["ts"] = t / 86400.0  # Dräger time: a fraction of a day
        frames["pixels"] = lungs[None] * (level[:, None, None] * (0.6 + 0.8 * rows[None] / 31.0)) + noise
        medibus = np.full((n, 52), -1000.0, dtype=np.float32)
        if pressure:
            medibus[:, MEDIBUS_BASE_INDEX["airway_pressure"]] = peep + np.where(phase < 0.35, 13.0, 0.0)
        frames["medibus_data"] = medibus
        path = tmp_path / name
        frames.tofile(path)
        return path

    return write


@pytest.fixture
def processable(member, study, file_recording, breathing_bin):
    """A recording of the synthetic breathing file, segmented and saved: a tidal baseline and a PEEP trial."""

    def make(pressure=True):
        study.analysis_settings = {"peep_levels": [12, 10, 8, 6]}
        study.save()
        recording = file_recording(
            member,
            study,
            source=breathing_bin(f"breathing_{pressure}.bin", pressure=pressure),
            status=Recording.Status.TO_PROCESS,
        )
        Segment.objects.create(
            recording=recording, category="phase", label="tidal", phase_name="baseline", start=10, end=28
        )
        Segment.objects.create(
            recording=recording, category="phase", label="peep_trial", phase_name="trial", start=30, end=150
        )
        return recording

    return make


@pytest.fixture
def processed(processable):
    """A recording of the breathing file already through Process (claimed, then run as the worker runs it)."""

    def make(pressure=True):
        recording = processable(pressure=pressure)
        processing.run(recording.pk, Recording.claim_for_processing(recording.pk))
        recording.refresh_from_db()
        return recording

    return make
