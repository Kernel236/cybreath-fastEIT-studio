# From a file to the results

## The upload

`importing.py` reads a file as it arrives: its fingerprint (sha256, to refuse the same file twice), a copy under a
generated name (`recordings/<uuid>.bin`), and its header read by fastEIT (`fasteit_bridge.read_header`: the vendor, the
rate, the duration, the signals of the ventilator). A file fastEIT cannot analyse (a raw `.eit`) is kept, marked as
not analysable.

## Process

1. **The claim.** `Recording.claim_for_processing` changes the state to *Processing* with a conditional update, only
   from *To process* or *To review* (or from a *Processing* older than 30 minutes, taken for dead). It returns the time
   of the claim: the ticket of this run. Two clicks at the same time make one run.
2. **The queue.** The task `process_recording_task` (`django.tasks`) goes into the queue, a table of the database.
3. **The worker** (`manage.py db_worker`, one at a time) runs `processing.run`: it reads the segments and the
   information from the database, then calls `fasteit_bridge.process_recording`.
4. **fastEIT.** The preprocessing of the whole file once (the cardiac filter, the breaths, the quality flags, the
   exclusions), then each phase on its own: `tidal_features` for a tidal phase; `segment_peep_trial` and
   `peep_trial_features` for a PEEP trial, with the PEEP levels of the study, the steps placed by hand, and the two
   levels of the R/I. A phase fastEIT cannot analyse fails alone, with its words; the others go on.
5. **The save.** The analysis, its tables (`write_csv` of fastEIT) and what the review pages need, in one transaction,
   then the state *To review*, only if the ticket is still this run's: a run that hung and was claimed again saves
   nothing. An approved recording processed again from the table keeps its approval, and goes back to *Approved*,
   when its results are identical cell by cell to those approved (`processing.kept_approval`, `same_results`).

A failure goes back to *To process* with its message, shown on the Segment page; an approval kept for that run goes
with it.

## Review, results, export

- `review.py` reads the tables fastEIT wrote (never recomputes them) and gives the pages the breaths, the steps, the
  log, and the figures fastEIT prepared.
- *Rerun* after a change on the review page (a breath excluded, a step moved) is a new Process with those inputs.
- `export.py` keeps the approved recordings, combines their tables with `combine_tables` of fastEIT, leaves out the
  columns that serve only the review, and writes `recordings.csv`, `breaths.csv`, `steps.csv` and `README.txt`.

For the methods themselves (how a breath is found, what each index means and its source) see the
[documentation of fastEIT](https://kernel236.github.io/fastEIT/0.7/).
