# Study settings

Each study has its settings of the analysis, in *Admin*, *Studies*, *Analysis settings*, written as JSON:

```json
{"peep_levels": [16, 14, 12, 10, 8, 6, 4, 2, 0], "ri_levels": [14, 4]}
```

- **`peep_levels`**: the PEEP levels of the protocol of the PEEP trials, in cmH2O. fastEIT uses them to find the steps
  of a trial on the pressure curve, and to name them.
- **`ri_levels`**: the two levels of the protocol between which fastEIT computes the recruitment-to-inflation ratio
  (R/I), in any order. Without them a trial has no R/I; the rest of its analysis is the same.

A study of tidal recordings only needs no settings: `{}`.

After a change, process the recordings again (tick them in the table, then *Process*): an analysis keeps the settings
it was made with, and the export writes the two levels of the R/I as columns of `recordings.csv`.

The names must be written exactly: a name written wrong (for example `ri_level`) is ignored without a warning, and the
trials have no R/I.
