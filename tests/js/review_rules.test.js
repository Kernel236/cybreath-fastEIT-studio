// The rules of the Review the breaths page that need no browser, run with: node --test "tests/js/*.test.js"

import assert from "node:assert/strict";
import test from "node:test";

import {
  barSummary,
  blockFromTimes,
  blockLimits,
  blockTimes,
  breathExclusion,
  breathIndexAt,
  fastEITBlocks,
  imageShares,
  logSummary,
  markCounts,
  markText,
  moveBlock,
  firstPhaseToWork,
  neighbour,
  nextToLook,
  nextBlock,
  pendingText,
  peepLevel,
  pressureSource,
  readingLines,
  readingText,
  rerunButton,
  rerunQuestion,
  resizeBlock,
  reviewExclusionOf,
  sameForEveryStep,
  samePhase,
  shareText,
  stepText,
  stepsAsBlocks,
  stepsPayload,
  stepsToSend,
  vtText,
  withTyped,
  workOver,
} from "../../cybreath/static/cybreath/review_rules.js";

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

// The blocks of breaths of the steps placed by hand: a block goes from breath "first" to breath "last" of the phase.
// Ten breaths of 3 s, the first from 30 to 33 s, peak 1 s after the start.
const BREATHS = Array.from({ length: 10 }, (_, i) => ({ start: 30 + 3 * i, peak: 31 + 3 * i, end: 33 + 3 * i }));
const block = (first, last, peep = 10) => ({ first, last, peep, plateau: null, driving_pressure: null, tidal_volume: null });

test("breathExclusion: a narrow exclusion around the peak, named by its time", () => {
  assert.deepEqual(breathExclusion({ peak: 65.36 }), { start: 65.31, end: 65.41, label: "breath 01:05.4" });
});

test("blockTimes and blockFromTimes: from breaths to seconds and back", () => {
  assert.deepEqual(blockTimes(BREATHS, block(2, 4)), { start: 36, end: 45 });
  assert.deepEqual(blockFromTimes(BREATHS, 36, 45), { first: 2, last: 4 });
  assert.deepEqual(blockFromTimes(BREATHS, 35.99, 45.01), { first: 2, last: 4 }); // a step a little wider
  assert.deepEqual(blockFromTimes(BREATHS, 36.0001, 45), { first: 3, last: 4 }); // breath 2 starts before: out, as in fastEIT
  assert.equal(blockFromTimes(BREATHS, 70, 80), null); // no breath inside
});

test("breathIndexAt: the breath under a time, or the nearest one", () => {
  assert.equal(breathIndexAt(BREATHS, 37), 2);
  assert.equal(breathIndexAt(BREATHS, 10), 0);
  assert.equal(breathIndexAt(BREATHS, 99), 9);
});

test("nextBlock: 5 breaths after the last block, with the next level of the protocol", () => {
  const levels = [12, 10, 8];
  assert.deepEqual(nextBlock(BREATHS, [], 45, levels), block(2, 6, 12)); // centred on the view
  assert.deepEqual(nextBlock(BREATHS, [block(0, 2, 12)], 0, levels), block(3, 7, 10));
  assert.deepEqual(nextBlock(BREATHS, [block(0, 7, 12)], 0, levels), block(8, 9, 10)); // the end of the phase
  assert.equal(nextBlock(BREATHS, [block(0, 9, 12)], 0, levels), null); // no breath left
  assert.equal(nextBlock(BREATHS, [block(0, 1), block(2, 3), block(4, 5)], 0, levels).peep, null); // past the protocol
  assert.deepEqual(nextBlock(BREATHS, [], 30, levels), block(0, 4, 12)); // at the start of the phase
});

test("blockLimits: a block moves between its neighbours, inside the phase", () => {
  const blocks = [block(0, 2), block(5, 6), block(8, 9)];
  assert.deepEqual(blockLimits(blocks, 1, 10), [3, 7]);
  assert.deepEqual(blockLimits(blocks, 0, 10), [0, 4]);
  assert.deepEqual(blockLimits(blocks, 2, 10), [7, 9]);
});

test("moveBlock keeps its breaths and stops at the limits", () => {
  assert.deepEqual(moveBlock(block(3, 5), 2, [0, 9]), block(5, 7));
  assert.deepEqual(moveBlock(block(3, 5), 9, [0, 9]), block(7, 9));
  assert.deepEqual(moveBlock(block(3, 5), -9, [2, 9]), block(2, 4));
});

test("resizeBlock changes one edge, at least one breath, inside the limits", () => {
  assert.deepEqual(resizeBlock(block(3, 5), "last", 2, [0, 9]), block(3, 7));
  assert.deepEqual(resizeBlock(block(3, 5), "first", -5, [1, 9]), block(1, 5));
  assert.deepEqual(resizeBlock(block(3, 5), "first", 4, [0, 9]), block(5, 5)); // never fewer than one breath
  assert.deepEqual(resizeBlock(block(3, 5), "last", -9, [0, 9]), block(3, 3));
});

test("stepsPayload: the steps as the server wants them, the known values only", () => {
  const blocks = [block(0, 2, 12), { ...block(3, 5, 10), driving_pressure: 13.5 }];
  assert.deepEqual(stepsPayload(BREATHS, blocks), [
    { start: 30, end: 39, peep: 12 },
    { start: 39, end: 48, peep: 10, driving_pressure: 13.5 },
  ]);
});

test("pendingText: what Rerun will apply", () => {
  assert.equal(pendingText(0, false), "");
  assert.equal(pendingText(1, false), "1 breath to exclude");
  assert.equal(pendingText(2, true), "2 breaths to exclude · steps changed");
  assert.equal(pendingText(0, true), "steps changed");
  assert.equal(pendingText(1, false, 2), "1 breath to exclude · 2 breaths back");
});

test("reviewExclusionOf finds the exclusion the review made for a breath, never one drawn by hand", () => {
  const breath = { peak: 16.0 };
  const mine = { id: 7, category: "exclusion", source: "review", start: 15.95, end: 16.05 };
  const drawn = { id: 8, category: "exclusion", source: "manual", start: 15.95, end: 16.05 };
  assert.equal(reviewExclusionOf(breath, [drawn, mine]), mine);
  assert.equal(reviewExclusionOf(breath, [drawn]), null);
  assert.equal(reviewExclusionOf({ peak: 30 }, [mine]), null);
});

test("stepsToSend: the steps of every trial, edited or saved before (none may be lost: the list replaces them)", () => {
  const supine = { name: "supine", type: "peep_trial", breaths: BREATHS.slice(0, 5) }; // 30 - 45 s
  const parkBench = { name: "park bench", type: "peep_trial", breaths: BREATHS.slice(5) }; // 45 - 60 s
  const baseline = { name: "baseline", type: "tidal", breaths: BREATHS };
  const saved = [
    { start: 30, end: 39, peep: 12 },
    { start: 48, end: 57, peep: 10, driving_pressure: 13.5 },
  ];
  const edited = new Map([["park bench", [block(1, 2, 8)]]]); // only the second trial was opened and changed

  assert.deepEqual(stepsToSend([baseline, supine, parkBench], edited, saved), [
    { start: 30, end: 39, peep: 12 }, // the first trial keeps its steps
    { start: 48, end: 54, peep: 8 },
  ]);
});

test("stepsAsBlocks: the saved steps inside a phase, as blocks with their values", () => {
  const phase = { breaths: BREATHS };
  assert.deepEqual(stepsAsBlocks(phase, [{ start: 36, end: 45, peep: 10, tidal_volume: 450 }, { start: 90, end: 99, peep: 8 }]), [
    { first: 2, last: 4, peep: 10, plateau: null, driving_pressure: null, tidal_volume: 450 },
  ]);
  // Saved before plateau and ΔP were exclusive: fastEIT uses the plateau, so the box shows only that one.
  const [both] = stepsAsBlocks(phase, [{ start: 36, end: 45, peep: 4, plateau: 13, driving_pressure: 10 }]);
  assert.deepEqual([both.plateau, both.driving_pressure], [13, null]);
});

test("fastEITBlocks: each step of fastEIT from its first to its last breath used, with its PEEP", () => {
  // fastEIT skips the first seconds after the PEEP changes: copying the whole step would analyse them too.
  const breaths = BREATHS.map((b, i) => ({ ...b, step: i < 5 ? 0 : 1, mark: [2, 3, 4, 7, 8, 9].includes(i) ? "used" : "valid" }));
  const phase = {
    breaths,
    steps: [
      { step: 0, start: 30, end: 45, peep_set: 12, peep: 12.2 },
      { step: 1, start: 45, end: 60, peep_set: null, peep: 9.874 },
    ],
  };
  assert.deepEqual(fastEITBlocks(phase), [block(2, 4, 12), block(7, 9, 9.9)]);
  const noneUsed = { breaths: BREATHS, steps: [{ step: 0, start: 36, end: 45, peep_set: 10, peep: 10 }] };
  assert.deepEqual(fastEITBlocks(noneUsed), [block(2, 4, 10)]); // no breath used: the whole step
});

test("workOver: what the review page does when a work ends", () => {
  assert.deepEqual(workOver("to_review", "", false), { reload: true });
  assert.deepEqual(workOver("to_review", "", true), {
    reload: false,
    text: "Processed by another window: reload the page to see it (your changes are not applied).",
    kind: "pending",
  });
  assert.deepEqual(workOver("to_process", "Processing failed: ValueError.", false), {
    reload: false,
    text: "Processing failed: ValueError.",
    kind: "problem",
  });
  assert.deepEqual(workOver("to_process", "", false), {
    reload: false,
    text: "Not processed: open the Segment page.",
    kind: "problem",
  });
});

test("barSummary: one part per phase and the warnings of fastEIT, once each", () => {
  const warning = { layer: "preprocessing", level: "warning", message: "No heart rate given." };
  const phases = [
    { name: "baseline", type: "tidal", status: "done", n_used: 5, steps: [], log: [warning] },
    { name: "trial", type: "peep_trial", status: "done", n_used: 18, steps: [{}, {}, {}, {}], log: [warning] },
    { name: "after", type: "peep_trial", status: "needs_steps", n_used: null, steps: [], log: [] },
  ];
  assert.equal(barSummary(phases), "baseline: 5 breaths used · trial: 4 steps, 18 used · after: needs steps · 1 warning");
});

test("vtText: the tidal volume fastEIT used for a breath, and where it comes from", () => {
  assert.equal(vtText({ tidal_volume_used: 450, tidal_volume_source: "typed_recording" }), "450 mL (typed in the Information)");
  assert.equal(vtText({ tidal_volume_used: 452.4, tidal_volume_source: "breaths" }), "452 mL (measured)");
  assert.equal(vtText({ tidal_volume_used: null, tidal_volume_source: null }), "-");
});

test("sameForEveryStep: one value typed once for every block (pressure control: the same ΔP at every PEEP)", () => {
  const blocks = [block(0, 2, 12), block(3, 5, 10)];
  assert.deepEqual(sameForEveryStep(blocks, "driving_pressure", 14).map((b) => b.driving_pressure), [14, 14]);
  assert.deepEqual(blocks.map((b) => b.driving_pressure), [null, null]); // a new list: the old one is untouched
  const withPlateau = [{ ...block(0, 2, 12), plateau: 25 }, block(3, 5, 10)];
  assert.deepEqual(sameForEveryStep(withPlateau, "driving_pressure", 14).map((b) => b.plateau), [null, null]);
});

test("withTyped: plateau and ΔP are one value typed two ways, typing one empties the other", () => {
  const typed = { ...block(0, 2, 4), plateau: 13, driving_pressure: 10 }; // 13 - 4 is 9, not 10: which one?
  const plateau = withTyped(typed, "plateau", 14);
  assert.deepEqual([plateau.plateau, plateau.driving_pressure], [14, null]);
  const pressure = withTyped(typed, "driving_pressure", 9);
  assert.deepEqual([pressure.driving_pressure, pressure.plateau], [9, null]);
  assert.equal(withTyped(typed, "plateau", null).driving_pressure, 10); // emptying a field keeps the other
  assert.equal(withTyped(typed, "tidal_volume", 450).plateau, 13); // the other values: untouched
  assert.equal(typed.plateau, 13); // a new block
});

test("pressureSource: where fastEIT took the ΔP of a step", () => {
  assert.equal(pressureSource({ driving_pressure_source: "typed", n_driving_pressure: 0 }), "typed");
  const typedAndCurve = { driving_pressure_source: "typed", n_driving_pressure: 0, driving_pressure_measured: 9.68 };
  assert.equal(pressureSource(typedAndCurve), "typed · curve 9.7"); // what the curve says, next to the value used
  assert.equal(pressureSource({ driving_pressure_source: "breaths", n_driving_pressure: 6 }), "curve, 6 breaths");
  assert.equal(pressureSource({ driving_pressure_source: "hold", n_driving_pressure: 1 }), "hold, 1 breath");
  assert.equal(pressureSource({ driving_pressure_source: null, n_driving_pressure: 0 }), "-");
  assert.equal(pressureSource({}), "-"); // processed before the app kept it
  assert.equal(pressureSource({ driving_pressure_source: "hold", n_driving_pressure: null }), "hold, 0 breaths");
});

const READ = [
  { id: 1, peep: 5.08, peep_from: 1.0, peep_to: 1.2, plateau: 15.31, plateau_from: 2.0, plateau_to: 2.2 },
  { id: 2, peep: 5.0, peep_from: 4.0, peep_to: 4.2, plateau: null, plateau_from: null, plateau_to: null }, // no pause
  { id: 3, peep: null, peep_from: null, peep_to: null, plateau: null, plateau_from: null, plateau_to: null }, // no curve
];

test("readingLines: a stroke over the window where fastEIT read, at the value read, a gap after each breath", () => {
  assert.deepEqual(readingLines([{ breaths: READ }], "peep"), {
    x: [1.0, 1.2, null, 4.0, 4.2, null],
    y: [5.08, 5.08, null, 5.0, 5.0, null],
  });
  assert.deepEqual(readingLines([{ breaths: READ }], "plateau"), { x: [2.0, 2.2, null], y: [15.31, 15.31, null] });
  assert.deepEqual(readingLines([{ breaths: [] }], "plateau"), { x: [], y: [] });
});

test("readingText: the value and where it was read, for the card of a breath", () => {
  assert.equal(readingText(READ[0], "plateau"), "15.3 cmH2O, read 00:02.0 - 00:02.2");
  assert.equal(readingText(READ[1], "plateau"), "-"); // no plateau
  assert.equal(readingText({ peep: 6.4, peep_from: null, peep_to: null }, "peep"), "6.4 cmH2O"); // from the ventilator
});

test("the review opens on the first phase that needs work", () => {
  const done = { name: "baseline", status: "done" };
  const steps = { name: "trial", status: "needs_steps" };
  const failed = { name: "hold", status: "failed" };
  assert.equal(firstPhaseToWork([done, steps, failed]), steps);
  assert.equal(firstPhaseToWork([done, { name: "other", status: "done" }]), done); // all done: the first
});

test("nextToLook jumps to the next breath flagged or not used, both ways", () => {
  const breaths = ["used", "flagged", "used", "excluded", "valid", "used"].map((mark, id) => ({ id, mark }));
  assert.equal(nextToLook(breaths, null, 1), breaths[1]); // none chosen: the first to look at
  assert.equal(nextToLook(breaths, breaths[1], 1), breaths[4]); // the used and the excluded are skipped
  assert.equal(nextToLook(breaths, breaths[4], -1), breaths[1]);
  assert.equal(nextToLook(breaths, breaths[4], 1), null); // none after: stay
  assert.equal(nextToLook(breaths.filter((b) => b.mark === "used"), null, 1), null);
});

test("rerunQuestion asks only for a Rerun without changes", () => {
  assert.equal(rerunQuestion(false), "Rerun with the same segments? It replaces this analysis and takes a few minutes.");
  assert.equal(rerunQuestion(true), null); // the changes are the reason of the Rerun
});
