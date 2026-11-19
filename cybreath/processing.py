"""Process: the inputs of a recording prepared for fastEIT, the analysis in the background, and what is saved.

As importing.py for the upload, this module holds the rules of one step of the app: it reads the database, calls
fasteit_bridge (the only module that calls fastEIT) and saves the results. It computes no analysis itself.
"""

import logging

from django.db import transaction
from django.utils import timezone

from .fasteit_bridge import EXCLUSION_MARGIN, UnreadableFile, process_recording
from .models import Analysis, Recording, ResultTable, Segment

logger = logging.getLogger(__name__)

UNREADABLE = "The file of this recording cannot be read."
MAX_NAME = 50  # characters of ResultTable.phase

# Two phases closer than this are one piece of recording: the short gap between them is not cut.
SHORTEST_GAP = 1.0  # seconds


def outside_phase_exclusions(phases, duration, margin):
    """The parts of the file outside every phase, as exclusions for fastEIT: what is not in a phase is cut.

    fastEIT widens every exclusion by `margin` on both sides, so each one is shortened by the margin on the side of
    a phase: after the widening it ends exactly on the edge of the phase. fastEIT counts touching as overlapping, so
    a breath that starts exactly on the edge of a phase is excluded with the outside (at most one per edge). A gap
    shorter than SHORTEST_GAP between two phases is not cut.

    Args:
        phases: (start, end) of each phase in seconds, in any order.
        duration: Of the file, in seconds.
        margin: fastEIT's exclusion_margin_seconds (EXCLUSION_MARGIN of the bridge).

    Returns:
        [(start, end), ...] in time order; [] without phases (then nothing is cut).
    """
    if not phases:
        return []
    ordered = sorted(phases)
    gaps = [(None, ordered[0][0])]  # before the first phase
    gaps += [(a_end, b_start) for (_, a_end), (b_start, _) in zip(ordered, ordered[1:], strict=False)]
    gaps.append((ordered[-1][1], None))  # after the last phase
    exclusions = []
    for after, before in gaps:
        if after is not None and before is not None and before - after < SHORTEST_GAP:
            continue
        start = 0.0 if after is None else after + margin
        end = duration if before is None else before - margin
        if end > start:
            exclusions.append((start, end))
    return exclusions


def phase_inputs(recording):
    """The phases of a recording, in time order, as the bridge wants them: {"name", "type", "start", "end"}.

    The name is the one typed for the export, or the type. Two phases with the same name would mix their rows in the
    tables of fastEIT, so a name already used gets the first free number: "tidal", "tidal 2", "tidal 3". A name
    stays within the 50 characters of ResultTable.phase.
    """
    phases, used = [], set()
    for segment in recording.segments.filter(category=Segment.Category.PHASE).order_by("start"):
        base = (segment.phase_name or segment.label)[:MAX_NAME]
        name, number = base, 1
        while name in used:
            number += 1
            suffix = f" {number}"
            name = base[: MAX_NAME - len(suffix)] + suffix
        used.add(name)
        phases.append({"name": name, "type": segment.label, "start": segment.start, "end": segment.end})
    return phases


def run(recording_id, claimed_at):
    """The work of Process, in the worker: analyse the recording with fastEIT and save what it gives.

    The recording was claimed before (Recording.claim_for_processing), at claimed_at: the run ends only that claim.
    If it no longer exists, there is nothing to do. A file fastEIT cannot read, or any other error, sends it back to
    "To process" with a message for the user. If the claim is no longer this run's (the segments changed, or the
    recording was claimed again), its results are old: nothing is saved.
    """
    try:
        recording = Recording.objects.select_related("study", "patient").get(pk=recording_id)
    except Recording.DoesNotExist:
        logger.info("Recording %s was deleted before its processing.", recording_id)
        return

    try:
        inputs = _inputs(recording)
        result = process_recording(recording.file.path, **inputs)
    except UnreadableFile as error:
        logger.warning("Recording %s: fastEIT cannot read its file: %s", recording.pk, error)
        recording.fail_processing(UNREADABLE, claimed_at)
        return
    except Exception as error:  # the worker must go on with the next recording; the error is in the log
        _failed(recording, claimed_at, error)
        return

    try:
        with transaction.atomic():  # the analysis, its tables and the new state together, or nothing
            analysis, _ = Analysis.objects.update_or_create(
                recording=recording,
                defaults={
                    "fasteit_version": result["fasteit_version"],
                    "settings_used": inputs,
                    "processed_at": timezone.now(),
                    # What the review page needs and the tables do not have (never the pixels).
                    "review": {
                        "phases": result["phases"],
                        "signal": result["signal"],
                        "pressure_channel": result["pressure_channel"],
                        "image": result["image"],
                        "breath_maps": result["breath_maps"],
                    },
                    "approved_by": None,
                    "approved_at": None,
                },
            )
            analysis.tables.all().delete()
            ResultTable.objects.bulk_create(
                ResultTable(analysis=analysis, phase=phase, name=name, content=text)
                for phase, tables in result["tables"].items()
                for name, text in tables.items()
            )
            if not recording.finish_processing(claimed_at):  # no longer this run's claim: these results are old
                transaction.set_rollback(True)
    except Exception as error:  # e.g. "database is locked": nothing was saved, the recording must not stay stuck
        _failed(recording, claimed_at, error)


def _failed(recording, claimed_at, error):
    """A run that failed: the error in the log, a short message for the user (never a path), back to To process."""
    logger.exception("Recording %s: processing failed.", recording.pk)
    recording.fail_processing(f"Processing failed: {type(error).__name__}.", claimed_at)


def _inputs(recording):
    """What fastEIT needs, from the database: phases, exclusions (drawn and outside the phases), steps, information.

    Also what is saved in Analysis.settings_used, so it is plain data (lists, numbers, text).
    """
    phases = phase_inputs(recording)
    segments = list(recording.segments.all())
    drawn = [(s.start, s.end, s.label or "exclusion") for s in segments if s.category == Segment.Category.EXCLUSION]
    spans = [(phase["start"], phase["end"]) for phase in phases]
    outside = [
        (start, end, "outside_phases")
        for start, end in outside_phase_exclusions(spans, recording.duration, EXCLUSION_MARGIN)
    ]
    steps = [
        {"start": s.start, "end": s.end, **s.parameters} for s in segments if s.category == Segment.Category.PEEP_STEP
    ]
    settings = recording.study.analysis_settings if recording.study else {}
    peep_levels, ri_levels = settings.get("peep_levels"), settings.get("ri_levels")
    return {
        "phases": phases,
        "exclusions": [list(exclusion) for exclusion in drawn + outside],
        "steps": steps,
        "patient_id": recording.patient.code if recording.patient else "",
        "label": recording.label,
        "tidal_volume_ml": recording.tidal_volume_ml,
        "heart_rate_bpm": recording.heart_rate_bpm,
        "peep_levels": peep_levels,
        "ri_levels": ri_levels,
    }
