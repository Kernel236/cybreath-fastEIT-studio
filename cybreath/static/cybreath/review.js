// The Review the breaths page: what Process produced, phase by phase. The breaths fastEIT found, marked on the
// signal it found them on as in its figure plot_breaths; the steps of a PEEP trial; the log; the tidal image with the
// regions of fastEIT. The data come from the page (json_script "review-data") and from two JSON views: the signals of
// the recording (as on the Segment page) and the data of the review (cybreath/review.py, from the tables of fastEIT).
// Nothing is computed here: the page finds the values of fastEIT, counts them for the legend and writes them.
// The changes (breaths to exclude, PEEP steps placed by hand) stay in the page until Rerun, which sends them all
// with one request (views.apply_review): saved and processed, or nothing.

import { follow, startWork } from "./process_bar.js";
import {
  blockFromTimes,
  blockLimits,
  blockTimes,
  breathExclusion,
  breathIndexAt,
  imageShares,
  logSummary,
  markCounts,
  markText,
  moveBlock,
  nearestIndex,
  neighbour,
  nextBlock,
  peepLevel,
  pendingText,
  plural,
  rerunButton,
  resizeBlock,
  samePhase,
  shareText,
  stepText,
  stepsPayload,
} from "./review_rules.js";
import { cutZones, elapsedText, formatTime, grabPart, plotlyText, segmentTitle, waitingText } from "./segment_rules.js";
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
  pending: [], // the breaths to exclude at Rerun: {start, end, label}
  blocks: new Map(), // the steps placed by hand being edited, by trial phase: [{first, last, peep, ...}]
  stepsChanged: false, // the steps placed by hand change at Rerun
  chosenBlock: null, // the index of the block chosen in the Steps tab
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
  for (const exclusion of state.pending) {
    // With the margin fastEIT adds: what Rerun will exclude, dotted until then.
    const [x0, x1] = [exclusion.start - data.margin, exclusion.end + data.margin];
    all.push(band(x0, x1, 0, LANE[0] - 0.01, "rgba(154, 154, 154, 0.25)", { line: { color: COLOURS.excluded, dash: "dot" } }));
  }
  for (const s of data.segments) {
    if (s.category !== "phase") continue;
    const chosen = samePhase(s, state.phase);
    all.push(
      band(s.start, s.end, LANE[0], LANE[1], `${COLOURS[s.label]}55`, {
        line: { color: chosen ? COLOURS.ink : COLOURS[s.label], width: chosen ? 2.5 : 1 },
        label: { text: plotlyText(segmentTitle(s)), font: { size: 11 }, textposition: "middle left" },
      }),
    );
  }
  // The steps placed by hand, over the band of their phase: they are dragged there.
  for (const phase of state.review.phases) {
    (state.blocks.get(phase.name) ?? []).forEach((block, k) => {
      const { start, end } = blockTimes(phase.breaths, block);
      const chosen = phase === state.phase && k === state.chosenBlock;
      all.push(
        band(start, end, LANE[0], LANE[1], "rgba(43, 43, 43, 0.28)", {
          line: { color: COLOURS.ink, width: chosen ? 2.5 : 1 },
          label: { text: `PEEP ${block.peep ?? "?"}`, font: { size: 11 }, textposition: "middle center" },
        }),
      );
    });
  }
  return all;
}

// The PEEP of each step, over its shading: between the band of the phases and the signals.
function stepLabels() {
  return state.review.phases.flatMap((phase) =>
    phase.steps.map((step) => ({
      x: (step.start + step.end) / 2, y: SIGNALS_TOP, xref: "x", yref: "paper", yanchor: "bottom", showarrow: false,
      text: `PEEP ${peepLevel(step)}`, font: { size: 10, color: COLOURS.ink },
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
  if (!breath) return { x: [], y: [] };
  return { x: [breath.peak], y: [state.review.signal[nearestIndex(state.time, breath.peak)]] };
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
  const notes = [];
  if (phase.status !== "done") {
    // A trial without steps still has its breaths (of the preprocessing): they are shown, and the steps go on them.
    const what = phase.status === "needs_steps" ? "This PEEP trial needs its steps: place them in the Steps tab." : "fastEIT could not analyse this phase.";
    notes.push(element("p", what, "problem"), element("p", phase.message, "note-small"));
    if (!phase.breaths.length) {
      $("breaths-tab").replaceChildren(...notes);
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
  if (phase.type === "peep_trial") fact("step", stepText(phase, breath) || "between the steps");
  fact("PEEP · plateau", `${value(breath.peep, "")} · ${value(breath.plateau, "cmH2O")}`);
  fact("ΔP", value(breath.driving_pressure, "cmH2O"));
  fact("Vt", value(breath.tidal_volume, "mL", 0));
  fact("ventral / dorsal", shareText(breath.share, ["ventral", "dorsal"]));
  fact("right / left", shareText(breath.share, ["right", "left"]));
  card.append(head, facts);
  if (breath.mark !== "excluded" && state.status !== "approved") {
    const pending = isPending(breath);
    const exclude = element("button", pending ? "Keep this breath (X)" : "Exclude this breath (X)", "button quiet");
    exclude.type = "button";
    exclude.addEventListener("click", () => toggleExclusion(breath));
    card.append(exclude);
    if (pending) card.append(element("span", " excluded at Rerun", "note-small"));
  }
  parts.push(card);
  $("breaths-tab").replaceChildren(...parts);
}

// ---------------------------------------------------------------------------------------------------------------
// The changes, applied by Rerun: breaths to exclude and the steps placed by hand

const isPending = (breath) => state.pending.some((e) => e.start === breathExclusion(breath).start);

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

const hasChanges = () => state.pending.length > 0 || state.stepsChanged;

// The blocks of a trial phase: those being edited, else the steps placed by hand saved before (inside this phase),
// else none for a trial that needs its steps; null (not editing) for a trial with the steps of fastEIT.
function blocksOf(phase) {
  if (phase.type !== "peep_trial") return null;
  if (!state.blocks.has(phase.name)) {
    const saved = data.steps
      .map((step) => ({ ...blockFromTimes(phase.breaths, step.start, step.end), ...blockValues(step) }))
      .filter((block) => block.first !== undefined);
    if (!saved.length && phase.status !== "needs_steps") return null;
    state.blocks.set(phase.name, saved);
  }
  return state.blocks.get(phase.name);
}

const blockValues = (step) => ({
  peep: step.peep ?? null,
  plateau: step.plateau ?? null,
  driving_pressure: step.driving_pressure ?? null,
  tidal_volume: step.tidal_volume ?? null,
});

// "Edit the steps": the steps of fastEIT become blocks of breaths placed by hand, to correct one. Only their PEEP
// is copied (of the protocol, else as measured): the pressures fastEIT measures again from the file.
function editSteps(phase) {
  const blocks = phase.steps.flatMap((step) => {
    const breaths = blockFromTimes(phase.breaths, step.start, step.end);
    const peep = step.peep_set ?? (step.peep === null ? null : Number(step.peep.toFixed(1)));
    return breaths ? [{ ...breaths, ...blockValues({}), peep }] : [];
  });
  state.blocks.set(phase.name, blocks);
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

const button = (text, onClick, className = "button quiet") => {
  const b = element("button", text, className);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
};

// The steps found by fastEIT: a row per step; a click shows it on the timeline.
function stepsTable(phase) {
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
  const editor = element("div", "", "block-editor");
  const breaths = element("span", plural(block.last - block.first + 1, "breath"), "block-count");
  const row = element("div", "", "block-row");
  row.append(
    element("strong", `Step ${k + 1}`),
    button("−", () => changeBlock(phase, k, resizeBlock(block, "last", -1, limits))),
    breaths,
    button("+", () => changeBlock(phase, k, resizeBlock(block, "last", 1, limits))),
    button("◀", () => changeBlock(phase, k, moveBlock(block, -1, limits))),
    button("▶", () => changeBlock(phase, k, moveBlock(block, 1, limits))),
  );
  editor.append(row);
  const fields = element("div", "", "block-fields");
  const field = (name, label, unit) => {
    const id = `block-${name}`;
    const input = Object.assign(element("input"), { id, type: "number", step: "0.1", min: "0", inputMode: "decimal" });
    input.value = block[name] ?? "";
    input.addEventListener("input", () => {
      const number = input.value === "" ? null : Number(input.value);
      block[name] = Number.isFinite(number) ? number : null;
      state.stepsChanged = true;
      renderBar();
      if (timelineEl.layout) Plotly.relayout(timelineEl, { shapes: shapes() });
    });
    input.addEventListener("change", () => $("block-list").replaceWith(Object.assign(blockList(phase, blocks), { id: "block-list" })));
    const labelEl = Object.assign(element("label", `${label} (${unit})`), { htmlFor: id });
    fields.append(labelEl, input);
  };
  field("peep", "PEEP", "cmH2O");
  field("plateau", "plateau", "cmH2O");
  field("driving_pressure", "ΔP", "cmH2O");
  field("tidal_volume", "Vt", "mL");
  editor.append(fields);
  editor.append(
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
  if (phase.steps.length) parts.push(element("h3", "Steps found by fastEIT"), stepsTable(phase));
  else if (!blocks?.length) {
    const protocol = data.peep_levels.length
      ? `the PEEP comes from the protocol of the study (${data.peep_levels.join(", ")}).`
      : "type the PEEP of each step.";
    parts.push(
      element(
        "p",
        `No airway pressure in this file: fastEIT cannot find the PEEP steps by itself. Place one block of breaths per step; ${protocol}`,
        "warning",
      ),
    );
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
  if (blocks.length) parts.push(Object.assign(blockList(phase, blocks), { id: "block-list" }));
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
      "Drag a block on the timeline: it moves by whole breaths. ΔP, plateau and Vt only if you have them (from the " +
        "ventilator or the case report form). Without blocks, fastEIT finds the steps from the pressure.",
      "note-small",
    ),
  );
  $("steps-tab").replaceChildren(...parts);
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
  if (warnings) phases.push(plural(warnings, "warning"));
  const pending = pendingText(state.pending.length, state.stepsChanged);
  $("process-summary").textContent = phases.join(" · ");
  $("pending-changes").textContent = pending ? `Not applied yet: ${pending}` : "";
  $("discard-button").hidden = !pending;
  $("rerun-button").textContent = pending ? "Rerun with the changes ↻" : "Rerun ↻";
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

// Every step placed by hand, of every trial phase: the whole list replaces those saved before.
function allSteps() {
  return state.review.phases.flatMap((phase) => stepsPayload(phase.breaths, state.blocks.get(phase.name) ?? []));
}

async function rerun() {
  $("rerun-button").disabled = true;
  const changes = { exclusions: state.pending, steps: state.stepsChanged ? allSteps() : null };
  const { response, answer } = await startWork(data.urls.apply, csrfToken, changes);
  const problem = answer.error || answer.errors?.join(" ");
  if (response?.status === 409 && state.status !== "approved") {
    followWork(); // someone, or another window, started it already
    return;
  }
  if (!response?.ok || response.redirected) {
    showWork(problem || "Rerun could not start: reload the page.", "problem");
    if (answer.status) showState(answer);
    else showState({ status: state.status, status_display: $("recording-state").textContent, stale: state.stale });
    return;
  }
  // Saved: the page no longer holds changes of its own, and reloads when the work is over.
  state.pending = [];
  state.stepsChanged = false;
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
  if (!state.phase || !["ArrowLeft", "ArrowRight", "x", "X"].includes(event.key)) return;
  if (event.target instanceof Element && event.target.closest("input, select, textarea, [contenteditable]")) return; // typing
  event.preventDefault();
  if (event.key === "x" || event.key === "X") {
    if (state.breath && state.breath.mark !== "excluded" && state.status !== "approved") toggleExclusion(state.breath);
    return;
  }
  choose(state.phase, neighbour(state.phase.breaths, state.breath, event.key === "ArrowRight" ? 1 : -1));
});

$("discard-button").addEventListener("click", () => {
  state.pending = [];
  state.blocks = new Map();
  state.stepsChanged = false;
  state.chosenBlock = null;
  changed();
});

window.addEventListener("beforeunload", (event) => {
  if (hasChanges()) event.preventDefault(); // changes not applied: the browser asks before leaving
});

// The blocks of the steps, in the band at the top of the timeline: pressing on one chooses it; dragging an edge
// changes its first or last breath, dragging its middle moves it, always by whole breaths. Plotly has no signal in
// the band, so the page handles the mouse there itself, from the pixels of the layout (as the Segment page).

function bandPoint(event) {
  const layout = timelineEl._fullLayout;
  if (!layout?.xaxis) return null;
  const box = timelineEl.getBoundingClientRect();
  const y = event.clientY - box.top - layout._size.t;
  if (y < 0 || y > (1 - LANE[0]) * layout._size.h) return null; // not in the band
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

for (const box of document.querySelectorAll("#regions input")) box.addEventListener("change", drawImage);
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
  timelineEl.addEventListener("mousedown", pressBand);
  window.addEventListener("mousemove", moveInBand);
  window.addEventListener("mouseup", releaseBand);
}

start();
