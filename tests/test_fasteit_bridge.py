"""What the app asks fastEIT: the header of an uploaded file, and the missing inputs of a recording."""

from pathlib import Path

import pytest

from cybreath.fasteit_bridge import UnreadableFile, missing_inputs, read_header

pytestmark = pytest.mark.django_db

# An example file of the ventilator software, kept out of git: the test runs only where the file is.
EXAMPLE_FILE = Path(__file__).resolve().parent.parent / "test_files" / "01_Healthy_Lung_01.bin"


def test_the_header_of_a_draeger_bin(synthetic_bin):
    header = read_header(synthetic_bin())

    assert header["vendor"] == "draeger"
    assert header["file_format"] == "bin"
    assert header["analysable"] is True
    assert (header["fs"], header["n_frames"], header["duration"]) == (50.0, 500, 10.0)
    assert {"airway_pressure", "flow", "volume"} <= set(header["signals"])
    assert "min_max_flag" not in header["signals"]  # a marker, not a signal


def test_a_file_without_a_ventilator_has_no_signals(synthetic_bin):
    header = read_header(synthetic_bin(ventilator=False))

    assert header["signals"] == []  # the "no data" values of Dräger do not count as a signal


def test_a_file_that_fasteit_cannot_read(tmp_path):
    broken = tmp_path / "broken.bin"
    broken.write_bytes(b"not an EIT file")

    with pytest.raises(UnreadableFile):
        read_header(broken)


@pytest.mark.skipif(not EXAMPLE_FILE.exists(), reason="the example file is not in test_files/")
def test_the_example_file_of_the_ventilator_software():
    header = read_header(EXAMPLE_FILE)

    assert header["analysable"] is True
    assert (header["fs"], header["n_frames"]) == (20.0, 1118)
    assert header["signals"] == []  # recorded without a ventilator


# Every file put in test_files/ by hand: real recordings to try the whole pipeline. Never in git, and never named in
# the code (a real file name can hold a patient code); the test id is only its number.
LOCAL_FILES = sorted(EXAMPLE_FILE.parent.glob("*.bin")) if EXAMPLE_FILE.parent.exists() else []


@pytest.mark.skipif(not LOCAL_FILES, reason="no files in test_files/")
@pytest.mark.parametrize("path", LOCAL_FILES, ids=[f"file{i}" for i in range(1, len(LOCAL_FILES) + 1)])
def test_every_local_file_is_read(path):
    header = read_header(path)

    assert header["analysable"] is True
    assert header["fs"] > 0
    assert header["n_frames"] > 0


def test_nothing_is_missing_with_all_the_signals_and_the_heart_rate(user, make_recording):
    recording = make_recording(user)  # airway_pressure, flow, volume
    recording.heart_rate_bpm = 75

    assert missing_inputs(recording) == []


def test_no_volume_and_no_flow_means_no_tidal_volume(user, make_recording):
    recording = make_recording(user)
    recording.signals = ["airway_pressure"]
    recording.heart_rate_bpm = 75

    assert missing_inputs(recording) == ["tidal volume"]


def test_a_typed_tidal_volume_is_enough(user, make_recording):
    recording = make_recording(user)
    recording.signals = ["airway_pressure"]
    recording.heart_rate_bpm = 75
    recording.tidal_volume_ml = 450

    assert missing_inputs(recording) == []


def test_the_tidal_volume_of_the_ventilator_is_enough(user, make_recording):
    recording = make_recording(user)
    recording.signals = ["airway_pressure", "tidal_volume"]
    recording.heart_rate_bpm = 75

    assert missing_inputs(recording) == []


def test_no_heart_rate_and_no_pressure(user, make_recording):
    recording = make_recording(user)
    recording.signals = ["volume"]

    assert missing_inputs(recording) == ["heart rate", "airway pressure"]


def test_the_pressure_of_the_pressure_pod_counts(user, make_recording):
    recording = make_recording(user)
    recording.signals = ["airway_pressure_pod", "volume"]
    recording.heart_rate_bpm = 75

    assert missing_inputs(recording) == []


def test_a_file_that_cannot_be_analysed_has_no_missing_inputs(user, make_recording):
    recording = make_recording(user)
    recording.analysable = False
    recording.signals = []

    assert missing_inputs(recording) == []


def test_a_file_without_frames_is_refused(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from cybreath import fasteit_bridge

    empty = SimpleNamespace(fs=50.0, n_frames=0, duration=0.0, vendor="draeger", file_format="bin")
    monkeypatch.setattr(fasteit_bridge, "load_data", lambda path: empty)

    with pytest.raises(UnreadableFile, match="no frames"):
        read_header(tmp_path / "empty.bin")
