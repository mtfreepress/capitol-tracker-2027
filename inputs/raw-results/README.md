# Montana SOS final general-election canvasses

These are the original CSV files supplied for the tracker. Preserve their contents.
The 2027 profile selects **only `2026-general.csv`**. The 2022 and 2024 files remain
archived here for possible later use; no directory glob or automatic historical
fallback imports them.

`npm run pipeline:elections -- --session-config config/session-2027.json` sums the
selected file's candidate/precinct rows into legislative district totals. It checks
race/district agreement, unique candidate/precinct rows, vote counts, parties and
complete expected 2026 coverage: 100 House races and 25 Senate races. District
geography/cycle metadata comes from the existing 2024–2033 geography CSV.

The result is `inputs/districts/districts-2027.json`; provenance, row counts, total
votes and holdover districts are in `.artifacts/election-inputs-report.json`.
The main pipeline regenerates this input before generating lawmaker data and includes
its report as `electionReview` in the runner report. No network request is needed.

The selected file contains general-election results, not primary results. Only its
legislative races are imported; statewide races are not apportioned into legislative
districts. Primary/governor charts are omitted when absent. Senate seats outside the
2026 cycle retain their known 2024 cycle label, with an explicit no-2026-race message
and no imported historical vote totals. This does not change the selected raw year.

For reference, the selected final canvass contains 23,754 rows, of which 1,958 are
legislative candidate/precinct records. Their sums are 468,057 House candidate votes
and 228,869 Senate candidate votes. House and Senate totals overlap in voters and
must not be added together as statewide turnout.
