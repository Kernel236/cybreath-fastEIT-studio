// The Results page: what fastEIT found for each phase, one phase at a time. On the left the numbers a clinician reads
// first, on the right the curves and the Summary (tidal) or Steps (PEEP trial) tab; the tab "Tables to export" is
// drawn by the server (the template), the Log as on the Review page. Approve and Withdraw are plain forms.
// The data come from the page (json_script "results-data") and from recording_results (cybreath/review.py without
// the signal). Nothing is computed here: the numbers are those of fastEIT, chosen and written for reading.

import { logElements } from "./log_panel.js";
import { bestStep, summaryRows, tidalKeyNumbers, trialCurves, trialKeyNumbers, written } from "./results_rules.js";
import { barSummary } from "./review_rules.js";
import { BLUES, COLOURS, FONT } from "./timeline.js";

const $ = (id) => document.getElementById(id);
const data = JSON.parse($("results-data").textContent);
const Plotly = window.Plotly;
const OK = getComputedStyle(document.documentElement).getPropertyValue("--ok").trim();

// The sections of fastEIT's page "Clinical indices" that define the numbers of each kind of phase.
const DOCS = { tidal: "#3-tidal-recordings", peep_trial: "#4-peep-trials" };

const state = { phases: [], phase: null };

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
  if (phase.status !== "done" || (phase.type === "peep_trial" && !phase.results) || (phase.type === "tidal" && !phase.summary)) {
    const old = phase.status === "done" ? [element("p", "Processed before this page: Rerun from the Review page to see its results.", "note-small")] : [];
    $("key-numbers").replaceChildren(...(phase.status === "done" ? old : notAnalysed(phase)));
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
  const c = trialCurves(phase.steps);
  const [a, b, d] = chartBoxes(3);
  const crossing = phase.results?.crossing_peep;
  const marker = (color, symbol = "circle") => ({ color, size: 7, symbol });
  Plotly.newPlot(
    a,
    [
      { x: c.peep, y: c.collapse, name: "collapse", mode: "lines+markers", line: { color: COLOURS.tidal }, marker: marker(COLOURS.tidal) },
      { x: c.peep, y: c.overdistension, name: "overdistension", mode: "lines+markers", line: { color: COLOURS.peep_trial }, marker: marker(COLOURS.peep_trial) },
    ],
    layout("Collapse and overdistension", "PEEP (cmH2O)", "%", {
      shapes: crossing === null ? [] : [{ type: "line", xref: "x", yref: "paper", x0: crossing, x1: crossing, y0: 0, y1: 1, line: { color: COLOURS.ink, dash: "dot", width: 1.5 } }],
      annotations: crossing === null ? [] : [{ x: crossing, y: 1, xref: "x", yref: "paper", xanchor: "left", yanchor: "top", xshift: 4, showarrow: false, text: `crossing ${written(crossing)}`, font: { size: 10 } }],
    }),
    CONFIG,
  );
  const colours = c.compliance.map((_, i) => (i === c.best ? OK : COLOURS.ink));
  Plotly.newPlot(
    b,
    [{ x: c.peep, y: c.compliance, name: "each step (median of its breaths)", mode: "lines+markers", line: { color: COLOURS.ink }, marker: { color: colours, size: c.compliance.map((_, i) => (i === c.best ? 11 : 7)) } }],
    layout("Compliance", "PEEP (cmH2O)", c.complianceUnit),
    CONFIG,
  );
  const pct = (values) => values.map((v) => (v === null ? null : Math.round(v * 100)));
  Plotly.newPlot(
    d,
    [
      { x: c.peep.map(String), y: pct(c.dorsal), name: "dorsal", type: "bar", marker: { color: BLUES[6][1] } },
      { x: c.peep.map(String), y: pct(c.ventral), name: "ventral", type: "bar", marker: { color: BLUES[3][1] } },
    ],
    layout("Ventilation ventral / dorsal", "PEEP (cmH2O)", "%", { barmode: "stack" }),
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
  const [a, b, d] = chartBoxes(3);
  const traces = [];
  for (const [group, regions] of DISTRIBUTION) {
    regions.forEach((region, k) => {
      const share = phase.shares?.[region];
      if (share === null || share === undefined) return;
      const colour = BLUES[Math.round(((k + 1) / regions.length) * 7)][1];
      traces.push({
        type: "bar", orientation: "h", y: [group], x: [Math.round(share * 100)], name: region,
        marker: { color: colour }, text: [`${Math.round(share * 100)}`], textposition: "inside", hovertemplate: `${region}: %{x} %<extra></extra>`,
      });
    });
  }
  const distribution = layout("Distribution of the ventilation", "%", "", { barmode: "stack", showlegend: false, yaxis: { autorange: "reversed" } });
  distribution.margin.l = 104; // room for the names of the groups
  Plotly.newPlot(a, traces, distribution, CONFIG);

  const used = phase.breaths.filter((breath) => breath.mark === "used");
  const flagged = phase.breaths.filter((breath) => breath.mark === "flagged");
  const tiv = phase.summary?.find((row) => row.feature === "tiv" && row.region === "global")?.median ?? null;
  Plotly.newPlot(
    b,
    [
      { x: used.map((x) => x.peak), y: used.map((x) => x.tiv), name: "used", mode: "markers", marker: { color: COLOURS.tidal, size: 6 } },
      { x: flagged.map((x) => x.peak), y: flagged.map((x) => x.tiv), name: "flagged", mode: "markers", marker: { color: COLOURS.peep_trial, size: 8, symbol: "triangle-up" } },
    ],
    layout("TIV breath by breath", "time (s)", "a.u.", {
      shapes: tiv === null ? [] : [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: tiv, y1: tiv, line: { color: COLOURS.ink, dash: "dash", width: 1 } }],
      annotations: tiv === null ? [] : [{ xref: "paper", x: 1, y: tiv, xanchor: "right", yanchor: "bottom", showarrow: false, text: `median ${written(tiv, 2)}`, font: { size: 10 } }],
    }),
    CONFIG,
  );
  Plotly.newPlot(
    d,
    [{ x: used.map((x) => x.peak), y: used.map((x) => x.eeli), name: "breaths used", mode: "lines+markers", line: { color: COLOURS.ink, width: 1 }, marker: { size: 4, color: COLOURS.ink } }],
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
  t.append(element("thead"));
  t.tHead.append(head);
  const body = element("tbody");
  rows.forEach((cells, i) => {
    const tr = element("tr", "", rowClass(i));
    for (const cell of cells) tr.append(element("td", cell));
    body.append(tr);
  });
  t.append(body);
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
    const rows = summaryRows(phase.summary).map((r) => [
      r.unit ? `${r.label} (${r.unit})` : r.label, r.median, r.quartiles, r.regions.ventral, r.regions.dorsal, r.regions.right, r.regions.left,
    ]);
    const note = element("p", `The medians of fastEIT over the ${phase.n_used} breaths used, and its regions.`, "note-small");
    $("phase-tab").replaceChildren(table(["index", "whole lung", "Q1 - Q3", "ventral", "dorsal", "right", "left"], rows), note);
    return;
  }
  const best = bestStep(phase.steps);
  const rows = phase.steps.map((s) => [
    String(s.step), written(s.peep_set), written(s.peep), `${s.n_analysed} / ${s.n_breaths}`, written(s.driving_pressure),
    written(s.tidal_volume, 0), written(s.compliance_ml), written(s.compliance_ml_pct_of_best ?? s.compliance_pct_of_best, 0),
    written(s.collapse, 0), written(s.overdistension, 0), written(s.d_eeli_tiv_vs_previous, 2),
  ]);
  const headers = ["step", "PEEP set", "measured", "breaths used", "ΔP", "Vt mL", "compliance mL/cmH2O", "% of best", "collapse %", "overdist. %", "ΔEELI vs previous"];
  const note = element("p", "The step with the best compliance (fastEIT's) in green.", "note-small");
  $("phase-tab").replaceChildren(table(headers, rows, (i) => (i === best ? "best" : "")), note);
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

for (const chip of document.querySelectorAll(".table-chips button")) {
  chip.addEventListener("click", () => {
    for (const other of document.querySelectorAll(".table-chips button")) {
      other.setAttribute("aria-pressed", String(other === chip));
    }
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
