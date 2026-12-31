// The small forms written in place with HTMX (a row of the table, the notes in the header of a recording): Esc is
// Cancel, the piece as it was. On the page, not on the forms: it keeps working after every redraw.
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") event.target.closest(".row-form")?.querySelector("[data-cancel]")?.click();
});
