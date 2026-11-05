"""The missing inputs of a recording, with the signal names of fastEIT."""

import pytest

from cybreath.fasteit_bridge import missing_inputs

pytestmark = pytest.mark.django_db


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
