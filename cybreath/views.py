"""The pages of the app."""

import csv
import io
import json
import logging
from collections import Counter

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.template.defaultfilters import pluralize
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_cache_control
from django.utils.dateparse import parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .export import check_selection, combined_tables, export_tables, readme_text, zip_bytes, zip_name
from .fasteit_bridge import (
    EXCLUSION_MARGIN,
    FASTEIT_DOCS,
    STEP_PARAMETERS,
    USED_SIGNALS,
    UnreadableFile,
    frame,
    missing_inputs,
    signal_marks,
    timeline,
)
from .first_run import spend_code
from .forms import (
    DRAWN_CATEGORIES,
    EIT_EXTENSIONS,
    PHASE_TYPES,
    FirstRunForm,
    RecordingForm,
    RowInfoForm,
    SegmentForm,
    StepForm,
    TidalVolumeForm,
    UploadForm,
    overlapping_phases,
    same_names,
)
from .importing import AlreadyUploaded, import_file
from .models import Analysis, Recording, Segment, Study, unfinished_phase
from .review import review_data
from .tasks import process_recording_task

logger = logging.getLogger(__name__)


@login_not_required
def landing(request):
    """The presentation page: open to everyone, the only page besides the login (and /setup/ on a new installation)."""
    first_run = not get_user_model().objects.exists()  # a new installation: where to start
    return render(request, "cybreath/landing.html", {"fasteit_docs": FASTEIT_DOCS, "first_run": first_run})


@login_not_required
def first_run_page(request):
    """The first opening: while the installation has no user, the setup code (in the log of the server) creates the
    administrator, who is then logged in. With any user the page does not exist."""
    if get_user_model().objects.exists():
        raise Http404("This installation already has its administrator.")
    form = FirstRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if spend_code():  # once only: of two people at the same instant, one goes on
            user = form.save()
            login(request, user)
            welcome = "Welcome. You are the administrator: create the accounts of your colleagues in Admin."
            messages.success(request, welcome)
            return redirect("cybreath:home")
        form.add_error("code", "The code was just used: restart the server (deploy/start.sh) for a new one.")
    return render(request, "cybreath/first_run.html", {"form": form})


# The order of the rows of a table: by patient (those without one at the end, the same on SQLite and PostgreSQL),
# label and file name; the id last, so two equal rows never swap places between two reloads.
TABLE_ORDER = (F("patient__code").asc(nulls_last=True), "label", "filename", "pk")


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
        "htmx": bool(request.headers.get("HX-Request")),
        "move_studies": Study.objects.visible_to(request.user)
        .exclude(pk=getattr(context.get("selected"), "pk", None))
        .order_by("name"),
    }
    # The table of now, with its filters: the "Back" of the other pages comes back here (last_table), and "Next"
    # follows its rows in this order (next_recordings).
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


def last_table(request, recording):
    """Where "Back" goes, and what it says: the last table the user saw, with its filters (kept in the session by
    table_page); without one, the table of the recording (its study, or the unassigned files)."""
    seen = request.session.get("table", "")
    if seen and url_has_allowed_host_and_scheme(seen, allowed_hosts={request.get_host()}):
        return seen, "the recordings"
    return table_url(recording), recording.study.name if recording.study else "the unassigned files"


def step_url(recording):
    """The page of a recording for its state: Segment until it is processed (Segment follows the work of a first
    Process, which has no analysis to review yet), Review the breaths when it is to review, Results once approved;
    its information when it cannot be analysed or has no file (demo data)."""
    if not recording.analysable or not recording.file:
        name = "cybreath:edit_recording"
    elif recording.status == Recording.Status.TO_REVIEW:
        name = "cybreath:review"
    elif recording.status == Recording.Status.APPROVED:
        name = "cybreath:results"
    else:
        name = "cybreath:segment"
    return reverse(name, args=[recording.pk])


def next_recordings(request, recording):
    """ "Next" on the pages of a recording: the recording after it in the last table the user saw (its filters and
    its order, kept in the session by table_page), and the next one to review after it. Each is None at the end of
    the table, or when the recording is not in it; a recording deleted or out of sight since then is skipped. Each
    carries its step_url, the page to open."""
    ids = request.session.get("table_ids", [])
    later = ids[ids.index(recording.pk) + 1 :] if recording.pk in ids else []
    found = Recording.objects.visible_to(request.user).select_related("patient").in_bulk(later)
    following = [found[pk] for pk in later if pk in found]
    for other in following:
        other.step_url = step_url(other)
    to_review = [other for other in following if other.status == Recording.Status.TO_REVIEW]
    return {
        "next": following[0] if following else None,
        "next_to_review": to_review[0] if to_review else None,
    }


def table_url(recording):
    """The address of the table a recording is listed in: its study, or the unassigned files."""
    if recording.study_id:
        return reverse("cybreath:study", args=[recording.study_id])
    return reverse("cybreath:unassigned")


VENDORS = {"draeger": "Dräger", "timpel": "Timpel"}


def signals_text(signals):
    """The signals of a file as the page shows them: those fastEIT uses, in words, then how many others."""
    if not signals:
        return "none from the ventilator"
    used = [name.replace("_", " ") for name in signals if name in USED_SIGNALS]
    others = len(signals) - len(used)
    text = ", ".join(used) or "none that fastEIT uses"
    return f"{text}, and {others} more" if others else text


def edit_recording(request, pk):
    """The information of a recording: name, study, patient, label and the rest. Any member of its study."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    # Decided on the recording as it is saved, before the form changes it: moving it to another study, or to the
    # unassigned files, needs the same rights as deleting it.
    can_delete = recording.can_be_deleted_by(request.user)
    # The form gets its own copy: when it is not valid, the page still shows the recording as it is saved.
    editable = Recording.objects.get(pk=recording.pk)
    form = RecordingForm(request.POST or None, instance=editable, user=request.user, can_move=can_delete)
    # The page the form was sent from (the Segment page), if it is a page of this site: after Save, back there.
    return_to = request.POST.get("back", "")
    if not url_has_allowed_host_and_scheme(return_to, allowed_hosts={request.get_host()}):
        return_to = ""
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():  # the recording and, if it changes the analysis, its approval together
            form.save()
        messages.success(request, f"{editable.filename} saved.")
        return redirect(return_to or last_table(request, editable)[0])
    context = {
        "recording": recording,
        "form": form,
        "return_to": return_to,  # kept in the form after an error, so the next Save still goes back there
        "back": last_table(request, recording),
        "vendor": VENDORS.get(recording.vendor, recording.vendor),
        "signals": signals_text(recording.signals),
        "missing": missing_inputs(recording),
        "can_delete": can_delete,
    }
    return render(request, "cybreath/edit_recording.html", context)


def delete_recording(request, pk):
    """Delete a recording, with its file, segments and results: GET asks, POST deletes."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    if not recording.can_be_deleted_by(request.user):
        raise PermissionDenied("Only the person who uploaded it, the study lead and the administrator can delete it.")
    if request.method == "POST":
        back = last_table(request, recording)[0]
        recording.delete()  # the file goes too, once the deletion is saved (models.delete_the_file)
        messages.success(request, f"{recording.filename} deleted.")
        return redirect(back)
    return render(request, "cybreath/delete_recording.html", {"recording": recording})


def back_to_table(request):
    """The table the user came from (the field "back" of its form), never another site."""
    back = request.POST.get("back", "")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
        back = resolve_url("cybreath:home")
    return back


def ticked(request):
    """The recordings ticked in a table that the user can see: a forged "abc", or the id of a recording of someone
    else, is left out."""
    ids = [value for value in request.POST.getlist("recording") if value.isdigit()]
    return Recording.objects.visible_to(request.user).filter(pk__in=ids)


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


def upload_page(request):
    """The upload page: choose files or a folder and where they go; its JavaScript sends them one by one."""
    studies = Study.objects.visible_to(request.user)
    chosen = request.GET.get("study", "")
    if not (chosen.isdigit() and studies.filter(pk=chosen).exists()):
        chosen = ""  # an unknown study, or none: the unassigned files
    context = {"studies": studies, "chosen": chosen, "accept": ",".join(sorted(EIT_EXTENSIONS))}
    return render(request, "cybreath/upload.html", context)


@require_POST
def upload(request):
    """Receive one file (the upload page sends them one by one) and create its recording.

    Answers in JSON, for the JavaScript of the upload page: 201 with the new recording, otherwise the reason:
    400 not a valid upload, 409 already uploaded, 422 fastEIT cannot read the file.
    """
    form = UploadForm(request.POST, request.FILES, user=request.user)
    if not form.is_valid():
        reasons = [reason for field_errors in form.errors.values() for reason in field_errors]
        return JsonResponse({"error": " ".join(reasons)}, status=400)
    uploaded = form.cleaned_data["file"]

    try:
        recording = import_file(uploaded, uploaded.name, request.user, form.cleaned_data["study"])
    except AlreadyUploaded as refused:
        return JsonResponse({"error": str(refused)}, status=409)
    except UnreadableFile as error:
        logger.info("Upload refused, fastEIT cannot read %s: %s", uploaded.name, error)
        return JsonResponse({"error": f"fastEIT cannot read this file: {error}"}, status=422)

    return JsonResponse(
        {
            "id": recording.pk,
            "filename": recording.filename,
            "analysable": recording.analysable,
            "missing": missing_inputs(recording),
        },
        status=201,
    )


# The Segment page: its data as JSON.

UNREADABLE = "The file of this recording cannot be read."


def analysable_recordings(user):
    """The recordings of the user that the Segment page can open: with a file that has reconstructed images."""
    return Recording.objects.visible_to(user).filter(analysable=True).exclude(file="")


def recording_signals(request, pk):
    """Every sample of the signals of a recording, as JSON, for the timeline of the Segment page."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    try:
        data = timeline(recording.file.path)
    except UnreadableFile as error:
        logger.warning("Recording %s: fastEIT cannot read its file: %s", recording.pk, error)
        return JsonResponse({"error": UNREADABLE}, status=404)
    response = JsonResponse(data)
    # The file of a recording never changes: the browser keeps the signals for a day, for this user only (private).
    # Only a good answer: an error must not be kept.
    patch_cache_control(response, private=True, max_age=86400)
    return response


def recording_frame(request, pk, index):
    """One image of a recording, as JSON: the image at the cursor of the Segment page."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    try:
        return JsonResponse(frame(recording.file.path, index))
    except UnreadableFile as error:
        logger.warning("Recording %s: fastEIT cannot read its file: %s", recording.pk, error)
        return JsonResponse({"error": UNREADABLE}, status=404)
    except IndexError:
        return JsonResponse({"error": "No such frame."}, status=404)


NOT_A_LIST = "The page sent something that is not a list of segments."


def segments_json(recording):
    """The phases and exclusions of a recording, in time order: the fields the Segment page sends, their id, and
    their source ("manual", drawn on the Segment page; "review", a breath excluded on the review page)."""
    drawn = recording.segments.filter(category__in=DRAWN_CATEGORIES)
    return list(drawn.values("id", "category", "label", "phase_name", "start", "end", "source"))


@require_POST
def save_segments(request, pk):
    """Keep the phases and exclusions sent by the Segment page: the whole list, when Save is pressed. Any member.

    Every segment is checked (SegmentForm), then the phases together (overlapping_phases). With a single error
    nothing changes; otherwise the new list replaces the old one in one transaction. The PEEP steps are not touched.
    While the recording is processed nothing changes: the work would end on segments that are no longer there.
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if recording.is_being_processed():
        return JsonResponse({"errors": ["Wait: the recording is being processed."]}, status=409)
    try:
        items = json.loads(request.body)["segments"]
    except (ValueError, KeyError, TypeError):  # not JSON, not a dictionary, or without "segments"
        return JsonResponse({"errors": [NOT_A_LIST]}, status=400)
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        return JsonResponse({"errors": [NOT_A_LIST]}, status=400)

    forms = [SegmentForm(item, duration=recording.duration) for item in items]
    errors = []
    for number, form in enumerate(forms, start=1):
        if not form.is_valid():
            for field_errors in form.errors.values():
                errors += [f"Segment {number}: {message}" for message in field_errors]
    if not errors:
        drawn = [form.instance for form in forms]
        errors = overlapping_phases(drawn) + same_names(drawn)
    if errors:
        return JsonResponse({"errors": errors}, status=400)

    drawn = recording.segments.filter(category__in=DRAWN_CATEGORIES)  # the PEEP steps stay out
    fields = ("category", "label", "phase_name", "start", "end")
    before = sorted(drawn.values_list(*fields))
    after = sorted(tuple(form.cleaned_data[name] for name in fields) for form in forms)
    # A segment sent back unchanged keeps its source: a breath excluded by a review can still be brought back there.
    sources = {values[:-1]: values[-1] for values in drawn.values_list(*fields, "source")}
    with transaction.atomic():  # all or nothing: the page never finds half a list
        if after != before:  # new segments: the recording waits for Process (or for a phase), not approved
            has_phase = any(form.cleaned_data["category"] == Segment.Category.PHASE for form in forms)
            recording.segments_changed(has_phase)
            recording.save(update_fields=["status", "process_error", "processing_started_at"])
        drawn.delete()
        for form in forms:
            segment = form.save(commit=False)
            segment.recording = recording
            segment.source = sources.get(tuple(form.cleaned_data[name] for name in fields), "manual")
            segment.save()
    # The new state too: the page updates its badge without a reload.
    answer = {"segments": segments_json(recording), "status": recording.status}
    return JsonResponse(answer | {"status_display": recording.get_status_display()})


# The Segment page itself.


def segment_page(request, pk):
    """The Segment page: the phases and exclusions of a recording, drawn on the timeline of its signals.

    The page is HTML; its signals, its images and the saving of the segments go through the JSON views above.
    A file without reconstructed images, or a recording without a file (demo data), goes to its information.
    """
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    if not recording.analysable:
        messages.warning(request, "This file has no reconstructed images: it cannot be segmented yet.")
        return redirect("cybreath:edit_recording", pk=recording.pk)
    if not recording.file:
        messages.warning(request, "This recording has no file: it is demo data.")
        return redirect("cybreath:edit_recording", pk=recording.pk)

    context = page_context(request, recording)
    context["page_data"] |= {"margin": EXCLUSION_MARGIN, "missing": context["missing"]}
    context["page_data"]["urls"] |= {
        "frame": reverse("cybreath:recording_frame", args=[recording.pk, 0]),
        "save": reverse("cybreath:save_segments", args=[recording.pk]),
        "review": reverse("cybreath:review", args=[recording.pk]),
    }
    # The Information tab: the form of the edit page, sent to it, which comes back here.
    context["form"] = RecordingForm(
        instance=recording, user=request.user, can_move=recording.can_be_deleted_by(request.user)
    )
    return render(request, "cybreath/segment.html", context)


def page_context(request, recording):
    """What the pages Segment, Review the breaths and Results share: the header of the recording and the data of the
    timeline and of the Process bar (page_data, written by json_script: safe whatever the names typed by the users)."""
    minutes, seconds = divmod(round(recording.duration), 60)
    return {
        "recording": recording,
        "signal_marks": signal_marks(recording.signals),
        "missing": missing_inputs(recording),
        "length": f"{minutes}:{seconds:02d} min",
        "vendor": VENDORS.get(recording.vendor, recording.vendor),
        "back": last_table(request, recording),
        **next_recordings(request, recording),
        "page_data": {
            "duration": recording.duration,
            "fs": recording.fs,
            "n_frames": recording.n_frames,
            "segments": segments_json(recording),
            "status": recording.status,
            "error": recording.process_error,
            "stale": recording.status == Recording.Status.PROCESSING and not recording.is_being_processed(),
            "urls": {
                "signals": reverse("cybreath:recording_signals", args=[recording.pk]),
                "process": reverse("cybreath:start_processing", args=[recording.pk]),
                "status": reverse("cybreath:recording_status", args=[recording.pk]),
            },
        },
    }


# Review the breaths: what Process produced, phase by phase.


def review_page(request, pk):
    """The page "Review the breaths": the breaths fastEIT found and used in each phase, the steps of a trial, the log
    and the tidal image. The page is HTML; its data come from JSON views (the signals of the Segment page and
    recording_review). Before Process, or after the segments changed, it sends back to the Segment page.
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = Analysis.objects.filter(recording=recording).first()
    if analysis is None or recording.status in (Recording.Status.TO_SEGMENT, Recording.Status.TO_PROCESS):
        messages.info(request, "Process the recording first: then review its breaths.")
        return redirect("cybreath:segment", pk=recording.pk)
    context = page_context(request, recording)
    steps = recording.segments.filter(category=Segment.Category.PEEP_STEP)
    context["page_data"] |= {
        "margin": EXCLUSION_MARGIN,
        "steps": [{"start": step.start, "end": step.end, **step.parameters} for step in steps],  # placed by hand
        "peep_levels": recording.study.analysis_settings.get("peep_levels", []) if recording.study else [],
    }
    context["page_data"]["urls"] |= {
        "data": reverse("cybreath:review_data", args=[recording.pk]),
        "apply": reverse("cybreath:apply_review", args=[recording.pk]),
        "breath_image": reverse("cybreath:breath_image", args=[recording.pk, 0]),
    }
    context["analysis"] = analysis
    context["old_analysis"] = "signal" not in analysis.review  # made before this page: Rerun to see the breaths
    return render(request, "cybreath/review.html", context)


def breath_image(request, pk, breath_id):
    """The TIV image of one breath, as JSON, for the review page: {"breath", "tiv_map": 32 rows of 32 values, None
    outside the lung mask}. Saved by Process (fastEIT's breath_tiv_map); 404 for a breath without it, or for an
    analysis made before fastEIT 0.7.0a2."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = get_object_or_404(Analysis, recording=recording)
    saved = analysis.review.get("breath_maps") or {}
    values = saved.get("maps", {}).get(str(breath_id))
    if values is None:
        return JsonResponse({"error": "No image for this breath."}, status=404)
    image = [None] * 1024  # 32 x 32, row by row
    for index, value in zip(saved["pixels"], values, strict=True):
        image[index] = value
    return JsonResponse({"breath": breath_id, "tiv_map": [image[row * 32 : row * 32 + 32] for row in range(32)]})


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
    context = page_context(request, recording)
    context["page_data"]["urls"]["data"] = reverse("cybreath:results_data", args=[recording.pk])
    context["page_data"]["docs"] = f"{FASTEIT_DOCS}features/"  # where fastEIT defines its indices
    context["fasteit_docs"] = FASTEIT_DOCS
    context["analysis"] = analysis
    context["approval_problem"] = recording.approval_problem()
    context["tables"] = export_view(export_tables(analysis))
    context["warnings"] = log_warnings(analysis)
    return render(request, "cybreath/results.html", context)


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
    """Approve ✓ on the Results page: a form, then back to the page with a message (Post / Redirect / Get). Any member.
    Only a recording "To review" is approved (Recording.approve)."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    seen = parse_datetime(request.POST.get("processed_at", ""))  # the ticket: the analysis the page showed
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


@require_GET
def results_download(request, pk):
    """The button "Download the tables (zip)" of the Results page: the tables of this recording and a README.txt,
    approved or not (the README says so). Nothing to download before Process, or if fastEIT analysed no phase."""
    recording = get_object_or_404(Recording.objects.visible_to(request.user), pk=pk)
    analysis = get_object_or_404(Analysis, recording=recording)
    tables = export_tables(analysis)
    if not tables:
        raise Http404("fastEIT analysed no phase of this recording.")
    return zip_response([recording], tables)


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


@require_POST
def withdraw_approval(request, pk):
    """Withdraw the approval: the recording is to review again. Any member."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if recording.status == Recording.Status.APPROVED:
        recording.withdraw_approval()
        recording.save(update_fields=["status"])
        messages.info(request, "Approval withdrawn: the recording is to review again.")
    return redirect("cybreath:results", pk=recording.pk)


def recording_review(request, pk):
    """The data of the review page, as JSON: the breaths, steps and log of each phase, the signal of the breaths, the
    tidal image and the shares of the regions (cybreath.review)."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    analysis = get_object_or_404(Analysis, recording=recording)
    return JsonResponse(review_data(analysis))


# Process: start the work in the background, and say how it is going.


def status_json(recording):
    """The state of a recording for the page: while Processing, since when and for how many seconds."""
    started = recording.processing_started_at
    return {
        "status": recording.status,
        "status_display": recording.get_status_display(),
        "error": recording.process_error,
        "started_at": started.isoformat() if started else None,
        "seconds": int((timezone.now() - started).total_seconds()) if started else None,
        # Processing, but for longer than STALE_AFTER: the run is taken for dead, Process can start again.
        "stale": recording.status == Recording.Status.PROCESSING and not recording.is_being_processed(),
    }


@require_POST
def start_processing(request, pk):
    """The Process button: claim the recording ("Processing") and put its work in the queue. Any member.

    A second click, or a second person, finds it claimed: 409. The claim is one UPDATE, already saved (each query
    commits on its own here), so the worker never finds a recording that is not Processing yet. If the work cannot
    be queued, the claim is given back with a message: the recording must not stay Processing with nothing to do.
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if not recording.segments.filter(category=Segment.Category.PHASE).exists():
        return JsonResponse({"error": "Add a phase and save first."}, status=400)
    return start_work(recording)


def queue_work(recording):
    """Claim the recording and put its work in the queue: "queued", "busy" (already claimed, or not ready) or
    "failed" (the queue refused it: the claim is given back, the recording never stays Processing for nothing)."""
    claimed_at = Recording.claim_for_processing(recording.pk)
    if claimed_at is None:
        return "busy"
    try:
        process_recording_task.enqueue(recording.pk, claimed_at.isoformat())
    except Exception:
        logger.exception("Recording %s: the work could not be queued.", recording.pk)
        recording.fail_processing("The work could not be queued: try again.", claimed_at)
        return "failed"
    return "queued"


def start_work(recording):
    """The answer of the Process and Rerun buttons of a page: 202 in the queue, 409 busy, 503 not queued."""
    outcome = queue_work(recording)
    if outcome == "busy":
        return JsonResponse({"error": "It is already being processed, or it is not ready."}, status=409)
    recording.refresh_from_db()
    if outcome == "failed":
        return JsonResponse(status_json(recording) | {"error": recording.process_error}, status=503)
    return JsonResponse(status_json(recording), status=202)


@require_POST
def process_recordings(request):
    """ "Process" in the bar of the ticked recordings: every one with a file and its phases goes in the queue (To
    process, a Rerun of To review); approved ones after a question, as they lose their approval. Any member."""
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
            recording.withdraw_approval()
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


NOT_CHANGES = "The page sent something that is not a list of changes."


@require_POST
def apply_review(request, pk):
    """Rerun from the review page with its changes: the breaths excluded and the PEEP steps placed by hand. Any member.

    The body is {"exclusions": [{"start", "end", "label"}], "steps": null or [{"start", "end", "peep", and if known
    "plateau", "driving_pressure", "tidal_volume"}], and optionally "restore": [id]}: the exclusions made by an
    earlier review to take away, breaths brought back (only those: an exclusion drawn on the Segment page is changed
    there). Everything is checked first (SegmentForm, StepForm, the ids): with a single error nothing changes. Then,
    in one transaction, the new exclusions, the ones taken away, the steps (a list replaces all the steps placed by
    hand; null leaves them) and the new state; then the work starts as with the Process button.
    Without changes it is a plain Rerun. Not while the recording is processed, nor once it is approved (409).
    """
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    if recording.status == Recording.Status.APPROVED or recording.is_being_processed():
        return JsonResponse({"errors": ["It is being processed, or approved: nothing changed."]}, status=409)
    try:
        body = json.loads(request.body)
        exclusions, steps = body["exclusions"], body["steps"]
    except (ValueError, KeyError, TypeError):  # not JSON, not a dictionary, or without its two keys
        return JsonResponse({"errors": [NOT_CHANGES]}, status=400)
    restore = body.get("restore", [])
    lists = isinstance(exclusions, list) and isinstance(steps, list | None)  # steps null: leave them as they are
    if not lists or not all(isinstance(item, dict) for item in exclusions + (steps or [])):
        return JsonResponse({"errors": [NOT_CHANGES]}, status=400)
    if not isinstance(restore, list) or not all(type(item) is int for item in restore):
        return JsonResponse({"errors": [NOT_CHANGES]}, status=400)
    # Only the exclusions an earlier review made on this recording come back from the review page.
    brought_back = recording.segments.filter(pk__in=restore, category=Segment.Category.EXCLUSION, source="review")
    if brought_back.count() != len(set(restore)):
        return JsonResponse(
            {"errors": ["A breath to bring back was not excluded by a review: reload the page."]}, status=400
        )

    duration = recording.duration
    exclusion_forms = [SegmentForm(item | {"category": "exclusion"}, duration=duration) for item in exclusions]
    step_forms = [StepForm(item, duration=duration) for item in steps or []]
    errors = []
    for kind, forms in (("Exclusion", exclusion_forms), ("Step", step_forms)):
        for number, form in enumerate(forms, start=1):
            if not form.is_valid():
                for name, messages_ in form.errors.items():
                    where = "" if name == "__all__" else f"{name.replace('_', ' ')}: "
                    errors += [f"{kind} {number}: {where}{message}" for message in messages_]
    if errors:
        return JsonResponse({"errors": errors}, status=400)

    if exclusion_forms or steps is not None or restore:
        with transaction.atomic():  # all the changes and the new state, or nothing
            brought_back.delete()
            for form in exclusion_forms:
                segment = form.save(commit=False)
                segment.recording = recording
                segment.source = "review"
                segment.save()
            if steps is not None:  # the whole list of the steps placed by hand
                recording.segments.filter(category=Segment.Category.PEEP_STEP).delete()
                for form in step_forms:
                    values = form.cleaned_data
                    known = {name: values[name] for name in STEP_PARAMETERS if values[name] is not None}
                    Segment.objects.create(
                        recording=recording,
                        category=Segment.Category.PEEP_STEP,
                        start=values["start"],
                        end=values["end"],
                        source="review",
                        parameters=known,
                    )
            recording.segments_changed(has_phase=True)
            recording.save(update_fields=["status", "process_error", "processing_started_at"])
    return start_work(recording)


def recording_status(request, pk):
    """How Process is going, as JSON: the page asks it every 2 seconds while the recording is Processing."""
    recording = get_object_or_404(analysable_recordings(request.user), pk=pk)
    return JsonResponse(status_json(recording))
