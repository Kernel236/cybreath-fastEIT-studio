// The Log tab of the Review and Results pages: the messages of fastEIT for a phase, grouped by the step of fastEIT
// that wrote them, with a sign for each level (✓ a check passed, · a fact, ⚠ a warning) and the count on top.

import { logSummary } from "./review_rules.js";

const LEVEL_SIGNS = { ok: "✓", info: "·", warning: "⚠" };

const element = (tag, text = "", className = "") => {
  const el = document.createElement(tag);
  el.textContent = text; // the messages stay text
  if (className) el.className = className;
  return el;
};

/** The elements of the Log tab for the log of a phase ([{layer, level, message}]). */
export function logElements(log) {
  if (!log.length) return [element("p", "No log: fastEIT did not analyse this phase.", "note-small")];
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
  return parts;
}
