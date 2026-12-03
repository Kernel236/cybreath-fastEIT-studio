# Data model

| Model | What it is |
| --- | --- |
| `Study` | a study: its name, its members, its patients, the settings of its analysis (`peep_levels`, `ri_levels`) |
| `StudyMembership` | a person in a study, *Member* or *Study lead* |
| `Patient` | the code of a patient in a study (never a name) |
| `Recording` | a file: what fastEIT read from its header (signals, rate, duration), its fingerprint, its information (patient, label, position, interface, tidal volume, heart rate, the file name shown, notes), its state |
| `Segment` | a part of a recording: a phase (tidal or PEEP trial, with its name), an exclusion, or a PEEP step placed by hand |
| `Analysis` | the result of Process: the version of fastEIT, the inputs it used, what the review pages show; who approved it, when, and with which version of fastEIT (`approved_version`) |
| `ResultTable` | one table of fastEIT for one phase, as CSV: `recordings`, `breaths`, `steps`, `settings`, `log` |
| `BackupRun` | one backup: when, which archive, how many new recordings, how it went |

A recording has at most one analysis; an analysis has its tables. The frames of a recording are never in the
database: they are read from its file when a page needs them (the database keeps only the few maps the review shows).

## The states of a recording

![The states of a recording](../assets/states.svg)

- **To segment**: no phase yet.
- **To process**: phases saved, no analysis matching them (or the last attempt failed, with its message).
- **Processing**: in the queue or in the worker.
- **To review**: analysed; the breaths and results can be checked.
- **Approved**: checked by a person; only approved recordings are exported.

When the phases, the exclusions, the steps, or an information fastEIT uses change (the study, the patient, the label,
the position, the interface, the tidal volume, the heart rate), the analysis no longer matches the recording: the
recording goes back to *To process*, and an approval is withdrawn. An approved recording processed again from the
table stays approved when its results are identical cell by cell (the approval belongs to the numbers); otherwise it
is *To review*. An approval is given only to the analysis the person saw: two people approving
at the same time, or an approval of an analysis that has changed meanwhile, never mixes them up.
