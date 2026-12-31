// The ticked recordings of the table (studies.html): the bar of the actions (Export, Delete, Move) shows only while a
// recording is ticked, and says how many; "select all" ticks every box. HTMX redraws the rows (the filters): the
// listeners are on the page, not on the boxes, so they keep working after every redraw.
const boxes = () => [...document.querySelectorAll('input[name="recording"][form="table-form"]')];

function update() {
  const actions = document.getElementById("table-actions");
  if (!actions) return; // no recordings
  const n = boxes().filter((box) => box.checked).length;
  actions.hidden = n === 0;
  document.getElementById("ticked-count").textContent = `${n} ticked`;
}

document.addEventListener("change", (event) => {
  if (event.target.id === "pick-all") for (const box of boxes()) box.checked = event.target.checked;
  if (event.target.matches('input[name="recording"], #pick-all')) update();
});
document.addEventListener("htmx:afterSwap", update);
update();

// While a recording is processed the table asks for itself every 5 seconds (studies.html): the list stays where it was
// scrolled. Only for that redraw (the request came from the table: the header HX-Trigger is its id); a new filter starts
// from the top.
let scrolled = 0;
const asked = (event) => event.detail.requestConfig?.headers["HX-Trigger"] === "recordings";
document.addEventListener("htmx:beforeSwap", (event) => {
  if (asked(event)) scrolled = document.querySelector(".recordings-scroll")?.scrollTop ?? 0;
});
document.addEventListener("htmx:afterSwap", (event) => {
  const list = document.querySelector(".recordings-scroll");
  if (asked(event) && list) list.scrollTop = scrolled;
});
