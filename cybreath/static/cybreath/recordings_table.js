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
// Esc in the small form of a row: Cancel (the row as it was).
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") event.target.closest(".row-form")?.querySelector("[data-cancel]")?.click();
});
document.addEventListener("htmx:afterSwap", update);
update();
