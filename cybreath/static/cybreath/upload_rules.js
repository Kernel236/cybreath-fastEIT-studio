// The rules of the upload page that need no browser (tests/js/upload_rules.test.js).

/**
 * The answer of the server to one file: its JSON ({"analysable", ...} or {"error"}). A file over the limit of the
 * installation (nginx answers 413, in HTML) is said in words; another answer that is not JSON gives its code.
 */
export function uploadAnswer(status, text) {
  if (status === 413) return { error: "The file is larger than 2 GB, the largest file CyBreath takes." };
  try {
    return JSON.parse(text);
  } catch {
    return { error: `The server answered ${status}.` };
  }
}
