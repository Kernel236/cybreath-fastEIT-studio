// The tables to export (cybreath/export_preview.html, on the Results page and the export summary): a click on the
// button of a table shows that table and hides the others. Runs when the page loads it, as a module.
for (const group of document.querySelectorAll(".table-chips")) {
  const chips = [...group.querySelectorAll("button")];
  const boxes = [...group.parentElement.querySelectorAll(".export-table")];
  for (const chip of chips) {
    chip.addEventListener("click", () => {
      for (const other of chips) other.setAttribute("aria-pressed", String(other === chip));
      for (const box of boxes) box.hidden = box.dataset.table !== chip.dataset.table;
    });
  }
}
