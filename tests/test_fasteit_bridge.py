"""What the app asks fastEIT: the header of an uploaded file, the missing inputs of a recording, and the signals and
images of a recording for the browser."""

import io
import json
from pathlib import Path

import fasteit
import numpy as np
import pandas as pd
import pytest
from fasteit.parsers.draeger.bin.draeger_dtypes import FRAME_BASE_DTYPE

from cybreath.fasteit_bridge import (
    EXCLUSION_MARGIN,
    REVIEW_REGIONS,
    UnreadableFile,
    frame,
    json_values,
    missing_inputs,
    process_recording,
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


# Process: fastEIT analyses a recording phase by phase (the synthetic breathing file: 180 s, a trial from 30 to 150 s).

BASELINE = {"name": "baseline", "type": "tidal", "start": 10.0, "end": 28.0}
TRIAL = {"name": "trial", "type": "peep_trial", "start": 30.0, "end": 150.0}


def run(path, **changes):
    inputs = {
        "phases": [BASELINE, TRIAL],
        "exclusions": [],
        "steps": [],
        "patient_id": "P01",
        "label": "T0",
        "tidal_volume_ml": None,
        "heart_rate_bpm": None,
        "peep_levels": (12, 10, 8, 6),
        "ri_levels": None,
    }
    return process_recording(path, **(inputs | changes))


def trial_summary(result):
    """The row of the trial in the table recordings of fastEIT, as the export writes it."""
    return pd.read_csv(io.StringIO(result["tables"]["trial"]["recordings"])).iloc[0]


def test_both_phases_are_analysed(breathing_bin):
    result = run(breathing_bin())

    assert [p["status"] for p in result["phases"]] == ["done", "done"]
    assert set(result["tables"]["trial"]) == {"recordings", "breaths", "steps", "settings", "log"}
    assert set(result["tables"]["baseline"]) == {"recordings", "breaths", "settings", "log"}
    assert result["phases"][1]["n_used"] > 0
    assert result["phases"][1]["n_breaths"] >= result["phases"][1]["n_used"]
    assert result["fasteit_version"] == fasteit.__version__
    json.dumps(result, allow_nan=False)  # plain data, ready for the database


def test_the_r_i_is_between_the_two_levels_of_the_study(breathing_bin):
    # fastEIT 0.7.0a6: the two steps of the R/I are the ones at two levels of the protocol, given by the study.
    summary = trial_summary(run(breathing_bin(), ri_levels=[6, 12]))  # in any order: the higher is the high one

    assert (summary["ri_peep_high__global"], summary["ri_peep_low__global"]) == (12, 6)
    assert summary["ri__global"] > 0


def test_without_the_two_levels_there_is_no_r_i(breathing_bin):
    result = run(breathing_bin())

    assert result["phases"][1]["status"] == "done"  # the rest of the trial is analysed
    assert pd.isna(trial_summary(result).get("ri__global"))  # no column, or an empty one


def test_a_trial_without_pressure_needs_steps(breathing_bin):
    result = run(breathing_bin(pressure=False))

    baseline, trial = result["phases"]
    assert trial["status"] == "needs_steps"
    assert "place them by hand" in trial["message"]  # the words of fastEIT
    assert "trial" not in result["tables"]
    assert baseline["status"] == "done"


def test_steps_by_hand_analyse_a_trial_without_pressure(breathing_bin):
    steps = [
        {"start": 30 + 30 * i + 14, "end": 30 + 30 * i + 29, "peep": level} for i, level in enumerate((12, 10, 8, 6))
    ]
    result = run(breathing_bin(pressure=False), steps=steps)

    assert result["phases"][1]["status"] == "done"
    assert result["tables"]["trial"]["steps"].count("\n") == 5  # the header and the 4 steps


def test_the_csv_is_the_one_of_fastEIT(breathing_bin):
    breaths = run(breathing_bin())["tables"]["baseline"]["breaths"]

    assert breaths.startswith("patient_id,label,phase,breath_id,")
    assert ",baseline," in breaths.splitlines()[1]  # the phase is named as the app named it
    assert "True" not in breaths and "False" not in breaths  # booleans are 1 / 0 in the CSV of fastEIT


def test_the_exclusions_reach_fastEIT(breathing_bin):
    plain = run(breathing_bin())["phases"][0]["n_used"]
    with_one_out = run(breathing_bin("again.bin"), exclusions=[(15.0, 16.0, "cough")])["phases"][0]["n_used"]

    assert with_one_out < plain


def test_a_step_across_the_edge_of_the_trial_still_reaches_fastEIT(breathing_bin):
    steps = [
        {"start": 30 + 30 * i + 14, "end": 30 + 30 * i + 29, "peep": level} for i, level in enumerate((12, 10, 8, 6))
    ]
    steps[0]["start"] = 25.0  # begins before the trial: fastEIT keeps only the breaths inside the phase
    result = run(breathing_bin(pressure=False), steps=steps)

    assert result["tables"]["trial"]["steps"].count("\n") == 5  # the header and the 4 steps


# What the review page needs and the tables do not have: the signal of the breaths, the tidal image, the regions.


def test_process_recording_gives_the_signal_of_the_breaths(breathing_bin):
    result = run(breathing_bin())

    assert len(result["signal"]) == 180 * 20  # one value per image (180 s at 20 Hz)


def test_process_recording_gives_the_tidal_image_inside_the_lung(breathing_bin):
    image = run(breathing_bin())["image"]

    assert len(image["tiv_map"]) == 32 and all(len(row) == 32 for row in image["tiv_map"])
    assert any(value is None for row in image["tiv_map"] for value in row)  # outside the lung
    assert list(image["regions"]) == REVIEW_REGIONS
    for mask in image["regions"].values():  # every region inside the lung
        assert all(image["tiv_map"][r][c] is not None for r in range(32) for c in range(32) if mask[r][c])


def test_process_recording_gives_the_shares_of_fasteit(breathing_bin):
    baseline, trial = run(breathing_bin())["phases"]

    assert set(baseline["shares"]) == set(REVIEW_REGIONS)
    assert all(0 <= value <= 1 for value in baseline["shares"].values())
    assert set(trial["shares"]) == {str(step) for step in range(4)}  # 4 steps: 12, 10, 8, 6 (from 0)
    assert set(trial["shares"]["0"]) == set(REVIEW_REGIONS)


def test_a_trial_without_steps_has_no_shares(breathing_bin):
    trial = run(breathing_bin(pressure=False))["phases"][1]

    assert trial["status"] == "needs_steps" and trial["shares"] is None


def test_a_trial_that_needs_steps_keeps_its_breaths(breathing_bin):
    # Without steps fastEIT gives no tables, but the breaths of the preprocessing are there: the review shows them.
    baseline, trial = run(breathing_bin(pressure=False))["phases"]

    lines = trial["breaths_csv"].splitlines()
    assert lines[0].startswith("breath_id,") and "used" not in lines[0].split(",")
    assert len(lines) - 1 >= 35  # one breath every 3 s in the 120 s of the trial
    assert "True" not in trial["breaths_csv"]  # written by fastEIT's write_csv: booleans 1 / 0
    assert baseline["breaths_csv"] is None  # an analysed phase has its tables


def test_a_file_with_a_gap_in_its_times_ends_where_its_times_end(synthetic_bin):
    # The device lost three frames: the times jump. The file ends after its last frame, not at n_frames / fs.
    header = read_header(synthetic_bin(gap_after=250))

    assert (header["n_frames"], header["fs"]) == (500, 50.0)
    assert header["duration"] == pytest.approx(499 / 50 + 0.06 + 1 / 50)  # 10.06 s, not 500 / 50 = 10 s


def test_a_tidal_phase_keeps_the_summary_of_fastEIT(breathing_bin):
    # Medians and quartiles over the breaths used: fastEIT gives them (TidalFeatures.summary), the tables do not.
    baseline, trial = run(breathing_bin())["phases"]

    rows = {(row["feature"], row["region"]): row for row in baseline["summary"]}
    assert rows[("tiv", "global")]["median"] > 0 and rows[("tiv", "global")]["n_breaths"] == baseline["n_used"]
    assert rows[("tiv", "global")]["q1"] <= rows[("tiv", "global")]["median"] <= rows[("tiv", "global")]["q3"]
    assert 0 < rows[("share", "ventral")]["median"] < 1
    assert trial["summary"] is None  # a trial has its results in its tables


def test_process_recording_keeps_the_tiv_image_of_each_breath_inside_the_lung(breathing_bin):
    # fastEIT's breath_tiv_map, for the review of one breath; only the pixels of the lung mask are kept (small).
    result = run(breathing_bin())

    maps = result["breath_maps"]
    lung = sum(value is not None for row in result["image"]["tiv_map"] for value in row)
    assert len(maps["pixels"]) == lung  # the pixels of the lung mask, row by row
    assert len(maps["maps"]) >= 40  # the breaths of the baseline and of the trial
    first = next(iter(maps["maps"].values()))
    assert len(first) == lung and any(value is not None and value > 0 for value in first)
