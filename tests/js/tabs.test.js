// The arrows on the tabs of the panels (Segment, Review the breaths, Results), run with: node --test "tests/js/*.test.js"

import assert from "node:assert/strict";
import test from "node:test";

import { nextTab } from "../../cybreath/static/cybreath/tabs.js";

test("the arrows move between the tabs, round; Home and End go to the ends", () => {
  assert.equal(nextTab(3, 0, "ArrowRight"), 1);
  assert.equal(nextTab(3, 2, "ArrowRight"), 0); // round
  assert.equal(nextTab(3, 0, "ArrowLeft"), 2);
  assert.equal(nextTab(3, 1, "Home"), 0);
  assert.equal(nextTab(3, 1, "End"), 2);
  assert.equal(nextTab(3, 1, "x"), null); // any other key: not for the tabs
});
