"""Process: what the app prepares for fastEIT, the work in the background, and what it saves."""

import pytest

from cybreath.fasteit_bridge import read_header
from cybreath.processing import outside_phase_exclusions


def test_outside_the_phases_is_excluded_up_to_the_margin():
    # Before the first phase, the gap of 2 s between the two, after the last; each 0.5 s away from the phases:
    # fastEIT widens every exclusion by 0.5 s, so after that they end exactly on the edges of the phases.
    assert outside_phase_exclusions([(30, 150), (10, 28)], 180, 0.5) == [(0, 9.5), (28.5, 29.5), (150.5, 180)]


def test_a_gap_shorter_than_one_second_is_kept():
    assert outside_phase_exclusions([(10, 28), (28.6, 150)], 180, 0.5) == [(0, 9.5), (150.5, 180)]


def test_no_phase_means_nothing_is_excluded():
    assert outside_phase_exclusions([], 180, 0.5) == []


def test_a_phase_from_the_start_to_the_end_excludes_nothing():
    assert outside_phase_exclusions([(0, 180)], 180, 0.5) == []


def test_the_breathing_file_is_read_by_fastEIT(breathing_bin):
    header = read_header(breathing_bin())

    assert (header["fs"], header["duration"]) == (50.0, 180.0)
    assert "airway_pressure" in header["signals"]
    assert "airway_pressure" not in read_header(breathing_bin("no_pressure.bin", pressure=False))["signals"]


pytestmark = pytest.mark.django_db
