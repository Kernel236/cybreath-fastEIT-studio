"""The data of the review and results pages, read from what Process saved.

The breaths, the steps and the log of each phase come from the tables fastEIT wrote (the same CSV of the export: what
the user reviews is what goes out); the signal of the breaths, the tidal image and the shares of the regions from
Analysis.review. Nothing is computed here: the values are those of fastEIT, read from the CSV and named for the page.
"""

import csv
import io

# The halves of the lung in the tables of fastEIT (columns share__ventral, ...).
HALVES = ["ventral", "dorsal", "right", "left"]
# Where fastEIT read the PEEP and the plateau of a breath (columns of its table breaths, fastEIT 0.7.0a5): shown on the
# review page, never exported (cybreath.export).
READINGS = ["peep_from", "peep_to", "plateau_from", "plateau_to"]
# The results of a PEEP trial, in the row of its phase in the table recordings of fastEIT (the columns name__global).
TRIAL_RESULTS = [
    "crossing_peep",
    "best_peep_compliance",
    "best_peep_compliance_ml",
    "ri",
    "ri_peep_high",
    "ri_peep_low",
    "recruited_volume_ml",
]
# The indices of a step the Results page shows, as fastEIT names them in its table steps.
STEP_INDICES = [
    "compliance",
    "compliance_ml",
    "compliance_pct_of_best",
    "compliance_ml_pct_of_best",
    "collapse",
    "overdistension",
    "d_eeli_tiv_vs_previous",
]


def review_data(analysis, signal=True):
    """Everything the review and results pages show, as plain data for JSON.

    Args:
        analysis: The Analysis of a recording.
        signal: False for the Results page: without the signal of the breaths and the tidal image (hundreds of KB).

    Returns:
        {"fasteit_version", "signal" (one value per image, or None for an analysis made before the review page),
        "image" (or None), "phases": [the phase as Process saved it, with "breaths", "steps", "log", "summary" (a
        tidal phase: fastEIT's medians and quartiles, None before lesson 10b) and "results" (a PEEP trial: its row of
        the table recordings, see TRIAL_RESULTS)]}. A phase fastEIT could not analyse ("needs_steps", "failed") has no
        tables: no steps or log, only its message; a trial that needs its steps still has its breaths (those of the
        preprocessing, saved by Process as breaths_csv).
    """
    tables = {}
    for table in analysis.tables.all():
        tables.setdefault(table.phase, {})[table.name] = table.content
    phases = []
    for phase in analysis.review["phases"]:
        saved = tables.get(phase["name"], {})
        breaths = saved.get("breaths") or phase.get("breaths_csv")
        phases.append(
            {
                **{key: value for key, value in phase.items() if key != "breaths_csv"},
                "shares": phase.get("shares"),
                "summary": phase.get("summary"),
                "results": _trial_results(saved.get("recordings")) if phase["type"] == "peep_trial" else None,
                "breaths": [_breath(row) for row in _rows(breaths)],
                "steps": [_step(row) for row in _rows(saved.get("steps"))],
                "log": [
                    {"layer": row["layer"], "level": row["level"], "message": row["message"]}
                    for row in _rows(saved.get("log"))
                ],
            }
        )
    return {
        "fasteit_version": analysis.fasteit_version,
        "signal": analysis.review.get("signal") if signal else None,
        # The curve fastEIT read PEEP and plateau on (fastEIT 0.7.0a5): the Review draws the readings on its row.
        "pressure_channel": analysis.review.get("pressure_channel"),
        "image": analysis.review.get("image") if signal else None,
        "phases": phases,
    }


def _trial_results(text):
    """The results of a PEEP trial from the row of its phase in the table recordings; None without the table."""
    rows = _rows(text)
    if not rows:
        return None
    return {name: _number(rows[0].get(f"{name}__global")) for name in TRIAL_RESULTS}


def breath_mark(row):
    """The mark of a breath, with the rule of fastEIT's figure (plot_breaths), in this order: excluded (grey cross),
    flagged by a quality check (orange triangle), used for the indices (filled blue circle), else valid but not used
    (empty blue circle)."""
    if row["excluded"] == "1":
        return "excluded"
    if row["is_valid"] == "0":
        return "flagged"
    if row.get("used") == "1":  # no "used" column: a trial without steps, nothing used
        return "used"
    return "valid"


def _rows(text):
    """The rows of a CSV of fastEIT as dictionaries of text; none for a table that is not there."""
    return list(csv.DictReader(io.StringIO(text))) if text else []


def _number(text):
    """A number of the CSV, rounded as the other numbers sent to the pages; an empty cell (missing) is None."""
    return round(float(text), 3) if text else None


def _time(text):
    """A time of the CSV in seconds, exactly as fastEIT wrote it: never rounded. The steps placed by hand are snapped
    to these times and fastEIT keeps a breath in a step only if it is inside it (a Dräger time is a fraction of a
    day: 63.96 s is 63.959999999999994, which rounded would start after its own breath)."""
    return float(text) if text else None


def _whole(text):
    """A whole number of the CSV ("2", or "2.0" in a column with missing values); an empty cell is None."""
    return int(float(text)) if text else None


def _breath(row):
    return {
        "id": _whole(row["breath_id"]),
        "start": _time(row["start_time"]),
        "peak": _time(row["peak_time"]),
        "end": _time(row["end_time"]),
        "mark": breath_mark(row),
        "flags": [
            name.removeprefix("flag_").replace("_", " ")
            for name, value in row.items()
            if name.startswith("flag_") and value == "1"
        ],
        "exclusion": row.get("exclusion_label") or None,
        "peep": _number(row.get("peep")),
        "plateau": _number(row.get("plateau")),
        "driving_pressure": _number(row.get("driving_pressure")),
        # Where fastEIT read them on the pressure curve, in seconds (the median of the samples in [from, to)).
        **{name: _time(row.get(name)) for name in READINGS},
        "tidal_volume": _number(row.get("tidal_volume")),
        # The Vt fastEIT used (typed, measured on a curve or by the ventilator) and where it comes from.
        "tidal_volume_used": _number(row.get("tidal_volume_used")),
        "tidal_volume_source": row.get("tidal_volume_source") or None,
        "tiv": _number(row.get("tiv")),
        "eeli": _number(row.get("eeli")),
        "step": _whole(row.get("peep_step")),  # PEEP trial only
        "peep_set": _number(row.get("peep_set")),
        "share": {half: _number(row.get(f"share__{half}")) for half in HALVES},
    }


def _step(row):
    return {
        "step": _whole(row["step"]),
        "peep_set": _number(row["peep_set"]),
        "peep": _number(row["peep"]),  # the PEEP of the step: measured, or typed with a step placed by hand
        "peep_measured": _number(row.get("peep_measured")),  # on the pressure curve (fastEIT 0.7.0a3)
        "start": _time(row["start_time"]),
        "end": _time(row["end_time"]),
        "n_breaths": _whole(row["n_breaths"]),
        "n_analysed": _whole(row["n_analysed"]),
        "enough": row["enough"] == "1",
        "driving_pressure": _number(row["driving_pressure"]),
        # Where fastEIT took the ΔP: "typed", "breaths" (the curve) or "hold"; and from how many breaths.
        "driving_pressure_source": row.get("driving_pressure_source") or None,
        "n_driving_pressure": _whole(row.get("n_driving_pressure")),
        "driving_pressure_measured": _number(row.get("driving_pressure_measured")),  # the curve's, even if typed wins
        "tidal_volume": _number(row["tidal_volume"]),
        **{name: _number(row.get(name)) for name in STEP_INDICES},
        "share": {half: _number(row.get(f"share__{half}")) for half in HALVES},
    }
