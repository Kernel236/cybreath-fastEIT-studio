// The rules of the Segment page that need no browser: times, cut parts, the text of the bar, the answer to a save.
// Tested with node --test (tests/js/). The server checks the segments again: these rules only warn early.
// Times are seconds from the start of the file.

const PHASE_TYPES = { tidal: "tidal", peep_trial: "PEEP trial" };

/** 90 -> "01:30.0". */
export function formatTime(seconds) {
  const tenths = Math.round(seconds * 10); // rounded first: 119.96 is 02:00.0, not 01:60.0
  const minutes = Math.floor(tenths / 600);
  const rest = (tenths % 600) / 10;
  return `${String(minutes).padStart(2, "0")}:${rest.toFixed(1).padStart(4, "0")}`;
}

/** "01:30.0", "1:30", "90" or "90.5" -> seconds; anything else (a letter, a minus, 75 seconds) -> null. */
export function parseTime(text) {
  const value = text.trim();
  const clock = /^(\d+):([0-5]?\d(?:\.\d+)?)$/.exec(value);
  if (clock) return Number(clock[1]) * 60 + Number(clock[2]);
  return /^\d+(?:\.\d+)?$/.test(value) ? Number(value) : null;
}

/**
 * A time typed in a field of the editor, inside the file; null if it is not a time or is past the end.
 * The fields show a tenth of a second: the end of the file as the field writes it (594.1 for 594.06) is the end.
 */
export function fieldTime(text, duration) {
  const value = parseTime(text);
  if (value === null || value <= duration) return value;
  return value - duration <= 0.05 + 1e-9 ? duration : null;
}

/** A name typed by a user, made safe for Plotly, which reads < > & in its texts as a kind of HTML. */
export function plotlyText(text) {
  return text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

/** A dragged range, in order and inside the file. */
export function clampToFile(start, end, duration) {
  return [Math.max(0, Math.min(start, end)), Math.min(duration, Math.max(start, end))];
}

const EDGE = 6; // pixels on each side of an edge of a segment that grab that edge
const SHORTEST = 0.1; // seconds: the shortest segment
const hundredth = (seconds) => Math.round(seconds * 100) / 100;

/** Which part of a segment drawn from startPx to endPx the mouse grabs at x: "start", "end", "move" or null. */
export function grabPart(x, startPx, endPx) {
  if (x < startPx - EDGE || x > endPx + EDGE) return null;
  const toStart = Math.abs(x - startPx);
  const toEnd = Math.abs(x - endPx);
  if (Math.min(toStart, toEnd) <= EDGE) return toStart <= toEnd ? "start" : "end";
  return "move";
}

/**
 * The times of a segment dragged by `shift` seconds: an edge changes one end, the middle moves the whole segment
 * (the same length). The segment stays inside the file and at least 0.1 s long.
 */
export function dragTimes(part, start, end, shift, duration) {
  if (part === "start") return [hundredth(Math.min(Math.max(0, start + shift), end - SHORTEST)), end];
  if (part === "end") return [start, hundredth(Math.max(Math.min(duration, end + shift), start + SHORTEST))];
  const moved = Math.min(Math.max(shift, -start), duration - end);
  return [hundredth(start + moved), hundredth(end + moved)];
}

/**
 * The index of the time closest to t, in the times of the file (sorted, from the first image): the image at the cursor,
 * the peak of a breath on the signal. Never t x fs: after a gap in the times (the device lost frames) it is wrong.
 */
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

const isPhase = (segment) => segment.category === "phase";

/** The parts outside every phase, which are cut: [[start, end], ...]. Without any phase nothing is cut. */
export function cutZones(segments, duration) {
  const phases = segments.filter(isPhase).sort((a, b) => a.start - b.start);
  if (phases.length === 0) return [];
  const zones = [];
  let from = 0;
  for (const phase of phases) {
    if (phase.start > from) zones.push([from, phase.start]);
    from = Math.max(from, phase.end);
  }
  if (from < duration) zones.push([from, duration]);
  return zones;
}

/** Whether two phases overlap (fastEIT would analyse the same breaths twice). Touching is not overlapping. */
export function overlappingPhases(segments) {
  const phases = segments.filter(isPhase).sort((a, b) => a.start - b.start);
  return phases.some((phase, i) => i > 0 && phase.start < phases[i - 1].end);
}

/** The name shown for a segment: its name, or its type. */
export function segmentTitle(segment) {
  if (isPhase(segment)) return segment.phase_name || PHASE_TYPES[segment.label] || segment.label;
  return segment.label || "exclusion";
}

/**
 * The name a new phase gets: none for the first of its type (its type is its name in the export), then "tidal 2",
 * "tidal 3"... as Process numbers them. The server refuses two phases with the same typed name.
 */
export function defaultPhaseName(segments, type) {
  const names = new Set(segments.filter(isPhase).map((s) => s.phase_name || s.label));
  if (!names.has(type)) return "";
  let number = 2;
  while (names.has(`${type} ${number}`)) number += 1;
  return `${type} ${number}`;
}

/** "PEEP trial phase", "tidal phase" or "exclusion". */
export function segmentKind(segment) {
  return isPhase(segment) ? `${PHASE_TYPES[segment.label] || segment.label} phase` : "exclusion";
}

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function minutes(seconds) {
  const total = Math.round(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")} min`;
}

/** The text of the bar at the bottom: what "Process" will analyse, and what is missing. */
export function summaryText(segments, missing) {
  const phases = segments.filter(isPhase);
  if (phases.length === 0) return "Add a phase first: everything outside the phases is cut.";
  const types = [];
  for (const [label, name] of Object.entries(PHASE_TYPES)) {
    const n = phases.filter((p) => p.label === label).length;
    if (n > 0) types.push(plural(n, `${name} phase`));
  }
  const length = phases.reduce((sum, p) => sum + (p.end - p.start), 0);
  const parts = [`To analyse: ${types.join(" and ")}, ${minutes(length)}`];
  const exclusions = segments.length - phases.length;
  if (exclusions > 0) parts.push(plural(exclusions, "exclusion"));
  for (const name of missing) parts.push(`no ${name}`);
  return parts.join(" · ");
}

/**
 * What the answer of the server means for the page.
 * fetch follows a redirect by itself: an expired session answers with the login page (redirected, status 200).
 * A 403 is an old CSRF token (after a new login in another tab): both need a reload.
 */
export function saveOutcome(response) {
  if (response.redirected || response.status === 403) return "signed-out";
  if (response.status === 400 || response.status === 409) return "refused"; // the server says why
  return response.ok ? "saved" : "failed";
}

/**
 * The Process button: on only "To process", with everything saved and a phase; otherwise it says why. A work
 * Processing for too long (stale: the worker stopped during it) can be started again.
 */
export function processButton(status, unsaved, hasPhase, stale = false) {
  const text = "Process";
  if (!hasPhase) return { disabled: true, title: "Add a phase first.", text };
  if (status === "processing" && !stale) return { disabled: true, title: "It is being processed.", text };
  // Changes not saved: one click saves them, then starts the work (the server checks them first).
  if (unsaved) return { disabled: false, title: "Save the segments, then analyse them with fastEIT.", text: "Save and process" };
  if (status === "processing") return { disabled: false, title: "Process again: the last work did not finish.", text };
  if (status === "to_process") return { disabled: false, title: "Analyse the phases with fastEIT.", text };
  return { disabled: true, title: "Processed: review the breaths next.", text };
}

/** What Save does to a recording already processed or approved: said as soon as there is a change (or ""). */
export function saveWarning(status) {
  if (status === "approved") return "Save sends it back to To process: the approval is withdrawn.";
  if (status === "to_review") return "Save sends it back to To process: the results no longer hold.";
  return "";
}

const WAIT_FOR_WORKER = 120; // seconds: a work of a few minutes of recording takes much less

/** The time of a work: 65 -> "1:05". */
export function elapsedText(seconds) {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/**
 * The text of the bar while Processing. The work goes on without the page: the next recording can be opened. After
 * two minutes it is probably waiting for its turn (one recording at a time), or the app needs a restart.
 */
export function waitingText(seconds) {
  const text = `Processing… ${elapsedText(seconds)}`;
  if (seconds < WAIT_FOR_WORKER) return `${text} · you can open the next recording meanwhile.`;
  return `${text} · waiting for its turn (one recording at a time). If nothing moves for long, stop CyBreath and open it again.`;
}

/** What the bar says when a work is over: processed, failed (with the reason), or thrown away. */
export function afterProcessing(status, error) {
  if (status === "to_review") return { text: "✓ Processed: review the breaths next.", kind: "" };
  if (error) return { text: error, kind: "problem" };
  if (status === "to_process") return { text: "Not processed: the segments changed meanwhile. Process again.", kind: "pending" };
  return { text: "", kind: "" };
}

// The heights of the timeline, in pixels: the band of the segments at the top, the global impedance bigger, the
// ventilator signals (pressure, flow, volume) smaller. Plotly places the rows with fractions of the plot: they are
// computed from these, so the band and the signals keep their height whatever signals the file has.
const TIMELINE_PX = { top: 6, bottom: 34, lane: 28, laneGap: 8, main: 140, gap: 14, aux: 75 };

/**
 * Where the rows of a timeline with `rows` signals go: {height, margin: {t, b}, lane: [from, to], domains: [[from,
 * to], ...]}, the fractions of the plot as Plotly wants them (0 at the time axis, 1 at the top), the first row the
 * global impedance.
 */
export function timelineGeometry(rows) {
  const { top, bottom, lane, laneGap, main, gap, aux } = TIMELINE_PX;
  const plot = lane + laneGap + main + (rows - 1) * (gap + aux);
  const domains = [];
  let upper = plot - lane - laneGap; // the top of the next row, in pixels from the time axis
  for (let i = 0; i < rows; i++) {
    const height = i === 0 ? main : aux;
    domains.push([Math.max(0, upper - height) / plot, upper / plot]);
    upper -= height + gap;
  }
  return { height: plot + top + bottom, margin: { t: top, b: bottom }, lane: [(plot - lane) / plot, 1], domains };
}

/**
 * The keys of the Segment page: Delete (or Backspace) removes the chosen segment, Ctrl+S (Cmd+S) saves, the arrows move
 * the cursor by a second (with Shift by ten). Nothing while typing in a field, nor the arrows on a tab (they move
 * between the tabs), nor with other modifiers (shortcuts of the browser or of the system). Delete only with the tab
 * Segments open (segmentsOpen): with Information open the chosen segment is not in sight.
 */
export function shortcut({ key, ctrlKey, metaKey, shiftKey, altKey, typing = false, onTab = false, segmentsOpen = true }) {
  if (typing || altKey) return null;
  if ((ctrlKey || metaKey) && key.toLowerCase() === "s") return { action: "save" };
  if (ctrlKey || metaKey) return null;
  if (key === "Delete" || key === "Backspace") return segmentsOpen ? { action: "delete" } : null;
  if ((key === "ArrowLeft" || key === "ArrowRight") && !onTab) {
    const seconds = shiftKey ? 10 : 1;
    return { action: "cursor", seconds: key === "ArrowLeft" ? -seconds : seconds };
  }
  return null;
}
