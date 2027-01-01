# Montana SOS final general-election canvasses

These are the original CSV files supplied for the tracker. Preserve their contents.

Run `npm run pipeline:elections -- --session-config config/session-2027.json`
to regenerate `inputs/districts/districts-2027.json` offline. The tracker uses the
last legislative election for each seat. The 2024–2033 geography file identifies
which Senate seats were in cycle in 2024.

- For 100 House seats and 25 Senate seats, the importer sums legislative rows in
  `inputs/districts/election-results/2026-general-statewide-precinct-vote-counts.csv`.
  Each candidate's district total must match the raw `2026-general.csv` canvass.
- For the other 25 Senate seats, the importer uses the 2024 general and primary
  legislative totals in `inputs/districts/election-results/`. The 2024 House rows
  are ignored.
- The 2026 primary CSV contains 301 candidates across 125 districts. It comes
  from the June 12, 2026 snapshot in MTFP's `mt-2026-elections` project
  (`inputs/results/cleaned/2026-primary-legislative.json`). The source workbook
  is `inputs/results/raw/2026_06_12_primary-legislative.xlsx`. This snapshot has
  not been checked against a final primary canvass. The SOS interface fetch
  script leaves this CSV alone. For updates, export each `resultsTotal` entry
  as district (`race`), party (full name), candidate and votes.
- Each lawmaker page shows the primary for the member's party. The primary
  winner can differ from the general election candidate, as in HD 57.
- The 2024 governor comparison reuses only `gen_elex.gov` from the matching
  district in `inputs/districts/districts-2025.json`. Both sessions share the
  2024–2033 map. The earlier tracker estimated split precincts by House vote
  share and rounded district results to whole votes.

The pipeline runs this step after roster generation. It checks that each active
member has results and reports possible differences between the member and winner
for editorial review. The standalone command skips the roster check if no generated
roster exists. Source hashes, counts and the roster review appear in
`.artifacts/election-inputs-report.json` and the runner's `electionReview`.

For reference, the selected final canvass contains 23,754 rows, of which 1,958 are
legislative candidate/precinct records. Their sums are 468,057 House candidate votes
and 228,869 Senate candidate votes. House and Senate totals overlap in voters and
must not be added together as statewide turnout.
