# Analyse a study

A recording goes through three pages: **Segment** (you cut it into phases), **Review the breaths** (you check what
fastEIT found), **Results** (you read the indices and approve). Then the approved recordings of a study are exported
as tables ready for statistical analysis. All the analysis is done by the
[fastEIT](https://kernel236.github.io/fastEIT/0.7/) library: the app collects your choices and shows its results.

## 1. Recordings

![The table of the recordings](../assets/screens/recordings.webp)

On the left, the studies you are a member of, *All recordings*, and the *Unassigned files* (files not yet given to a
study, seen only by who uploaded them). On the right, the table of the recordings:

- **the state** of each recording: *To segment*, *To process*, *Processing*, *To review*, *Approved*. The state, the
  patient and the label open the recording at the page it needs next (Segment, Review the breaths or Results); a row
  *Processing* updates itself when the work is over;
- **what is missing** in yellow (for example *no tidal volume*): click it to type the value; next to *To review*,
  what stops the approval (*needs steps*, *phase not analysed*);
- **patient, label and notes** are changed in the row: **✎** (or *add a note*), then Enter saves and Esc cancels;
  the notes are also under the name of the recording, on its Segment, Review and Results pages;
- **the filters**: a text, and the states with how many recordings each has. They stay in the address of the page.

Tick some recordings to act on them together: **Process**, **Export**, **Move** to another study, **Delete** (the
recordings you uploaded, and those of the studies you lead).

## 2. Upload

![The upload page](../assets/screens/upload.webp)

Choose the files, or a whole folder, and the study they go to. Each file becomes a recording as soon as it arrives.

- CyBreath analyses reconstructed images: Dräger `.bin` files and Timpel exports. The `.eit` files of a folder can be
  kept, not analysed.
- The same file twice is refused, even renamed.
- Each file is saved with a generated name; its original name stays only in the database.

## 3. Segment

![A tidal recording on the Segment page](../assets/screens/segment-tidal.webp)

The timeline shows the whole recording: the global impedance, and the signals of the ventilator when the file has
them (pressure, flow, volume). Click the timeline to see the image at that moment; turn the wheel to zoom.

Cut the recording with the three buttons, then drag on the timeline:

- **+ Tidal phase**: a part to analyse breath by breath;
- **+ PEEP trial phase**: a decremental PEEP trial, cut by fastEIT into its steps;
- **+ Exclusion**: a part to leave out (a suction, a movement).

Outside the phases, the recording is not analysed. *Save* keeps the phases; *Process* sends them to fastEIT, and
with changes not saved yet it reads *Save and process*: one click for both. On a recording already processed or
approved, the bar says that saving sends it back to *To process* (an approval is withdrawn, after a question).

Keys: **← →** move the cursor by a second (with Shift, ten), **Delete** removes the chosen segment, **Ctrl+S** (Cmd+S on
a Mac) saves; the arrows also move between the tabs. **Whole file**, above the timeline, zooms out.

![A PEEP trial on the Segment page](../assets/screens/segment-peep-trial.webp)

## 4. Process

*Process* (on the Segment page, or on the ticked recordings of the table) puts the recording in the queue. A worker
analyses one recording at a time: the state is *Processing*, then *To review*. A long recording takes a few minutes;
meanwhile you can open the next one: **Next to segment**, in the bar, goes to the next recording still to segment
or to process.

At the top right of the pages of a recording, **Previous** and **Next** are the rows around it in the table you came
from (with its filters), opened at the same page when they have it: from a Review, the Review of the next one (a
recording not processed yet opens at its Segment). Then the next one with the work of the page: **Next to segment** on
Segment, **Next to review** on Review the breaths and on Results.

A thought while you look at a recording goes in its **notes**, under its name (*add a note*, or **✎**): the same notes
as in the table. They change nothing in the analysis, and an approval stays.

## 5. Review the breaths

![The breaths of a tidal phase](../assets/screens/review-tidal.webp)

Every breath fastEIT found is on the timeline:

- **●** used for the indices;
- **○** valid, not used;
- **▲** flagged by a quality check;
- **✕** excluded.

Click a breath to see its card (its image, its values, why it is flagged), or use the arrows; **F** jumps to the next
breath flagged or not used. Exclude a breath with **X**; a breath you excluded here comes back the same way (*Bring this
breath back*), while one excluded on the Segment page comes back there, by removing its exclusion. The lines in blue
and orange show where fastEIT read the PEEP and the plateau on the pressure. *Rerun* analyses the recording again with
your changes.

The page opens on the phase that needs work, if one does: a trial that needs its steps, or a phase fastEIT could not
analyse, has a mark on its tab.

![The steps of a PEEP trial](../assets/screens/review-peep-trial.webp)

For a PEEP trial, the tab **Steps** lists the steps fastEIT found: the PEEP set and measured, the breaths used, the
driving pressure and where it comes from. **Edit the steps** copies them as blocks of breaths you can move, to correct
one; a trial without a pressure signal is split this way, by hand.

## 6. Results

![The results of a tidal phase](../assets/screens/results-tidal.webp)

The indices of each phase, with their figures and tables, as fastEIT computed them; each name links to how fastEIT
computes it. For a PEEP trial: the crossing PEEP of collapse and overdistension, the best PEEP by compliance, the
recruitment-to-inflation ratio between the two levels set in the study, and the steps, with the collapse and the
overdistension of each half of the lung (ventral, dorsal, right, left) as a share of that half.

![The results of a PEEP trial](../assets/screens/results-peep-trial.webp)

**Approve** when the analysis is right: only approved recordings are exported; then **Next to review** takes you on.
*Withdraw* the approval to change something. *Rerun* without changes asks first: it replaces the analysis. A recording
can also be downloaded alone, from its Results.

The approval belongs to the numbers. An approved recording processed again from the table (for example after an
update of fastEIT) stays approved, by the same person on the same date, if its results are identical cell by cell; its
Results say so (*kept at the Rerun: results identical to those approved with fastEIT ...*). If anything changes, even
one column more, it is to review and approve again.

## 7. Export

![The summary before an export](../assets/screens/export-summary.webp)

Tick the recordings in the table and choose **Export**. A summary says what goes in (the approved recordings), what is
left out and why, and what blocks the export (for example two recordings of the same patient with the same label).
Click a file to see its first rows. The zip holds:

- `recordings.csv`: one row per recording and phase;
- `breaths.csv`: one row per breath used;
- `steps.csv`: one row per PEEP step;
- `README.txt`: what each column is, and the versions of CyBreath and fastEIT.

No name of a person is in the export: the patients are their codes.
