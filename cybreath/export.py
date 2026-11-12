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

from .fasteit_bridge import combine_csv

EXPORTED = ["recordings", "breaths", "steps"]
QUALITY = {"excluded", "exclusion_label", "is_valid", "used"}  # and every flag_* column


def export_tables(analysis):
    """The tables to export of an analysis: {name: CSV text}, in the order of EXPORTED, without the tables no phase
    has; empty if fastEIT analysed no phase."""
    by_phase = {}
    for table in analysis.tables.filter(name__in=EXPORTED):
        by_phase.setdefault(table.phase, {})[table.name] = table.content
    analyses = []
    for phase in analysis.review["phases"]:  # in the order of the phases
        tables = by_phase.get(phase["name"])
        if tables:
            analyses.append(tables | {"breaths": _used_breaths(tables["breaths"])})
    if not analyses:
        return {}
    combined = combine_csv(analyses)
    return {name: combined[name] for name in EXPORTED if name in combined}


def _used_breaths(text):
    """The rows of the breaths used, without the columns of quality."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    used = header.index("used")
    keep = [i for i, name in enumerate(header) if name not in QUALITY and not name.startswith("flag_")]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([header[i] for i in keep])
    writer.writerows([row[i] for i in keep] for row in reader if row[used] == "1")
    return out.getvalue()
