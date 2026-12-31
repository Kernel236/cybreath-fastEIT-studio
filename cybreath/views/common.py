"""What the pages share: the order of the tables, where Back, Previous and Next go, the page of a recording for its
state, the ticked recordings of a table, and the header and data of the pages of a recording."""

from django.db.models import F
from django.shortcuts import resolve_url
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from ..fasteit_bridge import (
    missing_inputs,
    signal_marks,
)
from ..forms import (
    DRAWN_CATEGORIES,
)
from ..models import Recording

# The order of the rows of a table: by patient (those without one at the end, the same on SQLite and PostgreSQL),
# label and file name; the id last, so two equal rows never swap places between two reloads.
TABLE_ORDER = (F("patient__code").asc(nulls_last=True), "label", "filename", "pk")


VENDORS = {"draeger": "Dräger", "timpel": "Timpel"}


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


def page_url(recording, page):
    """The same page ("segment", "review", "results") for another recording, when it has it: Segment needs the file,
    Review the breaths and Results an analysis ("To review" or "Approved"). Otherwise the page of its state."""
    processed = recording.status in (Recording.Status.TO_REVIEW, Recording.Status.APPROVED)
    if recording.analysable and recording.file and (page == "segment" or processed):
        return reverse(f"cybreath:{page}", args=[recording.pk])
    return step_url(recording)


# The work of each page, and the states of the recordings still waiting for it: "Next to segment" on Segment (a
# recording to process is finished there too), "Next to review" on Review the breaths and on Results (Approve).
WORK = {
    "segment": ("Next to segment", {Recording.Status.TO_SEGMENT, Recording.Status.TO_PROCESS}),
    "review": ("Next to review", {Recording.Status.TO_REVIEW}),
    "results": ("Next to review", {Recording.Status.TO_REVIEW}),
}


def neighbours(request, recording, page):
    """Previous and Next on the pages of a recording: the rows around it in the last table the user saw (its filters
    and its order, kept in the session by table_page), each with its page_url, this same page when it has it. And
    the next one with the work of this page (WORK), with its step_url. None at the ends of the table, or when the
    recording is not in it; a recording deleted or out of sight since then is skipped."""
    ids = request.session.get("table_ids", [])
    if recording.pk not in ids:
        ids = [recording.pk]  # not in the last table: nothing around it
    here = ids.index(recording.pk)
    found = Recording.objects.visible_to(request.user).select_related("patient").in_bulk(ids)
    before = [found[pk] for pk in ids[:here] if pk in found]
    after = [found[pk] for pk in ids[here + 1 :] if pk in found]
    previous = before[-1] if before else None
    following = after[0] if after else None
    for other in (previous, following):
        if other:
            other.page_url = page_url(other, page)
    label, states = WORK[page]
    to_work = next((other for other in after if other.status in states), None)
    if to_work:
        to_work.step_url = step_url(to_work)
    return {"previous": previous, "next": following, "next_to_work": to_work, "work_label": label}


def table_url(recording):
    """The address of the table a recording is listed in: its study, or the unassigned files."""
    if recording.study_id:
        return reverse("cybreath:study", args=[recording.study_id])
    return reverse("cybreath:unassigned")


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


def analysable_recordings(user):
    """The recordings of the user that the Segment page can open: with a file that has reconstructed images."""
    return Recording.objects.visible_to(user).filter(analysable=True).exclude(file="")


def segments_json(recording):
    """The phases and exclusions of a recording, in time order: the fields the Segment page sends, their id, and
    their source ("manual", drawn on the Segment page; "review", a breath excluded on the review page)."""
    drawn = recording.segments.filter(category__in=DRAWN_CATEGORIES)
    return list(drawn.values("id", "category", "label", "phase_name", "start", "end", "source"))


def page_context(request, recording, page):
    """What the pages Segment, Review the breaths and Results share: the header of the recording and the data of the
    timeline and of the Process bar (page_data, written by json_script: safe whatever the names typed by the users)."""
    minutes, seconds = divmod(round(recording.duration), 60)
    # Each page of a recording renews the login (SESSION_COOKIE_AGE), as the table does: 12 hours from the last one.
    request.session.modified = True
    return {
        "recording": recording,
        "signal_marks": signal_marks(recording.signals),
        "missing": missing_inputs(recording),
        "length": f"{minutes}:{seconds:02d} min",
        "vendor": VENDORS.get(recording.vendor, recording.vendor),
        "back": last_table(request, recording),
        **neighbours(request, recording, page),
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
