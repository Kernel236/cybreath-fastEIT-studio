// The Review the breaths page: what Process produced, phase by phase. The breaths fastEIT found, marked on the
// signal it found them on as in its figure plot_breaths; the steps of a PEEP trial; the log; the tidal image with the
// regions of fastEIT. The data come from the page (json_script "review-data") and from two JSON views: the signals of
// the recording (as on the Segment page) and the data of the review (cybreath/review.py, from the tables of fastEIT).
// Nothing is computed here: the page finds the values of fastEIT, counts them for the legend and writes them.

import { follow, startWork } from "./process_bar.js";
import {
  imageShares,
  logSummary,
  markCounts,
  markText,
  nearestIndex,
  neighbour,
  rerunButton,
  shareText,
} from "./review_rules.js";
import { cutZones, elapsedText, formatTime, plotlyText, segmentTitle, waitingText } from "./segment_rules.js";
import { BLUES, COLOURS, LANE, drawOverview, drawTimeline, linkOverview, visibleRange, zoomTo } from "./timeline.js";

const $ = (id) => document.getElementById(id);
const data = JSON.parse($("review-data").textContent);
const Plotly = window.Plotly;
const timelineEl = $("timeline");
const overviewEl = $("overview");
const imageEl = $("tidal-image");
const csrfToken = document.querySelector("[name=csrfmiddlewaretoken]").value;

// The marks of fasteit.plotting.plot_breaths, in the order they are drawn.
const MARKS = {
  used: { symbol: "circle", color: COLOURS.tidal, sign: "●", name: "used" },
  valid: { symbol: "circle-open", color: COLOURS.tidal, sign: "○", name: "valid, not used" },
  flagged: { symbol: "triangle-up", color: COLOURS.peep_trial, sign: "▲", name: "flagged" },
  excluded: { symbol: "x", color: COLOURS.excluded, sign: "✕", name: "excluded" },
};
// The groups of regions drawn on the image (names of fastEIT's roi_masks) and the line of each.
const REGION_LINES = {
  "ventral dorsal": { color: COLOURS.ink, dash: "solid" },
  "right left": { color: COLOURS.ink, dash: "dash" },
  "layer_1 layer_2 layer_3 layer_4": { color: COLOURS.peep_trial, dash: "dot" },
};
const SIGNALS_TOP = LANE[0] - 0.03; // where the signals start, under the band of the segments (as in timeline.js)

const state = {
  review: null, // {signal, image, phases: [...]} from cybreath/review.py
  time: null, // seconds of each image, from the signals of the recording
  phase: null, // the phase shown in the panel
  breath: null, // the chosen breath, or null
  status: data.status,
  stale: data.stale,
  ringTrace: null, // the index of the trace of the ring around the chosen breath
};

// ---------------------------------------------------------------------------------------------------------------
// The timeline: the analysed signal with a mark per breath, then the signals of the ventilator

// What is cut, the exclusions, the phases in the band at the top, the steps of the trials shaded under it.
function shapes() {
  const band = (x0, x1, y0, y1, fill, extra = {}) => ({
    type: "rect", xref: "x", yref: "paper", x0, x1, y0, y1, fillcolor: fill, line: { width: 0 }, ...extra,
  });
  const all = cutZones(data.segments, data.duration).map(([from, to]) => band(from, to, 0, LANE[1], "rgba(110, 118, 128, 0.20)"));
  for (const phase of state.review.phases) {
    phase.steps.forEach((step, k) => {
      if (k % 2 === 0) all.push(band(step.start, step.end, 0, SIGNALS_TOP, "rgba(43, 43, 43, 0.05)"));
    });
  }
  for (const s of data.segments) {
    if (s.category === "exclusion") all.push(band(s.start, s.end, 0, LANE[0] - 0.01, "rgba(154, 154, 154, 0.35)"));
  }
  for (const s of data.segments) {
    if (s.category !== "phase") continue;
    const chosen = s.phase_name === state.phase?.name;
    all.push(
      band(s.start, s.end, LANE[0], LANE[1], `${COLOURS[s.label]}55`, {
        line: { color: chosen ? COLOURS.ink : COLOURS[s.label], width: chosen ? 2.5 : 1 },
        label: { text: plotlyText(segmentTitle(s)), font: { size: 11 }, textposition: "middle left" },
      }),
    );
  }
  return all;
}

// The PEEP of each step, over its shading: between the band of the phases and the signals.
function stepLabels() {
  return state.review.phases.flatMap((phase) =>
    phase.steps.map((step) => ({
      x: (step.start + step.end) / 2, y: SIGNALS_TOP, xref: "x", yref: "paper", yanchor: "bottom", showarrow: false,
      text: `PEEP ${step.peep_set ?? step.peep}`, font: { size: 10, color: COLOURS.ink },
    })),
  );
}

// One trace per kind of mark, every phase together: at the peak of each breath, on the analysed signal.
function markTraces() {
  const signal = state.review.signal;
  return Object.entries(MARKS).map(([mark, style]) => {
    const points = state.review.phases.flatMap((phase, p) =>
      phase.breaths.map((breath, b) => ({ breath, p, b })).filter(({ breath }) => breath.mark === mark),
    );
    return {
      type: "scattergl",
      mode: "markers",
      x: points.map(({ breath }) => breath.peak),
      y: points.map(({ breath }) => signal[nearestIndex(state.time, breath.peak)]),
      customdata: points.map(({ p, b }) => [p, b]),
      text: points.map(({ breath }) => plotlyText(`breath ${breath.id}: ${markText(breath)}`)),
      hovertemplate: "%{text}<extra></extra>",
      yaxis: "y",
      marker: { symbol: style.symbol, color: style.color, size: 8, line: { width: 1.5, color: style.color } },
      name: style.name,
    };
  });
}

function ring() {
  const breath = state.breath;
  const x = breath ? [breath.peak] : [];
  const y = breath ? [state.review.signal[nearestIndex(state.time, breath.peak)]] : [];
  return { x, y };
}

async function drawSignals(signals) {
  const rows = [{ name: "analysed", unit: "a.u.", values: state.review.signal }, ...signals.signals.slice(1)];
  const traces = markTraces();
  state.ringTrace = rows.length + traces.length;
  traces.push({
    type: "scatter", mode: "markers", yaxis: "y", hoverinfo: "skip", ...ring(),
    marker: { symbol: "circle-open", size: 18, color: COLOURS.ink, line: { width: 2 } },
  });
  await drawTimeline(timelineEl, {
    time: state.time, rows, duration: data.duration, shapes: shapes(), traces, annotations: stepLabels(),
  });
  await drawOverview(overviewEl, { time: state.time, values: state.review.signal, duration: data.duration });
  linkOverview(timelineEl, overviewEl, data.duration);
  timelineEl.on("plotly_click", (event) => {
    const mark = event.points.find((point) => Array.isArray(point.customdata));
    if (mark) {
      const [p, b] = mark.customdata;
      choose(state.review.phases[p], state.review.phases[p].breaths[b]);
      return;
    }
    const x = event.points[0]?.x;
    const phase = state.review.phases.find((ph) => ph.start <= x && x <= ph.end);
    if (phase) choose(phase, null);
  });
}

// The chosen breath in view, and the ring around it.
function showOnTimeline() {
  if (!timelineEl.layout) return; // no timeline: an analysis made before this page
  Plotly.relayout(timelineEl, { shapes: shapes() });
  const { x, y } = ring();
  Plotly.restyle(timelineEl, { x: [x], y: [y] }, [state.ringTrace]);
  const breath = state.breath;
  if (!breath) return;
  const [from, to] = visibleRange(timelineEl);
  if (breath.peak < from || breath.peak > to) zoomTo(timelineEl, breath.peak - (to - from) / 2, breath.peak + (to - from) / 2, data.duration);
}

// ---------------------------------------------------------------------------------------------------------------
// The tidal image of the recording, with the regions of fastEIT

function drawImage() {
  const image = state.review.image;
  if (!image) return;
  const lung = image.tiv_map.map((row) => row.map((value) => (value === null ? 0 : 1)));
  const outline = (z, line) => ({
    type: "contour", z, showscale: false, hoverinfo: "skip",
    contours: { start: 0.5, end: 0.5, size: 1, coloring: "none" }, line: { width: 1.5, ...line },
  });
  const traces = [
    { type: "heatmap", z: image.tiv_map, colorscale: BLUES, showscale: false, hovertemplate: "%{z:.3f}<extra></extra>" },
    outline(lung, { color: COLOURS.ink, width: 1 }),
  ];
  for (const box of document.querySelectorAll("#regions input")) {
    if (!box.checked) continue;
    for (const name of box.value.split(" ")) traces.push(outline(image.regions[name], REGION_LINES[box.value]));
  }
  const note = (text, x, y) => ({
    text, x, y, xref: "paper", yref: "paper", showarrow: false, font: { size: 10, color: COLOURS.ink },
  });
  Plotly.react(
    imageEl,
    traces,
    {
      margin: { l: 0, r: 0, t: 0, b: 0 },
      paper_bgcolor: "rgba(0,0,0,0)",
      showlegend: false,
      xaxis: { visible: false, constrain: "domain" },
      yaxis: { visible: false, autorange: "reversed", scaleanchor: "x" }, // row 0 at the top: ventral
      annotations: [note("ventral", 0.5, 0.99), note("dorsal", 0.5, 0.01), note("R", 0.01, 0.5), note("L", 0.99, 0.5)],
    },
    { displayModeBar: false, responsive: true },
  );
}

// The shares of fastEIT next to each group of regions: of the phase, or of the step of the chosen breath.
function showShares() {
  const { label, shares } = imageShares(state.phase, state.breath);
  $("shares-label").textContent = label ? `· ${label}` : "";
  for (const box of document.querySelectorAll("#regions input")) {
    box.closest("label").querySelector(".share").textContent = shareText(shares, box.value.split(" "));
  }
}

// ---------------------------------------------------------------------------------------------------------------
// The panel: one phase at a time, with its breaths, its steps and its log

const element = (tag, text = "", className = "") => {
  const el = document.createElement(tag);
  el.textContent = text; // the names typed by the users stay text
  if (className) el.className = className;
  return el;
};
// A value of fastEIT written for reading: one decimal (whole numbers for volumes); "-" when fastEIT has none.
const value = (number, unit, digits = 1) =>
  number === null || number === undefined ? "-" : `${Number(number.toFixed(digits))} ${unit}`.trim();

function choose(phase, breath) {
  state.phase = phase;
  state.breath = breath;
  render();
  showOnTimeline();
}

function renderPhaseTabs() {
  const tabs = state.review.phases.map((phase) => {
    const button = element("button", "", "phase-tab");
    button.type = "button";
    button.setAttribute("aria-pressed", String(phase === state.phase));
    button.append(element("span", "", `swatch ${phase.type}`), element("span", phase.name));
    button.addEventListener("click", () => choose(phase, null));
    return button;
  });
  $("phase-tabs").replaceChildren(...tabs);
}

function renderBreaths() {
  const phase = state.phase;
  const parts = [];
  if (phase.status !== "done") {
    const what = phase.status === "needs_steps" ? "This PEEP trial needs its steps." : "fastEIT could not analyse this phase.";
    parts.push(element("p", what, "problem"), element("p", phase.message, "note-small"));
    $("breaths-tab").replaceChildren(...parts);
    return;
  }
  const counts = markCounts(phase.breaths);
  const legend = element("p", "", "breath-legend");
  legend.append(element("span", `${phase.breaths.length} found`));
  for (const [mark, style] of Object.entries(MARKS)) {
    if (counts[mark]) legend.append(element("span", `${style.sign} ${counts[mark]} ${style.name}`, `mark-${mark}`));
  }
  const span = element(
    "p",
    `${formatTime(phase.start)} - ${formatTime(phase.end)} · ${elapsedText(phase.end - phase.start)} min`,
    "note-small",
  );
  parts.push(legend, span);

  const breath = state.breath;
  if (!breath) {
    parts.push(element("p", "Click a breath on the timeline, or use the arrows ← →.", "note-small"));
    $("breaths-tab").replaceChildren(...parts);
    return;
  }
  const card = element("div", "", "breath-card");
  const head = element("div", "", "breath-head");
  const previous = element("button", "◀", "button quiet");
  const next = element("button", "▶", "button quiet");
  previous.type = next.type = "button";
  previous.title = "The breath before (←)";
  next.title = "The breath after (→)";
  previous.addEventListener("click", () => choose(phase, neighbour(phase.breaths, breath, -1)));
  next.addEventListener("click", () => choose(phase, neighbour(phase.breaths, breath, 1)));
  head.append(element("h3", `Breath ${breath.id} · ${formatTime(breath.peak)}`), previous, next);
  const facts = element("dl", "", "breath-facts");
  const fact = (name, text, className = "") => facts.append(element("dt", name), element("dd", text, className));
  fact("fastEIT", markText(breath), `mark-${breath.mark}`);
  fact("start · peak · end", `${formatTime(breath.start)} · ${formatTime(breath.peak)} · ${formatTime(breath.end)}`);
  if (phase.type === "peep_trial") fact("step", breath.step === null ? "between the steps" : `${breath.step} · PEEP set ${breath.peep_set}`);
  fact("PEEP · plateau", `${value(breath.peep, "")} · ${value(breath.plateau, "cmH2O")}`);
  fact("ΔP", value(breath.driving_pressure, "cmH2O"));
  fact("Vt", value(breath.tidal_volume, "mL", 0));
  fact("ventral / dorsal", shareText(breath.share, ["ventral", "dorsal"]));
  fact("right / left", shareText(breath.share, ["right", "left"]));
  card.append(head, facts);
  parts.push(card);
  $("breaths-tab").replaceChildren(...parts);
}

function renderSteps() {
  const phase = state.phase;
  $("tab-steps").hidden = phase.type !== "peep_trial";
  if (phase.type !== "peep_trial") return;
  if (!phase.steps.length) {
    $("steps-tab").replaceChildren(element("p", "No steps: fastEIT could not split this trial.", "note-small"));
    return;
  }
  const table = element("table", "", "steps-table");
  const head = element("tr");
  for (const name of ["step", "PEEP set", "measured", "breaths used", "ΔP", "Vt mL"]) head.append(element("th", name));
  table.append(element("thead"));
  table.tHead.append(head);
  const body = element("tbody");
  for (const step of phase.steps) {
    const row = element("tr");
    const used = element("td", `${step.n_analysed} / ${step.n_breaths}`, step.enough ? "" : "problem");
    if (!step.enough) used.title = "Not enough breaths for fastEIT.";
    row.append(
      element("td", String(step.step)), element("td", value(step.peep_set, "")), element("td", value(step.peep, "")),
      used, element("td", value(step.driving_pressure, "")), element("td", value(step.tidal_volume, "", 0)),
    );
    row.tabIndex = 0;
    row.title = "Show this step on the timeline";
    const show = () => {
      choose(phase, phase.breaths.find((b) => b.step === step.step && b.mark === "used") ?? null);
      zoomTo(timelineEl, step.start - 5, step.end + 5, data.duration);
    };
    row.addEventListener("click", show);
    row.addEventListener("keydown", (event) => event.key === "Enter" && show());
    body.append(row);
  }
  table.append(body);
  $("steps-tab").replaceChildren(table);
}

const LEVEL_SIGNS = { ok: "✓", info: "·", warning: "⚠" };

function renderLog() {
  const log = state.phase.log;
  if (!log.length) {
    $("log-tab").replaceChildren(element("p", "No log: fastEIT did not analyse this phase.", "note-small"));
    return;
  }
  const parts = [element("p", logSummary(log), "log-summary")];
  const layers = new Map(); // the lines of each step of fastEIT, in their order
  for (const line of log) layers.set(line.layer, [...(layers.get(line.layer) ?? []), line]);
  for (const [layer, lines] of layers) {
    const list = element("ul", "", "log-list");
    for (const line of lines) {
      const item = element("li", "", `log-${line.level}`);
      item.append(element("span", LEVEL_SIGNS[line.level] ?? "·", "log-sign"), element("span", line.message));
      list.append(item);
    }
    parts.push(element("h3", layer.replaceAll("_", " ")), list);
  }
  $("log-tab").replaceChildren(...parts);
}

// The bar: one line for every phase, the warnings of fastEIT, and Rerun.
function renderBar() {
  const phases = state.review.phases.map((phase) => {
    if (phase.status === "needs_steps") return `${phase.name}: needs steps`;
    if (phase.status !== "done") return `${phase.name}: not analysed`;
    if (phase.type === "peep_trial") return `${phase.name}: ${phase.steps.length} steps, ${phase.n_used} used`;
    return `${phase.name}: ${phase.n_used} breaths used`;
  });
  // The log of the preprocessing is in every phase: a warning counts once.
  const warnings = new Set(
    state.review.phases.flatMap((phase) => phase.log.filter((l) => l.level === "warning").map((l) => `${l.layer} ${l.message}`)),
  ).size;
  if (warnings) phases.push(`${warnings} warning${warnings === 1 ? "" : "s"}`);
  $("process-summary").textContent = phases.join(" · ");
}

function render() {
  renderPhaseTabs();
  renderBreaths();
  renderSteps();
  renderLog();
  showShares();
  if ($("tab-steps").hidden && $("tab-steps").getAttribute("aria-selected") === "true") openTab($("tab-breaths"));
}

// ---------------------------------------------------------------------------------------------------------------
// Rerun: Process again, with the same segments

function showWork(text, kind = "") {
  $("work-state").textContent = text;
  $("work-state").className = `save-state ${kind}`;
}

function showState(answer) {
  state.status = answer.status;
  state.stale = Boolean(answer.stale);
  $("recording-state").textContent = answer.status_display;
  $("recording-state").className = `state ${answer.status}`;
  const button = rerunButton(state.status, state.stale);
  Object.assign($("rerun-button"), { disabled: button.disabled, title: button.title });
}

function followWork() {
  follow(
    data.urls.status,
    (answer) => {
      showState(answer);
      if (answer.status === "processing" && !answer.stale) showWork(waitingText(answer.seconds ?? 0), "pending");
      else if (answer.status === "processing") showWork("The last work did not finish: Rerun.", "problem");
      else if (answer.status === "to_review") location.reload(); // the new analysis
      else showWork(answer.error || "Not processed: open the Segment page.", "problem");
    },
    () => showWork("Cannot read the state of the work: reload the page.", "problem"),
  );
}

async function rerun() {
  $("rerun-button").disabled = true;
  const { response, answer } = await startWork(data.urls.process, csrfToken);
  if (response?.status === 409) {
    followWork(); // someone, or another window, started it already
    return;
  }
  if (!response?.ok || response.redirected) {
    showWork(answer.error || "Rerun could not start: reload the page.", "problem");
    if (answer.status) showState(answer);
    return;
  }
  showState(answer);
  showWork(waitingText(0), "pending");
  followWork();
}

// ---------------------------------------------------------------------------------------------------------------

const tabs = [...document.querySelectorAll("#panel-tabs [role=tab]")];

function openTab(tab) {
  for (const other of tabs) {
    const open = other === tab;
    other.setAttribute("aria-selected", String(open));
    $(other.getAttribute("aria-controls")).hidden = !open;
  }
}

for (const tab of tabs) tab.addEventListener("click", () => openTab(tab));

document.addEventListener("keydown", (event) => {
  if (!state.phase || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
  if (event.target instanceof Element && event.target.closest("input, select, textarea, [contenteditable]")) return; // typing
  event.preventDefault();
  choose(state.phase, neighbour(state.phase.breaths, state.breath, event.key === "ArrowRight" ? 1 : -1));
});

for (const box of document.querySelectorAll("#regions input")) box.addEventListener("change", drawImage);
$("rerun-button").addEventListener("click", rerun);

function fail(text) {
  const message = element("p", text, "problem");
  timelineEl.replaceChildren(message);
}

async function start() {
  showState({ status: data.status, status_display: $("recording-state").textContent, stale: data.stale });
  if (state.status === "processing" && !state.stale) {
    showWork(waitingText(0), "pending"); // the page opened while a Rerun runs: follow it
    followWork();
  } else if (data.error) {
    showWork(data.error, "problem");
  }
  let review = {};
  let signals = {};
  try {
    [review, signals] = await Promise.all([
      fetch(data.urls.data).then((r) => r.json()),
      fetch(data.urls.signals).then((r) => r.json()),
    ]);
  } catch {
    // no connection, or an answer that is not JSON (the login page, after a long pause): the message below
  }
  if (!review.phases) {
    fail("The review could not be loaded: reload the page.");
    return;
  }
  state.review = review;
  state.phase = review.phases[0];
  renderBar();
  render();
  if (!review.signal) {
    fail("No breaths to draw: Rerun to see them here."); // the page says why, above
    return;
  }
  if (!signals.time) {
    fail(signals.error || "The signals could not be loaded: reload the page.");
    return;
  }
  state.time = signals.time;
  drawImage();
  await drawSignals(signals);
}

start();
