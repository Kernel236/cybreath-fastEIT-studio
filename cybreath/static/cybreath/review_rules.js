// The rules of the Review the breaths page that need no browser: tested with node --test (tests/js/).
// The values are those of fastEIT (cybreath/review.py reads them from its tables): here they are only found, counted
// for the legend and written for the page.

/** The index of the time closest to t, in times sorted from the first image: where a breath peak sits on the signal. */
export function nearestIndex(times, t) {
  let low = 0;
  let high = times.length - 1;
  while (high - low > 1) {
    const middle = Math.floor((low + high) / 2);
    if (times[middle] < t) low = middle;
    else high = middle;
  }
  return Math.abs(times[high] - t) < Math.abs(times[low] - t) ? high : low;
}

/** How many breaths have each mark, for the legend of a phase. */
export function markCounts(breaths) {
  const counts = { used: 0, valid: 0, flagged: 0, excluded: 0 };
  for (const breath of breaths) counts[breath.mark] += 1;
  return counts;
}

/** What fastEIT did with a breath: "used", "valid, not used", "flagged: short", "excluded: cough". */
export function markText(breath) {
  if (breath.mark === "used") return "used";
  if (breath.mark === "valid") return "valid, not used";
  if (breath.mark === "flagged") return `flagged: ${breath.flags.join(", ")}`;
  return breath.exclusion ? `excluded: ${breath.exclusion}` : "excluded";
}

/** "1 check", "2 checks": for the Log tab and the bar. */
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** The top line of the Log tab: "12 checks passed · 2 warnings". */
export function logSummary(log) {
  const passed = log.filter((line) => line.level === "ok").length;
  const warnings = log.filter((line) => line.level === "warning").length;
  const text = `${plural(passed, "check")} passed`;
  return warnings ? `${text} · ${plural(warnings, "warning")}` : text;
}

/** The shares (0-1) of some regions as percentages: "41 / 59 %"; "-" if one is missing. */
export function shareText(shares, names) {
  const values = names.map((name) => shares?.[name]);
  if (values.some((value) => value === null || value === undefined)) return "-";
  return `${values.map((value) => Math.round(value * 100)).join(" / ")} %`;
}

/** The PEEP of a step as fastEIT labels it (plot_breaths): the level of the protocol, else the measured one. */
export function peepLevel(step) {
  const level = step.peep_set ?? step.peep;
  return level === null || level === undefined ? "?" : String(Number(level.toFixed(1)));
}

/** The step of a breath of a trial: "1 · PEEP 10"; "" for a breath outside the steps. */
export function stepText(phase, breath) {
  const step = phase.steps.find((s) => s.step === breath?.step);
  return step ? `${step.step} · PEEP ${peepLevel(step)}` : "";
}

/** A phase drawn on the Segment page and a phase of the analysis are the same one: the same span (the name of the
 * analysis can differ, "tidal 2" for a phase without a typed name). */
export function samePhase(segment, phase) {
  return Boolean(phase) && segment.start === phase.start && segment.end === phase.end;
}

/**
 * The shares written next to the tidal image: for a tidal phase the median of fastEIT over its breaths used; for a
 * PEEP trial the one of the step of the chosen breath (fastEIT gives them step by step).
 */
export function imageShares(phase, breath) {
  if (!phase.shares) return { label: "", shares: null }; // a phase fastEIT could not analyse
  if (phase.type === "tidal") return { label: "median of the phase", shares: phase.shares };
  const step = stepText(phase, breath);
  if (!step) return { label: "choose a breath of a step", shares: null };
  return { label: `step ${step}`, shares: phase.shares[String(breath.step)] ?? null };
}

/** The breath after (direction 1) or before (-1) the current one, stopping at the ends; the first if none is chosen. */
export function neighbour(breaths, current, direction) {
  if (!breaths.length) return null;
  if (!current) return breaths[0];
  const index = breaths.indexOf(current) + direction;
  return breaths[Math.min(Math.max(index, 0), breaths.length - 1)];
}

/** The Rerun button: Process again with the same segments, when processed and not approved. */
export function rerunButton(status, stale) {
  if (status === "processing" && stale) return { disabled: false, title: "Process again: the last work did not finish." };
  if (status === "processing") return { disabled: true, title: "It is being processed." };
  if (status === "approved") return { disabled: true, title: "Approved: it cannot be processed again." };
  return { disabled: false, title: "Analyse again with fastEIT, with the same segments." };
}
