// The Segment page: the timeline of a recording, with its phases and exclusions. Drawn with Plotly.js (a static
// file, no CDN). The data come from the page (json_script "segment-data") and from the JSON views of the app;
// the rules that need no browser are in segment_rules.js. Times are seconds from the start of the file.
// The segments are saved when the user presses Save: the whole list goes to the server, which checks it again.

import {
  afterProcessing,
  clampToFile,
  cutZones,
  dragTimes,
  fieldTime,
  formatTime,
  frameIndex,
  grabPart,
  overlappingPhases,
  plotlyText,
  processButton,
  saveOutcome,
  segmentKind,
  segmentTitle,
  summaryText,
  waitingText,
} from "./segment_rules.js";

const data = JSON.parse(document.getElementById("segment-data").textContent);
const Plotly = window.Plotly;

const css = getComputedStyle(document.documentElement);
const colour = (name) => css.getPropertyValue(name).trim();
const COLOURS = {
  tidal: colour("--used"),
  peep_trial: colour("--flag"),
  excluded: colour("--excluded"),
  ink: colour("--ink"),
  rule: colour("--rule"),
  cursor: "#d33",
};
// The colours of the image: matplotlib "Blues", as the figures of fasteit.plotting.
const BLUES = [
  [0, "#f7fbff"], [0.125, "#deebf7"], [0.25, "#c6dbef"], [0.375, "#9ecae1"], [0.5, "#6baed6"],
  [0.625, "#4292c6"], [0.75, "#2171b5"], [0.875, "#08519c"], [1, "#08306b"],
];
const NAMES = {
  global_impedance: "global impedance",
  airway_pressure: "pressure",
  airway_pressure_pod: "pressure (Pod)",
  flow: "flow",
  volume: "volume",
};
const LANE = [0.92, 1]; // the band of the segments, at the top of the timeline (a fraction of its height)
const FONT = { family: css.getPropertyValue("--sans"), size: 12, color: COLOURS.ink };

const $ = (id) => document.getElementById(id);
const timelineEl = $("timeline");
const overviewEl = $("overview");
const frameEl = $("frame-image");

// Only the fields the server keeps: what the page draws and sends back.
const plain = ({ category, label, phase_name, start, end }) => ({ category, label, phase_name, start, end });
// The times of the segments are kept to a hundredth of a second.
const round = (seconds) => Math.round(seconds * 100) / 100;

const state = {
  segments: data.segments.map(plain),
  selected: null, // the segment chosen in the list or in the band of the timeline
  unsaved: false, // changes not saved yet: Save is on, and the browser asks before the page is left
  version: 0, // counts the changes: a change made while a save is on its way still waits for the next Save
  saving: false,
  status: data.status, // of the recording: to_segment, to_process, processing, to_review, approved
  stale: data.stale, // Processing for too long: the worker stopped during the work, Process can start again
  tool: null, // the kind of segment the next drag draws: "tidal", "peep_trial" or "exclusion"
  cursor: 0,
  signals: null, // {time, signals: [{name, unit, values}]}
};

// ---------------------------------------------------------------------------------------------------------------
// The timeline

// The time axis: ticks as mm:ss, about ten of them, recomputed at every zoom.
const STEPS = [0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600];

function timeTicks([from, to]) {
  const step = STEPS.find((s) => (to - from) / s <= 10) ?? 7200;
  const tickvals = [];
  for (let t = Math.ceil(from / step) * step; t <= to + 1e-9; t += step) tickvals.push(Number(t.toFixed(3)));
  const text = (t) => (step < 1 ? formatTime(t) : formatTime(t).slice(0, -2));
  return { tickvals, ticktext: tickvals.map(text) };
}

// The shapes drawn over the signals: what is cut, what is excluded (with the margin of fastEIT), the segments in
// their band at the top, and the cursor. Only the selected segment can be dragged, in the band.
function shapes() {
  const all = [];
  const band = (x0, x1, y0, y1, fill, extra = {}) => ({
    type: "rect", xref: "x", yref: "paper", x0, x1, y0, y1, fillcolor: fill, line: { width: 0 }, ...extra,
  });
  for (const [from, to] of cutZones(state.segments, data.duration)) {
    all.push(band(from, to, 0, LANE[1], "rgba(110, 118, 128, 0.20)"));
  }
  const underLane = LANE[0] - 0.01; // the exclusions cover the signals, not the band of the segments
  for (const s of state.segments) {
    if (s.category !== "exclusion") continue;
    all.push(band(s.start, s.end, 0, underLane, "rgba(154, 154, 154, 0.35)"));
    all.push(band(s.start - data.margin, s.start, 0, underLane, "rgba(154, 154, 154, 0.15)"));
    all.push(band(s.end, s.end + data.margin, 0, underLane, "rgba(154, 154, 154, 0.15)"));
  }
  // The phases first, the exclusions over them.
  const phases = state.segments.filter((s) => s.category === "phase");
  const exclusions = state.segments.filter((s) => s.category !== "phase");
  for (const s of [...phases, ...exclusions]) {
    const isPhase = s.category === "phase";
    const line = isPhase ? COLOURS[s.label] : COLOURS.excluded;
    const chosen = s === state.selected;
    all.push(
      band(s.start, s.end, isPhase ? LANE[0] : LANE[0] + 0.015, LANE[1], isPhase ? `${line}55` : `${line}aa`, {
        line: { color: chosen ? COLOURS.ink : line, width: chosen ? 2.5 : 1 },
        label: { text: plotlyText(segmentTitle(s)), font: { size: 11 }, textposition: "middle left" },
      }),
    );
  }
  all.push({
    type: "line", xref: "x", yref: "paper", x0: state.cursor, x1: state.cursor, y0: 0, y1: LANE[1],
    line: { color: COLOURS.cursor, width: 1.5 },
  });
  return all;
}

function drawTimeline() {
  const { time, signals } = state.signals;
  const rows = signals.length;
  const gap = 0.035;
  const signalsTop = LANE[0] - 0.03; // the signals start a little under the band of the segments
  const height = (signalsTop - gap * (rows - 1)) / rows;
  // Plotly names the y axes of the signals y, y2, y3... and their layouts yaxis, yaxis2, yaxis3...
  const axisNumber = (i) => (i === 0 ? "" : String(i + 1));
  const layout = {
    height: 90 + rows * 115,
    margin: { l: 78, r: 12, t: 6, b: 34 },
    font: FONT,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    dragmode: "pan",
    selectdirection: "h",
    hovermode: "x unified",
    showlegend: false,
    shapes: shapes(),
  };
  const traces = signals.map((signal, i) => {
    const top = signalsTop - i * (height + gap);
    const name = NAMES[signal.name] || signal.name.replaceAll("_", " ");
    layout[`yaxis${axisNumber(i)}`] = {
      domain: [top - height, top],
      fixedrange: true, // the wheel zooms the time only
      title: { text: signal.unit ? `${name}<br>(${signal.unit})` : name, font: { size: 11 } },
      zeroline: false,
      gridcolor: COLOURS.rule,
    };
    return {
      type: "scattergl", // WebGL: every sample of the file, hundreds of thousands of points
      mode: "lines",
      x: time,
      y: signal.values, // a null is a gap: the line stops
      yaxis: `y${axisNumber(i)}`,
      line: { color: COLOURS.ink, width: 1 },
      name,
      hovertemplate: `%{y:.2f} ${signal.unit || ""}`,
    };
  });
  layout.xaxis = {
    domain: [0, 1],
    anchor: `y${axisNumber(rows - 1)}`, // the time axis under the last signal
    range: [0, data.duration],
    ...timeTicks([0, data.duration]),
    zeroline: false,
    gridcolor: COLOURS.rule,
    hoverformat: ".2f",
  };
  const config = {
    scrollZoom: true,
    displaylogo: false,
    responsive: true,
    modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d"],
  };
  return Plotly.newPlot(timelineEl, traces, layout, config);
}

function drawOverview() {
  const layout = {
    height: 72,
    margin: { l: 78, r: 12, t: 2, b: 2 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(127,127,127,0.06)",
    xaxis: { range: [0, data.duration], fixedrange: true, visible: false },
    yaxis: { fixedrange: true, visible: false },
    dragmode: "select",
    selectdirection: "h",
    showlegend: false,
    shapes: [overviewWindow([0, data.duration])],
  };
  const global = state.signals.signals[0];
  const trace = {
    type: "scattergl",
    mode: "lines",
    x: state.signals.time,
    y: global.values,
    line: { color: COLOURS.ink, width: 0.6 },
    hoverinfo: "none",
  };
  return Plotly.newPlot(overviewEl, [trace], layout, { displayModeBar: false, responsive: true });
}

function overviewWindow([from, to]) {
  return {
    type: "rect", xref: "x", yref: "paper", x0: from, x1: to, y0: 0, y1: 1,
    line: { color: COLOURS.tidal, width: 1.5 },
    fillcolor: "rgba(57, 135, 229, 0.08)",
  };
}

const visibleRange = () => timelineEl.layout.xaxis.range.map(Number);

function zoomTo(from, to) {
  const length = Math.min(to - from, data.duration);
  const start = Math.min(Math.max(0, from), data.duration - length);
  Plotly.relayout(timelineEl, { "xaxis.range": [start, start + length] });
}

// After a zoom: new ticks, and the window of the overview.
function afterRelayout(event) {
  if ("xaxis.range[0]" in event || "xaxis.range" in event || "xaxis.autorange" in event) {
    const range = visibleRange();
    const ticks = timeTicks(range); // a relayout of the ticks only: it does not come back here as a zoom
    Plotly.relayout(timelineEl, { "xaxis.tickvals": ticks.tickvals, "xaxis.ticktext": ticks.ticktext });
    Plotly.relayout(overviewEl, { shapes: [overviewWindow(range)] });
  }
}

const redrawShapes = () => Plotly.relayout(timelineEl, { shapes: shapes() });

// The band of the segments, at the top of the timeline: pressing on a segment chooses it (an exclusion before the
// phase under it); dragging an edge changes its start or end, dragging its middle moves it whole. Plotly does not
// see this band (it has no signal), so the page handles the mouse there itself, from the pixels of the layout.

function bandPoint(event) {
  const layout = timelineEl._fullLayout;
  if (!layout?.xaxis) return null;
  const box = timelineEl.getBoundingClientRect();
  const y = event.clientY - box.top - layout._size.t;
  if (y < 0 || y > (1 - LANE[0]) * layout._size.h) return null; // not in the band
  const x = event.clientX - box.left - layout._size.l;
  return { x, time: layout.xaxis.p2d(x), px: (time) => layout.xaxis.d2p(time) };
}

function segmentAt(point) {
  const grabbed = (s) => grabPart(point.x, point.px(s.start), point.px(s.end)) !== null;
  const here = state.segments.filter(grabbed);
  return here.find((s) => s.category === "exclusion") ?? here[0] ?? null;
}

let dragging = null; // {segment, part, from, start, end}: the segment being dragged, as it was when pressed

function pressBand(event) {
  const point = bandPoint(event);
  if (!point || state.tool) return;
  const segment = segmentAt(point);
  select(segment);
  if (!segment) return;
  const part = grabPart(point.x, point.px(segment.start), point.px(segment.end));
  dragging = { segment, part, from: point.time, start: segment.start, end: segment.end };
  event.preventDefault(); // no text selection while dragging
}

let frameRequested = false;

function moveInBand(event) {
  const layout = timelineEl._fullLayout;
  if (dragging) {
    const box = timelineEl.getBoundingClientRect();
    const shift = layout.xaxis.p2d(event.clientX - box.left - layout._size.l) - dragging.from;
    [dragging.segment.start, dragging.segment.end] = dragTimes(dragging.part, dragging.start, dragging.end, shift, data.duration);
    if (!frameRequested) {
      frameRequested = true; // one redraw per screen frame, not one per mouse event
      requestAnimationFrame(() => {
        frameRequested = false;
        redrawShapes();
      });
    }
    return;
  }
  // The pointer says what a press would do: an edge resizes, the middle moves.
  const point = bandPoint(event);
  const segment = point && !state.tool ? segmentAt(point) : null;
  const part = segment ? grabPart(point.x, point.px(segment.start), point.px(segment.end)) : null;
  timelineEl.style.cursor = part === "move" ? "grab" : part ? "ew-resize" : "";
}

function releaseBand() {
  if (!dragging) return;
  const { segment, start, end } = dragging;
  dragging = null;
  if (segment.start === start && segment.end === end) return; // a press without a drag: only chosen
  const [newStart, newEnd] = [segment.start, segment.end];
  Object.assign(segment, { start, end }); // changeTimes decides from where the segment was
  changeTimes(segment, newStart, newEnd);
}

// ---------------------------------------------------------------------------------------------------------------
// The image at the cursor: asked to the server at every click (one image, about 8 KB).

let frameRequest = null;

async function showFrame(time) {
  const index = frameIndex(time, data.fs, data.n_frames);
  frameRequest?.abort();
  frameRequest = new AbortController();
  let image;
  try {
    const response = await fetch(data.urls.frame.replace(/\/0\/$/, `/${index}/`), { signal: frameRequest.signal });
    if (!response.ok) return;
    image = await response.json();
  } catch {
    return; // a newer click, or no connection: the old image stays
  }
  $("frame-time").textContent = `· ${formatTime(image.time)}`;
  const note = (text, x, y) => ({
    text, x, y, xref: "paper", yref: "paper", showarrow: false, font: { size: 10, color: COLOURS.ink },
  });
  Plotly.react(
    frameEl,
    [{ type: "heatmap", z: image.pixels, colorscale: BLUES, showscale: false, hovertemplate: "%{z:.3f}<extra></extra>" }],
    {
      margin: { l: 0, r: 0, t: 0, b: 0 },
      paper_bgcolor: "rgba(0,0,0,0)",
      xaxis: { visible: false, constrain: "domain" },
      yaxis: { visible: false, autorange: "reversed", scaleanchor: "x" }, // row 0 at the top: ventral
      annotations: [note("ventral", 0.5, 0.99), note("dorsal", 0.5, 0.01), note("R", 0.01, 0.5), note("L", 0.99, 0.5)],
    },
    { displayModeBar: false, responsive: true },
  );
}

function moveCursor(time) {
  state.cursor = Math.min(Math.max(0, time), data.duration);
  redrawShapes();
  showFrame(state.cursor);
}

// ---------------------------------------------------------------------------------------------------------------
// Creating, choosing, changing and deleting segments

const toolButtons = [...document.querySelectorAll(".segment-tools [data-kind]")];
const toolMessage = $("tool-message");
const HINT = toolMessage.textContent;
const OVERLAP = "A phase cannot overlap another phase: they would count the same breaths twice.";

function say(text, problem = false) {
  toolMessage.textContent = text;
  toolMessage.classList.toggle("problem", problem);
}

// A button chooses the kind of the next segment; the next drag on the timeline draws it. The same button again stops.
function chooseTool(kind) {
  state.tool = state.tool === kind ? null : kind;
  for (const button of toolButtons) button.setAttribute("aria-pressed", String(button.dataset.kind === state.tool));
  Plotly.relayout(timelineEl, { dragmode: state.tool ? "select" : "pan" });
  say(state.tool ? "Drag on the timeline to draw it. Press the button again to stop." : HINT);
}

function drawn(event) {
  Plotly.relayout(timelineEl, { selections: [] }); // the grey box of the selection goes away
  if (!state.tool || !event?.range?.x) return;
  const [start, end] = clampToFile(...event.range.x.map(Number), data.duration).map(round);
  const kind = state.tool;
  chooseTool(kind); // back to moving the timeline
  if (end - start < 0.1) return;
  const segment = kind === "exclusion"
    ? { category: "exclusion", label: "", phase_name: "", start, end }
    : { category: "phase", label: kind, phase_name: "", start, end };
  if (segment.category === "phase" && overlappingPhases([...state.segments, segment])) {
    say(OVERLAP, true);
    return;
  }
  state.segments.push(segment);
  select(segment);
  changed();
}

function select(segment) {
  state.selected = segment;
  render();
}

// New times for a segment (from the fields or from a drag): kept only if they make sense.
function changeTimes(segment, start, end) {
  [start, end] = clampToFile(start, end, data.duration).map(round);
  const moved = { ...segment, start, end };
  const others = state.segments.filter((s) => s !== segment);
  if (end - start < 0.1) {
    say("A segment must last at least 0.1 s.", true);
  } else if (moved.category === "phase" && overlappingPhases([...others, moved])) {
    say(OVERLAP, true);
  } else {
    Object.assign(segment, { start, end });
    say(HINT);
    changed();
    return;
  }
  render(); // the segment goes back where it was
}

const editor = {
  box: $("segment-editor"),
  name: $("editor-name"),
  type: $("editor-type"),
  typeLabel: $("editor-type-label"),
  start: $("editor-start"),
  end: $("editor-end"),
};

editor.name.addEventListener("change", () => {
  const s = state.selected;
  const name = editor.name.value.trim();
  if (s.category === "phase") s.phase_name = name;
  else s.label = name;
  changed();
});

editor.type.addEventListener("change", () => {
  state.selected.label = editor.type.value;
  changed();
});

// Only the field that changed is read: the other time stays as it is (the fields show a tenth of a second only).
for (const [field, which] of [[editor.start, "start"], [editor.end, "end"]]) {
  field.addEventListener("change", () => {
    const value = fieldTime(field.value, data.duration);
    field.setAttribute("aria-invalid", String(value === null));
    if (value === null) {
      say(`Write a time as mm:ss.s (e.g. 01:30.0), within the file (${formatTime(data.duration)}).`, true);
      return;
    }
    const s = state.selected;
    const [start, end] = which === "start" ? [value, s.end] : [s.start, value];
    if (end <= start) {
      field.setAttribute("aria-invalid", "true");
      say("A segment must end after it starts.", true);
      return;
    }
    changeTimes(s, start, end);
  });
}

// Typing not finished yet (no Enter, no click elsewhere) counts as a change: the browser asks before leaving.
for (const field of [editor.name, editor.start, editor.end]) {
  field.addEventListener("input", () => {
    state.unsaved = true;
    updateSaveButton();
  });
}

$("editor-delete").addEventListener("click", () => {
  state.segments = state.segments.filter((s) => s !== state.selected);
  state.selected = null;
  changed();
});

// ---------------------------------------------------------------------------------------------------------------
// The panel, the bar at the bottom, and the timeline: all drawn again from the state after every change

function render() {
  state.segments.sort((a, b) => a.start - b.start);
  $("segment-count").textContent = state.segments.length;

  const list = $("segment-list");
  list.replaceChildren(
    ...state.segments.map((s) => {
      const button = document.createElement("button");
      button.type = "button";
      button.setAttribute("aria-pressed", String(s === state.selected));
      const swatch = document.createElement("span");
      swatch.className = `swatch ${s.category === "phase" ? s.label : "exclusion"}`;
      const title = document.createElement("b");
      title.textContent = segmentTitle(s); // a name typed by a user is text, never HTML
      const rest = document.createTextNode(` · ${segmentKind(s)} · ${formatTime(s.start)} - ${formatTime(s.end)}`);
      button.append(swatch, title, rest);
      button.addEventListener("click", () => select(s === state.selected ? null : s));
      const item = document.createElement("li");
      item.append(button);
      return item;
    }),
  );

  const s = state.selected;
  editor.box.classList.toggle("is-empty", !s);
  if (s) {
    const isPhase = s.category === "phase";
    editor.name.value = isPhase ? s.phase_name : s.label;
    editor.name.placeholder = isPhase ? segmentKind(s).replace(" phase", "") : "e.g. cough";
    editor.type.hidden = !isPhase;
    editor.typeLabel.hidden = !isPhase;
    editor.type.value = isPhase ? s.label : "tidal";
    editor.start.value = formatTime(s.start);
    editor.end.value = formatTime(s.end);
    editor.start.removeAttribute("aria-invalid");
    editor.end.removeAttribute("aria-invalid");
  }

  $("process-summary").textContent = summaryText(state.segments, data.missing);
  const hasPhase = state.segments.some((x) => x.category === "phase");
  const process = processButton(state.status, state.unsaved, hasPhase, state.stale);
  Object.assign($("process-button"), { disabled: process.disabled, title: process.title });
  updateSaveButton();

  if (state.signals) redrawShapes();
}

// ---------------------------------------------------------------------------------------------------------------
// Saving: when the user presses Save. Nothing is sent before: the changes stay in the page.

const saveState = $("save-state");
const saveButton = $("save-button");
const csrfToken = document.querySelector("#information-tab [name=csrfmiddlewaretoken]").value;

function showSave(text, kind = "") {
  saveState.textContent = text;
  saveState.className = `save-state ${kind}`; // "pending" (yellow), "problem" (red), or nothing (green)
}

function updateSaveButton() {
  // While the recording is processed the server refuses new segments: the work would end on old ones.
  saveButton.disabled = state.saving || !state.unsaved || (state.status === "processing" && !state.stale);
}

async function save() {
  const version = state.version;
  state.saving = true;
  updateSaveButton();
  showSave("Saving...");
  let response = null;
  try {
    response = await fetch(data.urls.save, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ segments: state.segments.map(plain) }),
      credentials: "same-origin",
    });
  } catch {
    // no connection: said below
  }
  state.saving = false;
  const outcome = response ? saveOutcome(response) : "failed";
  if (outcome === "saved") {
    const answer = await response.json();
    showState(answer); // "To process", or "To segment" without a phase
    state.unsaved = state.version !== version; // a change made meanwhile waits for the next Save
    showSave(state.unsaved ? "Not saved yet" : "✓ saved", state.unsaved ? "pending" : "");
  } else if (outcome === "refused") {
    // The changes stay in the page, to be corrected and saved again.
    const answer = await response.json().catch(() => ({ errors: [] }));
    showSave(`Not saved: ${answer.errors.join(" ")}`, "problem");
  } else if (outcome === "signed-out") {
    showSave("Signed out, or the page is old: reload it. The changes were not saved.", "problem");
  } else {
    showSave(response ? `Not saved: the server answered ${response.status}.` : "Not saved: no connection to the server.", "problem");
  }
  render();
}

// ---------------------------------------------------------------------------------------------------------------
// Process: the work runs in the worker; the page asks how it is going every 2 seconds while it is Processing.

function showState(answer) {
  state.status = answer.status;
  state.stale = Boolean(answer.stale);
  const badge = $("recording-state");
  badge.textContent = answer.status_display;
  badge.className = `state ${answer.status}`;
  render();
}

async function startProcessing() {
  $("process-button").disabled = true;
  let response = null;
  try {
    response = await fetch(data.urls.process, { method: "POST", headers: { "X-CSRFToken": csrfToken }, credentials: "same-origin" });
  } catch {
    // no connection: said below
  }
  const answer = response ? await response.json().catch(() => ({})) : {};
  if (response?.status === 409) {
    poll(); // someone, or another window, started it already: follow that work
    return;
  }
  if (!response?.ok || response.redirected) {
    showSave(answer.error || "Process could not start: reload the page.", "problem");
    if (answer.status) showState(answer);
    render();
    return;
  }
  showState(answer);
  showSave(waitingText(0), "pending");
  poll();
}

let pollTimer = null;
let pollMisses = 0; // requests in a row without an answer: a short Wi-Fi blip is not the end of the work

function poll() {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(async () => {
    let answer = null;
    try {
      const response = await fetch(data.urls.status);
      if (response.ok && !response.redirected) answer = await response.json();
    } catch {
      // no connection: tried again below
    }
    if (!answer) {
      pollMisses += 1;
      if (pollMisses < 3) poll();
      else showSave("Cannot read the state of the work: reload the page.", "problem");
      return;
    }
    pollMisses = 0;
    showState(answer);
    if (answer.status === "processing" && !answer.stale) {
      showSave(waitingText(answer.seconds ?? 0), "pending");
      poll(); // still working: ask again in 2 seconds
    } else if (answer.status === "processing") {
      showSave("The last work did not finish: Process again.", "problem");
    } else {
      const { text, kind } = afterProcessing(answer.status, answer.error);
      showSave(text, kind);
    }
  }, 2000);
}

function changed() {
  state.version += 1;
  state.unsaved = true;
  showSave("Not saved yet", "pending");
  render();
}

window.addEventListener("beforeunload", (event) => {
  // Changes not saved, or a save on its way: the browser asks before leaving.
  if (state.unsaved || state.saving) event.preventDefault();
});

// ---------------------------------------------------------------------------------------------------------------
// The tabs of the panel: Segments and Information

const tabs = [...document.querySelectorAll("#panel-tabs [role=tab]")];
for (const tab of tabs) {
  tab.addEventListener("click", () => {
    for (const other of tabs) {
      const open = other === tab;
      other.setAttribute("aria-selected", String(open));
      $(other.getAttribute("aria-controls")).hidden = !open;
    }
  });
}

// ---------------------------------------------------------------------------------------------------------------

async function start() {
  render();
  for (const button of toolButtons) button.addEventListener("click", () => chooseTool(button.dataset.kind));
  saveButton.addEventListener("click", save);
  $("process-button").addEventListener("click", startProcessing);
  if (state.status === "processing" && !state.stale) {
    showSave(waitingText(0), "pending"); // the page opened while the work runs: follow it
    poll();
  } else if (state.stale) {
    showSave("The last work did not finish: Process again.", "problem");
  } else if (data.error) {
    showSave(data.error, "problem"); // why the last work failed, also after the page was closed
  }
  let answer = {};
  try {
    answer = await (await fetch(data.urls.signals)).json();
  } catch {
    // no connection, or an answer that is not JSON (the login page, after a long pause): the message below
  }
  if (!answer.signals) {
    const message = document.createElement("p");
    message.className = "problem";
    message.textContent = answer.error || "The signals could not be loaded: reload the page.";
    timelineEl.replaceChildren(message);
    for (const button of toolButtons) button.disabled = true;
    return;
  }
  state.signals = answer;
  await drawTimeline();
  await drawOverview();
  timelineEl.on("plotly_relayout", afterRelayout);
  timelineEl.on("plotly_click", (event) => moveCursor(event.points[0].x));
  timelineEl.on("plotly_selected", drawn);
  timelineEl.addEventListener("mousedown", pressBand);
  window.addEventListener("mousemove", moveInBand);
  window.addEventListener("mouseup", releaseBand);
  overviewEl.on("plotly_selected", (event) => {
    if (event?.range) zoomTo(...event.range.x.map(Number));
    Plotly.relayout(overviewEl, { selections: [] });
  });
  overviewEl.on("plotly_click", (event) => {
    const [from, to] = visibleRange();
    zoomTo(event.points[0].x - (to - from) / 2, event.points[0].x + (to - from) / 2);
  });
  showFrame(0);
}

start();
