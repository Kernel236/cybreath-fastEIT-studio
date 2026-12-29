"""The only module of the app that talks to fastEIT.

Every call to the library goes through here, so the rule "all the analysis is done by fastEIT" can be checked by
reading one file.
"""

import io
import math
import re
import tempfile

import fasteit
import numpy as np
import pandas as pd
from fasteit.config import AnalysisConfig, PreprocessingConfig, SegmentationConfig
from fasteit.export import combine_tables, recording_tables, write_csv
from fasteit.export.tables import BREATH_COLUMNS_LEFT_OUT
from fasteit.features import peep_trial_features, tidal_features
from fasteit.models import RecordingContext, Segment
from fasteit.models.reconstructed_data import ReconstructedFrameData
from fasteit.parsers.errors import ParserError
from fasteit.parsers.loader import load_data
from fasteit.preprocessing.auxiliary import DRAEGER_MARKERS, auxiliary_signals
from fasteit.preprocessing.lung_mask import breath_tiv_map
from fasteit.preprocessing.pipeline import (
    FLOW_CHANNEL,
    PRESSURE_CHANNELS,
    TIDAL_VOLUME_VALUE_CHANNELS,
    VOLUME_CHANNEL,
    global_impedance,
    pixel_values,
    preprocess,
    recording_time,
)
from fasteit.segmentation import segment_peep_trial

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
# The regions of fastEIT (EITRecording.roi_masks) drawn on the tidal image of the review page: the halves of the lung
# and its four layers, ventral to dorsal.
REVIEW_REGIONS = ["ventral", "dorsal", "right", "left", "layer_1", "layer_2", "layer_3", "layer_4"]


def docs_url(version):
    """The documentation of a version of fastEIT, published by minor version: "0.7.0a1" and "0.7.2" -> .../0.7/.
    Not a version of fastEIT (the "demo" analyses of demo_data): the documentation of the version installed."""
    match = re.match(r"(\d+)\.(\d+)", version) or re.match(r"(\d+)\.(\d+)", FASTEIT_VERSION)
    major, minor = match.groups()
    return f"https://kernel236.github.io/fastEIT/{major}.{minor}/"


FASTEIT_DOCS = docs_url(FASTEIT_VERSION)
# How to cite fastEIT: the DOI of all its versions on Zenodo (each version has its own DOI too); with the version,
# written next to it, it names the code that made the numbers.
FASTEIT_DOI = "10.5281/zenodo.25733369"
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
    image = pixel_values(raw, index)  # this image only, with the "no data" values of the vendor as NaN, then null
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
    signals, duration = [], raw.duration
    if analysable:
        table, _units = auxiliary_signals(raw)
        signals = [name for name in table.columns if name not in DRAEGER_MARKERS]
        # The end of the file from its times, not n_frames / fs: a device that lost frames ends later (9 SPARK
        # files of 381, up to 3.3 s), and the last seconds must be reachable on the timeline.
        # Rounded to the microsecond: the times are fractions of a day, 179.95 + 0.05 would be 180.00000000000003.
        duration = round(float(recording_time(raw)[-1] + 1 / raw.fs), 6)
    return {
        "vendor": raw.vendor,
        "file_format": raw.file_format,
        "analysable": analysable,
        "fs": raw.fs,
        "n_frames": raw.n_frames,
        "duration": duration,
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


# Process: the whole analysis of a recording, phase by phase, into plain data for the database.

STEP_PARAMETERS = ("peep", "plateau", "driving_pressure", "tidal_volume")


def process_recording(
    path, *, phases, exclusions, steps, patient_id, label, tidal_volume_ml, heart_rate_bpm, peep_levels, ri_levels
):
    """Analyse a recording with fastEIT: the preprocessing of the whole file once, then each phase on its own.

    A tidal phase gives tidal_features; a PEEP trial gives segment_peep_trial (with the steps placed by hand that
    touch it, if any) and peep_trial_features. A trial without pressure and without steps cannot be split by fastEIT:
    that phase is "needs_steps"; a phase fastEIT cannot analyse is "failed"; both with the words of fastEIT, and the
    other phases go on.

    Args:
        path: The file of the recording.
        phases: [{"name", "type" ("tidal" or "peep_trial"), "start", "end"}], with names already different.
        exclusions: [(start, end, label)]: those drawn by the user and the parts outside the phases.
        steps: The PEEP steps placed by hand: [{"start", "end", "peep", and if known "plateau", "driving_pressure",
            "tidal_volume"}]; each goes to the trial that contains it.
        patient_id, label, tidal_volume_ml: The information of the recording (fastEIT RecordingContext).
        heart_rate_bpm: For the cardiac filter; None if not known.
        peep_levels: The PEEP levels of the protocol of the study, or None.
        ri_levels: The two PEEP levels of the protocol between which fastEIT computes the R/I, or None (no R/I).

    Returns:
        {"fasteit_version", "phases": [{"name", "type", "start", "end", "status" ("done", "needs_steps" or "failed"),
        "message", "n_breaths", "n_used", "shares", "breaths_csv", "summary"}], "tables": {phase name: {table name:
        CSV text as write_csv writes it}}, "signal", "image"}. "summary", for a tidal phase, is fastEIT's (_summary).

        What the review page needs and the tables do not have: "signal" is the signal fastEIT found the breaths on
        (detection_signal), one value per image; "image" is {"tiv_map": 32 rows of 32 values, None outside the lung
        mask, "regions": {name: 32 rows of 32 0 / 1} for REVIEW_REGIONS}; "shares" is the share of the tidal
        ventilation of each region (see _shares), None for a phase not analysed; "breaths_csv", only for a trial that
        needs its steps, is the breaths of the preprocessing inside the phase (the review shows them and the steps
        placed by hand snap to them), not for the export; "breath_maps" is the TIV image of each breath shown on the
        review page, inside the lung mask (_breath_maps).

    Raises:
        UnreadableFile: as load_images.
    """
    raw = load_images(path)
    recording = preprocess(
        raw,
        config=PreprocessingConfig(heart_rate_bpm=heart_rate_bpm),
        exclusions=[Segment(start, end, "exclusion", label_) for start, end, label_ in exclusions],
        context=RecordingContext(patient_id=patient_id, label=label, tidal_volume_ml=tidal_volume_ml),
    )
    results, tables = [], {}
    for phase in phases:
        segment = Segment(phase["start"], phase["end"], "phase", phase["type"])
        result = {**phase, "status": "done", "message": "", "n_breaths": None, "n_used": None, "shares": None}
        result["breaths_csv"] = None
        result["summary"] = None
        if phase["type"] == "tidal":
            features = tidal_features
        else:
            # The steps that touch the phase: fastEIT keeps only their breaths inside it.
            touching = [s for s in steps if s["start"] < phase["end"] and s["end"] > phase["start"]]
            config = SegmentationConfig(peep_levels=tuple(peep_levels)) if peep_levels else SegmentationConfig()
            try:
                trial = segment_peep_trial(recording, config, peep_steps=[_step(s) for s in touching], phase=segment)
            except ValueError as error:  # no pressure and no steps placed by hand, or steps fastEIT cannot use
                breaths = _phase_breaths(recording, phase)
                results.append(result | {"status": "needs_steps", "message": str(error), "breaths_csv": breaths})
                continue
            features = None
        try:  # a phase fastEIT cannot analyse (e.g. without breaths) fails alone, with the words of fastEIT
            if features:
                features = tidal_features(recording, phase=segment)
            else:
                features = peep_trial_features(trial, _ri_config(ri_levels))
            phase_tables = recording_tables(features, phase=phase["name"])
        except ValueError as error:
            results.append(result | {"status": "failed", "message": str(error)})
            continue
        summary = phase_tables["recordings"].iloc[0]
        result["n_breaths"], result["n_used"] = int(summary["n_breaths"]), int(summary["n_used"])
        result["shares"] = _shares(features, phase["type"])
        if phase["type"] == "tidal":
            result["summary"] = _summary(features)
        tables[phase["name"]] = _as_csv(phase_tables)
        results.append(result)
    # The tidal image inside the lung mask, as fastEIT draws it in plot_breaths.
    tidal_image = np.where(recording.lung_mask, recording.tiv_map, np.nan)
    image = {
        "tiv_map": [json_values(row) for row in tidal_image],
        "regions": {name: recording.roi_masks[name].astype(int).tolist() for name in REVIEW_REGIONS},
    }
    return {
        "fasteit_version": FASTEIT_VERSION,
        "phases": results,
        "tables": tables,
        "signal": json_values(recording.detection_signal),
        "pressure_channel": recording.pressure_channel,  # the curve fastEIT read PEEP and plateau on, or None
        "image": image,
        "breath_maps": _breath_maps(recording, [p for p in results if p["status"] in ("done", "needs_steps")]),
    }


def _breath_maps(recording, phases):
    """The TIV image of each breath of the phases shown on the review page (fastEIT's breath_tiv_map: the same
    definition as tiv_map, which is their mean over the valid breaths), to see whether that breath is an artefact.

    Only the pixels of the lung mask are kept, row by row (about 300 KB for 10 minutes): {"pixels": [their index in
    the 32 x 32 image], "maps": {breath id: [one value per pixel]}}.
    """
    lung = np.flatnonzero(recording.lung_mask)
    breaths = recording.breaths
    inside = np.zeros(len(breaths), dtype=bool)
    for phase in phases:  # the breaths inside a phase, as _phase_breaths
        inside |= (breaths.start_time >= phase["start"]).to_numpy() & (breaths.end_time <= phase["end"]).to_numpy()
    maps = {}
    for breath_id in breaths.breath_id[inside]:
        maps[str(int(breath_id))] = json_values(breath_tiv_map(recording, int(breath_id)).ravel()[lung])
    return {"pixels": lung.tolist(), "maps": maps}


def _phase_breaths(recording, phase):
    """The breaths of the preprocessing inside a phase (start and end within it), as fastEIT's write_csv writes its
    breaths table: the same columns, without the frame numbers (left out of the export too)."""
    breaths = recording.breaths
    inside = breaths[(breaths.start_time >= phase["start"]) & (breaths.end_time <= phase["end"])]
    return _as_csv({"breaths": inside.drop(columns=BREATH_COLUMNS_LEFT_OUT, errors="ignore")})["breaths"]


def _summary(features):
    """The summary of fastEIT for a tidal phase (TidalFeatures.summary): for each index and region ("global" for the
    whole lung) the median and the quartiles over the breaths used, and how many have a value. The exported tables do
    not have it (they are breath by breath): the Results page shows it."""
    table = features.summary
    rows = zip(
        table["feature"],
        table["region"],
        json_values(table["median"]),
        json_values(table["q1"]),
        json_values(table["q3"]),
        table["n_breaths"],
        strict=True,
    )
    return [
        {"feature": feature, "region": region, "median": median, "q1": q1, "q3": q3, "n_breaths": int(n)}
        for feature, region, median, q1, q3, n in rows
    ]


def _shares(features, kind):
    """The share (0-1) of the tidal ventilation of each region of REVIEW_REGIONS, as fastEIT computes it.

    A tidal phase: the median over its breaths used (TidalFeatures.summary). A PEEP trial: the one of each step
    (PeepTrialFeatures.step_regions), by step number as text: {"0": {region: share}, "1": ...}.
    """
    if kind == "tidal":
        rows = features.summary[(features.summary.feature == "share") & features.summary.region.isin(REVIEW_REGIONS)]
        return dict(zip(rows.region, json_values(rows["median"]), strict=True))
    rows = features.step_regions[features.step_regions.region.isin(REVIEW_REGIONS)]
    shares = {}
    for step, region, share in zip(rows.step, rows.region, json_values(rows.share), strict=True):
        shares.setdefault(str(int(step)), {})[region] = share
    return shares


def _ri_config(ri_levels):
    """The two levels of the R/I for fastEIT (0.7.0a6: they are the study's, fastEIT no longer chooses them), the
    higher one first whatever the order typed in the settings of the study. Without them, no R/I."""
    if not ri_levels:
        return AnalysisConfig()
    if len(ri_levels) != 2:
        raise ValueError('The R/I needs two PEEP levels in the settings of the study: "ri_levels": [14, 4].')
    high, low = sorted(ri_levels, reverse=True)
    return AnalysisConfig(ri_peep_high=high, ri_peep_low=low)


def _step(step):
    """A PEEP step placed by hand, as fastEIT wants it: a peep_step segment with its known values."""
    known = {name: step[name] for name in STEP_PARAMETERS if step.get(name) is not None}
    return Segment(step["start"], step["end"], "peep_step", parameters=known)


def combine_csv(analyses):
    """Several analyses (phases, recordings) as one set of tables, with fastEIT's combine_tables: a table missing in an
    analysis (steps of a tidal phase) is skipped, a column missing in one is empty.

    Args:
        analyses: [{table name: CSV text as write_csv writes it}], one per analysis.

    Returns:
        {table name: CSV text}, as write_csv writes it.

    Raises:
        ValueError: as combine_tables (no analysis, or two with the same patient_id, label and phase).
    """
    # Every cell as text, only an empty cell missing: a patient "007" stays "007", a label "NA" stays "NA".
    frames = [
        {
            name: pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, na_values=[""])
            for name, text in tables.items()
        }
        for tables in analyses
    ]
    return _as_csv(combine_tables(frames))


def _as_csv(tables):
    """The tables as the CSV text that write_csv writes (booleans 1 / 0, a missing value an empty cell)."""
    with tempfile.TemporaryDirectory() as folder:
        return {name: path.read_text() for name, path in write_csv(tables, folder).items()}
