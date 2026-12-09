# Local renderer baseline

`canonical.json` preserves all 3,996 rendered HTML routes and semantic snapshots of 16 representative pages: landing/search, chambers, governor, participation, bills, lawmakers, committees, calendar, and reports.

This baseline comes from local cached source data, after the documented voting and link corrections. It is not a production capture or a screenshot suite. Framework markup, generated asset hashes, and CSS classes are excluded; titles, canonical URLs, headings, main text, links, and images are compared. Source release identity is recorded so ordinary data changes are not confused with renderer regressions.

Run `npm run build:measured` and `npm run pages:parity` to check a renderer change. A baseline update is explicit: `npm run pages:capture`, followed by review of the fixture diff. Do not automatically capture during builds or tests. See `docs/migration-review.md` for the intentional changes accepted when establishing this fixture.
