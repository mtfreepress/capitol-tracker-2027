# Internal relationship model

The normal runner now builds `.artifacts/relationships/model.sqlite` after source
validation/document indexing and before generated actions. Python's built-in SQLite
library owns this private build artifact. There is no hosted database, service,
installation requirement or browser dependency. It is rebuilt from acquired sources
and selected session inputs; it is excluded from canonical publication, site uploads,
PDF uploads and persisted source snapshots.

## Model and identities

Source identities are `(sessionId, entity kind, official source ID)`. Examples:
`3/bills/7329`, `3/statuses/99545`, `2/votes/1031`. A bill's identity is independent of
its HB/SB number, and a status's identity is independent of its chronological position.
SQLite row IDs are private implementation details and can change on rebuild.

The model separates bills, drafts, source statuses, status codes, progress categories,
floor votes, executive actions, floor/committee ballots, legislators, districts,
committees, committee memberships, meetings, hearings, document metadata and reference
vocabularies. Roster/committee presentation profiles and assignment overrides are kept
separate from official source entities. Unnumbered drafts from the complete bill
search are included, even though the UI only publishes numbered bills.

A vote contains references to ballots. Each ballot connects to a legislator directly
or through its committee membership. Legislator names, parties and districts are
joined when generating the UI's enriched roll call; they are not copied into every
internal ballot. Committee membership data is shared by ballots that reference it.
Bill/status/committee relationships similarly use source identities.

The state provides both summaries and full records for the same ID. For example, a
status may contain just `vote: {id: 1031}`, while the vote feed supplies that vote's
full roll call. The repository keeps these as distinct **source views of one entity**.
It does not merge their fields or discard differences. Identical views deduplicate;
nested entities are represented by references. Repeated array entries and ordering
are preserved so existing domain validators still detect conflicting ballots.

The schema has:

| Table/view | Purpose |
| --- | --- |
| `entities` / `identities` | One logical identity per kind/source ID in the selected session; readable identities include the session |
| `entity_views` | Distinct normalized source views, with checksums and references instead of embedded shared entities |
| `edges` | Foreign keys joining nested entity views, preserving field/array positions |
| `links` | Indexed scalar foreign-key relationships such as sponsor, legislator, committee and bill-status IDs |
| `roots` / `root_edges` | Lossless projections for acquired source files and selected roster/committee inputs |
| `metadata` | Schema/session identity and canonical source fingerprint |

All edges/links have SQLite foreign-key constraints. Known source IDs lacking a full
record remain explicitly unresolved identities, listed in the report. No names,
parties or memberships are invented to fill them. Current 2027 inputs have none;
the historical source snapshot lacks seven referenced committee definitions. Legacy
editorial profiles without official IDs retain their existing scoped profile keys.
Invalid current-session committee assignments fail rather than creating guesses.

## Generator integration

After a successful repository build, the pipeline sets `CAPITOL_RELATIONSHIPS` for
subsequent generator processes. Action/vote/bill readers and roster/committee consumers
resolve source views through it. Required managed views cannot silently fall back to
raw files. Source validation/acquisition still inspect the actual acquired files before
activation. Direct diagnostic generator calls retain the existing raw-source mode when
no repository is selected.

The compatibility layer materializes only the requested source view using indexed
traversal; it does not load the complete database. Existing generators still produce
the same action files, calendar, bill/committee/lawmaker pages, analytics and compact
browser projections. Those derived UI views may intentionally embed roll calls for
rendering. This change normalizes the internal source layer, not the public UI schema.
Public action IDs such as `HB10-0001` remain unchanged; migrating them is separate work.
Editorial annotations, election inputs and document URL selection remain in their
existing adapters.

A failed rebuild leaves the previous database intact. Source views and entity bodies
are checksum-checked on read. Session/source-root mismatches and missing/cyclic
references fail. The model is recreated after restoring a source snapshot, so hosted
rollback continues using its retained exact public files and matching source snapshot.

## Inspection and reproduction

Normal commands remain `npm run local:build`, `npm run local:refresh` and
`npm run pipeline:run`. The runner includes relationship counts, unresolved identities,
bytes and build time in its report. There is no extra owner setup step.

To build/check a model explicitly from the selected session:

```sh
python3 -m packages.data.relationships --session-config config/session.json
python3 scripts/pipeline/verify_relationships.py --session-config config/session.json --model /tmp/relationships.sqlite --report /tmp/relationships-report.json
```

Use the config and state paths from the same isolated workspace for 2027. The
verification command compares **every** reconstructed source view against the original
JSON/CSV, including full bill search responses and nonempty historical roll calls.

Native queries can inspect relationships without expanding full source records:

```python
from packages.data.relationships import Repository
repo = Repository('/path/to/workspace/.artifacts/relationships/model.sqlite')
try:
    print(repo.related('2/votes/1031', 'legislatorVotes'))
    print(repo.related('2/floorBallots/76649', 'legislatorId'))
finally:
    repo.close()
```

## Measurements and limits

See [relationship-verification.json](relationship-verification.json). The archived
2025 check reconstructs all 14,076 managed source views exactly, including 495,139
ballots. All 1,759 generated action files also match byte-for-byte: 57,056 actions,
8,568 with votes. The 2027 end-to-end run produced the same canonical release identity.

This is a structural foundation, **not an end-to-end speed improvement**. The indexed
2025 cache occupies 228.6 MB versus 153.5 MB of its JSON/CSV inputs; building it took
30.1 seconds. Historical action generation took 7.7 seconds through the repository
versus 2.7 seconds directly from raw files. The current preseason repository builds
in roughly one second. Hardware/cache conditions affect these timings.

Raw evidence is deliberately retained, so this also adds local disk usage. The cache
never travels in routine site/source/PDF uploads. Replacing compatibility projections
with narrower ID-based analytical queries and measuring dependency-aware reuse are
subsequent optimizations. Do not claim reduced browser payloads, fewer API calls,
stable public action IDs or automatic remote retention changes from this work.
