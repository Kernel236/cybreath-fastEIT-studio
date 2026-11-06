"""The only module of the app that talks to fastEIT.

Every call to the library goes through here, so the rule "all the analysis is done by fastEIT" can be checked by
reading one file.
"""

from fasteit.models.reconstructed_data import ReconstructedFrameData
from fasteit.parsers.errors import ParserError
from fasteit.parsers.loader import load_data
from fasteit.preprocessing.auxiliary import DRAEGER_MARKERS, auxiliary_signals
from fasteit.preprocessing.pipeline import FLOW_CHANNEL, PRESSURE_CHANNELS, TIDAL_VOLUME_VALUE_CHANNELS, VOLUME_CHANNEL

# Where fastEIT finds the tidal volume of each breath, if no tidal volume is typed for the recording.
TIDAL_VOLUME_CHANNELS = (VOLUME_CHANNEL, FLOW_CHANNEL, *TIDAL_VOLUME_VALUE_CHANNELS)
# The ventilator signals the analysis uses: the pages name these and only count the others.
USED_SIGNALS = (*PRESSURE_CHANNELS, *TIDAL_VOLUME_CHANNELS)


class UnreadableFile(Exception):
    """fastEIT could not read the file; the message says why."""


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
    try:
        raw = load_data(path)
    except (ParserError, ValueError, NotImplementedError) as error:
        raise UnreadableFile(str(error)) from error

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


def missing_inputs(recording):
    """What fastEIT will lack for this recording: the yellow "missing data" warning of the home.

    The same inputs that make fastEIT write a warning when it processes the recording:
    - no tidal volume (none typed, none in the file): no values in mL;
    - no heart rate: the cardiac component is not filtered;
    - no airway pressure: no PEEP, plateau, driving pressure or automatic PEEP steps.

    Returns:
        The missing inputs, e.g. ["heart rate"]; empty if nothing is missing or the file cannot be analysed.
    """
    if not recording.analysable:
        return []
    signals = set(recording.signals)
    missing = []
    if recording.tidal_volume_ml is None and not signals.intersection(TIDAL_VOLUME_CHANNELS):
        missing.append("tidal volume")
    if recording.heart_rate_bpm is None:
        missing.append("heart rate")
    if not signals.intersection(PRESSURE_CHANNELS):
        missing.append("airway pressure")
    return missing
