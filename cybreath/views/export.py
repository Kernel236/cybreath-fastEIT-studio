"""The export of the ticked recordings: the summary, then the zip."""

import csv
import io

from django.contrib import messages
from django.db.models import F
from django.http import FileResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..export import check_selection, combined_tables, readme_text, zip_bytes, zip_name
from .common import TABLE_ORDER, back_to_table, ticked


def export_view(tables, limit=None):
    """The tables to export ({name: CSV text}) as the template cybreath/export_preview.html draws them: [{"name",
    "header", "rows" (the first `limit`, each a list of (value, column)), "n_rows", "more" (rows not shown), "empty"
    (how many empty cells in each column that has some, counted on every row)}]."""
    views = []
    for name, text in tables.items():
        header, *rows = csv.reader(io.StringIO(text))
        empty = {column: sum(row[i] == "" for row in rows) for i, column in enumerate(header)}
        shown = rows[:limit]
        views.append(
            {
                "name": name,
                "header": header,
                "rows": [list(zip(row, header, strict=True)) for row in shown],
                "n_rows": len(rows),
                "more": len(rows) - len(shown),
                "empty": {column: n for column, n in empty.items() if n},
            }
        )
    return views


CHANGED = "The recordings changed since the summary: check the export again."


@require_POST
def export_summary(request):
    """ "Export selected" in a table: what the export of the ticked recordings contains, what stays out and why, what
    blocks it, and a preview of the files; its form posts the recordings shown to export_download."""
    back = back_to_table(request)
    chosen = ticked(request)
    if not chosen.exists():
        messages.warning(request, "Tick the recordings to export first.")
        return redirect(back)
    return render(request, "cybreath/export_summary.html", export_context(chosen, back))


@require_POST
def export_download(request):
    """The zip of the recordings shown by the summary: checked again, as they may have changed since."""
    context = export_context(ticked(request), back_to_table(request))
    # The summary posts only the recordings it showed in the export: one fewer (no longer approved, deleted, not
    # visible) means the zip would differ from what the user saw.
    if len(context["selection"].included) != len(request.POST.getlist("recording")):
        context["selection"].problems.insert(0, (CHANGED, []))
        context["blocked"] = True
    if context["blocked"]:
        return render(request, "cybreath/export_summary.html", context, status=409)
    return zip_response(context["selection"].included, context["files"])


def export_context(chosen, back):
    """The export of these recordings (cybreath.export), as the summary page shows it."""
    ordered = chosen.select_related("patient", "study", "analysis").order_by(
        F("study__name").asc(nulls_last=True), *TABLE_ORDER
    )
    selection = check_selection(list(ordered))
    files = {}
    if selection.included and not selection.problems:
        try:
            files = combined_tables([recording.analysis for recording in selection.included])
        except ValueError as error:  # combine_tables of fastEIT refused the keys of the saved tables
            selection.problems.append((str(error), []))
    included = selection.included
    studies = sorted({recording.study.name if recording.study else "Unassigned" for recording in included})
    return {
        "selection": selection,
        "files": files,
        "blocked": not files,  # nothing approved, a problem, or no tables (the demo analyses)
        "tables": export_view(files, limit=100),
        "readme": readme_text(included, timezone.localtime()) if included else "",
        "zip_name": zip_name(included, timezone.localdate()) if included else "",
        "studies": studies,
        "back": back,
    }


def zip_response(recordings, tables):
    """A zip as a download: FileResponse writes Content-Disposition, so the browser saves it with this name."""
    content = zip_bytes(tables, readme_text(recordings, timezone.localtime()))
    name = zip_name(recordings, timezone.localdate())
    return FileResponse(io.BytesIO(content), as_attachment=True, filename=name, content_type="application/zip")
