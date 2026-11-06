"""What the app asks fastEIT: the header of an uploaded file, the missing inputs of a recording, and the signals and
images of a recording for the browser."""

import json
from pathlib import Path

import numpy as np
import pytest
from fasteit.parsers.draeger.bin.draeger_dtypes import FRAME_BASE_DTYPE

from cybreath.fasteit_bridge import (
    EXCLUSION_MARGIN,
    UnreadableFile,
    frame,
    json_values,
    missing_inputs,
    read_header,
    timeline,
)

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


def test_no_pressure(user, make_recording):
    recording = make_recording(user)
    recording.signals = ["volume"]
    recording.heart_rate_bpm = 75

    assert missing_inputs(recording) == ["airway pressure"]


def test_the_heart_rate_is_never_a_missing_input(user, make_recording):
    # Almost never known in our studies: it can be typed, but no yellow warning without it (decision of 2026-11-07).
    recording = make_recording(user)  # airway_pressure, flow, volume; no heart rate

    assert missing_inputs(recording) == []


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


# The signals and the images for the browser (the Segment page).


def test_json_values_turns_nan_into_none():
    # NaN is not valid JSON: a gap in a signal (a pressure sensor unplugged) becomes null, and the plot leaves a gap.
    assert json_values(np.array([1.23456, np.nan, 2.0], dtype=np.float32)) == [1.235, None, 2.0]


def test_the_timeline_has_every_sample(synthetic_bin):
    data = timeline(synthetic_bin(pixel_values=True))  # 500 frames at 50 Hz

    assert len(data["time"]) == 500
    assert data["time"][:2] == [0.0, 0.02]
    first = data["signals"][0]
    assert (first["name"], first["unit"]) == ("global_impedance", "a.u.")
    assert len(first["values"]) == 500
    assert first["values"][3] == 3 * 1024  # image 3: 1024 pixels worth 3
    names = [s["name"] for s in data["signals"]]
    assert {"airway_pressure", "flow", "volume"} <= set(names)
    assert names.index("flow") < names.index("volume")  # the order of TIMELINE_SIGNALS
    json.dumps(data, allow_nan=False)  # valid JSON: no NaN anywhere


def test_a_file_without_a_ventilator_has_only_the_global_impedance(synthetic_bin):
    data = timeline(synthetic_bin(ventilator=False))

    assert [s["name"] for s in data["signals"]] == ["global_impedance"]


def test_one_frame(synthetic_bin):
    image = frame(synthetic_bin(pixel_values=True), 7)

    assert image["index"] == 7
    assert image["time"] == 0.14
    assert len(image["pixels"]) == 32
    assert all(len(row) == 32 for row in image["pixels"])
    assert image["pixels"][31][31] == 7.0


@pytest.mark.parametrize("index", [500, -1])
def test_a_frame_outside_the_file(synthetic_bin, index):
    # -1 must not quietly give the last image, as a Python index would.
    with pytest.raises(IndexError):
        frame(synthetic_bin(), index)


def test_a_file_gone_from_the_disk(tmp_path):
    with pytest.raises(UnreadableFile) as error:
        timeline(tmp_path / "gone.bin")

    assert str(tmp_path) not in str(error.value)  # never a path of the server in a message


def test_the_exclusion_margin_comes_from_fasteit():
    assert EXCLUSION_MARGIN == 0.5


def test_json_values_turns_infinity_into_none():
    assert json_values(np.array([np.inf, -np.inf, 1.0])) == [None, None, 1.0]


def test_the_no_data_pixels_of_draeger_are_gaps_as_for_fasteit(synthetic_bin):
    # Dräger writes "no data" pixels in two ways: -1000, and a bit pattern that is a huge negative float32 (an
    # electrode not connected). fastEIT (pixel_values) reads both as missing: the frame is a gap, not a dip.
    path = synthetic_bin(pixel_values=True)
    frames = np.fromfile(path, dtype=FRAME_BASE_DTYPE)
    frames["pixels"][5, 0, 0] = -1000.0
    frames["pixels"][6, 0, :2] = np.array([0xFF7FC99E, 0xFF7FC99E], dtype=np.uint32).view(np.float32)
    frames.tofile(path)

    values = timeline(path)["signals"][0]["values"]
    assert values[4] == 4 * 1024
    assert values[5] is None and values[6] is None
    assert frame(path, 5)["pixels"][0][0] is None
