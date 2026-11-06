// The rules of the Segment page that need no browser: times, cut parts, the text of the bar, the saving queue.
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

/** The number of the image at a time, inside the file. */
export function frameIndex(time, fs, nFrames) {
  return Math.min(nFrames - 1, Math.max(0, Math.round(time * fs)));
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
 * One save at a time: while a save is on its way, only the newest list waits, and goes when the first is done.
 * Without it, a quick drag sends many saves, and an old one arriving last would overwrite the new one.
 */
export class SaveQueue {
  constructor(send) {
    this.send = send; // (segments) => Promise
    this.busy = false;
    this.waiting = null;
  }

  push(segments) {
    if (this.busy) {
      this.waiting = segments;
      return;
    }
    this.busy = true;
    // The executor of a Promise runs at once: the save starts now, and an error in send becomes a rejection.
    new Promise((resolve) => resolve(this.send(segments)))
      .catch(() => {}) // the page reports the failure in send; the queue goes on
      .finally(() => {
        this.busy = false;
        const next = this.waiting;
        this.waiting = null;
        if (next !== null) this.push(next);
      });
  }
}

/**
 * What the answer of the server means for the page.
 * fetch follows a redirect by itself: an expired session answers with the login page (redirected, status 200).
 * A 403 is an old CSRF token (after a new login in another tab): both need a reload.
 */
export function saveOutcome(response) {
  if (response.redirected || response.status === 403) return "signed-out";
  if (response.status === 400) return "refused";
  return response.ok ? "saved" : "failed";
}
