"""Process: the inputs of a recording prepared for fastEIT, the analysis in the background, and what is saved.

As importing.py for the upload, this module holds the rules of one step of the app: it reads the database, calls
fasteit_bridge (the only module that calls fastEIT) and saves the results. It computes no analysis itself.
"""

# Two phases closer than this are one piece of recording: the short gap between them is not cut.
SHORTEST_GAP = 1.0  # seconds


def outside_phase_exclusions(phases, duration, margin):
    """The parts of the file outside every phase, as exclusions for fastEIT: what is not in a phase is cut.

    fastEIT widens every exclusion by `margin` on both sides, so each one is shortened by the margin on the side of
    a phase: after the widening it ends exactly on the edge of the phase, and no breath of the phase is lost. A gap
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
