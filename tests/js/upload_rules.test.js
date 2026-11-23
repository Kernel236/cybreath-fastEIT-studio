// The rules of the upload page that need no browser, run with: node --test "tests/js/*.test.js"

import assert from "node:assert/strict";
import test from "node:test";

import { uploadAnswer } from "../../cybreath/static/cybreath/upload_rules.js";

test("the answer of the server, read as JSON", () => {
  assert.deepEqual(uploadAnswer(201, '{"analysable": true}'), { analysable: true });
  assert.deepEqual(uploadAnswer(400, '{"error": "Already uploaded."}'), { error: "Already uploaded." });
});

test("a file over the limit says so in words, not as a number", () => {
  assert.deepEqual(uploadAnswer(413, "<html>413 Request Entity Too Large</html>"), {
    error: "The file is larger than 2 GB, the largest file CyBreath takes.",
  });
});

test("another answer that is not JSON gives its code", () => {
  assert.deepEqual(uploadAnswer(502, "<html>Bad gateway</html>"), { error: "The server answered 502." });
});
