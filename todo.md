# Capitol Tracker migration TODOs

The active end-to-end checklist is now [../todo.md](../todo.md), alongside
`plan.md`. The notes below are retained from the earlier migration; source gaps
are carried into that checklist, and payload tasks should be reassessed against
the completed Astro renderer rather than assumed to describe its current output.

## State-source gaps to investigate

- Requester/requestor source: generated bills currently populate `requestor` from explicit requester-like fields if present, but the current local Montana bill records do not expose the legacy requester object. Until a state source is found, generated `requestor` falls back to sponsor name so the UI remains populated. Investigate whether requester data moved to another API endpoint.
- Deadline category source: generated bills currently preserve the legacy UI placeholder value `"undefined"` for `deadlineCategory`, `transmittalDeadline`, and `secondHouseReturnIfAmendedDeadline`. The current local bill records expose `deadlineCodeId`, but we do not yet have the lookup table/date mapping needed to recreate the old fields from state source.
- Requester/org labels from legacy: some legacy requesters were agencies, interim committees, legislative committees, or “Unknown Requester Type” labels rather than lawmakers. If editorially important for 2027, find the authoritative requester endpoint and map those labels explicitly.
- Bill parity mismatches are diagnostic now, not release blockers. Current Montana Legislature data should remain the source of truth where it differs from the archived 2025 tracker.

## Payload optimization follow-ups

- Audit list pages after the first bill-row projection pass and keep shrinking page props to the fields actually rendered.
- Split large calendar day props. Some calendar day pages still serialize large action wrappers and repeated bill rows.
- Split committee page props. Committee pages currently embed committee detail plus all relevant bill rows; these should use compact bill-table rows and possibly precomputed buckets.
- Evaluate whether bill detail pages need full action data in initial page props or can lazy-load heavy secondary sections.
- Check image sizes only after JSON payloads are under control. Current build warnings point first to page-data JSON, not images.
