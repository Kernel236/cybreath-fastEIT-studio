// The rules of the Results page that need no browser, run with: node --test "tests/js/*.test.js"

import assert from "node:assert/strict";
import test from "node:test";

import {
  bestStep,
  missingTrialResults,
  summaryRows,
  tidalKeyNumbers,
  trialCurves,
  trialKeyNumbers,
} from "../../cybreath/static/cybreath/results_rules.js";

const row = (feature, region, median, q1 = median, q3 = median, n = 20) => ({ feature, region, median, q1, q3, n_breaths: n });
const TIDAL = {
  type: "tidal",
  n_used: 20,
  breaths: [{ mark: "used", tidal_volume_source: "breaths" }, { mark: "flagged", tidal_volume_source: "breaths" }],
  summary: [
    row("tidal_volume_used", "global", 452.3, 446, 457),
    row("driving_pressure", "global", 12.94, 12.6, 13.3, 18),
    row("compliance_ml", "global", 34.91),
    row("gi", "global", 0.421, 0.4, 0.45),
    row("cov_vd", "global", 0.523),
    row("share", "ventral", 0.441),
    row("share", "dorsal", 0.559),
    row("tiv", "global", 1.02, 0.97, 1.08),
    row("tiv", "ventral", 0.45),
  ],
};

test("tidalKeyNumbers: four numbers of fastEIT's summary, with where they come from", () => {
  const [vt, pressure, regions, gi] = tidalKeyNumbers(TIDAL);
  assert.deepEqual([vt.value, vt.unit, vt.how], ["452", "mL", "measured (median)"]);
  assert.deepEqual([pressure.value, pressure.unit], ["12.9", "cmH2O · 34.9 mL/cmH2O"]);
  assert.equal(pressure.how, "18 breaths with a plateau of 20");
  assert.deepEqual([regions.value, regions.how], ["44 / 56", "centre of ventilation 52 % (ventral → dorsal)"]);
  assert.deepEqual([gi.value, gi.how], ["0.42", "Q1 - Q3: 0.4 - 0.45"]);
});

test("tidalKeyNumbers: a value fastEIT does not have is a dash, never a number made up", () => {
  const typed = { ...TIDAL, breaths: [{ mark: "used", tidal_volume_source: "typed_recording" }], summary: [] };
  const [vt, pressure] = tidalKeyNumbers(typed);
  assert.deepEqual([vt.value, vt.how], ["-", "typed in the Information"]);
  assert.equal(pressure.value, "-");
});

const STEPS = [
  { step: 0, peep_set: 12, peep: 12.2, compliance_ml: 41, compliance_ml_pct_of_best: 93, collapse: 0, overdistension: 4, share: { ventral: 0.5, dorsal: 0.5, right: 0.52, left: 0.48 } },
  { step: 1, peep_set: 10, peep: 10.1, compliance_ml: 44, compliance_ml_pct_of_best: 100, collapse: 2, overdistension: 1, share: { ventral: 0.46, dorsal: 0.54, right: 0.51, left: 0.49 } },
  { step: 2, peep_set: 8, peep: 8.0, compliance_ml: 39, compliance_ml_pct_of_best: 89, collapse: 9, overdistension: 0, share: { ventral: 0.43, dorsal: 0.57, right: 0.5, left: 0.5 } },
];
const TRIAL = {
  type: "peep_trial",
  steps: STEPS,
  results: {
    crossing_peep: 10.64, best_peep_compliance: 10, best_peep_compliance_ml: 10,
    ri: 0.623, ri_peep_high: 12, ri_peep_low: 8, recruited_volume_ml: 210.4,
  },
};

test("trialKeyNumbers: crossing PEEP, best PEEP, R/I, from the table recordings of fastEIT", () => {
  const [crossing, best, ri] = trialKeyNumbers(TRIAL);
  assert.deepEqual([crossing.value, crossing.unit], ["10.6", "cmH2O"]);
  assert.deepEqual([best.value, best.unit, best.how], ["10", "cmH2O · 44 mL/cmH2O", "in EIT units: 10"]);
  assert.deepEqual([ri.name, ri.value, ri.how], ["Recruitment-to-inflation (R/I), 12 → 8", "0.62", "recruited volume 210 mL"]);
});

test("bestStep: the step fastEIT marks as 100 % of the best compliance", () => {
  assert.equal(bestStep(STEPS), 1);
  assert.equal(bestStep([{ compliance_ml_pct_of_best: null, compliance_pct_of_best: 100 }]), 0); // without Vt
  assert.equal(bestStep([{ compliance_ml_pct_of_best: null, compliance_pct_of_best: null }]), null);
});

test("trialCurves: the steps by PEEP, from low to high, with what fastEIT gives", () => {
  const curves = trialCurves(STEPS);
  assert.deepEqual(curves.peep, [8, 10, 12]);
  assert.deepEqual(curves.collapse, [9, 2, 0]);
  assert.deepEqual(curves.overdistension, [0, 1, 4]);
  assert.deepEqual(curves.compliance, [39, 44, 41]);
  assert.equal(curves.complianceUnit, "mL/cmH2O");
  assert.deepEqual(curves.dorsal, [0.57, 0.54, 0.5]);
  assert.deepEqual(curves.right, [0.5, 0.51, 0.52]); // the other half of the lung, to switch the chart
  assert.deepEqual(curves.left, [0.5, 0.49, 0.48]);
  assert.equal(curves.best, 1); // the step at PEEP 10, in the order of the curves
});

test("summaryRows: one row per index, the whole lung and the regions fastEIT gives", () => {
  const rows = summaryRows(TIDAL.summary);
  const tiv = rows.find((r) => r.feature === "tiv");
  assert.deepEqual([tiv.median, tiv.quartiles, tiv.regions.ventral, tiv.regions.dorsal], ["1.02", "0.97 - 1.08", "0.45", "-"]);
  const share = rows.find((r) => r.feature === "share");
  assert.deepEqual([share.median, share.regions.ventral, share.regions.dorsal], ["-", "44", "56"]); // as percentages
  assert.deepEqual(
    rows.map((r) => r.feature),
    ["tidal_volume_used", "tiv", "share", "driving_pressure", "compliance_ml", "gi", "cov_vd"],
  ); // in the order of the page, only the indices fastEIT gave
});

test("summaryRows: an index without any value (no pressure, no Vt) is left out; missing quartiles are one dash", () => {
  const summary = [
    { feature: "tiv", region: "global", median: 1.02, q1: null, q3: null, n_breaths: 4 },
    { feature: "driving_pressure", region: "global", median: null, q1: null, q3: null, n_breaths: 0 },
  ];
  const rows = summaryRows(summary);
  assert.deepEqual(rows.map((r) => r.feature), ["tiv"]);
  assert.equal(rows[0].quartiles, "-");
});

test("missingTrialResults: why a trial has no compliance, and what to do", () => {
  const noPressure = { ...TRIAL, steps: STEPS.map((s) => ({ ...s, compliance: null, compliance_ml: null, driving_pressure: null })) };
  assert.equal(
    missingTrialResults(noPressure),
    "No step has a driving pressure, so fastEIT cannot compute the compliance, collapse and overdistension, the " +
      "crossing PEEP and R/I. Type the ΔP (or the plateau) of each step on the Review page, Steps tab, then Rerun.",
  );
  assert.equal(missingTrialResults({ ...TRIAL, steps: STEPS.map((s) => ({ ...s, driving_pressure: 12 })) }), null);
  assert.equal(missingTrialResults({ ...TRIAL, steps: [] }), null); // no steps: another reason, said elsewhere
});
