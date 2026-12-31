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
 * The signals one under the other, under the band of the segments, where geometry (timelineGeometry, the same the
 * page uses for its shapes) puts them. rows: [{name, unit, values}], the first at the top; traces: more traces drawn
 * with them (for example the marks of the breaths on the first signal, axis "y").
 */
/** The y axis of the row i of drawTimeline ("y", "y2", ...): to draw a trace over that signal. */
export const axisOf = (i) => (i === 0 ? "y" : `y${i + 1}`);

export function drawTimeline(el, { time, rows, duration, shapes, geometry, traces = [] }) {
  // Plotly names the y axes of the signals y, y2, y3... and their layouts yaxis, yaxis2, yaxis3...
  const axisNumber = (i) => (i === 0 ? "" : String(i + 1));
  const layout = {
    height: geometry.height,
    margin: { l: 78, r: 12, ...geometry.margin },
    font: FONT,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    dragmode: "pan",
    selectdirection: "h",
    hovermode: "x unified",
    showlegend: false,
    shapes,
  };
  const lines = rows.map((signal, i) => {
    const name = NAMES[signal.name] || signal.name.replaceAll("_", " ");
    layout[`yaxis${axisNumber(i)}`] = {
      domain: geometry.domains[i],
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
  // No toolbar of Plotly: it covered the end of the band of the segments. The wheel zooms, a drag moves (or draws a
  // segment), the strip of the whole file moves the window, and "Whole file" (wholeFileButton) zooms out.
  const config = { scrollZoom: true, displayModeBar: false, responsive: true };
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

/** The button "Whole file" of a page: the timeline shows the whole recording again. */
export function wholeFileButton(button, timelineEl, duration) {
  button.addEventListener("click", () => zoomTo(timelineEl, 0, duration, duration));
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
