"""The data of the review page, read from what Process saved.

The breaths, the steps and the log of each phase come from the tables fastEIT wrote (the same CSV of the export: what
the user reviews is what goes out); the signal of the breaths, the tidal image and the shares of the regions from
Analysis.review. Nothing is computed here: the values are those of fastEIT, read from the CSV and named for the page.
"""

import csv
import io

# The halves of the lung in the tables of fastEIT (columns share__ventral, ...).
HALVES = ["ventral", "dorsal", "right", "left"]


def review_data(analysis):
    """Everything the review page shows, as plain data for JSON.

    Returns:
        {"fasteit_version", "signal" (one value per image, or None for an analysis made before the review page),
        "image" (or None), "phases": [the phase as Process saved it, with "breaths", "steps" and "log"]}. A phase
        fastEIT could not analyse ("needs_steps", "failed") has no tables: no steps or log, only its message; a trial
        that needs its steps still has its breaths (those of the preprocessing, saved by Process as breaths_csv).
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
        "signal": analysis.review.get("signal"),
        "image": analysis.review.get("image"),
        "phases": phases,
    }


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
        "tidal_volume": _number(row.get("tidal_volume")),
        "step": _whole(row.get("peep_step")),  # PEEP trial only
        "peep_set": _number(row.get("peep_set")),
        "share": {half: _number(row.get(f"share__{half}")) for half in HALVES},
    }


def _step(row):
    return {
        "step": _whole(row["step"]),
        "peep_set": _number(row["peep_set"]),
        "peep": _number(row["peep"]),
        "start": _time(row["start_time"]),
        "end": _time(row["end_time"]),
        "n_breaths": _whole(row["n_breaths"]),
        "n_analysed": _whole(row["n_analysed"]),
        "enough": row["enough"] == "1",
        "driving_pressure": _number(row["driving_pressure"]),
        "tidal_volume": _number(row["tidal_volume"]),
    }
