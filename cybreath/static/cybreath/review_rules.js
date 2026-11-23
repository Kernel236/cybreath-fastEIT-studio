// The rules of the Review the breaths page that need no browser: tested with node --test (tests/js/).
// The values are those of fastEIT (cybreath/review.py reads them from its tables): here they are only found, counted
// for the legend and written for the page.

import { formatTime } from "./segment_rules.js";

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

/**
 * The exclusion an earlier review made for this breath (a short one around its peak, see breathExclusion), or null:
 * only that one can be taken away from this page. One drawn on the Segment page is changed there.
 */
export function reviewExclusionOf(breath, segments) {
  const { start } = breathExclusion(breath);
  const made = (s) => s.category === "exclusion" && s.source === "review" && Math.abs(s.start - start) < 0.005;
  return segments.find(made) ?? null;
}

/** The phase the page opens on: the first one fastEIT did not finish ("needs_steps", "failed"), else the first. */
export function firstPhaseToWork(phases) {
  return phases.find((phase) => phase.status !== "done") ?? phases[0];
}

/**
 * The next breath worth a look (key F; Shift+F backwards): flagged by a quality check, or valid but not used. The used
 * and the excluded ones are skipped. Null when there is none in that direction.
 */
export function nextToLook(breaths, current, direction) {
  const worth = (breath) => breath.mark === "flagged" || breath.mark === "valid";
  const start = current ? breaths.indexOf(current) + direction : direction > 0 ? 0 : breaths.length - 1;
  for (let i = start; i >= 0 && i < breaths.length; i += direction) if (worth(breaths[i])) return breaths[i];
  return null;
}

/** What Rerun asks before starting: only without changes (a click by mistake costs minutes and replaces the analysis). */
export function rerunQuestion(hasChanges) {
  return hasChanges ? null : "Rerun with the same segments? It replaces this analysis and takes a few minutes.";
}

/** The Rerun button: Process again with the same segments, when processed and not approved. */
export function rerunButton(status, stale) {
  if (status === "processing" && stale) return { disabled: false, title: "Process again: the last work did not finish." };
  if (status === "processing") return { disabled: true, title: "It is being processed." };
  if (status === "approved") return { disabled: true, title: "Approved: it cannot be processed again." };
  return { disabled: false, title: "Analyse again with fastEIT, with the same segments." };
}

// ---------------------------------------------------------------------------------------------------------------
// The changes of the review, applied by Rerun: a breath excluded, the PEEP steps placed by hand.

const hundredths = (seconds) => Math.round(seconds * 100) / 100; // the times of the segments, as on the Segment page

/** "Exclude this breath": a narrow exclusion around its peak (fastEIT widens it by its margin), named by its time. */
export function breathExclusion(breath) {
  const label = `breath ${formatTime(breath.peak)}`;
  return { start: hundredths(breath.peak - 0.05), end: hundredths(breath.peak + 0.05), label };
}

// A step placed by hand is a block of whole breaths of the phase: from breath "first" to breath "last" (their
// indices), with its PEEP and, if known, plateau, driving pressure and tidal volume. Its edges are those of its
// breaths, as found by fastEIT: the start of the first, the end of the last.

/** Where a block is, in seconds. */
export function blockTimes(breaths, block) {
  return { start: breaths[block.first].start, end: breaths[block.last].end };
}

/**
 * The breaths of a step saved in seconds: {first, last}, or null if none is inside. Inside as fastEIT decides it (the
 * whole breath within the step, no tolerance): the times are exactly fastEIT's (cybreath/review.py).
 */
export function blockFromTimes(breaths, start, end) {
  const inside = breaths.flatMap((breath, i) => (breath.start >= start && breath.end <= end ? [i] : []));
  return inside.length ? { first: inside[0], last: inside.at(-1) } : null;
}

const known = (value) => value ?? null;

/** The steps saved before (start, end, PEEP and the values known) that are inside a phase, as its blocks. */
export function stepsAsBlocks(phase, steps) {
  return steps.flatMap((step) => {
    const breaths = blockFromTimes(phase.breaths, step.start, step.end);
    if (!breaths) return [];
    const values = {
      peep: known(step.peep),
      driving_pressure: known(step.driving_pressure),
      tidal_volume: known(step.tidal_volume),
    };
    // A plateau saved with a ΔP (before they were exclusive) empties it: fastEIT uses the plateau.
    return [withTyped({ ...breaths, ...values }, "plateau", known(step.plateau))];
  });
}

/**
 * "Edit the steps": each step of fastEIT as a block, from its first to its last breath used. fastEIT skips the first
 * seconds after the PEEP changes; a step placed by hand uses every valid breath inside it, so copying the whole step
 * would change the analysis of a step nobody touched. Only the PEEP is copied (of the protocol, else as measured):
 * the pressures fastEIT measures again from the file.
 */
export function fastEITBlocks(phase) {
  return phase.steps.flatMap((step) => {
    const used = phase.breaths.flatMap((b, i) => (b.step === step.step && b.mark === "used" ? [i] : []));
    const breaths = used.length ? { first: used[0], last: used.at(-1) } : blockFromTimes(phase.breaths, step.start, step.end);
    if (!breaths) return [];
    const peep = step.peep_set ?? (step.peep === null ? null : Number(step.peep.toFixed(1)));
    return [{ ...breaths, peep, plateau: null, driving_pressure: null, tidal_volume: null }];
  });
}

/** The breath under a time on the timeline, or the nearest one. */
export function breathIndexAt(breaths, t) {
  const under = breaths.findIndex((breath) => breath.start <= t && t <= breath.end);
  if (under >= 0) return under;
  const distance = (breath) => Math.abs(breath.peak - t);
  return breaths.reduce((best, breath, i) => (distance(breath) < distance(breaths[best]) ? i : best), 0);
}

const BLOCK_BREATHS = 5; // a new block: 5 breaths, as on the Dräger

/**
 * "+ Next step": 5 breaths after the last block (the first block: around the breath at the centre of the view), with
 * the next level of the protocol of the study; null when no breath is left.
 */
export function nextBlock(breaths, blocks, centre, levels) {
  const first = blocks.length
    ? Math.max(...blocks.map((block) => block.last)) + 1
    : Math.max(0, breathIndexAt(breaths, centre) - 2);
  if (first > breaths.length - 1) return null;
  const last = Math.min(breaths.length - 1, first + BLOCK_BREATHS - 1);
  return { first, last, peep: levels[blocks.length] ?? null, plateau: null, driving_pressure: null, tidal_volume: null };
}

/** The breaths a block can use: between the block before and the block after (blocks in time order). */
export function blockLimits(blocks, index, n) {
  const low = index > 0 ? blocks[index - 1].last + 1 : 0;
  const high = index < blocks.length - 1 ? blocks[index + 1].first - 1 : n - 1;
  return [low, high];
}

const clamp = (value, low, high) => Math.min(Math.max(value, low), high);

/** A block moved by whole breaths, with the same number of breaths, inside its limits. */
export function moveBlock(block, delta, [low, high]) {
  const size = block.last - block.first;
  const first = clamp(block.first + delta, low, high - size);
  return { ...block, first, last: first + size };
}

/** One edge of a block moved by whole breaths ("first" or "last"): at least one breath, inside its limits. */
export function resizeBlock(block, edge, delta, [low, high]) {
  if (edge === "first") return { ...block, first: clamp(block.first + delta, low, block.last) };
  return { ...block, last: clamp(block.last + delta, block.first, high) };
}

const STEP_VALUES = ["peep", "plateau", "driving_pressure", "tidal_volume"];

/** The steps as Rerun sends them: where each block is, its PEEP and the values that are known. */
export function stepsPayload(breaths, blocks) {
  return blocks.map((block) => {
    const step = blockTimes(breaths, block);
    for (const name of STEP_VALUES) {
      if (block[name] !== null && block[name] !== undefined && block[name] !== "") step[name] = block[name];
    }
    return step;
  });
}

/**
 * The steps Rerun sends: of every trial phase, its blocks being edited, else the steps saved before inside it. The
 * list replaces all the steps placed by hand, so a trial not opened on this page must not lose its own.
 */
export function stepsToSend(phases, edited, saved) {
  return phases
    .filter((phase) => phase.type === "peep_trial")
    .flatMap((phase) => stepsPayload(phase.breaths, edited.get(phase.name) ?? stepsAsBlocks(phase, saved)));
}

/**
 * When a work ends: the review page reloads to show the new analysis, unless it holds changes not applied (a work
 * started by another window): then it says so and keeps them.
 */
export function workOver(status, error, pending) {
  if (status === "to_review" && !pending) return { reload: true };
  if (status === "to_review") {
    const text = "Processed by another window: reload the page to see it (your changes are not applied).";
    return { reload: false, text, kind: "pending" };
  }
  return { reload: false, text: error || "Not processed: open the Segment page.", kind: "problem" };
}

/** The changes Rerun will apply, for the bar: "2 breaths to exclude · steps changed". */
export function pendingText(exclusions, stepsChanged, restored = 0) {
  const parts = exclusions ? [`${plural(exclusions, "breath")} to exclude`] : [];
  if (restored) parts.push(`${plural(restored, "breath")} back`);
  if (stepsChanged) parts.push("steps changed");
  return parts.join(" · ");
}

/**
 * The bar of the Review and Results pages: one part per phase ("baseline: 5 breaths used", "trial: 4 steps, 18
 * used", "after: needs steps") and the warnings of fastEIT, each once (the log of the preprocessing is in every phase).
 */
export function barSummary(phases) {
  const parts = phases.map((phase) => {
    if (phase.status === "needs_steps") return `${phase.name}: needs steps`;
    if (phase.status !== "done") return `${phase.name}: not analysed`;
    if (phase.type === "peep_trial") return `${phase.name}: ${phase.steps.length} steps, ${phase.n_used} used`;
    return `${phase.name}: ${phase.n_used} breaths used`;
  });
  const warnings = new Set(
    phases.flatMap((phase) => phase.log.filter((l) => l.level === "warning").map((l) => `${l.layer} ${l.message}`)),
  ).size;
  if (warnings) parts.push(plural(warnings, "warning"));
  return parts.join(" · ");
}

// Where fastEIT took the tidal volume of a breath (tidal_volume_source).
const VT_SOURCES = { typed_recording: "typed in the Information", breaths: "measured" };

/** The tidal volume fastEIT used for a breath, with its source: "450 mL (typed in the Information)"; "-" if none. */
export function vtText(breath) {
  if (breath.tidal_volume_used === null || breath.tidal_volume_used === undefined) return "-";
  const source = VT_SOURCES[breath.tidal_volume_source];
  return `${Math.round(breath.tidal_volume_used)} mL${source ? ` (${source})` : ""}`;
}

// Plateau and ΔP are one value typed two ways (ΔP = plateau - PEEP): each empties the other.
const OTHER_PRESSURE = { plateau: "driving_pressure", driving_pressure: "plateau" };

/** A block with one value typed: a plateau empties the ΔP and a ΔP the plateau, so the two never disagree. */
export function withTyped(block, name, value) {
  const other = OTHER_PRESSURE[name];
  return other && value !== null ? { ...block, [name]: value, [other]: null } : { ...block, [name]: value };
}

/** One value typed once for every block of a trial (pressure control: the same ΔP at every PEEP): a new list. */
export function sameForEveryStep(blocks, name, value) {
  return blocks.map((block) => withTyped(block, name, value));
}

// Under the tables of the steps (Review and Results): what the PEEP and "ΔP from" columns are.
export const STEPS_NOTE =
  "PEEP: of the step, the one typed for steps placed by hand; PEEP measured: on the pressure curve. ΔP from: typed " +
  "(with the value of the curve, if any), the curve (breaths with an end-inspiratory pause) or inspiratory holds.";

/** Where fastEIT took the ΔP of a step (driving_pressure_source): "typed", "curve, 6 breaths", "hold, 1 breath". */
export function pressureSource(step) {
  const n = step.n_driving_pressure ?? 0;
  const curve = step.driving_pressure_measured;
  if (step.driving_pressure_source === "typed") return curve == null ? "typed" : `typed · curve ${curve.toFixed(1)}`;
  if (step.driving_pressure_source === "breaths") return `curve, ${plural(n, "breath")}`;
  if (step.driving_pressure_source === "hold") return `hold, ${plural(n, "breath")}`;
  return "-";
}

// ---------------------------------------------------------------------------------------------------------------
// Where fastEIT read the PEEP and the plateau of each breath on the pressure curve (fastEIT 0.7.0a5: the columns
// peep_from, peep_to, plateau_from, plateau_to; the median of the samples in [from, to)).

/** One line for every reading of a kind ("peep" or "plateau"): a stroke over its window at the value read, and a gap
 * (null) after each, as fastEIT draws them in plot_pressure_readings. Breaths without the reading are left out. */
export function readingLines(phases, kind) {
  const x = [];
  const y = [];
  for (const phase of phases) {
    for (const breath of phase.breaths) {
      const [from, to, read] = [breath[`${kind}_from`], breath[`${kind}_to`], breath[kind]];
      if (from == null || to == null || read == null) continue;
      x.push(from, to, null);
      y.push(read, read, null);
    }
  }
  return { x, y };
}

/** A reading for the card of a breath: "15.3 cmH2O, read 00:02.0 - 00:02.2"; without a window (values of the
 * ventilator) only the value; "-" if fastEIT read nothing. */
export function readingText(breath, kind) {
  const read = breath[kind];
  if (read == null) return "-";
  const [from, to] = [breath[`${kind}_from`], breath[`${kind}_to`]];
  const value = `${read.toFixed(1)} cmH2O`;
  return from == null || to == null ? value : `${value}, read ${formatTime(from)} - ${formatTime(to)}`;
}
