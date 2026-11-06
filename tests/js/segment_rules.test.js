// The rules of the Segment page that need no browser, run with: node --test tests/js/
// The server checks the same rules again (tests/test_save_segments.py): here they only warn early.

import assert from "node:assert/strict";
import test from "node:test";

import {
  SaveQueue,
  clampToFile,
  cutZones,
  fieldTime,
  formatTime,
  frameIndex,
  overlappingPhases,
  parseTime,
  plotlyText,
  saveOutcome,
  segmentKind,
  segmentTitle,
  summaryText,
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

test("the image at a time stays inside the file", () => {
  assert.equal(frameIndex(1.0, 50, 500), 50);
  assert.equal(frameIndex(-1, 50, 500), 0);
  assert.equal(frameIndex(10.0, 50, 500), 499);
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
    summaryText([phase(90, 560), exclusion(250, 262)], ["heart rate"]),
    "To analyse: 1 PEEP trial phase, 7:50 min · 1 exclusion · no heart rate",
  );
  assert.equal(summaryText([phase(0, 90, "tidal"), phase(100, 190, "tidal")], []), "To analyse: 2 tidal phases, 3:00 min");
  assert.equal(summaryText([exclusion(1, 2)], []), "Add a phase first: everything outside the phases is cut.");
});

const later = () => new Promise((resolve) => setTimeout(resolve, 0));

test("the queue sends the newest list after the one in flight", async () => {
  const sent = [];
  const finish = [];
  const queue = new SaveQueue((list) => {
    sent.push(list);
    return new Promise((resolve) => finish.push(resolve));
  });

  queue.push("A");
  queue.push("B");
  queue.push("C"); // B is never sent: C is newer
  assert.deepEqual(sent, ["A"]);
  finish[0]();
  await later();
  assert.deepEqual(sent, ["A", "C"]);
  finish[1]();
  await later();
  assert.deepEqual(sent, ["A", "C"]);
});

test("a failed save does not stop the queue", async () => {
  const sent = [];
  const queue = new SaveQueue((list) => {
    sent.push(list);
    return list === "A" ? Promise.reject(new Error("network")) : Promise.resolve();
  });

  queue.push("A");
  queue.push("B");
  await later();
  assert.deepEqual(sent, ["A", "B"]);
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
