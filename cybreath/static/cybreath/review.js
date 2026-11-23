// The Review the breaths page: what Process produced, phase by phase. The breaths fastEIT found, marked on the
// signal it found them on as in its figure plot_breaths; the steps of a PEEP trial; the log; the tidal image with the
// regions of fastEIT. The data come from the page (json_script "review-data") and from two JSON views: the signals of
// the recording (as on the Segment page) and the data of the review (cybreath/review.py, from the tables of fastEIT).
// Nothing is computed here: the page finds the values of fastEIT, counts them for the legend and writes them.
// The changes (breaths to exclude, PEEP steps placed by hand) stay in the page until Rerun, which sends them all
// with one request (views.apply_review): saved and processed, or nothing.

import { logElements } from "./log_panel.js";
import { follow, startWork } from "./process_bar.js";
import {
  barSummary,
  blockFromTimes,
  blockLimits,
  blockTimes,
  breathExclusion,
  breathIndexAt,
  fastEITBlocks,
  imageShares,
  markCounts,
  markText,
  moveBlock,
  firstPhaseToWork,
  neighbour,
  nextToLook,
  nextBlock,
  peepLevel,
  pendingText,
  plural,
  pressureSource,
  readingLines,
  readingText,
  rerunButton,
  rerunQuestion,
  resizeBlock,
  reviewExclusionOf,
  sameForEveryStep,
  samePhase,
  shareText,
  stepText,
  stepsAsBlocks,
  STEPS_NOTE,
  stepsToSend,
  vtText,
  withTyped,
  workOver,
} from "./review_rules.js";
import {
  cutZones,
  elapsedText,
  formatTime,
  grabPart,
  nearestIndex,
  plotlyText,
  segmentTitle,
  timelineGeometry,
  waitingText,
} from "./segment_rules.js";
import {
  axisOf,
  BLUES,
  COLOURS,
  drawOverview,
  drawTimeline,
  linkOverview,
  visibleRange,
  wholeFileButton,
  zoomTo,
} from "./timeline.js";
import { keyboardTabs } from "./tabs.js";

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

const state = {
  review: null, // {signal, image, phases: [...]} from cybreath/review.py
  time: null, // seconds of each image, from the signals of the recording
  phase: null, // the phase shown in the panel
  breath: null, // the chosen breath, or null
  status: data.status,
  stale: data.stale,
  ringTrace: null, // the index of the trace of the ring around the chosen breath
  pending: [], // the breaths to exclude at Rerun: {start, end, label}
  restore: [], // the exclusions of an earlier review to take away at Rerun (their ids): breaths brought back
  blocks: new Map(), // the steps placed by hand being edited, by trial phase: [{first, last, peep, ...}]
  stepsChanged: false, // the steps placed by hand change at Rerun
  chosenBlock: null, // the index of the block chosen in the Steps tab
  geometry: null, // where the band and the signals go on the timeline (timelineGeometry)
};

// ---------------------------------------------------------------------------------------------------------------
// The timeline: the analysed signal with a mark per breath, then the signals of the ventilator

// The steps of a trial as the timeline shows them: those placed by hand while they are edited (or were saved),
// else those fastEIT found. Never both: they are the same steps.
function shownSteps(phase) {
  const blocks = state.blocks.get(phase.name);
  if (blocks?.length) return blocks.map((block) => ({ ...blockTimes(phase.breaths, block), peep: block.peep ?? "?", byHand: true }));
  return phase.steps.map((step) => ({ start: step.start, end: step.end, peep: peepLevel(step), byHand: false }));
}

// What is cut, the exclusions, the steps shaded over the signals; in the band at the top, one row: the colour of
// each phase, over it the steps of a trial with their PEEP (bottom centre; those placed by hand darker: they are
// dragged there), and over everything the outline of each phase with its name (top left), always readable.
function shapes() {
  const band = (x0, x1, y0, y1, fill, extra = {}) => ({
    type: "rect", xref: "x", yref: "paper", x0, x1, y0, y1, fillcolor: fill, line: { width: 0 }, ...extra,
  });
  const [laneBottom] = state.geometry.lane;
  const signalsTop = state.geometry.domains[0][1];
  const all = cutZones(data.segments, data.duration).map(([from, to]) => band(from, to, 0, 1, "rgba(110, 118, 128, 0.20)"));
  for (const phase of state.review.phases) {
    for (const step of shownSteps(phase)) {
      // Every step shaded, a thin line between two steps.
      all.push(band(step.start, step.end, 0, signalsTop, "rgba(43, 43, 43, 0.06)", { line: { color: "rgba(43, 43, 43, 0.3)", width: 1 } }));
    }
  }
  for (const s of data.segments) {
    if (s.category === "exclusion") all.push(band(s.start, s.end, 0, signalsTop, "rgba(154, 154, 154, 0.35)"));
  }
  for (const exclusion of state.pending) {
    // With the margin fastEIT adds: what Rerun will exclude, dotted until then.
    all.push(
      band(exclusion.start - data.margin, exclusion.end + data.margin, 0, signalsTop, "rgba(154, 154, 154, 0.25)", {
        line: { color: COLOURS.excluded, dash: "dot" },
      }),
    );
  }
  const phases = data.segments.filter((s) => s.category === "phase");
  for (const s of phases) all.push(band(s.start, s.end, laneBottom, 1, `${COLOURS[s.label]}55`));
  for (const phase of state.review.phases) {
    shownSteps(phase).forEach((step, k) => {
      const chosen = step.byHand && phase === state.phase && k === state.chosenBlock;
      all.push(
        band(step.start, step.end, laneBottom, 1, step.byHand ? "rgba(43, 43, 43, 0.28)" : "rgba(43, 43, 43, 0.08)", {
          line: { color: COLOURS.ink, width: chosen ? 2.5 : step.byHand ? 1 : 0.5 },
          label: { text: `PEEP ${step.peep}`, font: { size: 9 }, textposition: "bottom center" },
        }),
      );
    });
  }
  for (const s of phases) {
    const chosen = samePhase(s, state.phase);
    all.push(
      band(s.start, s.end, laneBottom, 1, "rgba(0, 0, 0, 0)", {
        line: { color: chosen ? COLOURS.ink : COLOURS[s.label], width: chosen ? 2.5 : 1 },
        label: { text: plotlyText(segmentTitle(s)), font: { size: 9 }, textposition: "top left" },
      }),
    );
  }
  return all;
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
  if (!breath) return { x: [], y: [] };
  return { x: [breath.peak], y: [state.review.signal[nearestIndex(state.time, breath.peak)]] };
}

// The readings of fastEIT on the pressure curve: shown or hidden (their two traces).
$("show-readings").addEventListener("change", (event) => {
  if (timelineEl.layout && state.readingTraces?.length) {
    Plotly.restyle(timelineEl, { visible: event.target.checked }, state.readingTraces);
  }
});

async function drawSignals(signals) {
  const rows = [{ name: "analysed", unit: "a.u.", values: state.review.signal }, ...signals.signals.slice(1)];
  const traces = markTraces();
  state.ringTrace = rows.length + traces.length;
  traces.push({
    type: "scatter", mode: "markers", yaxis: "y", hoverinfo: "skip", ...ring(),
    marker: { symbol: "circle-open", size: 18, color: COLOURS.ink, line: { width: 2 } },
  });
  // Where fastEIT read PEEP and plateau, on the row of the curve it read them on (none before fastEIT 0.7.0a5):
  // a stroke over each window at the value read, as its figure plot_pressure_readings.
  const pressureRow = rows.findIndex((row) => row.name === state.review.pressure_channel);
  state.readingTraces = [];
  const kinds = [["peep", COLOURS.tidal, "PEEP read"], ["plateau", COLOURS.peep_trial, "plateau read"]];
  for (const [kind, colour, name] of pressureRow > 0 ? kinds : []) {
    const { x, y } = readingLines(state.review.phases, kind);
    if (!x.length) continue;
    state.readingTraces.push(rows.length + traces.length);
    traces.push({
      type: "scattergl", mode: "lines", x, y, yaxis: axisOf(pressureRow), name, visible: $("show-readings").checked,
      line: { color: colour, width: 3 }, hovertemplate: `${name} %{y:.1f} cmH2O<extra></extra>`,
    });
  }
  $("readings-toggle").hidden = !state.readingTraces.length;
  state.geometry = timelineGeometry(rows.length);
  await drawTimeline(timelineEl, {
    time: state.time, rows, duration: data.duration, geometry: state.geometry, shapes: shapes(), traces,
  });
  await drawOverview(overviewEl, { time: state.time, values: state.review.signal, duration: data.duration });
  linkOverview(timelineEl, overviewEl, data.duration);
  wholeFileButton($("whole-file"), timelineEl, data.duration);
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

// The tidal image of the recording, or of the chosen breath (breathMap, fastEIT's breath_tiv_map): the same lung
// mask and regions over it, so the two can be compared.
function drawImage(breathMap = null) {
  const image = state.review.image;
  if (!image) return;
  const lung = image.tiv_map.map((row) => row.map((value) => (value === null ? 0 : 1)));
  const outline = (z, line) => ({
    type: "contour", z, showscale: false, hoverinfo: "skip",
    contours: { start: 0.5, end: 0.5, size: 1, coloring: "none" }, line: { width: 1.5, ...line },
  });
  const traces = [
    {
      type: "heatmap", z: breathMap ?? image.tiv_map, colorscale: BLUES, showscale: false,
      hovertemplate: "%{z:.3f}<extra></extra>",
    },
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
/** A button made of one symbol, with the words a screen reader says, and a mouse shows (title). */
const labelled = (control, words) => {
  control.setAttribute("aria-label", words);
  control.title = words;
  return control;
};

const button = (text, onClick, className = "button quiet") => {
  const b = element("button", text, className);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
};
// A value of fastEIT written for reading: one decimal (whole numbers for volumes); "-" when fastEIT has none.
const value = (number, unit, digits = 1) =>
  number === null || number === undefined ? "-" : `${Number(number.toFixed(digits))} ${unit}`.trim();

function choose(phase, breath) {
  state.phase = phase;
  state.breath = breath;
  render();
  showOnTimeline();
  showBreathImage(breath);
}

let imageRequest = null;

// The image of the chosen breath, asked to the server (saved by Process); the recording's when none is chosen, or
// when the analysis has no images of its breaths (made before fastEIT 0.7.0a2).
async function showBreathImage(breath) {
  imageRequest?.abort();
  $("image-title").textContent = "Tidal image of the recording";
  if (!breath || !state.review.image) {
    drawImage();
    return;
  }
  imageRequest = new AbortController();
  let answer = null;
  try {
    const url = data.urls.breath_image.replace(/\/0\/image\/$/, `/${breath.id}/image/`);
    const response = await fetch(url, { signal: imageRequest.signal });
    if (response.ok) answer = await response.json();
  } catch {
    return; // a newer choice, or no connection: the image stays
  }
  if (!answer) {
    drawImage();
    return;
  }
  $("image-title").textContent = `TIV image of breath ${breath.id}`;
  drawImage(answer.tiv_map);
}

function renderPhaseTabs() {
  const tabs = state.review.phases.map((phase) => {
    const button = element("button", "", "phase-tab");
    button.type = "button";
    button.setAttribute("aria-pressed", String(phase === state.phase));
    button.append(element("span", "", `swatch ${phase.type}`), element("span", phase.name));
    if (phase.status !== "done") {
      // The phase that stops the approval: a mark on its tab, said in words to a screen reader.
      button.classList.add("needs-work");
      button.append(element("span", phase.status === "needs_steps" ? " needs its steps" : " not analysed", "visually-hidden"));
    }
    button.addEventListener("click", () => choose(phase, null));
    return button;
  });
  $("phase-tabs").replaceChildren(...tabs);
}

function renderBreaths() {
  const phase = state.phase;
  const notes = [];
  if (phase.status !== "done") {
    // A trial without steps still has its breaths (of the preprocessing): they are shown, and the steps go on them.
    const what =
      phase.status === "needs_steps"
        ? "This PEEP trial needs its steps: place them in the Steps tab."
        : "fastEIT could not analyse this phase.";
    notes.push(element("p", what, "problem"), element("p", phase.message, "note-small"));
    if (!phase.breaths.length) {
      $("breaths-tab").replaceChildren(...notes, element("p", NO_BREATHS, "warning"));
      return;
    }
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
  const parts = [...notes, legend, span];

  const breath = state.breath;
  if (!breath) {
    parts.push(element("p", "Click a breath on the timeline, or use the arrows ← →; F jumps to the next one flagged or not used.", "note-small"));
    $("breaths-tab").replaceChildren(...parts);
    return;
  }
  const card = element("div", "", "breath-card");
  const head = element("div", "", "breath-head");
  const previous = element("button", "◀", "button quiet");
  const next = element("button", "▶", "button quiet");
  previous.type = next.type = "button";
  previous.title = "The breath before (←)";
  previous.setAttribute("aria-label", "The breath before");
  next.setAttribute("aria-label", "The breath after");
  next.title = "The breath after (→)";
  previous.addEventListener("click", () => choose(phase, neighbour(phase.breaths, breath, -1)));
  next.addEventListener("click", () => choose(phase, neighbour(phase.breaths, breath, 1)));
  head.append(element("h3", `Breath ${breath.id} · ${formatTime(breath.peak)}`), previous, next);
  const facts = element("dl", "", "breath-facts");
  const fact = (name, text, className = "") => facts.append(element("dt", name), element("dd", text, className));
  fact("fastEIT", markText(breath), `mark-${breath.mark}`);
  fact("start · peak · end", `${formatTime(breath.start)} · ${formatTime(breath.peak)} · ${formatTime(breath.end)}`);
  if (phase.type === "peep_trial") fact("step", stepText(phase, breath) || "between the steps");
  fact("PEEP", readingText(breath, "peep"));
  fact("plateau", readingText(breath, "plateau"));
  fact("ΔP", value(breath.driving_pressure, "cmH2O"));
  fact("Vt", vtText(breath));
  fact("ventral / dorsal", shareText(breath.share, ["ventral", "dorsal"]));
  fact("right / left", shareText(breath.share, ["right", "left"]));
  card.append(head, facts);
  if (breath.mark !== "excluded" && state.status !== "approved") {
    const pending = isPending(breath);
    card.append(button(pending ? "Keep this breath (X)" : "Exclude this breath (X)", () => toggleExclusion(breath)));
    if (pending) card.append(element("span", " excluded at Rerun", "note-small"));
  } else if (breath.mark === "excluded" && state.status !== "approved") {
    if (reviewExclusionOf(breath, data.segments)) {
      const back = isRestored(breath);
      card.append(button(back ? "Keep it excluded (X)" : "Bring this breath back (X)", () => toggleRestore(breath)));
      if (back) card.append(element("span", " back at Rerun", "note-small"));
    } else {
      card.append(element("p", "Excluded on the Segment page: remove the exclusion there.", "note-small"));
    }
  }
  parts.push(card);
  $("breaths-tab").replaceChildren(...parts);
}

// ---------------------------------------------------------------------------------------------------------------
// The changes, applied by Rerun: breaths to exclude and the steps placed by hand

const isPending = (breath) => state.pending.some((e) => e.start === breathExclusion(breath).start);
const isRestored = (breath) => state.restore.includes(reviewExclusionOf(breath, data.segments)?.id);
const hasChanges = () => state.pending.length > 0 || state.restore.length > 0 || state.stepsChanged;

function toggleRestore(breath) {
  const id = reviewExclusionOf(breath, data.segments).id;
  const index = state.restore.indexOf(id);
  if (index >= 0) state.restore.splice(index, 1);
  else state.restore.push(id);
  changed();
}

function toggleExclusion(breath) {
  const exclusion = breathExclusion(breath);
  const index = state.pending.findIndex((e) => e.start === exclusion.start);
  if (index >= 0) state.pending.splice(index, 1);
  else state.pending.push(exclusion);
  changed();
}

// After a change: the panel, the bar and the timeline.
function changed() {
  render();
  renderBar();
  showOnTimeline();
}

// Steps in seconds as blocks of breaths of the phase, with their values; a step with no breath inside is left out.
// The blocks of a trial phase: those being edited, else the steps placed by hand saved before (inside this phase),
// else none for a trial that needs its steps; null (not editing) for a trial with the steps of fastEIT.
function blocksOf(phase) {
  if (phase.type !== "peep_trial") return null;
  if (!state.blocks.has(phase.name)) {
    const saved = stepsAsBlocks(phase, data.steps);
    if (!saved.length && phase.status !== "needs_steps") return null;
    state.blocks.set(phase.name, saved);
  }
  return state.blocks.get(phase.name);
}

// "Edit the steps": the steps of fastEIT become blocks placed by hand, to correct one (fastEITBlocks).
function editSteps(phase) {
  state.blocks.set(phase.name, fastEITBlocks(phase));
  state.chosenBlock = null;
  state.stepsChanged = true;
  changed();
}

function changeBlock(phase, k, block) {
  state.blocks.get(phase.name)[k] = block;
  state.chosenBlock = k;
  state.stepsChanged = true;
  changed();
}

// The centre of the part of the file on the timeline: where the first block goes.
function viewCentre() {
  if (!timelineEl.layout) return (state.phase.start + state.phase.end) / 2;
  const [from, to] = visibleRange(timelineEl);
  return (from + to) / 2;
}

// The steps found by fastEIT: a row per step; a click shows it on the timeline.
function stepsTable(phase) {
  const table = element("table", "", "steps-table");
  const head = element("tr");
  for (const name of ["step", "PEEP set", "PEEP", "PEEP measured", "breaths used", "ΔP", "ΔP from", "Vt mL"]) {
    head.append(element("th", name));
  }
  table.append(element("thead"));
  table.tHead.append(head);
  const body = element("tbody");
  for (const step of phase.steps) {
    const row = element("tr");
    const used = element("td", `${step.n_analysed} / ${step.n_breaths}`, step.enough ? "" : "problem");
    if (!step.enough) used.title = "Not enough breaths for fastEIT.";
    row.append(
      element("td", String(step.step)), element("td", value(step.peep_set, "")), element("td", value(step.peep, "")),
      element("td", value(step.peep_measured, "")), used, element("td", value(step.driving_pressure, "")),
      element("td", pressureSource(step)), element("td", value(step.tidal_volume, "", 0)),
    );
    row.tabIndex = 0;
    row.title = "Show this step on the timeline";
    const show = () => {
      choose(phase, phase.breaths.find((b) => b.step === step.step && b.mark === "used") ?? null);
      if (timelineEl.layout) zoomTo(timelineEl, step.start - 5, step.end + 5, data.duration);
    };
    row.addEventListener("click", show);
    row.addEventListener("keydown", (event) => event.key === "Enter" && show());
    body.append(row);
  }
  table.append(body);
  return table;
}

// The blocks placed by hand: one line each; a click chooses it.
function blockList(phase, blocks) {
  const list = element("ol", "", "block-list");
  list.id = "block-list"; // redrawn alone when a value of the chosen block is typed
  blocks.forEach((block, k) => {
    const { start, end } = blockTimes(phase.breaths, block);
    const breaths = block.last - block.first + 1;
    const text = `${plural(breaths, "breath")} · ${formatTime(start)} - ${formatTime(end)} · PEEP ${block.peep ?? "?"}`;
    const item = button(text, () => {
      state.chosenBlock = k;
      changed();
    }, "block-item");
    item.setAttribute("aria-pressed", String(k === state.chosenBlock));
    const line = element("li");
    line.append(item);
    list.append(line);
  });
  return list;
}

// The chosen block: its breaths, where it is, its PEEP and the values known.
function blockEditor(phase, blocks, k) {
  const block = blocks[k];
  const limits = blockLimits(blocks, k, phase.breaths.length);
  const row = element("div", "", "block-row");
  row.append(
    element("strong", `Step ${k + 1}`),
    labelled(button("−", () => changeBlock(phase, k, resizeBlock(block, "last", -1, limits))), "One breath fewer"),
    element("span", plural(block.last - block.first + 1, "breath"), "block-count"),
    labelled(button("+", () => changeBlock(phase, k, resizeBlock(block, "last", 1, limits))), "One breath more"),
    labelled(button("◀", () => changeBlock(phase, k, moveBlock(block, -1, limits))), "Move one breath earlier"),
    labelled(button("▶", () => changeBlock(phase, k, moveBlock(block, 1, limits))), "Move one breath later"),
  );
  // Pressure control: the same ΔP at every PEEP, typed once in this step.
  const sameDrivingPressure = button("Same ΔP for every step", () => {
    state.blocks.set(phase.name, sameForEveryStep(blocks, "driving_pressure", block.driving_pressure));
    state.stepsChanged = true;
    changed();
  });
  const updateSame = () => (sameDrivingPressure.disabled = block.driving_pressure === null || blocks.length < 2);
  updateSame();
  // Each box next to its own label; a plateau typed empties the ΔP and a ΔP the plateau (withTyped).
  const fields = element("div", "", "block-fields");
  const inputs = {};
  const field = (name, label, unit) => {
    const id = `block-${name}`;
    const input = Object.assign(element("input"), { id, type: "number", step: "0.1", min: "0", inputMode: "decimal" });
    input.value = block[name] ?? "";
    input.addEventListener("input", () => {
      const number = input.value === "" ? null : Number(input.value);
      Object.assign(block, withTyped(block, name, Number.isFinite(number) ? number : null));
      for (const [other, box] of Object.entries(inputs)) if (other !== name) box.value = block[other] ?? "";
      state.stepsChanged = true;
      updateSame();
      renderBar();
      if (timelineEl.layout) Plotly.relayout(timelineEl, { shapes: shapes() });
    });
    input.addEventListener("change", () => $("block-list").replaceWith(blockList(phase, blocks)));
    const labelEl = Object.assign(element("label", `${label} (${unit})`), { htmlFor: id });
    const pair = element("div", "", "block-field");
    pair.append(labelEl, input);
    fields.append(pair);
    inputs[name] = input;
  };
  field("peep", "PEEP", "cmH2O");
  field("plateau", "plateau", "cmH2O");
  field("driving_pressure", "ΔP", "cmH2O");
  field("tidal_volume", "Vt", "mL");
  const editor = element("div", "", "block-editor");
  editor.append(
    row,
    fields,
    sameDrivingPressure,
    button(`Delete step ${k + 1}`, () => {
      blocks.splice(k, 1);
      state.chosenBlock = null;
      state.stepsChanged = true;
      changed();
    }, "button danger-quiet"),
  );
  return editor;
}

function renderSteps() {
  const phase = state.phase;
  $("tab-steps").hidden = phase.type !== "peep_trial";
  if (phase.type !== "peep_trial") return;
  const parts = [];
  const blocks = blocksOf(phase);
  if (phase.steps.length) {
    parts.push(element("h3", "Steps found by fastEIT"), stepsTable(phase), element("p", STEPS_NOTE, "note-small"));
  }
  else if (!blocks?.length) {
    const protocol = data.peep_levels.length
      ? `the PEEP comes from the protocol of the study (${data.peep_levels.join(", ")}).`
      : "type the PEEP of each step.";
    const warning =
      "No airway pressure in this file: fastEIT cannot find the PEEP steps by itself. Place one block of breaths " +
      `per step; ${protocol}`;
    parts.push(element("p", warning, "warning"));
  }
  if (phase.status === "needs_steps" && !phase.breaths.length) {
    parts.push(element("p", NO_BREATHS, "warning"));
    $("steps-tab").replaceChildren(...parts);
    return;
  }
  if (!blocks) {
    parts.push(
      button("Edit the steps", () => editSteps(phase)),
      element("p", "Copies the steps of fastEIT as blocks of breaths placed by hand, to correct one.", "note-small"),
    );
    $("steps-tab").replaceChildren(...parts);
    return;
  }
  parts.push(element("h3", "Steps placed by hand"));
  if (blocks.length) parts.push(blockList(phase, blocks));
  if (blocks[state.chosenBlock]) parts.push(blockEditor(phase, blocks, state.chosenBlock));
  const next = nextBlock(phase.breaths, blocks, viewCentre(), data.peep_levels);
  const add = button(next && next.peep !== null ? `+ Next step (PEEP ${next.peep})` : "+ Next step", () => {
    blocks.push(next);
    state.chosenBlock = blocks.length - 1;
    state.stepsChanged = true;
    changed();
  });
  add.disabled = !next || state.status === "approved";
  parts.push(
    add,
    element(
      "p",
      "Drag a block on the timeline: it moves by whole breaths. ΔP (or the plateau) is needed for the compliance " +
        "and the results of the trial when the file has no plateau: from the ventilator or the case report form. " +
        "Vt only if you have it. Without blocks, fastEIT finds the steps from the pressure.",
      "note-small",
    ),
  );
  $("steps-tab").replaceChildren(...parts);
}

// A trial without steps whose analysis has no breaths: made before the app kept them (or by a worker still running
// an older version of the app). Rerun keeps them.
const NO_BREATHS = "This analysis has no breaths for this trial: Rerun to see them and place its steps.";

function renderLog() {
  $("log-tab").replaceChildren(...logElements(state.phase.log));
}

// The bar: one line for every phase, the warnings of fastEIT, and Rerun.
function renderBar() {
  const pending = pendingText(state.pending.length, state.stepsChanged, state.restore.length);
  $("process-summary").textContent = barSummary(state.review.phases);
  $("pending-changes").textContent = pending ? `Not applied yet: ${pending}` : "";
  $("discard-button").hidden = !pending;
  $("rerun-button").textContent = pending ? "Rerun with the changes" : "Rerun";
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
      else {
        const over = workOver(answer.status, answer.error, hasChanges());
        if (over.reload) location.reload(); // the new analysis
        else showWork(over.text, over.kind);
      }
    },
    () => showWork("Cannot read the state of the work: reload the page.", "problem"),
  );
}

async function rerun() {
  const question = rerunQuestion(hasChanges());
  if (question && !window.confirm(question)) return;
  $("rerun-button").disabled = true;
  const steps = state.stepsChanged ? stepsToSend(state.review.phases, state.blocks, data.steps) : null;
  const changes = { exclusions: state.pending, steps, restore: state.restore };
  const { response, answer } = await startWork(data.urls.apply, csrfToken, changes);
  if (response?.status === 409 && state.status !== "approved") {
    // Another window started a work: nothing was saved, the changes stay here; follow that work.
    showWork("Not applied: the recording was being processed. Your changes are still here.", "problem");
    followWork();
    return;
  }
  if (!response?.ok || response.redirected) {
    showWork(answer.error || answer.errors?.join(" ") || "Rerun could not start: reload the page.", "problem");
    if (answer.status) showState(answer);
    else showState({ status: state.status, status_display: $("recording-state").textContent, stale: state.stale });
    return;
  }
  // Saved: the page no longer holds changes of its own, and reloads when the work is over.
  state.pending = [];
  state.restore = [];
  state.stepsChanged = false;
  renderBar();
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
keyboardTabs(tabs);

document.addEventListener("keydown", (event) => {
  if (!state.phase || !["ArrowLeft", "ArrowRight", "x", "X", "f", "F"].includes(event.key)) return;
  if (event.ctrlKey || event.metaKey || event.altKey) return; // a shortcut of the browser (Ctrl+F: find)
  if (event.target instanceof Element && event.target.closest("input, select, textarea, [contenteditable]")) return; // typing
  if (event.target instanceof Element && event.target.closest('[role="tab"]') && event.key.startsWith("Arrow")) return; // the tabs
  event.preventDefault();
  if (event.key === "x" || event.key === "X") {
    const breath = state.breath;
    if (!breath || state.status === "approved") return;
    if (breath.mark !== "excluded") toggleExclusion(breath);
    else if (reviewExclusionOf(breath, data.segments)) toggleRestore(breath); // brought back at Rerun
    return;
  }
  if (event.key === "f" || event.key === "F") {
    // The next breath worth a look (Shift+F: the one before); none left: the breath stays.
    const found = nextToLook(state.phase.breaths, state.breath, event.shiftKey ? -1 : 1);
    if (found) choose(state.phase, found);
    return;
  }
  choose(state.phase, neighbour(state.phase.breaths, state.breath, event.key === "ArrowRight" ? 1 : -1));
});

$("discard-button").addEventListener("click", () => {
  state.pending = [];
  state.restore = [];
  state.blocks = new Map();
  state.stepsChanged = false;
  state.chosenBlock = null;
  changed();
});

window.addEventListener("beforeunload", (event) => {
  // Changes not applied: the browser asks before leaving.
  if (hasChanges()) event.preventDefault();
});

// The blocks of the steps, in the band at the top of the timeline: pressing on one chooses it; dragging an edge
// changes its first or last breath, dragging its middle moves it, always by whole breaths. Plotly has no signal in
// the band, so the page handles the mouse there itself, from the pixels of the layout (as the Segment page).

function bandPoint(event) {
  const layout = timelineEl._fullLayout;
  if (!layout?.xaxis) return null;
  const box = timelineEl.getBoundingClientRect();
  const y = event.clientY - box.top - layout._size.t;
  if (y < 0 || y > (1 - state.geometry.lane[0]) * layout._size.h) return null; // not in the band
  const x = event.clientX - box.left - layout._size.l;
  return { x, time: layout.xaxis.p2d(x), px: (time) => layout.xaxis.d2p(time) };
}

// The block under the pointer: {phase, k, part} ("start", "end" or "move"), or null.
function blockAt(point) {
  for (const phase of state.review.phases) {
    const blocks = state.blocks.get(phase.name) ?? [];
    for (const [k, block] of blocks.entries()) {
      const { start, end } = blockTimes(phase.breaths, block);
      const part = grabPart(point.x, point.px(start), point.px(end));
      if (part) return { phase, k, part };
    }
  }
  return null;
}

let dragging = null; // {phase, k, part, from (the breath pressed), block (as it was), limits}

function pressBand(event) {
  const point = bandPoint(event);
  const hit = point && state.status !== "approved" ? blockAt(point) : null;
  if (!hit) return;
  const blocks = state.blocks.get(hit.phase.name);
  const from = breathIndexAt(hit.phase.breaths, point.time);
  dragging = { ...hit, from, block: blocks[hit.k], limits: blockLimits(blocks, hit.k, hit.phase.breaths.length) };
  state.phase = hit.phase;
  state.chosenBlock = hit.k;
  event.preventDefault(); // no text selection while dragging
}

let frameRequested = false;

function moveInBand(event) {
  if (!dragging) {
    const point = bandPoint(event);
    const hit = point ? blockAt(point) : null;
    timelineEl.style.cursor = hit?.part === "move" ? "grab" : hit ? "ew-resize" : "";
    return;
  }
  const layout = timelineEl._fullLayout;
  const box = timelineEl.getBoundingClientRect();
  const time = layout.xaxis.p2d(event.clientX - box.left - layout._size.l);
  const delta = breathIndexAt(dragging.phase.breaths, time) - dragging.from;
  const { block, limits } = dragging;
  const moved =
    dragging.part === "move"
      ? moveBlock(block, delta, limits)
      : resizeBlock(block, dragging.part === "start" ? "first" : "last", delta, limits);
  state.blocks.get(dragging.phase.name)[dragging.k] = moved;
  if (!frameRequested) {
    frameRequested = true; // one redraw per screen frame, not one per mouse event
    requestAnimationFrame(() => {
      frameRequested = false;
      Plotly.relayout(timelineEl, { shapes: shapes() });
    });
  }
}

function releaseBand() {
  if (!dragging) return;
  const { phase, k, block } = dragging;
  dragging = null;
  const now = state.blocks.get(phase.name)[k];
  if (now.first !== block.first || now.last !== block.last) state.stepsChanged = true;
  openTab($("tab-steps"));
  changed();
}

for (const box of document.querySelectorAll("#regions input")) {
  box.addEventListener("change", () => showBreathImage(state.breath));
}
$("rerun-button").addEventListener("click", rerun);

function fail(text) {
  timelineEl.replaceChildren(element("p", text, "problem"));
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
  state.phase = firstPhaseToWork(review.phases); // where there is work to do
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
  timelineEl.addEventListener("mousedown", pressBand);
  window.addEventListener("mousemove", moveInBand);
  window.addEventListener("mouseup", releaseBand);
}

start();
