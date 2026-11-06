// The upload page: send the chosen files one by one, each in its own request, with a progress bar.
// The server answers in JSON: 201 with the new recording, otherwise {"error": "..."} with the reason.

const form = document.getElementById("upload-form");
const csrfToken = form.querySelector("[name=csrfmiddlewaretoken]").value;
const queueList = document.getElementById("queue");
const summary = document.getElementById("summary");
const done = document.getElementById("done");
const studySelect = document.getElementById("study");
const pickFiles = document.getElementById("pick-files");
const pickFolder = document.getElementById("pick-folder");
const withEit = document.getElementById("with-eit");

// The extensions fastEIT reads, given by the server in the accept attribute (forms.EIT_EXTENSIONS).
const FILE_EXTENSIONS = pickFiles.accept.split(",");

let uploading = false;
let items = []; // { file, row, sent }: the files of the current queue
let startedAt = 0;

function extension(name) {
  const dot = name.lastIndexOf(".");
  return dot === -1 ? "" : name.slice(dot).toLowerCase();
}

function megabytes(bytes) {
  return (bytes / 1e6).toFixed(1) + " MB";
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text; // text, never HTML: a file name cannot inject anything
  return node;
}

// One row of the list: ○ waiting, a progress bar while it uploads, ✓ ready, ✕ refused with the reason.
function addRow(file) {
  const row = document.createElement("li");
  const progress = element("progress", "");
  progress.max = 1;
  progress.value = 0;
  progress.hidden = true;
  row.append(
    element("span", "mark waiting", "○"),
    element("span", "name", file.name),
    element("span", "size", megabytes(file.size)),
    progress,
    element("span", "note"),
  );
  queueList.append(row);
  return { file, row, sent: 0 };
}

// The note of a row: a text, or the yellow "no ..." chips of the missing inputs, as in the table.
function setState(item, state, note, missing = []) {
  const mark = item.row.querySelector(".mark");
  mark.className = "mark " + state;
  mark.textContent = { waiting: "○", uploading: "○", ready: "✓", refused: "✕" }[state];
  item.row.querySelector("progress").hidden = state !== "uploading";
  const noteNode = item.row.querySelector(".note");
  noteNode.replaceChildren();
  if (note) noteNode.textContent = note;
  for (const name of missing) noteNode.append(element("span", "missing", "no " + name));
}

function uploadOne(item, study) {
  return new Promise((resolve) => {
    const request = new XMLHttpRequest(); // not fetch: only XMLHttpRequest reports the upload progress
    request.open("POST", form.dataset.url);
    request.setRequestHeader("X-CSRFToken", csrfToken);
    request.upload.onprogress = (event) => {
      item.sent = event.loaded;
      item.row.querySelector("progress").value = event.loaded / event.total;
      showSummary();
    };
    request.onload = () => {
      let answer = {};
      try {
        answer = JSON.parse(request.responseText);
      } catch {
        answer = { error: `The server answered ${request.status}.` };
      }
      if (request.status === 201 && answer.analysable) {
        setState(item, "ready", "", answer.missing);
      } else if (request.status === 201) {
        setState(item, "ready", "kept, cannot be analysed");
      } else {
        setState(item, "refused", answer.error);
      }
      item.sent = item.file.size;
      resolve();
    };
    request.onerror = () => {
      setState(item, "refused", "The connection was lost: choose the file again to retry.");
      resolve();
    };
    const body = new FormData();
    body.append("file", item.file);
    if (study) body.append("study", study);
    setState(item, "uploading");
    request.send(body);
  });
}

function showSummary() {
  const total = items.reduce((sum, item) => sum + item.file.size, 0);
  const sent = items.reduce((sum, item) => sum + item.sent, 0);
  const finished = items.filter((item) => item.row.querySelector(".mark.ready, .mark.refused")).length;
  const seconds = (performance.now() - startedAt) / 1000;
  const speed = seconds > 0 ? sent / seconds : 0;
  let text = `${finished} of ${items.length} files, ${megabytes(sent)} of ${megabytes(total)}`;
  if (uploading && speed > 0) {
    const left = Math.round((total - sent) / speed);
    text += `, ${(speed / 1e6).toFixed(1)} MB/s, about ${left < 60 ? left + " s" : Math.ceil(left / 60) + " min"} left`;
  }
  summary.textContent = text;
}

// While a queue uploads, the destination and the pickers are locked: every file goes where it was meant to.
function lock(locked) {
  for (const control of [studySelect, pickFiles, pickFolder, withEit]) control.disabled = locked;
}

async function uploadAll(files) {
  if (uploading || files.length === 0) return;
  uploading = true;
  lock(true);
  done.hidden = true;
  queueList.replaceChildren();
  items = files.map(addRow);
  startedAt = performance.now();
  const study = studySelect.value; // read once: the whole queue goes to the same place
  for (const item of items) {
    await uploadOne(item, study); // one after the other: a failed file does not stop the others
  }
  uploading = false;
  lock(false);
  showSummary();
  // The addresses come from the template, not written here.
  const link = document.getElementById("open-study");
  link.href = study ? link.dataset.studyUrl.replace("/0/", `/${study}/`) : link.dataset.unassignedUrl;
  done.hidden = false;
}

pickFiles.addEventListener("change", (event) => {
  const files = [...event.target.files].filter((file) => FILE_EXTENSIONS.includes(extension(file.name)));
  uploadAll(files);
  event.target.value = "";
});

pickFolder.addEventListener("change", (event) => {
  // From a folder only the .bin files, and the .eit files if the box is ticked.
  const wanted = withEit.checked ? [".bin", ".eit"] : [".bin"];
  const files = [...event.target.files].filter((file) => wanted.includes(extension(file.name)));
  if (files.length === 0) summary.textContent = "No .bin files in this folder.";
  uploadAll(files);
  event.target.value = "";
});

// Closing the tab stops the upload: the browser asks first.
window.addEventListener("beforeunload", (event) => {
  if (uploading) event.preventDefault();
});
