// The rules of the Segment page that need no browser, run with: node --test tests/js/
// The server checks the same rules again (tests/test_save_segments.py): here they only warn early.

import assert from "node:assert/strict";
import test from "node:test";

import {
  afterProcessing,
  defaultPhaseName,
  timelineGeometry,
  clampToFile,
  elapsedText,
  dragTimes,
  grabPart,
  cutZones,
  fieldTime,
  formatTime,
  nearestIndex,
  overlappingPhases,
  parseTime,
  plotlyText,
  processButton,
  saveOutcome,
  saveWarning,
  segmentKind,
  segmentTitle,
  shortcut,
  summaryText,
  waitingText,
} from "../../cybreath/static/cybreath/segment_rules.js";

const phase = (start, end, label = "peep_trial", phase_name = "") => ({ category: "phase", label, phase_name, start, end });
const exclusion = (start, end, label = "") => ({ category: "exclusion", label, phase_name: "", start, end });

test("times are written as mm:ss.s", () => {
  assert.equal(formatTime(90), "01:30.0");
  assert.equal(formatTime(612), "10:12.0");
  assert.equal(formatTime(0), "00:00.0");
  assert.equal(formatTime(119.96), "02:00.0"); // rounded to a tenth before splitting, not "01:60.0"
});

test("times are read as mm:ss.s or as seconds", () => {
  assert.equal(parseTime("01:30.0"), 90);
  assert.equal(parseTime("1:30"), 90);
  assert.equal(parseTime(" 90 "), 90);
  assert.equal(parseTime("90.5"), 90.5);
  assert.equal(parseTime("00:05.25"), 5.25);
});

test("a time typed wrong is null", () => {
  for (const bad of ["1:3o", "-5", "00:75", "00:60", "", "1:2:3", "abc", "1,5"]) {
    assert.equal(parseTime(bad), null, bad);
  }
});

test("a drag past the ends of the file stops at the ends", () => {
  assert.deepEqual(clampToFile(-3, 700, 612), [0, 612]);
  assert.deepEqual(clampToFile(200, 100, 612), [100, 200]); // dragged from right to left
});

test("the image at a time comes from the times of the file: after a gap, time x fs would be wrong", () => {
  const times = [0, 0.02, 0.04, 0.06, 0.08, 3.1, 3.12, 3.14, 3.16, 3.18]; // the device lost frames after 0.08 s
  assert.equal(nearestIndex(times, 3.121), 6); // 3.121 x 50 would be image 156
  assert.equal(nearestIndex(times, 0.041), 2);
  assert.equal(nearestIndex(times, -1), 0); // inside the file
  assert.equal(nearestIndex(times, 99), 9);
});

test("outside the phases is cut", () => {
  assert.deepEqual(cutZones([phase(90, 560)], 612), [[0, 90], [560, 612]]);
  assert.deepEqual(cutZones([exclusion(10, 20)], 612), []); // no phase: nothing is cut
  assert.deepEqual(cutZones([phase(0, 300), phase(300, 612)], 612), []); // two phases that touch
  assert.deepEqual(cutZones([phase(400, 500), phase(100, 200)], 612), [[0, 100], [200, 400], [500, 612]]);
});

test("phases may touch but not overlap; exclusions may overlap anything", () => {
  assert.equal(overlappingPhases([phase(0, 100), phase(90, 200)]), true);
  assert.equal(overlappingPhases([phase(0, 90), phase(90, 200)]), false);
  assert.equal(overlappingPhases([phase(0, 200), exclusion(50, 60), exclusion(55, 70)]), false);
});

test("a segment is named by its name, or by its type", () => {
  assert.equal(segmentTitle(phase(0, 1, "peep_trial", "trial")), "trial");
  assert.equal(segmentTitle(phase(0, 1, "tidal")), "tidal");
  assert.equal(segmentTitle(exclusion(0, 1, "cough")), "cough");
  assert.equal(segmentTitle(exclusion(0, 1)), "exclusion");
  assert.equal(segmentKind(phase(0, 1, "peep_trial")), "PEEP trial phase");
  assert.equal(segmentKind(exclusion(0, 1)), "exclusion");
});

test("the bar says what will be analysed and what is missing", () => {
  assert.equal(
    summaryText([phase(90, 560), exclusion(250, 262)], ["airway pressure"]),
    "To analyse: 1 PEEP trial phase, 7:50 min · 1 exclusion · no airway pressure",
  );
  assert.equal(summaryText([phase(0, 90, "tidal"), phase(100, 190, "tidal")], []), "To analyse: 2 tidal phases, 3:00 min");
  assert.equal(summaryText([exclusion(1, 2)], []), "Add a phase first: everything outside the phases is cut.");
});

test("the answer of the server becomes what the page says", () => {
  assert.equal(saveOutcome({ redirected: false, status: 200, ok: true }), "saved");
  assert.equal(saveOutcome({ redirected: true, status: 200, ok: true }), "signed-out"); // sent to the login page
  assert.equal(saveOutcome({ redirected: false, status: 403, ok: false }), "signed-out"); // an old CSRF token
  assert.equal(saveOutcome({ redirected: false, status: 400, ok: false }), "refused");
  assert.equal(saveOutcome({ redirected: false, status: 500, ok: false }), "failed");
});

test("a time typed in a field stays inside the file", () => {
  assert.equal(fieldTime("01:30.0", 594.06), 90);
  assert.equal(fieldTime("09:54.1", 594.06), 594.06); // the end of the file, as the field shows it (a tenth)
  assert.equal(fieldTime("09:54.2", 594.06), null);
  assert.equal(fieldTime("abc", 594.06), null);
});

test("a name drawn by Plotly is text, not HTML", () => {
  assert.equal(
    plotlyText('<a href="https://evil.example">cough</a> & co'),
    '&lt;a href="https://evil.example"&gt;cough&lt;/a&gt; &amp; co',
  );
});

test("a segment is grabbed by an edge or by its middle", () => {
  // The segment is drawn from pixel 100 to pixel 300; an edge is 6 pixels wide on each side.
  assert.equal(grabPart(103, 100, 300), "start");
  assert.equal(grabPart(297, 100, 300), "end");
  assert.equal(grabPart(200, 100, 300), "move");
  assert.equal(grabPart(50, 100, 300), null);
  assert.equal(grabPart(102, 100, 106), "start"); // a very short segment: the nearer edge
  assert.equal(grabPart(104, 100, 106), "end");
});

test("dragging an edge changes one end, dragging the middle moves the whole segment", () => {
  assert.deepEqual(dragTimes("start", 60, 300, -10, 612), [50, 300]);
  assert.deepEqual(dragTimes("end", 60, 300, 25.5, 612), [60, 325.5]);
  assert.deepEqual(dragTimes("move", 60, 300, 100, 612), [160, 400]); // the same length
});

test("a drag stays inside the file and keeps a segment at least 0.1 s long", () => {
  assert.deepEqual(dragTimes("move", 60, 300, 500, 612), [372, 612]);
  assert.deepEqual(dragTimes("move", 60, 300, -100, 612), [0, 240]);
  assert.deepEqual(dragTimes("start", 60, 300, 400, 612), [299.9, 300]);
  assert.deepEqual(dragTimes("end", 60, 300, -400, 612), [60, 60.1]);
  assert.deepEqual(dragTimes("end", 60, 300, 400, 612), [60, 612]);
});

test("the Process button says why it is off", () => {
  const process = (disabled, title) => ({ disabled, title, text: "Process" });
  assert.deepEqual(processButton("to_segment", false, false), process(true, "Add a phase first."));
  assert.deepEqual(processButton("to_process", false, true), process(false, "Analyse the phases with fastEIT."));
  assert.deepEqual(processButton("processing", false, true), process(true, "It is being processed."));
  assert.deepEqual(processButton("to_review", false, true), process(true, "Processed: review the breaths next."));
});

test("with changes not saved, the Process button saves first: one click", () => {
  const both = { disabled: false, title: "Save the segments, then analyse them with fastEIT.", text: "Save and process" };
  assert.deepEqual(processButton("to_process", true, true), both);
  assert.deepEqual(processButton("approved", true, true), both);
  assert.deepEqual(processButton("to_segment", true, false).disabled, true); // no phase: nothing to process
  assert.deepEqual(processButton("processing", true, true).disabled, true); // the server refuses a save meanwhile
});

test("saveWarning says what Save does to a recording processed or approved", () => {
  assert.equal(saveWarning("approved"), "Save sends it back to To process: the approval is withdrawn.");
  assert.equal(saveWarning("to_review"), "Save sends it back to To process: the results no longer hold.");
  assert.equal(saveWarning("to_process"), "");
  assert.equal(saveWarning("to_segment"), "");
});

test("the time of the work is written as m:ss", () => {
  assert.equal(elapsedText(0), "0:00");
  assert.equal(elapsedText(7), "0:07");
  assert.equal(elapsedText(65), "1:05");
});

test("the bar says the next recording can be opened, and after two minutes speaks of the queue", () => {
  assert.equal(waitingText(12), "Processing… 0:12 · you can open the next recording meanwhile.");
  assert.match(waitingText(130), /^Processing… 2:10 · waiting for its turn/);
  assert.doesNotMatch(waitingText(130), /worker/); // a doctor does not know what the worker is
});

test("a work taken for dead can be started again", () => {
  assert.deepEqual(processButton("processing", false, true, true), {
    disabled: false,
    title: "Process again: the last work did not finish.",
    text: "Process",
  });
});

test("what the bar says when the work is over", () => {
  assert.deepEqual(afterProcessing("to_review", ""), { text: "✓ Processed: review the breaths next.", kind: "" });
  assert.deepEqual(afterProcessing("to_process", "Processing failed: ValueError."), {
    text: "Processing failed: ValueError.",
    kind: "problem",
  });
  // The segments changed while it worked: its results were thrown away, it is not "processed".
  assert.deepEqual(afterProcessing("to_process", ""), {
    text: "Not processed: the segments changed meanwhile. Process again.",
    kind: "pending",
  });
});

test("a 409 of the server is a refusal with its reason", () => {
  assert.equal(saveOutcome({ redirected: false, status: 409, ok: false }), "refused");
});

test("defaultPhaseName: the second phase of a type gets a number, as Process would name it", () => {
  const tidal = { category: "phase", label: "tidal", phase_name: "" };
  assert.equal(defaultPhaseName([], "tidal"), ""); // the first: its type is its name
  assert.equal(defaultPhaseName([tidal], "tidal"), "tidal 2");
  assert.equal(defaultPhaseName([tidal, { ...tidal, phase_name: "tidal 2" }], "tidal"), "tidal 3");
  assert.equal(defaultPhaseName([tidal], "peep_trial"), "");
  assert.equal(defaultPhaseName([{ category: "exclusion", label: "tidal", phase_name: "" }], "tidal"), "");
});

test("timelineGeometry: the global impedance bigger, the ventilator signals smaller, the band always the same", () => {
  const alone = timelineGeometry(1); // a file with the global impedance only: no empty space under it
  const plot = (g) => g.height - g.margin.t - g.margin.b;
  const px = (g, [from, to]) => Math.round((to - from) * plot(g));
  assert.equal(px(alone, alone.domains[0]), 140);
  assert.equal(px(alone, alone.lane), 28); // one row: the phases and, in a trial, its steps
  assert.equal(alone.domains[0][0], 0); // down to the time axis

  const four = timelineGeometry(4); // with pressure, flow and volume
  assert.deepEqual(four.domains.map((d) => px(four, d)), [140, 75, 75, 75]);
  assert.equal(px(four, four.lane), 28); // the band keeps its height
  assert.equal(four.height, alone.height + 3 * (75 + 14));
  assert.ok(four.domains.every(([from, to], i) => i === 0 || to < four.domains[i - 1][0])); // in order, apart
  assert.ok(four.domains[0][1] < four.lane[0]); // the signals under the band
});

test("the keys of the Segment page", () => {
  const key = (k, more = {}) => shortcut({ key: k, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, ...more });
  assert.deepEqual(key("Delete"), { action: "delete" });
  assert.deepEqual(key("Backspace"), { action: "delete" });
  assert.deepEqual(key("s", { ctrlKey: true }), { action: "save" });
  assert.deepEqual(key("s", { metaKey: true }), { action: "save" }); // the Mac
  assert.deepEqual(key("ArrowRight"), { action: "cursor", seconds: 1 });
  assert.deepEqual(key("ArrowLeft", { shiftKey: true }), { action: "cursor", seconds: -10 });
  assert.equal(key("s"), null);
  assert.equal(key("ArrowRight", { ctrlKey: true }), null); // a shortcut of the browser or of the system
});

test("no key of the page while typing, nor the arrows on a tab", () => {
  const key = (k, more) => shortcut({ key: k, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, ...more });
  assert.equal(key("Delete", { typing: true }), null); // the name of a phase: Delete removes a letter
  assert.equal(key("s", { ctrlKey: true, typing: true }), null);
  assert.equal(key("ArrowLeft", { onTab: true }), null); // the arrows go to the next tab
});

test("Delete removes a segment only with the tab Segments open", () => {
  const key = (k, more) => shortcut({ key: k, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, ...more });
  assert.equal(key("Backspace", { segmentsOpen: false }), null); // the tab Information: the segment is not in sight
  assert.equal(key("Delete", { segmentsOpen: false }), null);
  assert.deepEqual(key("Delete", { segmentsOpen: true }), { action: "delete" });
  assert.deepEqual(key("s", { ctrlKey: true, segmentsOpen: false }), { action: "save" }); // saving still works
});
