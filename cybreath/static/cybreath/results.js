// The Results page: what fastEIT found for each phase, one phase at a time. On the left the numbers a clinician reads
// first, on the right the curves and the Summary (tidal) or Steps (PEEP trial) tab; the tab "Tables to export" is
// drawn by the server (the template), the Log as on the Review page. Approve and Withdraw are plain forms.
// The data come from the page (json_script "results-data") and from recording_results (cybreath/review.py without
// the signal). Nothing is computed here: the numbers are those of fastEIT, chosen and written for reading.

import { logElements } from "./log_panel.js";
import {
  bestStep,
  missingTrialResults,
  summaryRows,
  tidalKeyNumbers,
  trialCurves,
  trialKeyNumbers,
  written,
} from "./results_rules.js";
import { barSummary, pressureSource, STEPS_NOTE } from "./review_rules.js";
import { BLUES, COLOURS, FONT } from "./timeline.js";

const $ = (id) => document.getElementById(id);
const data = JSON.parse($("results-data").textContent);
const Plotly = window.Plotly;
const OK = getComputedStyle(document.documentElement).getPropertyValue("--ok").trim();

// The sections of fastEIT's page "Clinical indices" that define the numbers of each kind of phase.
const DOCS = { tidal: "#3-tidal-recordings", peep_trial: "#4-peep-trials" };

const state = {
  phases: [],
  phase: null,
  split: "ventral dorsal", // the halves of the lung in the chart of the shares by step: or "right left"
};

const element = (tag, text = "", className = "") => {
  const el = document.createElement(tag);
  el.textContent = text; // the names typed by the users stay text
  if (className) el.className = className;
  return el;
};

// ---------------------------------------------------------------------------------------------------------------
// The phase tabs and the numbers on the left

function renderPhaseTabs() {
  const tabs = state.phases.map((phase) => {
    const button = element("button", "", "phase-tab");
    button.type = "button";
    button.setAttribute("aria-pressed", String(phase === state.phase));
    button.append(element("span", "", `swatch ${phase.type}`), element("span", phase.name));
    button.addEventListener("click", () => choose(phase));
    return button;
  });
  $("phase-tabs").replaceChildren(...tabs);
}

// A phase fastEIT could not analyse: what it said, and where to fix it.
function notAnalysed(phase) {
  const what =
    phase.status === "needs_steps"
      ? "This PEEP trial has no steps: place them on the Review page, then Rerun."
      : "fastEIT could not analyse this phase.";
  return [element("p", what, "problem"), element("p", phase.message, "note-small")];
}

function renderKeyNumbers() {
  const phase = state.phase;
  const kind = phase.type === "tidal" ? "Tidal" : "PEEP trial";
  $("key-title").textContent = `${kind} · ${phase.name}`;
  if (phase.status !== "done") {
    $("key-numbers").replaceChildren(...notAnalysed(phase));
    return;
  }
  // Processed before this page: the analysis has no summary (tidal) or no results (PEEP trial).
  if ((phase.type === "peep_trial" && !phase.results) || (phase.type === "tidal" && !phase.summary)) {
    const text = "Processed before this page: Rerun from the Review page to see its results.";
    $("key-numbers").replaceChildren(element("p", text, "note-small"));
    return;
  }
  // A trial without a driving pressure: why it has no results, what to do, and fastEIT's own warnings.
  const missing = phase.type === "peep_trial" ? missingTrialResults(phase) : null;
  if (missing) {
    const warnings = element("ul", "", "phase-warnings");
    for (const line of phase.log.filter((l) => l.level === "warning" && l.layer !== "preprocessing")) {
      warnings.append(element("li", line.message));
    }
    $("key-numbers").replaceChildren(element("p", missing, "warning"), element("h3", "What fastEIT says"), warnings);
    return;
  }
  const numbers = phase.type === "tidal" ? tidalKeyNumbers(phase) : trialKeyNumbers(phase);
  const cards = numbers.map(({ name, value, unit, how }) => {
    const card = element("div", "", "card");
    const link = element("a", name, "name");
    link.href = data.docs + DOCS[phase.type];
    link.title = "How fastEIT computes it";
    const number = element("div", value, "value");
    if (unit && value !== "-") number.append(" ", element("small", unit)); // no unit without a number
    card.append(link, number);
    if (how) card.append(element("div", how, "how"));
    return card;
  });
  $("key-numbers").replaceChildren(...cards);
}

// ---------------------------------------------------------------------------------------------------------------
// The charts: small Plotly figures, the numbers of fastEIT

const layout = (title, xTitle, yTitle, extra = {}) => ({
  height: 270,
  margin: { l: 50, r: 12, t: 30, b: 76 },
  font: { ...FONT, size: 11 },
  title: { text: title, font: { size: 12 }, x: 0, xanchor: "left" },
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  xaxis: { title: { text: xTitle }, gridcolor: COLOURS.rule, zeroline: false },
  yaxis: { title: { text: yTitle }, gridcolor: COLOURS.rule, zeroline: false },
  legend: { orientation: "h", x: 0, y: -0.42, yanchor: "top", font: { size: 10 } }, // under the time or PEEP axis
  ...extra,
});
const CONFIG = { displayModeBar: false, responsive: true };

function chartBoxes(n) {
  const boxes = Array.from({ length: n }, () => element("div", "", "chart"));
  $("charts").replaceChildren(...boxes);
  return boxes;
}

function trialCharts(phase) {
  const curves = trialCurves(phase.steps);
  if (missingTrialResults(phase)) {
    shareChart(chartBoxes(1)[0], curves); // no compliance: only the shares, which need no pressure
    return;
  }
  const [collapseBox, complianceBox, shareBox] = chartBoxes(3);

  // Collapse and overdistension, with the crossing PEEP of fastEIT as a dotted line.
  const crossing = phase.results?.crossing_peep;
  const crossingLine = {
    type: "line", xref: "x", yref: "paper", x0: crossing, x1: crossing, y0: 0, y1: 1,
    line: { color: COLOURS.ink, dash: "dot", width: 1.5 },
  };
  const crossingNote = {
    x: crossing, y: 1, xref: "x", yref: "paper", xanchor: "left", yanchor: "top", xshift: 4, showarrow: false,
    text: `crossing ${written(crossing)}`, font: { size: 10 },
  };
  Plotly.newPlot(
    collapseBox,
    [
      {
        x: curves.peep, y: curves.collapse, name: "collapse", mode: "lines+markers",
        line: { color: COLOURS.tidal }, marker: { color: COLOURS.tidal, size: 7 },
      },
      {
        x: curves.peep, y: curves.overdistension, name: "overdistension", mode: "lines+markers",
        line: { color: COLOURS.peep_trial }, marker: { color: COLOURS.peep_trial, size: 7 },
      },
    ],
    layout("Collapse and overdistension", "PEEP (cmH2O)", "%", {
      shapes: crossing === null ? [] : [crossingLine],
      annotations: crossing === null ? [] : [crossingNote],
    }),
    CONFIG,
  );

  // Compliance step by step: the best step of fastEIT bigger and green.
  const colours = curves.compliance.map((_, i) => (i === curves.best ? OK : COLOURS.ink));
  const sizes = curves.compliance.map((_, i) => (i === curves.best ? 11 : 7));
  Plotly.newPlot(
    complianceBox,
    [
      {
        x: curves.peep, y: curves.compliance, name: "each step (median of its breaths)", mode: "lines+markers",
        line: { color: COLOURS.ink }, marker: { color: colours, size: sizes },
      },
    ],
    layout("Compliance", "PEEP (cmH2O)", curves.complianceUnit),
    CONFIG,
  );

  shareChart(shareBox, curves);
}

// The shares of fastEIT (0-1) by step, as whole percentages, one bar per PEEP level: ventral / dorsal or right / left,
// with two small buttons to switch.
function shareChart(box, curves) {
  const [first, second] = state.split.split(" ");
  const pct = (values) => values.map((v) => (v === null ? null : Math.round(v * 100)));
  const levels = curves.peep.map(String);
  const switcher = element("div", "", "chart-switch");
  for (const [split, label] of [["ventral dorsal", "ventral / dorsal"], ["right left", "right / left"]]) {
    const button = element("button", label);
    button.type = "button";
    button.setAttribute("aria-pressed", String(split === state.split));
    button.addEventListener("click", () => {
      state.split = split;
      shareChart(box, curves);
    });
    switcher.append(button);
  }
  const plot = element("div");
  box.replaceChildren(switcher, plot);
  Plotly.newPlot(
    plot,
    [
      { x: levels, y: pct(curves[second]), name: second, type: "bar", marker: { color: BLUES[6][1] } },
      { x: levels, y: pct(curves[first]), name: first, type: "bar", marker: { color: BLUES[3][1] } },
    ],
    layout(`Ventilation ${first} / ${second}`, "PEEP (cmH2O)", "%", { barmode: "stack" }),
    CONFIG,
  );
}

// The groups of regions of fastEIT and the colour of each part (light ventral, dark dorsal).
const DISTRIBUTION = [
  ["ventral / dorsal", ["ventral", "dorsal"]],
  ["right / left", ["right", "left"]],
  ["4 layers", ["layer_1", "layer_2", "layer_3", "layer_4"]],
];

function tidalCharts(phase) {
  const [distributionBox, tivBox, eeliBox] = chartBoxes(3);

  // The shares of fastEIT, one stacked bar per group of regions.
  const traces = [];
  for (const [group, regions] of DISTRIBUTION) {
    regions.forEach((region, k) => {
      const share = phase.shares?.[region];
      if (share === null || share === undefined) return;
      const colour = BLUES[Math.round(((k + 1) / regions.length) * 7)][1];
      const percent = Math.round(share * 100);
      traces.push({
        type: "bar", orientation: "h", y: [group], x: [percent], name: region, marker: { color: colour },
        text: [String(percent)], textposition: "inside", hovertemplate: `${region}: %{x} %<extra></extra>`,
      });
    });
  }
  const distribution = layout("Distribution of the ventilation", "%", "", {
    barmode: "stack", showlegend: false, yaxis: { autorange: "reversed" },
  });
  distribution.margin.l = 104; // room for the names of the groups
  Plotly.newPlot(distributionBox, traces, distribution, CONFIG);

  // TIV breath by breath, with the median of fastEIT as a dashed line.
  const used = phase.breaths.filter((breath) => breath.mark === "used");
  const flagged = phase.breaths.filter((breath) => breath.mark === "flagged");
  const tiv = phase.summary?.find((row) => row.feature === "tiv" && row.region === "global")?.median ?? null;
  const medianLine = {
    type: "line", xref: "paper", x0: 0, x1: 1, y0: tiv, y1: tiv, line: { color: COLOURS.ink, dash: "dash", width: 1 },
  };
  const medianNote = {
    xref: "paper", x: 1, y: tiv, xanchor: "right", yanchor: "bottom", showarrow: false,
    text: `median ${written(tiv, 2)}`, font: { size: 10 },
  };
  Plotly.newPlot(
    tivBox,
    [
      {
        x: used.map((breath) => breath.peak), y: used.map((breath) => breath.tiv), name: "used", mode: "markers",
        marker: { color: COLOURS.tidal, size: 6 },
      },
      {
        x: flagged.map((breath) => breath.peak), y: flagged.map((breath) => breath.tiv), name: "flagged",
        mode: "markers", marker: { color: COLOURS.peep_trial, size: 8, symbol: "triangle-up" },
      },
    ],
    layout("TIV breath by breath", "time (s)", "a.u.", {
      shapes: tiv === null ? [] : [medianLine],
      annotations: tiv === null ? [] : [medianNote],
    }),
    CONFIG,
  );

  Plotly.newPlot(
    eeliBox,
    [
      {
        x: used.map((breath) => breath.peak), y: used.map((breath) => breath.eeli), name: "breaths used",
        mode: "lines+markers", line: { color: COLOURS.ink, width: 1 }, marker: { size: 4, color: COLOURS.ink },
      },
    ],
    layout("EELI breath by breath", "time (s)", "a.u. (relative)"),
    CONFIG,
  );
}

function renderCharts() {
  const phase = state.phase;
  if (phase.status !== "done") {
    $("charts").replaceChildren();
    return;
  }
  if (phase.type === "peep_trial") trialCharts(phase);
  else tidalCharts(phase);
}

// ---------------------------------------------------------------------------------------------------------------
// The tab of the phase: Summary (tidal) or Steps (PEEP trial)

function table(headers, rows, rowClass = () => "") {
  const t = element("table", "", "results-table");
  const head = element("tr");
  for (const name of headers) head.append(element("th", name));
  t.createTHead().append(head);
  const body = t.createTBody();
  rows.forEach((cells, i) => {
    const tr = element("tr", "", rowClass(i));
    for (const cell of cells) tr.append(element("td", cell));
    body.append(tr);
  });
  return t;
}

function renderPhaseTab() {
  const phase = state.phase;
  $("tab-phase").textContent = phase.type === "tidal" ? "Summary" : "Steps";
  if (phase.status !== "done") {
    $("phase-tab").replaceChildren(...notAnalysed(phase));
    return;
  }
  if (phase.type === "tidal") {
    const headers = ["index", "whole lung", "Q1 - Q3", "ventral", "dorsal", "right", "left"];
    const rows = summaryRows(phase.summary).map((r) => [
      r.unit ? `${r.label} (${r.unit})` : r.label,
      r.median, r.quartiles, r.regions.ventral, r.regions.dorsal, r.regions.right, r.regions.left,
    ]);
    const text = `The medians of fastEIT over the ${phase.n_used} breaths used, and its regions.`;
    $("phase-tab").replaceChildren(table(headers, rows), element("p", text, "note-small"));
    return;
  }
  const best = bestStep(phase.steps);
  const headers = [
    "step", "PEEP set", "PEEP", "PEEP measured", "breaths used", "ΔP", "ΔP from", "Vt mL", "compliance mL/cmH2O",
    "% of best", "collapse %", "overdist. %", "ΔEELI vs previous",
  ];
  const rows = phase.steps.map((s) => [
    String(s.step), written(s.peep_set), written(s.peep), written(s.peep_measured), `${s.n_analysed} / ${s.n_breaths}`,
    written(s.driving_pressure), pressureSource(s), written(s.tidal_volume, 0), written(s.compliance_ml),
    written(s.compliance_ml_pct_of_best ?? s.compliance_pct_of_best, 0),
    written(s.collapse, 0), written(s.overdistension, 0), written(s.d_eeli_tiv_vs_previous, 2),
  ]);
  const steps = table(headers, rows, (i) => (i === best ? "best" : ""));
  const bestNote = best === null ? "" : " The step with the best compliance (fastEIT's) in green."; // none without ΔP
  $("phase-tab").replaceChildren(steps, element("p", STEPS_NOTE + bestNote, "note-small"));
}

function render() {
  renderPhaseTabs();
  renderKeyNumbers();
  renderCharts();
  renderPhaseTab();
  $("log-tab").replaceChildren(...logElements(state.phase.log));
}

function choose(phase) {
  state.phase = phase;
  render();
}

// ---------------------------------------------------------------------------------------------------------------
// The tabs, the tables to export (drawn by the server: here only which one shows), the start

const tabs = [...document.querySelectorAll("#panel-tabs [role=tab]")];
for (const tab of tabs) {
  tab.addEventListener("click", () => {
    for (const other of tabs) {
      const open = other === tab;
      other.setAttribute("aria-selected", String(open));
      $(other.getAttribute("aria-controls")).hidden = !open;
    }
    if (tab.id === "tab-phase") renderCharts(); // Plotly draws again at the size of the shown panel
  });
}

const chips = [...document.querySelectorAll(".table-chips button")];
for (const chip of chips) {
  chip.addEventListener("click", () => {
    for (const other of chips) other.setAttribute("aria-pressed", String(other === chip));
    for (const box of document.querySelectorAll(".export-table")) box.hidden = box.dataset.table !== chip.dataset.table;
  });
}

async function start() {
  let results = {};
  try {
    results = await (await fetch(data.urls.data)).json();
  } catch {
    // no connection, or the login page after a long pause: the message below
  }
  if (!results.phases) {
    $("key-numbers").replaceChildren(element("p", "The results could not be loaded: reload the page.", "problem"));
    return;
  }
  state.phases = results.phases;
  $("process-summary").textContent = barSummary(state.phases);
  choose(state.phases.find((phase) => phase.status === "done") ?? state.phases[0]);
}

start();
