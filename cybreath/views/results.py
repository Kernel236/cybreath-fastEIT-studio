"""The Results page: the numbers of fastEIT, the tables to export, Approve and Withdraw, the zip of one recording."""

import csv
import io

from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from ..export import CHANGE_IT, export_tables, unsafe_keys
from ..fasteit_bridge import (
    FASTEIT_DOCS,
)
from ..models import Analysis, Recording
from ..review import review_data
from .common import analysable_recordings, page_context
from .export import export_view, zip_response


def results_page(request, pk):
    """The page "Results": what fastEIT found for each phase, the tables to export, Approve and Withdraw.

    Only for a recording processed with the segments of today ("To review") or approved: before Process it sends to
    the Segment page, while it is processed to the Review (which follows the work). The tables to export are drawn
    here, by the template; the charts come from recording_results, as JSON.
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = Analysis.objects.filter(recording=recording).first()
    if analysis is None or recording.status in (Recording.Status.TO_SEGMENT, Recording.Status.TO_PROCESS):
        messages.info(request, "Process the recording first: then its results.")
        return redirect("cybreath:segment", pk=recording.pk)
    if recording.status == Recording.Status.PROCESSING:
        messages.info(request, "It is being processed: the results come when the work is over.")
        return redirect("cybreath:review", pk=recording.pk)
    context = page_context(request, recording, "results")
    context["page_data"]["urls"]["data"] = reverse("cybreath:results_data", args=[recording.pk])
    context["page_data"]["docs"] = f"{FASTEIT_DOCS}features/"  # where fastEIT defines its indices
    context["fasteit_docs"] = FASTEIT_DOCS
    context["analysis"] = analysis
    context["approval_problem"] = recording.approval_problem()
    context["tables"] = export_view(export_tables(analysis))
    context["warnings"] = log_warnings(analysis)
    return render(request, "cybreath/results.html", context)


def log_warnings(analysis):
    """The warnings of fastEIT in the log of every phase, once each (the preprocessing is in every phase)."""
    seen = []
    for table in analysis.tables.filter(name="log"):
        for row in csv.DictReader(io.StringIO(table.content)):
            if row["level"] == "warning" and row["message"] not in seen:
                seen.append(row["message"])
    return seen


def recording_results(request, pk):
    """The data of the Results page, as JSON: review_data without the signal and the image."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = get_object_or_404(Analysis, recording=recording)
    return JsonResponse(review_data(analysis, signal=False))


@require_POST
def approve_recording(request, pk):
    """Approve, on the Results page: a form, then back to the page with a message (Post / Redirect / Get). Any member.
    Only a recording "To review" is approved (Recording.approve)."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    try:
        seen = parse_datetime(request.POST.get("processed_at", ""))  # the ticket: the analysis the page showed
    except ValueError:  # well written but impossible (30 February): no analysis has it
        seen = None
    problem = recording.approval_problem()
    if problem:
        messages.error(request, f"Not approved: {problem[0].lower()}{problem[1:]}")
    elif recording.approve(request.user, seen):
        messages.success(request, "Approved: these are now the results of the study.")
    elif recording.status == Recording.Status.TO_REVIEW:
        messages.error(request, "Not approved: the results changed since this page was opened (reload the page).")
    else:
        messages.error(request, "Not approved: the recording is not to review any more (reload the page).")
    return redirect("cybreath:results", pk=recording.pk)


@require_POST
def withdraw_approval(request, pk):
    """Withdraw the approval: the recording is to review again. Any member."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if recording.status == Recording.Status.APPROVED:
        recording.withdraw_approval()
        recording.save(update_fields=["status"])
        messages.info(request, "Approval withdrawn: the recording is to review again.")
    return redirect("cybreath:results", pk=recording.pk)


@require_GET
def results_download(request, pk):
    """The button "Download the tables (zip)" of the Results page: the tables of this recording and a README.txt,
    approved or not (the README says so). Nothing to download before Process, or if fastEIT analysed no phase."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    analysis = get_object_or_404(Analysis, recording=recording)
    unsafe = unsafe_keys(analysis)  # the same check as the export of the table
    if unsafe:
        what, value, problem = unsafe[0]
        messages.error(request, f'Not downloaded: the {what} "{value}" {problem}. {CHANGE_IT}')
        return redirect("cybreath:results", pk=recording.pk)
    tables = export_tables(analysis)
    if not tables:
        raise Http404("fastEIT analysed no phase of this recording.")
    return zip_response([recording], tables)
