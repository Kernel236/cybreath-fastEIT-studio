// The tabs of the panels (Segment, Review the breaths, Results): besides the click, the arrows move between them, as
// the keyboard expects of tabs (role="tab"). Each page opens a tab with its own click handler: the arrows press it.

/** The index of the tab a key goes to among `count` tabs, round (ArrowLeft, ArrowRight, Home, End), or null. */
export function nextTab(count, index, key) {
  if (key === "ArrowRight") return (index + 1) % count;
  if (key === "ArrowLeft") return (index - 1 + count) % count;
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}

/** The arrows on the tabs: the tab they go to is opened (its click) and focused; a hidden tab is skipped. */
export function keyboardTabs(tabs) {
  for (const tab of tabs) {
    tab.addEventListener("keydown", (event) => {
      const shown = tabs.filter((t) => !t.hidden);
      const index = nextTab(shown.length, shown.indexOf(tab), event.key);
      if (index === null) return;
      event.preventDefault();
      shown[index].click();
      shown[index].focus();
    });
  }
}
