// The rules of the Review the breaths page that need no browser, run with: node --test "tests/js/*.test.js"

import assert from "node:assert/strict";
import test from "node:test";

import {
  imageShares,
  logSummary,
  markCounts,
  markText,
  nearestIndex,
  neighbour,
  peepLevel,
  rerunButton,
  samePhase,
  shareText,
  stepText,
} from "../../cybreath/static/cybreath/review_rules.js";

test("nearestIndex finds the image closest to a time", () => {
  const times = [0, 0.02, 0.04, 0.06, 0.08];
  assert.equal(nearestIndex(times, 0.041), 2);
  assert.equal(nearestIndex(times, 0.049), 2);
  assert.equal(nearestIndex(times, 0.051), 3);
  assert.equal(nearestIndex(times, -1), 0);
  assert.equal(nearestIndex(times, 99), 4);
});

test("markCounts counts the breaths by mark, for the legend", () => {
  const breaths = [{ mark: "used" }, { mark: "used" }, { mark: "flagged" }, { mark: "excluded" }];
  assert.deepEqual(markCounts(breaths), { used: 2, valid: 0, flagged: 1, excluded: 1 });
});

test("markText says what fastEIT did with a breath", () => {
  assert.equal(markText({ mark: "used", flags: [] }), "used");
  assert.equal(markText({ mark: "valid", flags: [] }), "valid, not used");
  assert.equal(markText({ mark: "flagged", flags: ["short", "amplitude outlier"] }), "flagged: short, amplitude outlier");
  assert.equal(markText({ mark: "excluded", flags: [], exclusion: "cough" }), "excluded: cough");
  assert.equal(markText({ mark: "excluded", flags: [], exclusion: null }), "excluded");
});

test("logSummary counts the checks passed and the warnings", () => {
  const log = [{ level: "ok" }, { level: "ok" }, { level: "info" }, { level: "warning" }];
  assert.equal(logSummary(log), "2 checks passed · 1 warning");
  assert.equal(logSummary([...log, { level: "warning" }]), "2 checks passed · 2 warnings");
  assert.equal(logSummary(log.slice(0, 3)), "2 checks passed");
  assert.equal(logSummary([{ level: "ok" }]), "1 check passed");
});

test("shareText writes the shares of fastEIT as percentages", () => {
  assert.equal(shareText({ ventral: 0.412, dorsal: 0.588 }, ["ventral", "dorsal"]), "41 / 59 %");
  assert.equal(shareText({ ventral: 0.412, dorsal: null }, ["ventral", "dorsal"]), "-");
  assert.equal(shareText(null, ["ventral", "dorsal"]), "-");
});

test("peepLevel: the level of the protocol, else the measured one, as plot_breaths labels a step", () => {
  assert.equal(peepLevel({ peep_set: 12, peep: 12.237 }), "12");
  assert.equal(peepLevel({ peep_set: null, peep: 9.874 }), "9.9"); // a study without a PEEP protocol
  assert.equal(peepLevel({ peep_set: null, peep: null }), "?");
});

const TRIAL = {
  type: "peep_trial",
  shares: { 0: { ventral: 0.5 }, 1: { ventral: 0.4 } },
  steps: [
    { step: 0, peep_set: 12, peep: 12.2 },
    { step: 1, peep_set: 10, peep: 10.2 },
  ],
};

test("stepText: the step of a breath with its PEEP", () => {
  assert.equal(stepText(TRIAL, { step: 1 }), "1 · PEEP 10");
  const noProtocol = { ...TRIAL, steps: [{ step: 1, peep_set: null, peep: 9.874 }] };
  assert.equal(stepText(noProtocol, { step: 1 }), "1 · PEEP 9.9"); // never "PEEP null"
  assert.equal(stepText(TRIAL, { step: null }), "");
});

test("samePhase: a phase of the band and a phase of the analysis are the same span", () => {
  const drawn = { category: "phase", phase_name: "", label: "tidal", start: 10, end: 28 }; // no name typed
  assert.equal(samePhase(drawn, { name: "tidal", start: 10, end: 28 }), true);
  assert.equal(samePhase(drawn, { name: "tidal 2", start: 30, end: 60 }), false);
  assert.equal(samePhase(drawn, null), false);
});

test("imageShares: the median of a tidal phase, the step of the chosen breath in a trial", () => {
  const tidal = { type: "tidal", shares: { ventral: 0.4 } };
  assert.deepEqual(imageShares(tidal, null), { label: "median of the phase", shares: tidal.shares });
  const trial = TRIAL;
  assert.deepEqual(imageShares(trial, { step: 1, peep_set: 10 }), { label: "step 1 · PEEP 10", shares: { ventral: 0.4 } });
  assert.deepEqual(imageShares(trial, { step: null, peep_set: null }), { label: "choose a breath of a step", shares: null });
  assert.deepEqual(imageShares(trial, null), { label: "choose a breath of a step", shares: null });
  assert.deepEqual(imageShares({ type: "tidal", shares: null }, null), { label: "", shares: null }); // not analysed
});

test("neighbour moves to the breath before or after, and stops at the ends", () => {
  const breaths = [{ id: 1 }, { id: 2 }, { id: 3 }];
  assert.equal(neighbour(breaths, breaths[1], 1), breaths[2]);
  assert.equal(neighbour(breaths, breaths[1], -1), breaths[0]);
  assert.equal(neighbour(breaths, breaths[2], 1), breaths[2]);
  assert.equal(neighbour(breaths, breaths[0], -1), breaths[0]);
  assert.equal(neighbour(breaths, null, 1), breaths[0]);
  assert.equal(neighbour([], null, 1), null);
});

test("rerunButton: on when there is something to process again", () => {
  assert.equal(rerunButton("to_review", false).disabled, false);
  assert.equal(rerunButton("processing", true).disabled, false); // the last work did not finish
  assert.deepEqual(rerunButton("processing", false), { disabled: true, title: "It is being processed." });
  assert.deepEqual(rerunButton("approved", false), {
    disabled: true,
    title: "Approved: it cannot be processed again.",
  });
});
