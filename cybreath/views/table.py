"""The table of the recordings (Recordings): the studies, the filters, the rows changed in place with HTMX, and
the actions on the ticked recordings (Delete, Move, Process)."""

from collections import Counter

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import pluralize
from django.views.decorators.http import require_POST

from ..fasteit_bridge import (
    missing_inputs,
)
from ..forms import (
    PHASE_TYPES,
    RowInfoForm,
    TidalVolumeForm,
)
from ..models import Analysis, Recording, Segment, Study, unfinished_phase
from .common import TABLE_ORDER, back_to_table, step_url, ticked
from .process import queue_work


def home(request):
    """All the recordings of the user, of every study and unassigned: the first page after the login.

    The recordings are the centre of the app; a study is a way to group them and to share them with its members.
    Someone working alone, without studies, sees the same page with every file unassigned.
    """
    recordings = Recording.objects.visible_to(request.user).select_related("patient", "study")
    ordered = recordings.prefetch_related("segments").order_by(F("study__name").asc(nulls_last=True), *TABLE_ORDER)
    return table_page(request, ordered, {"all_recordings": True})


def study(request, pk):
    """One study: the column of the studies and the table of its recordings."""
    # visible_to first: the study of someone else is "not found" (404), even with its id in the address bar.
    selected = get_object_or_404(Study.objects.visible_to(request.user), pk=pk)
    recordings = selected.recordings.select_related("patient").prefetch_related("segments")
    return table_page(request, recordings.order_by(*TABLE_ORDER), {"selected": selected})


def unassigned(request):
    """The files not assigned to a study: those the user uploaded (every one for the administrator)."""
    recordings = Recording.objects.visible_to(request.user).filter(study=None).prefetch_related("segments")
    return table_page(request, recordings.order_by(*TABLE_ORDER), {"unassigned": True})


def table_page(request, recordings, context):
    """A table of recordings, filtered by ?q= (patient, label, file name, notes) and ?state=. A request of HTMX (the
    header HX-Request) gets only the rows: the piece "recordings" of the template (a partial, Django 6)."""
    query = request.GET.get("q", "").strip()
    state = request.GET.get("state", "")
    if state not in Recording.Status.values:
        state = ""  # a state that does not exist filters nothing
    total = recordings.count()
    # A recording of this table being processed, whatever the filter: the table asks for itself every 5 seconds.
    processing = any(r.is_being_processed() for r in recordings.filter(status=Recording.Status.PROCESSING))
    if query:
        recordings = recordings.filter(
            Q(patient__code__icontains=query)
            | Q(label__icontains=query)
            | Q(filename__icontains=query)
            | Q(notes__icontains=query)
        )
    # How many recordings of each state the search finds: the numbers on the filters of the state.
    found = dict(recordings.order_by().values_list("status").annotate(n=Count("pk")))
    if state:
        recordings = recordings.filter(status=state)
    context |= {
        "recordings": table_rows(recordings),
        "total": total,
        "filters": {"q": query, "state": state},
        "state_counts": [(value, name, found.get(value, 0)) for value, name in Recording.Status.choices],
        "n_found": sum(found.values()),
        "processing": processing,
        "htmx": bool(request.headers.get("HX-Request")),
        "move_studies": Study.objects.visible_to(request.user)
        .exclude(pk=getattr(context.get("selected"), "pk", None))
        .order_by("name"),
    }
    # The table of now, with its filters: the "Back" of the other pages comes back here (last_table), and "Next"
    # follows its rows in this order (neighbours).
    request.session["table"] = request.get_full_path()
    request.session["table_ids"] = [recording.pk for recording in context["recordings"]]
    if request.headers.get("HX-Request"):
        return render(request, "cybreath/studies.html#recordings", context)
    return render(request, "cybreath/studies.html", study_column(request.user) | context)


def study_column(user):
    """The left column: the studies of the user, each with its counts, and the number of unassigned files."""
    approved = Q(recordings__status=Recording.Status.APPROVED)
    # pk__in and not visible_to(user).annotate(...): for a member, visible_to joins the memberships and keeps only
    # the user's one, and Count("memberships") would count on that same join, always 1 person.
    visible = Study.objects.visible_to(user).values("pk")
    studies = list(
        Study.objects.filter(pk__in=visible).annotate(
            n_patients=Count("patients", distinct=True),
            n_recordings=Count("recordings", distinct=True),
            n_members=Count("memberships", distinct=True),
            n_approved=Count("recordings", filter=approved, distinct=True),
        )
    )
    # The missing inputs come from the signals of each recording, so they are counted here and not by the database.
    by_id = {s.pk: s for s in studies}
    for s in studies:
        s.n_missing, s.missing = 0, Counter()
    to_do = Recording.objects.filter(study__in=studies).exclude(status=Recording.Status.APPROVED)
    for recording in to_do:
        missing = missing_inputs(recording)
        if missing:
            by_id[recording.study_id].n_missing += 1
            by_id[recording.study_id].missing.update(missing)
    for s in studies:
        s.n_to_do = s.n_recordings - s.n_approved - s.n_missing
        # A list of (input, count), the most frequent first. Not the Counter itself: in a template
        # s.missing.items is first tried as s.missing["items"], and a Counter answers 0 for a missing key.
        s.missing = s.missing.most_common()

    visible = Recording.objects.visible_to(user)
    return {"studies": studies, "n_all": visible.count(), "n_unassigned": visible.filter(study=None).count()}


def phase_text(segment):
    """A phase as the table shows it: its name for the export and its type, e.g. "trial (PEEP trial)"."""
    kind = PHASE_TYPES.get(segment.label, segment.label)
    return f"{segment.phase_name} ({kind})" if segment.phase_name and segment.phase_name != segment.label else kind


def table_rows(recordings):
    """The recordings of a table, each with its phases (marked in Segment), its missing inputs, the page to open it
    at (step_url) and, for one to review, what stops its approval (blocked: "needs steps", "phase not analysed")."""
    table = list(recordings)
    # What stops the approval of the recordings to review, from the phases of their analyses: one query for the
    # whole table, and only the phases (never the signal or the images of the review).
    to_review = [r.pk for r in table if r.status == Recording.Status.TO_REVIEW]
    analysed = Analysis.objects.filter(recording__in=to_review)
    analysed_phases = dict(analysed.values_list("recording_id", "review__phases"))
    for recording in table:
        recording.step_url = step_url(recording)
        unfinished = unfinished_phase(analysed_phases.get(recording.pk) or [])
        recording.blocked = None
        if unfinished:
            recording.blocked = "needs steps" if unfinished["status"] == "needs_steps" else "phase not analysed"
        phases = [s for s in recording.segments.all() if s.category == Segment.Category.PHASE]
        recording.phases = " + ".join(phase_text(s) for s in phases)
        recording.missing = missing_inputs(recording)
    return table


ROW_FORMS = {"info", "notes", "vt"}  # the small forms of a row: patient and label, the notes, the tidal volume


def recording_row(request, pk):
    """A row of the table, for HTMX: with ?edit=info or ?edit=notes its small form, without it the row as it is
    (Cancel)."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    editing = request.GET.get("edit")
    return row_response(request, recording, editing if editing in ROW_FORMS else None)


@require_POST
def save_row_info(request, pk):
    """Save patient and label typed in a row: the row again, or its small form with the error."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    form = RowInfoForm(request.POST, recording=recording)
    if not form.is_valid():
        return row_response(request, recording, "info", form)
    form.save()
    return row_response(request, recording)


@require_POST
def save_row_vt(request, pk):
    """Save the tidal volume typed from the badge "no tidal volume": the row again, or its box with the error."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    form = TidalVolumeForm(request.POST, recording=recording)
    if not form.is_valid():
        return row_response(request, recording, "vt", form)
    form.save()
    return row_response(request, recording)


@require_POST
def save_row_notes(request, pk):
    """Save the notes typed in a row: only for the people of the study, they change no state."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    recording.notes = request.POST.get("notes", "").strip()
    recording.save(update_fields=["notes"])
    return row_response(request, recording)


def row_response(request, recording, editing=None, form=None):
    """The piece "row" of the table template; ?all=1 when the table is "All recordings" (it has the study column)."""
    rows = Recording.objects.filter(pk=recording.pk).select_related("patient", "study").prefetch_related("segments")
    context = {
        "recording": table_rows(rows)[0],
        "editing": editing,
        "form": form,
        "all_recordings": request.GET.get("all") == "1",
    }
    return render(request, "cybreath/studies.html#row", context)


@require_POST
def delete_recordings(request):
    """Delete the recordings ticked in a table: the first POST asks, the second (with "confirm") deletes.

    Only the ones the user can delete; the others are listed as kept.
    """
    back = back_to_table(request)
    chosen = ticked(request)
    deletable = chosen.deletable_by(request.user)
    if not deletable.exists():
        messages.warning(request, "Tick the recordings you can delete first.")
        return redirect(back)

    if "confirm" not in request.POST:
        context = {
            # With their study: the same file name can be in two studies, and the deletion cannot be undone.
            "deletable": deletable.select_related("study").order_by(F("study__name").asc(nulls_last=True), "filename"),
            "kept": chosen.exclude(pk__in=deletable.values("pk")).select_related("study").order_by("filename"),
            "any_approved": deletable.filter(status=Recording.Status.APPROVED).exists(),
            "back": back,
        }
        return render(request, "cybreath/delete_recordings.html", context)

    n = deletable.count()
    deletable.delete()  # in one transaction; the signal still deletes the file of each recording
    messages.success(request, f"{n} recording{pluralize(n)} deleted.")
    return redirect(back)


@require_POST
def move_recordings(request):
    """ "Move" in the bar of the ticked recordings: to a study the user sees, or to the unassigned files. Only the
    recordings the user can move (the people who can delete them); if some were processed, a question first, as
    they go back to "To process"."""
    back = back_to_table(request)
    if "to_study" not in request.POST:  # a menu without places sends nothing: never "to the unassigned files"
        messages.warning(request, "Choose where to move them first.")
        return redirect(back)
    target_id = request.POST["to_study"]
    if target_id and not target_id.isdigit():
        raise Http404("No such study.")
    target = get_object_or_404(Study.objects.visible_to(request.user), pk=target_id) if target_id else None
    chosen = ticked(request)
    movable = chosen.deletable_by(request.user).select_related("patient", "study")
    if not movable.exists():
        messages.warning(request, "Tick the recordings you can move first.")
        return redirect(back)
    where = f'"{target.name}"' if target else "the unassigned files"
    movable = movable.exclude(pk__in=movable.filter(study=target).values("pk"))  # those already there stay as they are
    if not movable.exists():
        messages.info(request, f"Already in {where}: nothing moved.")
        return redirect(back)
    processed = (Recording.Status.TO_REVIEW, Recording.Status.APPROVED, Recording.Status.PROCESSING)
    if movable.filter(status__in=processed).exists() and "confirm" not in request.POST:
        context = {
            "movable": movable.order_by(*TABLE_ORDER),
            "kept": chosen.exclude(pk__in=movable.values("pk")).order_by("filename"),
            "n_processed": movable.filter(status__in=processed).count(),
            "target": target,
            "back": back,
        }
        return render(request, "cybreath/move_recordings.html", context)
    with transaction.atomic():  # every recording, or none
        for recording in movable:
            recording.move_to(target)
    n = len(movable)
    messages.success(request, f"{n} recording{pluralize(n)} moved to {where}.")
    return redirect(back)


@require_POST
def process_recordings(request):
    """ "Process" in the bar of the ticked recordings: every one with a file and its phases goes in the queue (To
    process, a Rerun of To review); approved ones after a question: they keep their approval only if the results are
    identical. Any member."""
    back = back_to_table(request)
    chosen = ticked(request)
    can_go = (Recording.Status.TO_PROCESS, Recording.Status.TO_REVIEW, Recording.Status.APPROVED)
    ready = list(
        chosen.filter(analysable=True, status__in=can_go, segments__category=Segment.Category.PHASE)
        .exclude(file="")
        .distinct()
        .order_by(*TABLE_ORDER)
    )
    left = chosen.exclude(pk__in=[recording.pk for recording in ready]).order_by("filename")
    if not ready:
        messages.warning(request, "Nothing to process: segment the recordings first (their phases).")
        return redirect(back)
    approved = [recording for recording in ready if recording.status == Recording.Status.APPROVED]
    if approved and "confirm" not in request.POST:
        context = {"ready": ready, "approved": approved, "left": left, "back": back}
        return render(request, "cybreath/process_recordings.html", context)
    outcomes = Counter()
    for recording in ready:
        if recording.status == Recording.Status.APPROVED:
            recording.open_for_rerun()  # its approval stays if the results are identical (processing.run)
            recording.save(update_fields=["status"])  # only the state: what someone changed meanwhile stays
        outcomes[queue_work(recording)] += 1
    queued, not_queued = outcomes["queued"], outcomes["busy"] + outcomes["failed"]
    if queued:
        messages.success(
            request, f"{queued} recording{pluralize(queued)} in the queue of Process: the worker does one at a time."
        )
    if not_queued:
        messages.warning(
            request,
            f"{not_queued} recording{pluralize(not_queued)} could not be queued (already processing, or the queue "
            "refused it): try again.",
        )
    if left:
        names = ", ".join(recording.filename for recording in left)
        messages.info(request, f"Left out (no phase, no file or already processing): {names}.")
    return redirect(back)
