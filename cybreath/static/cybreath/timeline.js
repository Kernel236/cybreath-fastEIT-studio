// The timeline of the Segment and Review the breaths pages: every sample of the signals of a recording, one under
// the other on one time axis, a band at the top for the segments, and under it an overview of the whole file that
// moves the window. Drawn with Plotly.js (a static file, no CDN). Times are seconds from the start of the file.

import { formatTime } from "./segment_rules.js";

const Plotly = window.Plotly;
const css = getComputedStyle(document.documentElement);
const colour = (name) => css.getPropertyValue(name).trim();

// The colours of fasteit.plotting (defined once in app.css).
export const COLOURS = {
  tidal: colour("--used"),
  peep_trial: colour("--flag"),
  excluded: colour("--excluded"),
  ink: colour("--ink"),
  rule: colour("--rule"),
  cursor: "#d33",
};
// The colours of the images: matplotlib "Blues", as the figures of fasteit.plotting.
export const BLUES = [
  [0, "#f7fbff"], [0.125, "#deebf7"], [0.25, "#c6dbef"], [0.375, "#9ecae1"], [0.5, "#6baed6"],
  [0.625, "#4292c6"], [0.75, "#2171b5"], [0.875, "#08519c"], [1, "#08306b"],
];
const NAMES = {
  global_impedance: "global impedance",
  analysed: "global impedance<br>analysed", // the signal fastEIT found the breaths on (review page)
  airway_pressure: "pressure",
  airway_pressure_pod: "pressure (Pod)",
  flow: "flow",
  volume: "volume",
};
export const LANE = [0.92, 1]; // the band of the segments, at the top of the timeline (a fraction of its height)
export const FONT = { family: css.getPropertyValue("--sans"), size: 12, color: COLOURS.ink };

// The time axis: ticks as mm:ss, about ten of them, recomputed at every zoom.
const STEPS = [0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600];

export function timeTicks([from, to]) {
  const step = STEPS.find((s) => (to - from) / s <= 10) ?? 7200;
  const tickvals = [];
  for (let t = Math.ceil(from / step) * step; t <= to + 1e-9; t += step) tickvals.push(Number(t.toFixed(3)));
  const text = (t) => (step < 1 ? formatTime(t) : formatTime(t).slice(0, -2));
  return { tickvals, ticktext: tickvals.map(text) };
}

/**
 * The signals one under the other, under the band of the segments. rows: [{name, unit, values}], the first at the
 * top; traces: more traces drawn with them (for example the marks of the breaths on the first signal, axis "y");
 * annotations: texts on the timeline (for example the PEEP of each step).
 */
export function drawTimeline(el, { time, rows, duration, shapes, traces = [], annotations = [] }) {
  const gap = 0.035;
  const signalsTop = LANE[0] - 0.03; // the signals start a little under the band of the segments
  const height = (signalsTop - gap * (rows.length - 1)) / rows.length;
  // Plotly names the y axes of the signals y, y2, y3... and their layouts yaxis, yaxis2, yaxis3...
  const axisNumber = (i) => (i === 0 ? "" : String(i + 1));
  const layout = {
    // At least the height of its panel: a file with the global impedance only still has room for the band at the
    // top and its names (and no empty space under the signal).
    height: Math.max(380, 90 + rows.length * 115),
    margin: { l: 78, r: 12, t: 6, b: 34 },
    font: FONT,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    dragmode: "pan",
    selectdirection: "h",
    hovermode: "x unified",
    showlegend: false,
    shapes,
    annotations,
  };
  const lines = rows.map((signal, i) => {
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
    anchor: `y${axisNumber(rows.length - 1)}`, // the time axis under the last signal
    range: [0, duration],
    ...timeTicks([0, duration]),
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
  return Plotly.newPlot(el, [...lines, ...traces], layout, config);
}

/** The whole file in a thin strip under the timeline, with the window the timeline shows. */
export function drawOverview(el, { time, values, duration }) {
  const layout = {
    height: 72,
    margin: { l: 78, r: 12, t: 2, b: 2 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(127,127,127,0.06)",
    xaxis: { range: [0, duration], fixedrange: true, visible: false },
    yaxis: { fixedrange: true, visible: false },
    dragmode: "select",
    selectdirection: "h",
    showlegend: false,
    shapes: [overviewWindow([0, duration])],
  };
  const trace = {
    type: "scattergl",
    mode: "lines",
    x: time,
    y: values,
    line: { color: COLOURS.ink, width: 0.6 },
    hoverinfo: "none",
  };
  return Plotly.newPlot(el, [trace], layout, { displayModeBar: false, responsive: true });
}

function overviewWindow([from, to]) {
  return {
    type: "rect", xref: "x", yref: "paper", x0: from, x1: to, y0: 0, y1: 1,
    line: { color: COLOURS.tidal, width: 1.5 },
    fillcolor: "rgba(57, 135, 229, 0.08)",
  };
}

/** The part of the file the timeline shows: [from, to] in seconds. */
export const visibleRange = (el) => el.layout.xaxis.range.map(Number);

/** Show [from, to] on the timeline, kept inside the file. */
export function zoomTo(el, from, to, duration) {
  const length = Math.min(to - from, duration);
  const start = Math.min(Math.max(0, from), duration - length);
  Plotly.relayout(el, { "xaxis.range": [start, start + length] });
}

/** After a zoom the ticks and the window of the overview follow; a drag or a click on the overview moves the window. */
export function linkOverview(timelineEl, overviewEl, duration) {
  timelineEl.on("plotly_relayout", (event) => {
    if ("xaxis.range[0]" in event || "xaxis.range" in event || "xaxis.autorange" in event) {
      const range = visibleRange(timelineEl);
      const ticks = timeTicks(range); // a relayout of the ticks only: it does not come back here as a zoom
      Plotly.relayout(timelineEl, { "xaxis.tickvals": ticks.tickvals, "xaxis.ticktext": ticks.ticktext });
      Plotly.relayout(overviewEl, { shapes: [overviewWindow(range)] });
    }
  });
  overviewEl.on("plotly_selected", (event) => {
    if (event?.range) zoomTo(timelineEl, ...event.range.x.map(Number), duration);
    Plotly.relayout(overviewEl, { selections: [] });
  });
  overviewEl.on("plotly_click", (event) => {
    const [from, to] = visibleRange(timelineEl);
    zoomTo(timelineEl, event.points[0].x - (to - from) / 2, event.points[0].x + (to - from) / 2, duration);
  });
}
