// Small text readable by everyone: at least 4.5:1 against its background (WCAG AA), read from app.css itself.
// Run with: node --test "tests/js/*.test.js"

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../../cybreath/static/cybreath/app.css", import.meta.url), "utf8");
const variables = Object.fromEntries([...css.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1], m[2]]));

/** The value of a property in the rule that starts a line with exactly this selector, its var() resolved. */
function value(selector, property) {
  const line = css.split("\n").find((l) => l.startsWith(`${selector} {`));
  assert.ok(line, `no rule for ${selector}`);
  const found = line.match(new RegExp(`(?:^|[\\s{;])${property}:\\s*([^;]+);`));
  assert.ok(found, `no ${property} in ${selector}`);
  const text = found[1].trim();
  return text.startsWith("var(") ? variables[text.slice(6, -1)] : text;
}

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const linear = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
}

function contrast(a, b) {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

const WHITE = "#ffffff";
const cases = [
  ["the key PEEP of the Review timeline", value(".key-peep", "color"), WHITE],
  ["the key plateau of the Review timeline", value(".key-plateau", "color"), WHITE],
  ['"add a note" in the table', value(".add-note", "color"), WHITE],
  ["the chip To review", value(".state.processing, .state.to_review", "color"), value(".state.processing, .state.to_review", "background")],
  ["the white of Approve on its green", WHITE, value(".button.approve", "background")],
];

for (const [name, text, ground] of cases) {
  test(`${name} is readable (4.5:1)`, () => {
    assert.ok(contrast(text, ground) >= 4.5, `${text} on ${ground}: ${contrast(text, ground).toFixed(2)}`);
  });
}
