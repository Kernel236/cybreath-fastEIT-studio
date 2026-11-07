"""The only module of the app that talks to fastEIT.

Every call to the library goes through here, so the rule "all the analysis is done by fastEIT" can be checked by
reading one file.
"""

import math
import re

import fasteit
import numpy as np
from fasteit.config import PreprocessingConfig
from fasteit.models.reconstructed_data import ReconstructedFrameData
from fasteit.parsers.draeger.bin.bin_utils import replace_draeger_sentinels
from fasteit.parsers.errors import ParserError
from fasteit.parsers.loader import load_data
from fasteit.preprocessing.auxiliary import DRAEGER_MARKERS, auxiliary_signals
from fasteit.preprocessing.exclusions import missing_frames
from fasteit.preprocessing.pipeline import (
    FLOW_CHANNEL,
    PRESSURE_CHANNELS,
    TIDAL_VOLUME_VALUE_CHANNELS,
    VOLUME_CHANNEL,
    pixel_values,
    recording_time,
)

# Where fastEIT finds the tidal volume of each breath, if no tidal volume is typed for the recording.
TIDAL_VOLUME_CHANNELS = (VOLUME_CHANNEL, FLOW_CHANNEL, *TIDAL_VOLUME_VALUE_CHANNELS)
# The ventilator signals the analysis uses: the pages name these and only count the others.
USED_SIGNALS = (*PRESSURE_CHANNELS, *TIDAL_VOLUME_CHANNELS)
# The ventilator waveforms drawn on the timeline of the Segment page, under the global impedance, in this order.
# Not the "value" channels of the ventilator (one number per breath, e.g. the set tidal volume).
TIMELINE_SIGNALS = (*PRESSURE_CHANNELS, FLOW_CHANNEL, VOLUME_CHANNEL)
# The version of fastEIT the app uses (pinned in pyproject.toml), and its documentation: the methods of the app are
# those of fastEIT, so the pages link to them instead of describing them again.
FASTEIT_VERSION = fasteit.__version__


def docs_url(version):
    """The documentation of a version of fastEIT, published by minor version: "0.7.0a1" and "0.7.2" -> .../0.7/."""
    major, minor = re.match(r"(\d+)\.(\d+)", version).groups()
    return f"https://kernel236.github.io/fastEIT/{major}.{minor}/"


FASTEIT_DOCS = docs_url(FASTEIT_VERSION)
# fastEIT widens every exclusion by this much on both sides: the Segment page shows it.
EXCLUSION_MARGIN = PreprocessingConfig().exclusion_margin_seconds


class UnreadableFile(Exception):
    """fastEIT could not read the file; the message says why."""


def load(path):
    """The file as fastEIT reads it (load_data): the header, and the frames mapped from the disk, not copied.

    Raises:
        UnreadableFile: if fastEIT does not recognise or cannot read the file, or the file is gone from the disk.
    """
    try:
        return load_data(path)
    except (ParserError, ValueError, NotImplementedError) as error:
        raise UnreadableFile(str(error)) from error
    except OSError as error:
        # Not str(error): it holds the path of the file on the server.
        raise UnreadableFile("the file is missing or cannot be opened.") from error


def load_images(path):
    """Like load, for a file that must have reconstructed images (the files the Segment page opens)."""
    raw = load(path)
    if not isinstance(raw, ReconstructedFrameData):
        raise UnreadableFile("the file has no reconstructed images.")
    return raw


def json_values(values):
    """Numbers ready for JSON: Python floats rounded to 3 decimals, and None (null) where a value is missing.

    NaN and infinity are not valid JSON, and a float32 seen by Python has 17 digits (0.02 becomes
    0.019999999552965164).
    """
    rounded = np.round(np.asarray(values, dtype=float), 3).tolist()
    return [value if math.isfinite(value) else None for value in rounded]


def global_impedance(raw):
    """The global impedance as fastEIT draws it in its figure of the segments (plot_segments): the sum of the pixels
    that have a value (pixel_values turns the "no data" values of Dräger into NaN). A frame with missing pixels,
    which preprocess excludes (missing_frames), is a gap, not a dip.

    pixel_values copies every pixel as float: about 250 MB for 10 minutes at 50 Hz, freed after the request.
    """
    pixels = pixel_values(raw)
    signal = np.nansum(pixels.reshape(len(pixels), -1), axis=1)
    signal[missing_frames(pixels)] = np.nan
    return signal


def timeline(path):
    """Every sample of the continuous signals of a recording, for the timeline of the Segment page.

    Nothing is reduced: the page shows the whole file. The global impedance comes first, then the ventilator
    waveforms of TIMELINE_SIGNALS that the file has, with their units in common units (cmH2O, L/s, mL).

    Returns:
        {"time": [seconds from the first frame], "signals": [{"name", "unit", "values"}, ...]}.

    Raises:
        UnreadableFile: as load, or if the file has no reconstructed images.
    """
    raw = load_images(path)
    table, units = auxiliary_signals(raw)
    signals = [{"name": "global_impedance", "unit": "a.u.", "values": json_values(global_impedance(raw))}]
    for name in TIMELINE_SIGNALS:
        if name in table.columns:
            signals.append({"name": name, "unit": units.get(name), "values": json_values(table[name].to_numpy())})
    return {"time": json_values(recording_time(raw)), "signals": signals}


def frame(path, index):
    """One image of a recording (32 x 32 pixels), as fastEIT reads it: the image at the cursor of the Segment page.

    Returns:
        {"index": the image number, "time": its time in seconds, "pixels": 32 rows of 32 values}.

    Raises:
        UnreadableFile: as load_images.
        IndexError: if the file has no image with this number (a negative number included).
    """
    raw = load_images(path)
    if not 0 <= index < raw.n_frames:
        raise IndexError(f"no image {index}: the file has {raw.n_frames}.")
    time = json_values(recording_time(raw)[index : index + 1])[0]  # rounded as on the timeline
    image = raw.pixels[index]
    if raw.vendor == "draeger":
        # As pixel_values, for one image only (pixel_values copies them all): "no data" becomes NaN, then null.
        image = replace_draeger_sentinels(image)
    return {"index": index, "time": time, "pixels": [json_values(row) for row in image]}


def read_header(path):
    """What the app saves about a file when it is uploaded, as fastEIT reads it.

    load_data maps the file without loading its frames, so this is fast even for a large file. The signals are those
    that the preprocessing will use: auxiliary_signals turns the "no data" values of Dräger into NaN and leaves out
    the channels without any value (a file recorded without a ventilator has none).

    Args:
        path: The uploaded file.

    Returns:
        A dict with vendor, file_format, analysable, fs, n_frames, duration and signals: fields of Recording.

    Raises:
        UnreadableFile: if fastEIT does not recognise or cannot read the file.
    """
    raw = load(path)
    if not (raw.fs and raw.fs > 0 and raw.n_frames > 0 and raw.duration > 0):
        # The timeline and the segments need a time axis: a file without frames is refused at the upload.
        raise UnreadableFile("the file has no frames, or no sampling frequency.")

    analysable = isinstance(raw, ReconstructedFrameData)  # .eit (raw impedances) and Dräger .asc are not
    signals = []
    if analysable:
        table, _units = auxiliary_signals(raw)
        signals = [name for name in table.columns if name not in DRAEGER_MARKERS]
    return {
        "vendor": raw.vendor,
        "file_format": raw.file_format,
        "analysable": analysable,
        "fs": raw.fs,
        "n_frames": raw.n_frames,
        "duration": raw.duration,
        "signals": signals,
    }


def signal_marks(signals):
    """The waveforms of the timeline, each with whether the file has it, for the header of the Segment page.

    Read from the signals saved at the upload: the file is not opened. The global impedance is always there.

    Args:
        signals: The signals of a recording, as fastEIT names them (Recording.signals).

    Returns:
        [("global impedance", True), ("pressure", bool), ("flow", bool), ("volume", bool)].
    """
    present = set(signals)
    return [
        ("global impedance", True),
        ("pressure", bool(present.intersection(PRESSURE_CHANNELS))),
        ("flow", FLOW_CHANNEL in present),
        ("volume", VOLUME_CHANNEL in present),
    ]


def missing_inputs(recording):
    """What fastEIT will lack for this recording: the yellow "missing data" warning of the pages.

    Inputs that make fastEIT write a warning when it processes the recording:
    - no tidal volume (none typed, none in the file): no values in mL;
    - no airway pressure: no PEEP, plateau, driving pressure or automatic PEEP steps.
    Not the heart rate: it is almost never known in our studies (decision of 2026-11-07). It can still be typed,
    and without it fastEIT does not filter the cardiac component (its log says so).

    Returns:
        The missing inputs, e.g. ["airway pressure"]; empty if nothing is missing or the file cannot be analysed.
    """
    if not recording.analysable:
        return []
    signals = set(recording.signals)
    missing = []
    if recording.tidal_volume_ml is None and not signals.intersection(TIDAL_VOLUME_CHANNELS):
        missing.append("tidal volume")
    if not signals.intersection(PRESSURE_CHANNELS):
        missing.append("airway pressure")
    return missing
