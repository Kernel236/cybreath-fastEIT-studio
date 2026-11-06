// The Segment page: the timeline of a recording, with its phases and exclusions. Drawn with Plotly.js (a static
// file, no CDN). The data come from the page (json_script "segment-data") and from the JSON views of the app;
// the rules that need no browser are in segment_rules.js. Times are seconds from the start of the file.

import { cutZones, formatTime, frameIndex } from "./segment_rules.js";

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

const timelineEl = document.getElementById("timeline");
const overviewEl = document.getElementById("overview");
const frameEl = document.getElementById("frame-image");

const state = {
  segments: data.segments.map(({ category, label, phase_name, start, end }) => ({ category, label, phase_name, start, end })),
  selected: null, // the segment chosen in the list or on the timeline
  cursor: 0,
  signals: null, // {time, signals: [{name, unit, values}]}
};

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
// their band at the top, and the cursor. The selected segment can be dragged in the band.
function shapes() {
  const all = [];
  const band = (x0, x1, y0, y1, fill, extra = {}) => ({
    type: "rect", xref: "x", yref: "paper", x0, x1, y0, y1, fillcolor: fill, line: { width: 0 }, ...extra,
  });
  for (const [from, to] of cutZones(state.segments, data.duration)) {
    all.push(band(from, to, 0, LANE[1], "rgba(110, 118, 128, 0.20)"));
  }
  for (const s of state.segments) {
    if (s.category !== "exclusion") continue;
    all.push(band(s.start, s.end, 0, LANE[0] - 0.01, "rgba(154, 154, 154, 0.35)"));
    all.push(band(s.start - data.margin, s.start, 0, LANE[0] - 0.01, "rgba(154, 154, 154, 0.15)"));
    all.push(band(s.end, s.end + data.margin, 0, LANE[0] - 0.01, "rgba(154, 154, 154, 0.15)"));
  }
  for (const s of state.segments) {
    const isPhase = s.category === "phase";
    const line = isPhase ? COLOURS[s.label] : COLOURS.excluded;
    const chosen = s === state.selected;
    all.push(
      band(s.start, s.end, isPhase ? LANE[0] : LANE[0] + 0.015, LANE[1], isPhase ? `${line}55` : `${line}aa`, {
        line: { color: line, width: chosen ? 3 : 1 },
        editable: chosen,
        label: { text: isPhase ? s.phase_name || s.label.replace("_", " ") : s.label, font: { size: 11 }, textposition: "middle left" },
      }),
    );
  }
  all.push({ type: "line", xref: "x", yref: "paper", x0: state.cursor, x1: state.cursor, y0: 0, y1: LANE[1], line: { color: COLOURS.cursor, width: 1.5 } });
  return all;
}

function drawTimeline() {
  const { time, signals } = state.signals;
  const rows = signals.length;
  const gap = 0.035;
  const height = (LANE[0] - 0.03 - gap * (rows - 1)) / rows;
  const layout = {
    height: 90 + rows * 115,
    margin: { l: 78, r: 12, t: 6, b: 34 },
    font: FONT,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    dragmode: "pan",
    hovermode: "x unified",
    showlegend: false,
    shapes: shapes(),
  };
  const traces = signals.map((signal, i) => {
    const axis = i === 0 ? "yaxis" : `yaxis${i + 1}`;
    const top = LANE[0] - 0.03 - i * (height + gap);
    const name = NAMES[signal.name] || signal.name.replaceAll("_", " ");
    layout[axis] = {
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
      yaxis: axis.replace("axis", ""),
      line: { color: COLOURS.ink, width: 1 },
      name,
      hovertemplate: `%{y:.2f} ${signal.unit || ""}`,
    };
  });
  layout.xaxis = {
    domain: [0, 1],
    anchor: rows === 1 ? "y" : `y${rows}`,
    range: [0, data.duration],
    ...timeTicks([0, data.duration]),
    zeroline: false,
    gridcolor: COLOURS.rule,
    hoverformat: ".2f",
  };
  const config = { scrollZoom: true, displaylogo: false, responsive: true, modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d"] };
  return Plotly.newPlot(timelineEl, traces, layout, config);
}

function drawOverview() {
  const global = state.signals.signals[0];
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
  const trace = { type: "scattergl", mode: "lines", x: state.signals.time, y: global.values, line: { color: COLOURS.ink, width: 0.6 }, hoverinfo: "none" };
  return Plotly.newPlot(overviewEl, [trace], layout, { displayModeBar: false, responsive: true });
}

function overviewWindow([from, to]) {
  return { type: "rect", xref: "x", yref: "paper", x0: from, x1: to, y0: 0, y1: 1, line: { color: COLOURS.tidal, width: 1.5 }, fillcolor: "rgba(57, 135, 229, 0.08)" };
}

function visibleRange() {
  return timelineEl.layout.xaxis.range.map(Number);
}

function zoomTo(from, to) {
  const length = Math.min(to - from, data.duration);
  const start = Math.min(Math.max(0, from), data.duration - length);
  Plotly.relayout(timelineEl, { "xaxis.range": [start, start + length] });
}

function followZoom(event) {
  const zoomed = "xaxis.range[0]" in event || "xaxis.range" in event || "xaxis.autorange" in event;
  if (!zoomed) return;
  const range = visibleRange();
  const ticks = timeTicks(range); // a relayout of the ticks only: it does not come back here as a zoom
  Plotly.relayout(timelineEl, { "xaxis.tickvals": ticks.tickvals, "xaxis.ticktext": ticks.ticktext });
  Plotly.relayout(overviewEl, { shapes: [overviewWindow(range)] });
}

export function redrawShapes() {
  return Plotly.relayout(timelineEl, { shapes: shapes() });
}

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
  document.getElementById("frame-time").textContent = `· ${formatTime(image.time)}`;
  const note = (text, x, y) => ({ text, x, y, xref: "paper", yref: "paper", showarrow: false, font: { size: 10, color: COLOURS.ink } });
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

export function moveCursor(time) {
  state.cursor = Math.min(Math.max(0, time), data.duration);
  redrawShapes();
  showFrame(state.cursor);
}

async function start() {
  try {
    const response = await fetch(data.urls.signals);
    const answer = await response.json();
    if (!response.ok) throw new Error(answer.error || "The signals could not be loaded.");
    state.signals = answer;
  } catch (error) {
    const message = document.createElement("p");
    message.className = "problem";
    message.textContent = error.message;
    timelineEl.replaceChildren(message);
    return;
  }
  await drawTimeline();
  await drawOverview();
  timelineEl.on("plotly_relayout", followZoom);
  timelineEl.on("plotly_click", (event) => moveCursor(event.points[0].x));
  overviewEl.on("plotly_selected", (event) => {
    if (event?.range) zoomTo(...event.range.x);
    Plotly.relayout(overviewEl, { selections: [] });
  });
  overviewEl.on("plotly_click", (event) => {
    const [from, to] = visibleRange();
    zoomTo(event.points[0].x - (to - from) / 2, event.points[0].x + (to - from) / 2);
  });
  showFrame(0);
}

export { state, data };
start();
