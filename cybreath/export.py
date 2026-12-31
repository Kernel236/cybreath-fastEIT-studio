"""What the export of a recording contains: the rule decided by Riccardo on 2026-11-12, in one place.

The Results page shows these tables (the tab "Tables to export") and the downloads write them (lesson 11):

- three tables at most: recordings (one row per phase), breaths, steps (PEEP trials only); not settings and log,
  which stay in the app;
- in breaths only the breaths used for the indices (used = 1), without the columns of quality, which would all say
  the same thing; the breaths not used, and why, are on the Review page;
- the phases of the recording together, with fastEIT's combine_tables (cybreath.fasteit_bridge.combine_csv).

The tables are those fastEIT wrote at Process (ResultTable): only rows and columns are left out, nothing is computed.
"""

import csv
import io
import zipfile
from collections import Counter
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.utils.text import get_valid_filename

from .fasteit_bridge import FASTEIT_DOI, combine_csv, docs_url
from .models import Recording, unsafe_cell
from .review import READINGS

EXPORTED = ["recordings", "breaths", "steps"]
QUALITY = ["excluded", "exclusion_label", "is_valid", "used"]  # and every flag_* column; and where PEEP and plateau
# were read (review.READINGS): they check the method on the review page, the statistics does not need them
KEYS = "The rows of the export are told apart by patient, label and phase."


def export_tables(analysis):
    """The tables to export of an analysis: {name: CSV text}, in the order of EXPORTED, without the tables no phase
    has; empty if fastEIT analysed no phase."""
    return combined_tables([analysis])


def combined_tables(analyses):
    """The tables to export of several analyses as one set (fastEIT's combine_tables): every phase of every analysis
    is a row of recordings; {name: CSV text}, empty if fastEIT analysed no phase."""
    phases = [tables for analysis in analyses for tables in _phase_tables(analysis)]
    if not phases:
        return {}
    combined = combine_csv(phases)
    return {name: combined[name] for name in EXPORTED if name in combined}


def _phase_tables(analysis):
    """The tables of each phase fastEIT analysed, in the order of the phases, with only the breaths used."""
    by_phase = {}
    for table in analysis.tables.filter(name__in=EXPORTED):
        by_phase.setdefault(table.phase, {})[table.name] = table.content
    return [
        tables | {"breaths": _used_breaths(tables["breaths"])}
        for phase in analysis.review["phases"]
        if (tables := by_phase.get(phase["name"]))
    ]


def _used_breaths(text):
    """The rows of the breaths used, without the columns of quality."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    used = header.index("used")
    keep = [i for i, name in enumerate(header) if name not in QUALITY + READINGS and not name.startswith("flag_")]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([header[i] for i in keep])
    writer.writerows([row[i] for i in keep] for row in reader if row[used] == "1")
    return out.getvalue()


# The keys of the rows, as the tables name them and as the pages do.
# The tables checked are those Process saved: a key changed counts once the recording is processed and approved
# again.
CHANGE_IT = "Change it, then Process and approve the recording again."
KEY_COLUMNS = {"patient_id": "patient code", "label": "label", "phase": "phase"}


def unsafe_keys(analysis):
    """The keys of the tables Process saved that a spreadsheet would read as a formula, or split (models.unsafe_cell):
    [(what, value, problem)], each once. The tables as saved, not the information of today: they are what the export
    writes. Written before the rule of the forms (not_a_formula), or by an older version."""
    found = []
    for table in analysis.tables.filter(name="recordings"):
        for row in csv.DictReader(io.StringIO(table.content)):
            for column, what in KEY_COLUMNS.items():
                value = row.get(column) or ""
                if (problem := unsafe_cell(value)) and (what, value, problem) not in found:
                    found.append((what, value, problem))
    return found


# ---------------------------------------------------------------------------------------------------------------
# The export of several recordings (lesson 11): checked first, then one zip with a README.


@dataclass
class Selection:
    """What an export of the recordings ticked in a table would contain.

    included: the approved recordings, in the order given; left_out: [(recording, its state)] for the others;
    problems: [(message, [recordings])] that block the export; versions: {fastEIT version: how many recordings}.
    """

    included: list
    left_out: list
    problems: list
    versions: dict

    @property
    def n_phases(self):
        return sum(len(recording.analysis.review["phases"]) for recording in self.included)


def check_selection(recordings):
    """Only approved recordings go in. A recording without patient or label, or two with the same patient, label and
    phase, block: fastEIT's combine_tables tells the rows apart by these keys."""
    included, left_out = [], []
    for recording in recordings:
        approved = recording.status == Recording.Status.APPROVED
        if approved and hasattr(recording, "analysis"):
            included.append(recording)
        else:  # an approved recording without analysis: only the demo data could have one
            left_out.append((recording, "No analysis" if approved else recording.get_status_display()))

    problems = []
    same_keys = {}  # (patient, label, the recordings) -> the phases they share
    by_key = {}
    for recording in included:
        for what, value, problem in unsafe_keys(recording.analysis):
            problems.append((f'{recording.filename}: the {what} "{value}" {problem}. {CHANGE_IT}', [recording]))
        if recording.patient is None:
            problems.append((f"{recording.filename}: no patient. {KEYS}", [recording]))
        elif not recording.label:
            problems.append((f"{recording.patient.code}: no label. {KEYS}", [recording]))
        else:
            for phase in recording.analysis.review["phases"]:
                by_key.setdefault((recording.patient.code, recording.label, phase["name"]), []).append(recording)
    for (code, label, phase), group in by_key.items():
        if len(group) > 1:
            same_keys.setdefault((code, label, tuple(group)), []).append(phase)
    for (code, label, group), phases in same_keys.items():
        count = "two" if len(group) == 2 else str(len(group))
        names = ", ".join(f'"{phase}"' for phase in phases)
        what = f"phase {names}" if len(phases) == 1 else f"phases {names}"
        problems.append(
            (f"{code} · {label}: {count} recordings with the same patient, label and {what}: give one another label.",
             list(group))
        )  # fmt: skip

    versions = dict(sorted(Counter(recording.analysis.fasteit_version for recording in included).items()))
    return Selection(included, left_out, problems, versions)


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def readme_text(recordings, now):
    """README.txt of an export: what the files are, the versions, how to cite fastEIT and the date; never the name
    of a person."""
    n_phases = sum(len(recording.analysis.review["phases"]) for recording in recordings)
    studies = sorted({recording.study.name if recording.study else "Unassigned" for recording in recordings})
    versions = Counter(recording.analysis.fasteit_version for recording in recordings)
    analysed = ", ".join(f"{version} ({_plural(n, 'recording')})" for version, n in sorted(versions.items()))
    docs = " and ".join(sorted({f"{docs_url(version)}export/" for version in versions}))
    states = sorted({r.get_status_display() for r in recordings if r.status != Recording.Status.APPROVED})
    approval = f"Not approved: {', '.join(states)}." if states else "Approved recordings only."
    lines = [
        f"CyBreath - fastEIT Studio: the tables of {_plural(len(recordings), 'recording')} "
        f"({_plural(n_phases, 'phase')})",
        f"Study: {studies[0]}" if len(studies) == 1 else f"Studies: {', '.join(studies)}",
        f"Exported on {now:%Y-%m-%d} at {now:%H:%M}",
        f"Analysed with fastEIT {analysed}; app cybreath-fasteit-studio {settings.APP_VERSION}",
        f"Cite fastEIT with its version and https://doi.org/{FASTEIT_DOI}",
        "",
        "recordings.csv  one row per recording and phase: patient_id, label and phase tell the rows apart",
        "breaths.csv     one row per breath fastEIT used for the medians (flagged and excluded breaths are left out)",
        "steps.csv       one row per PEEP step of every PEEP trial (no file without a trial)",
        "                The regions are columns: index__region, e.g. compliance__dorsal, collapse__ventral.",
        "",
        "An empty cell has no value (for example no pressure, no tidal volume): the reason is in the Log of the",
        f"recording, in the app. What each column means: {docs}",
        "",
        f"{approval} Research use only.",
    ]
    return "\n".join(lines) + "\n"


def zip_name(recordings, today):
    """One recording: patient and label; recordings of one study: the study; else "recordings". Then the date."""
    if len(recordings) == 1:
        recording = recordings[0]
        patient = recording.patient.code if recording.patient else ""
        stem = "_".join(part for part in (patient, recording.label) if part) if patient else f"recording-{recording.pk}"
    else:
        studies = {recording.study_id for recording in recordings}
        stem = recordings[0].study.name if len(studies) == 1 and None not in studies else "recordings"
    try:
        stem = get_valid_filename(stem)  # letters, digits, - _ . only: safe on every system
    except SuspiciousFileOperation:  # a name made only of other characters
        stem = "recordings"
    return f"{stem}_{today.isoformat()}.zip"


def zip_bytes(tables, readme):
    """The zip of an export, made in memory: one CSV per table, then README.txt."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in tables.items():
            archive.writestr(f"{name}.csv", text)
        archive.writestr("README.txt", readme)
    return buffer.getvalue()
