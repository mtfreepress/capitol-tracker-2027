# Montana Free Press Capitol Tracker

See [Private transcript reads](docs/private-transcripts.md) for the standalone client and demo checks.
See [Private legislative references](docs/reference-v1.md) for the separate reference export and offline fixtures.

For local 2027 testing:

```sh
npm run dev             # serve the prepared 2027 Astro preview
npm run local:build     # rebuild current code/inputs from cached 2027 sources
npm run local:refresh   # acquire fresh 2027 sources and rebuild, with no AWS writes
```

Open the URL printed by `npm run dev` (normally
http://127.0.0.1:3000/capitol-tracker-2027/). If your cached preview uses the staging path,
run `npm run local:build` once before starting it. Restart the server after rebuilding. See [run-local.md](run-local.md) for fresh-checkout setup and a
reviewable cleanup command for old local 2025 artifacts. `npm run dev:next` retains
the historical Next development command for explicit archive comparisons.

For the complete **2027 staging pipeline**, activate `.venv` and run:

```sh
npm run pipeline:run -- --deploy
```

The runner restores saved sources into an isolated workspace, refreshes official
session inputs, acquires/normalizes/validates data, persists complete source state,
uploads changed PDFs independently, builds/checks Astro, retains a recoverable
hosted version, and uploads changed site files. `--reconcile` performs strict full
acquisition; `--rollback` restores the preceding successful hosted site/data/PDFs.
Omit `--deploy` to acquire/build and produce local upload plans without AWS writes.
`build-and-deploy.sh` now invokes this same staging runner.

The runner selects `config/session-2027.json` and defaults to publication beneath
`capitol-tracker-2027-next`. Production requires an explicit environment selection
and a separate cutover review. See [handoff.md](handoff.md) for current evidence and
the remaining account/data decisions, [todo.md](todo.md) for the checklist, and
[deployment.md](deployment.md) for operation and CI setup.

This repository builds and deploys Montana Free Press’ public Capitol Tracker site. The implementation uses a single repository with separated layers:

- `packages/interface/`: acquires raw Montana Legislature API data and document PDFs.
- `packages/data/`: builds validated, immutable data releases consumed by the site.
- `src/`: the public UI. The UI and routes should remain stable while the internals are replaced.

The default pipeline now acquires and generates data within this repository. Rendering and runtime action generation require a validated immutable release. The old 2025 inputs and generated `src/data` snapshot were removed. For legacy comparison commands, use a checkout from before the cleanup.

Live staging/prod prefixes are controlled by workflow environment variables. The prepared production URL, pending cutover approval, is:

https://projects.montanafreepress.org/capitol-tracker-2027/

For archived renderer comparisons, see [run-local.md](run-local.md). The supported
2027 staging workflow is documented in [deployment.md](deployment.md).

The 2027 profile uses 2026 legislative results for 125 seats and 2024 results
for 25 holdover senators. Pages show the party primary and the 2024 governor
vote in each district. The pipeline checks 2026 general-election totals against the
final SOS canvass. See [the election import guide](inputs/raw-results/README.md).

The current data flow and API audit are documented in
[docs/data-pipeline-architecture.md](docs/data-pipeline-architecture.md), including
measured bulk-request savings and the proposed next model/storage improvements.
The reference Swagger exports are in `state-api-documentation/`.

## Requirements

- Node.js 22 for Astro and the retained Next reference tooling.
- Python 3.13+.
- AWS credentials for deploys.
- `GITHUB_TOKEN` only when explicitly refreshing the archived legacy comparison data.

Install dependencies:

```bash
npm ci
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
```

For day-to-day local work, `npm install` is also fine if you are not reproducing CI exactly.

## Advanced root-workspace commands

The low-level commands below use `config/session.json`, which selects the 70th Montana
Legislature (2027). The historical reference export uses `config/session-2025.json`. For current 2027 testing, use the local commands
above; for current deployment, use `pipeline:run` and its selected 2027 profile.

```bash
# Acquire source JSON/PDFs, generate canonical data, validate, and promote a local release.
npm run pipeline:update

# Same preparation, but without network acquisition/fetching.
npm run pipeline:update:offline

# Acquire only the Montana API bill snapshot into packages/interface/state.
npm run pipeline:acquire:bills

# Acquire legislator source records used to enrich vote rows.
npm run pipeline:acquire:legislators

# Acquire PDFs into the ignored .documents archive.
npm run pipeline:acquire:documents

# Acquire Montana API vote records and committee executive-action vote records into packages/interface/state.
# Use --limit or --bill first; full-session acquisition may take several minutes.
npm run pipeline:acquire:votes -- --limit 25
npm run pipeline:acquire:votes

# Refresh the temporary legacy normalized UI-data bridge directly.
npm run pipeline:refresh:legacy

# Report how current legacy UI data maps to acquired local source state.
npm run pipeline:source:inventory

# Build a source-derived bill collection preview and compare it to legacy bills.json.
npm run pipeline:bills:generate

# Build source-derived MTFP article page data from inputs/sessions/2027/articles.json.
npm run pipeline:articles:generate

# Build source-derived governor page data from page annotations and generated articles.
npm run pipeline:governor:generate

# Build source-derived House/Senate summary page data from page annotations and the official roster.
npm run pipeline:chambers:generate

# Build source-derived static page/component data from page annotations.
npm run pipeline:static-pages:generate

# Build source-derived committee collection data from committee inputs, roster assignments, and generated actions.
npm run pipeline:committees:generate

# Build source-derived lawmaker voting summaries and key-bill votes from generated action vote objects.
npm run pipeline:vote-analysis:generate

# Build source-derived lawmaker collection data from roster, district, annotation, generated bill, generated article, and generated committee inputs.
npm run pipeline:lawmakers:generate

# Build source-derived calendar data from generated actions and the configured session sine die date.
npm run pipeline:calendar:generate

# Compare locally normalized bill actions against current legacy action files.
npm run pipeline:actions:compare

# Build source-derived local action files with generated vote objects.
npm run pipeline:actions:generate

# Report current legacy/acquired vote coverage.
npm run pipeline:votes:inventory

# Run Python pipeline tests.
npm run pipeline:test

# Historical checkout only: validate legacy src/data inputs.
npm run pipeline:validate:inputs

# Run JS/Vitest tests.
npm test

# Start local development.
npm run dev

# Build static output for local testing, then serve it.
npm run build
npm run serve:build

# Build static output with production asset URLs.
npm run build:deploy

# Compatibility alias for a release-only build; all builds now require a release.
npm run build:strict-release

# Strict build and offline page checks, with timing/size in .artifacts/build-report.json.
npm run build:measured

# Offline E2E gate: regenerate local data/release, then build.
npm run pipeline:e2e:strict

# Prove generation/rendering work without src/data, copied legacy code, or existing releases.
npm run pipeline:e2e:isolated

# Historical checkout only: compare against the src/data snapshot.
npm run pipeline:compare:legacy

# Restore the previous validated LOCAL release, then render it without regenerating data.
npm run pipeline:rollback
npm run build:measured
```

Vote acquisition is resumable. Successful bill files are written as the command progresses; if the state API or local DNS fails mid-run, rerun the same command. The HTTP cache retries transient failures and falls back to cached data for previously acquired responses.

### Isolated 2027 bill acquisition

The production API remains `https://api.legmt.gov`. Session `3` is 2027; the
current Bill Explorer frontend uses `bearbeta.legmt.gov` while testing changes.
With the Python environment activated, test production bill metadata without
changing the archived working session or current release:

```sh
npm run pipeline:acquire:bills -- --session-id 3 --no-parity --state .pipeline-cache/session-3/state
python3 -m packages.data.source_normalization --session-id 3 --state .pipeline-cache/session-3/state --report .artifacts/session-3-normalization-report.json
```

The raw response retains unnumbered drafts; the bill list and individual records
contain only numbered bills. The preflight above checks those numbered records.
`--session-id` overrides bill acquisition only. For the complete connected 2027
profile, use `npm run pipeline:run`; its isolated workspace receives the selected
configuration and automatically generated session inputs.
Vocabulary recognition does not resolve the source-result discrepancies described
in [the normalization notes](inputs/normalization/README.md).

### Generate session rosters and committee inputs

With `.venv` activated, acquire official session inputs directly:

```sh
npm run pipeline:session-inputs -- --session-id 3 --fetch
```

This defaults to `https://api.legmt.gov`. To deliberately test the beta host, add
`--api-root https://bearbeta.legmt.gov`; hosts have separate HTTP caches. Requests
use JSON payloads and the scraper user agent, without browser-specific headers.
The nonstanding-committee request derives its **legislature ID** from the selected
session metadata rather than assuming it equals the session ID.

To use the supplied saved responses without network access:

```sh
npm run pipeline:session-inputs -- --session-id 3 \
  --legislators ../legislator-raw-test-2027.json \
  --standing ../standing-committees-2027-raw.json \
  --nonstanding ../committee-details-raw-2027.json \
  --types ../committee-types-raw.json \
  --directory ../committees-raw.json
```

Only `--legislators` and `--standing` are required for file import. An empty
committee response is recorded explicitly; memberships from a previous session
are never substituted. The mixed website directory is matched by `lawsSessionId`
and `lawsId`; its WordPress `id` is not the API committee ID.

Output goes to `.pipeline-cache/session-3/session-inputs/`, or `--output PATH`:

- `legislator-roster.json` and `official-roster.csv`: tracker-compatible roster and leadership inputs.
- `committees.csv`, `committees.json`, and `committee-assignments.csv`: committee metadata, source IDs, website links, meeting defaults and member roles.
- `state/legislators/`: the source list and ID lookup used by canonical vote/bill generation.
- `session-metadata.json`: source session/legislature IDs, document ordinals, start date and actual adjournment date, which may be null.
- `raw/`, `applied-overrides.json`, and `session-inputs-report.json`: source snapshots, applied manual additions, provenance/checksums and remaining data gaps.

Fill missing cities and phone numbers in [the contact spreadsheet](inputs/session-overrides/session-3-contacts.csv).
Explicit corrections belong in [inputs/session-overrides/session-3.json](inputs/session-overrides/session-3.json),
keyed by state IDs; see [the override guide](inputs/session-overrides/README.md).
Refreshes reapply these additions. Do not edit generated files directly.
Incomplete pagination, wrong sessions, duplicate identities and unresolved member
IDs stop generation and preserve the previous bundle. Failed network requests may
not publish stale fallback as a successful refresh.

The December 7 files and production acquisition both generate 150 legislators,
40 standing committees and 555 assignments, with identical generated input files.
The December 28 profile import supplies 150 portraits, 139 cities and 121 phone numbers.
The December 7 roster supplied two
conflicting singular majority-leader roles, so those titles are withheld for review.

The state API does not identify the chamber for past memberships. For each 2027
member, the importer uses the newest cumulative roster matching the full display
name from 2025, 2023 or 2021. This preserves earlier service across gaps and
chamber changes. [Service history](inputs/sessions/2027/service-history.json)
lists the roster years and additional verified terms keyed by state ID and name.
Each chamber appears in the biography, but a year counts only once on profiles
and cards. The original API memberships remain available in `raw/`.

This is a separately runnable acquisition/import pipeline. It does not select a
new default session, promote a release, deploy a site, or overwrite the archived
inputs. Full rollover still needs district/election data, editorial annotations,
fiscal/policy committee classifications and support for an unknown session end
date. Meeting defaults are not the actual hearing/calendar schedule, which remains
part of action/calendar acquisition and generation.

Vote acquisition writes two source streams:

- `packages/interface/state/sessions/<sessionId>/votes/`: `bills/v1/votes/findByBillId`, primarily floor vote records.
- `packages/interface/state/sessions/<sessionId>/executive-actions/`: `committees/v1/executiveActions/findByBillId`, committee executive-action vote records.

`npm run dev` links `.documents/*` into `public/*` for local PDF testing, regenerates `public/document-index.json`, and starts Next. `npm run build` unlinks those directories and writes a local static export that can be tested with `npm run serve:build` at `http://localhost:3000/capitol-tracker-2027/`. Deployment builds set `CAPITOL_ASSET_PREFIX` so exported assets point at the public host; local builds leave it unset so CSS and JS load from the local server.

## Data update flow

The main local/CI update command is:

```bash
npm run pipeline:update
```

That runs these phases, stopping on the first failure:

1. Acquire Montana API bills, legislators, floor votes, committee executive-action votes, and all configured document types into ignored local state and `.documents/`.
2. Validate that every bill has its source record, vote/committee-action snapshots, document metadata, and the PDFs referenced by that metadata. Empty vote/document results are valid; missing acquisition is an error.
3. Generate actions, calendar, bills, articles, governor/chamber/static pages, committees, vote analysis, lawmakers, and the header from owned inputs and acquired source records.
4. Build the document index, then assemble and validate a candidate immutable release. Invalid candidates leave the active release untouched.
5. Atomically update `.artifacts/current.json` and retain its prior value in `.artifacts/previous.json`. Identical content leaves both pointers unchanged.
6. Generate compact browser action files from the newly promoted release.

This command does not render or deploy the site. Use `npm run build:measured` to render locally. Source-backed header timestamps use the last content-change time in the JSON HTTP cache; identical responses preserve that timestamp. Existing cache entries use their stored fetch timestamp until their first content change.

`--skip-acquire` runs the same local generation and validation using existing source snapshots and documents. `--compare-legacy` adds optional archived comparisons. `--refresh-legacy` explicitly refreshes the deprecated comparison archive; it is never enabled by default.

The command writes `.artifacts/pipeline-report.json` and generator reports. Legacy comparison reports indicate whether comparison was enabled; source/action/vote inventory reports are refreshed only with `--compare-legacy`. The diagnostic paths include `.artifacts/source-coverage.json`, `.artifacts/action-parity.json`, `.artifacts/bill-parity.json`, `.artifacts/static-pages-parity.json`, `.artifacts/committee-parity.json`, `.artifacts/vote-analysis-parity.json`, `.artifacts/lawmaker-parity.json`, `.artifacts/calendar-parity.json`, and `.artifacts/vote-coverage.json`. To print a Markdown summary:

```bash
npm run pipeline:report
```

If you only want to work with the data already on disk:

```bash
npm run pipeline:update:offline
```

## Document/PDF workflow

PDFs are intentionally managed separately from the main static build because they dominate repository/build size.

Current transition behavior:

- `.documents/` is the local source of truth for acquired PDFs.
- `public/bill-texts`, `public/amendments`, `public/fiscal-notes`, `public/legal-notes`, and `public/veto-letters` are local symlinks created by `scripts/pipeline/link_documents.py`.
- `public/document-index.json` is generated from the files actually present under `.documents/`, including `veto-letters`.
- UI bill/document URLs are generated from the local document archive and consumed through the immutable release. The UI no longer falls back to archived `src/data` records.
- If amendments work in local dev but bill text does not, check whether `document-index.json` contains `bill-texts` entries and whether `.documents/bill-texts` has PDFs. `npm run dev` prints local PDF counts at startup.
- Veto PDFs are intentionally stored as separate documents when the state exposes both files. Governor veto letters are exposed as `vetoMemoUrl`; legislative veto-override mail-poll PDFs are exposed as `vetoPollUrl`. The bill UI displays the governor veto, poll send, and poll outcome as separate veto-progress steps.

Acquire documents:

```bash
# All configured document types for all acquired bills.
npm run pipeline:acquire:documents

# Examples for smaller checks.
python3 -m packages.interface.documents --bill HB-2
python3 -m packages.interface.documents --types bill-texts --bill HB-105
python3 -m packages.interface.documents --types amendments,fiscal-notes --limit 25
python3 -m packages.interface.documents --types veto-letters --bill HB-182
```

After acquiring PDFs outside `npm run dev`, rebuild local document indexes:

```bash
python3 scripts/pipeline/link_documents.py
npm run generate-docs
```

Deploy document changes independently:

```bash
npm run pipeline:deploy:documents -- \
  --bucket projects.montanafreepress.org \
  --prefix capitol-tracker-2027-next \
  --distribution-id E1G7ISX2SZFY34
```

Safety behavior:

- Local PDFs live in ignored `.documents/`.
- `scripts/pipeline/link_documents.py` symlinks PDF directories into `public/` for local development.
- Production builds remove those symlinks.
- `scripts/pipeline/deploy_documents.py` refuses to deploy an empty PDF archive unless `--allow-empty` is passed.

For a full local document refresh, use:

```bash
CAPITOL_S3_BUCKET=projects.montanafreepress.org \
CAPITOL_DEPLOY_PREFIX=capitol-tracker-2027-next \
CAPITOL_CLOUDFRONT_DISTRIBUTION_ID=E1G7ISX2SZFY34 \
./nightly-pdf-refresh.sh
```

If `CAPITOL_S3_BUCKET` is not set, the script acquires documents and rebuilds document indexes without deploying.

## Local prefixes and rollback

`config/session.json` owns the default `siteBasePath`. To test an alternate prefix locally, use the same override for preparation, build, and server:

```bash
CAPITOL_BASE_PATH=/capitol-local npm run pipeline:e2e:isolated
CAPITOL_BASE_PATH=/capitol-local npm run build:measured
CAPITOL_BASE_PATH=/capitol-local npm run serve:build
```

An empty `CAPITOL_BASE_PATH` supports root hosting. Next routing, document indexes, and the local server share the same validated setting. Do not switch prefixes between preparation and rendering because the document index is part of the release. The isolated gate renders in a temporary directory; run `build:measured` afterward to preview that release in the main checkout.

`npm run pipeline:rollback` validates the prior local release and swaps the current/previous pointers. Run `npm run build:measured` afterward to render it. Re-running data generation instead will select the release matching the current source inputs. This is a local data rollback, not an atomic deployed-site rollback.

Release validation checks sponsor/member/voter identities, committee and bill references, unique action IDs, vote totals, calendar action/vote copies, local document URLs, and agreement between collections, search indexes, and entity routes. It also checks that a voting summary belongs to its lawmaker. These checks run before promotion and when selecting a rollback target; an older release with invalid relationships is rejected.

Vote generation resolves source names through `inputs/lawmakers/name-aliases.json` and the configured roster. Identical repeated ballots for a source legislator count once; conflicting ballots stop generation. Missing vote summaries retain chamber averages and zero personal totals.

## Local page checks and migration snapshots

`npm run build:measured` fails on broken rendered URLs or invalid JSON-LD. `npm run pages:check` checks an existing build. The offline checker covers HTML `href`, `src`, `srcset`, and `poster` URLs, canonical/social metadata, fragment IDs, and every PDF URL in the document index. It resolves documents against `.documents/` without copying PDFs into the export. External destinations, CSS URLs, and links created only after JavaScript interaction are outside this check. Reports are written to `.artifacts/page-check-report.json`.

`npm run pages:parity` compares the route inventory and 16 representative pages with `tests/fixtures/pages/canonical.json`. Snapshots preserve titles, headings, main text, links, and images while ignoring framework markup and local prefixes. They require the same data release and a successful measured build. After intentional content/data changes, use `npm run pages:capture` and review the fixture diff before accepting the new baseline. Capture is never part of the normal build. These are local semantic snapshots; they do not substitute for browser interaction or desktop/mobile visual regression.

## Complete local Astro renderer

Astro now renders all 3,996 HTML routes from canonical release files: bills, lawmakers, committees, calendars, primary landing/search pages, six reports, 1,910 card/embed routes, participation and compatible error pages. `serve:astro` has no Next fallback. Rendering/data acquisition remain separate: no UI reads source caches or either legacy repository. Next is retained as the reference and default deployment renderer pending staging/cutover gates.

```sh
npm run build:measured
npm run build:astro
npm run pages:parity
npm run astro:parity
npm run test:browser:astro
npm run serve:astro
```

Open `http://127.0.0.1:3001/capitol-tracker-2027/`. Restart older preview processes after this continuation. `build-astro/` is complete and contains no `_next` assets. The local server separately serves the current release's document indexes and `.documents/` PDFs. The six reports retain populated initial rows; progress/articles are static, while bill-list reports use the established data-loading/retry controls. Bill cards hydrate only their indexed PDF control, and lawmaker cards use a small initial-URL embed script rather than React hydration. Both query/hash embed modes, dimensions and readonly embed code remain available. Participation remains explicitly archived.

`build:astro` now checks all standalone routes, metadata, fragments and PDF targets as part of its measured build, with preparation/render/check timings separated. A deterministic compatibility step retains the custom `/404/index.html` alongside generic `404.html`; a generated catch-all path preserves `/_not-found/`. These outputs are rendered by Astro, never copied from Next.

`astro:parity` compares the entire route inventory and semantic content against Next, including card body text, links, image bytes and textarea embed code outside `<main>`. It independently checks Astro without overlaying reference files, rejects Next payloads, validates generated-data hashes and checks island counts/styles with a 16 KiB props cap (largest 12,121 bytes). The 16 reviewed snapshots remain unchanged. Reports live in `.artifacts/astro-build-report.json` and `.artifacts/astro-parity-report.json`.

Browser tests start ephemeral loopback servers for the two complete exports. They cover desktop/mobile interaction and visual comparisons across all route families, including generated-data failure/retry, stale searches, stubbed address lookup, long report tables, PDFs, iframe embeds, query/hash modes, and real 404 responses. Long reports use viewport screenshots plus complete semantic/row comparisons. External requests are blocked and fallback fonts match; live fonts, geocoding and analytics remain outside this local gate. Next's hash-embed hydration mismatch was corrected by applying URL mode after hydration. Staging omits analytics; production-mode builds include the selected GA/Parse.ly integration.

For a fair loading comparison, use `npm run serve:build` (port 3000) against `serve:astro` (port 3001), on the same route with matching cache/browser/network conditions. `npm run dev:next` includes Next development overhead; `npm run dev` serves the built 2027 Astro preview. Browser artifacts now retain navigation timings/HTML bytes and resource lists alongside screenshots; individual local observations are not a CDN benchmark.

The current complete Astro export is about 186 MB, versus about 203 MB for Next, excluding PDFs. Full-site HTML plus route-data savings are about 15.6 MB; shared assets are measured separately. Both measured commands include local preparation and route/link checks; Astro additionally validates the release and copies a separate public-assets directory. Full reports and exact workstation timings are recorded in `docs/migration-review.md`. Generated indexes/lists are included in output measurements, and initial views remain populated before data loads.

`npm run package:preview` validates the complete site and copies only Astro into `.deploy-stage/mixed-preview/` (the historical path is retained for command compatibility). The package contains no Next assets/reference pages. Document deployment remains independent. See [run-local.md](run-local.md) and [deployment.md](deployment.md). No remote deployment is part of these commands.


`npm run serve:build` listens on loopback, serves archived PDFs, and returns 404 for unknown pages/assets. It supports both configured prefixes and root hosting.

Active UI labels use `sessionYear` from `config/session.json`; `siteYear` remains available for deployment/campaign metadata. The social image filename is also configured independently. Historical election dates and editorial material keep their original years. Review the selected 2027 participation copy before publication.

## Deployment

The staging workflow is `.github/workflows/pipeline-v2.yml`.

Deployment workflows in this branch are manual-only at the owner's request. The
staging job installs dependencies, tests contracts, restores saved sources/PDFs,
acquires and validates current data, generates through the private relationship
model, saves complete sources, uploads changed PDFs, builds/checks Astro and
publishes changed site files with retained recovery versions. Strict reconciliation
has passed through actual GitHub Actions.

The separate **PR checks** workflow runs Python/JavaScript tests on PRs and main
pushes without acquiring live data or deploying. **Manual production pipeline**
defaults to a production preview with no AWS credentials or writes. Explicit
publication/rollback waits for owner approval; production is not deployed. See
[production readiness](docs/production-readiness.md) for the prepared URL, scoped
policy, metadata checks and root-robots plan.

Manual site deploy:

```bash
CAPITOL_S3_BUCKET=projects.montanafreepress.org \
CAPITOL_DEPLOY_PREFIX=capitol-tracker-2027-next \
CAPITOL_CLOUDFRONT_DISTRIBUTION_ID=E1G7ISX2SZFY34 \
./build-and-deploy.sh
```


Deploy behavior:

- `scripts/pipeline/deploy.py` receives the Astro build and publishes shared canonical objects through content-hash manifests. The unified runner supplies these paths explicitly.
- It uploads changed files only.
- It deletes remotely managed files no longer present locally.
- It invalidates only HTML/current-data paths that need CloudFront refresh.
- The site deploy manifest is `.deploy-manifest.json` in the S3 prefix.
- The document deploy manifest is `.document-deploy-manifest.json` in the S3 prefix.
- Identical manifests cause no uploads, deletions, or invalidations, including the manifest itself.
- Site deployment requires a built `index.html`, a release pointer, and its release manifest. Remote manifest failures stop deployment unless the object is explicitly absent (404/NoSuchKey).
- The current-data pointer uploads after the release files. The deployment manifest uploads after invalidation succeeds so a failed invalidation can be retried.

Benchmark reports live in ignored `.artifacts/`: `pipeline-report.json` records phase timing and failure status; `build-report.json` records strict-build duration, file count, and output bytes; `deploy-report.json` records the planned changed files/bytes, deletions, duration, and result. Deployment bytes exclude the small deployment manifest itself. Failed uploads may have partially completed; changed bytes describe the plan, not confirmed transferred bytes.

The unified pipeline report includes source HTTP attempts (including retries), downloaded bytes, cache/reconciliation and bulk-read metrics. Consult phase reports for their individual scope. Offline runs report zero requests. Raw counters are collected in `pipeline-report.http.jsonl`; reports describe the most recent invocation of each command.

To check a repeated build locally without AWS access:

```bash
npm run pipeline:update:offline
npm run build:measured
python3 scripts/pipeline/deploy.py --bucket local-benchmark --dry-run \
  --manifest-output .artifacts/baseline-deploy-manifest.json
npm run pipeline:update:offline
npm run build:measured
python3 scripts/pipeline/deploy.py --bucket local-benchmark --dry-run \
  --remote-manifest .artifacts/baseline-deploy-manifest.json
```

The final comparison should report zero changed and deleted files. This requires local source snapshots; it does not yet prove the clean-checkout acquisition gate in the migration plan.

Legacy workflows:

- `.github/workflows/data.yml` is manual-only and exists as a compatibility check for the new update pipeline.
- `.github/workflows/refresh-all-pdfs.yml` is manual-only and validates document acquisition/indexing without committing generated files.

For a dry-run diff against an exported remote manifest:

```bash
python3 scripts/pipeline/deploy.py \
  --bucket projects.montanafreepress.org \
  --prefix capitol-tracker-2027-next \
  --dry-run
```

## Repository map

```text
config/session.json                 Session/API identifiers.
packages/interface/                 Raw API and PDF acquisition layer.
packages/interface/state/           Cached/acquired API state.
packages/data/                      Release builder and validators.
packages/contracts/                 Data release schemas and contract helpers.
src/pages/                          Public routes.
src/components/                     UI components.
inputs/sessions/2027/               Session-specific editorial data and manual corrections.
inputs/                             Manual annotations, rosters, districts, coverage inputs.
public/                             Static public assets and generated document indexes.
.documents/                         Ignored local PDF archive.
.artifacts/                         Ignored generated releases, reports, manifests.
scripts/pipeline/                   Update, parity, deploy, document, report scripts.
```

## Updating for a new session

1. Create a validated session profile based on `config/session-2027.json`. Keep session ID, legislature ID, ordinals, year and paths explicit; do not infer one identifier from another.
2. Use official metadata for session dates. Leave `sineDieDate` null until known; automatic session setup adopts a valid official end date when available.
3. Create separate editorial annotations, election inputs and manual corrections for that session. Raw roster/committee refreshes preserve additions from `inputs/session-overrides/session-<id>.json`.
4. Run `npm run pipeline:run -- --session-config config/session-2027.json` to acquire, validate and build without publishing.
5. Test on the explicit staging destination with `--deploy`; use `--reconcile` for a strict refresh. Follow [deployment.md](deployment.md) for credentials and environment selection.
6. Review source-data reports and hosted checks before approving production cutover. Reusing an archived tracker is diagnostic; the current state API remains authoritative.

## Migration status

The figures and comparisons below describe the historical 2025 migration.
For the current 70th Legislature, use the session 3 reports from `npm run local:build`.
The 2027 pipeline generates roster and committee files in `inputs/generated/session-3/`
and loads editorial data from `inputs/sessions/2027/`.

- The repository now has explicit interface, data, contract, pipeline, and UI boundaries.
- The main deploy path uses content-hash manifests and uploads changed files instead of blindly syncing the whole static output.
- PDF acquisition/storage/deploy is separated from the main site deploy through `.documents/` and `scripts/pipeline/deploy_documents.py`.
- The legacy normalized-data bridge is inside `packages.interface.legacy_normalized` and is opt-in for archived comparisons; `refresh-inputs.sh` remains a deprecated compatibility wrapper.
- Pipeline validation now checks normalized UI inputs, immutable release artifacts, source coverage, action-normalization smoke reports, vote coverage, and release-vs-legacy smoke parity. Current Montana Legislature source data is authoritative when it conflicts with the archived 2025 tracker.
- Current local source coverage is complete for bills: `1759/1759` current legacy bills match acquired Montana API bill state, with `0` missing legacy action files.
- Source-derived bill collection generation is active in `packages.data.generated_bills`. It writes `.artifacts/generated/bills/bills.json` and `.artifacts/bill-parity.json`; the immutable release now uses this generated collection directly instead of using legacy `src/data/bills.json` as a base. The generator assembles state bill metadata, configurable progress, requester labels, document URLs (`textUrl`, `fiscalNoteUrl`, `legalNoteUrl`, `amendmentsUrl`), calendar flags, editorial bill annotations from `inputs/sessions/2027/bills/`, article links from `inputs/sessions/2027/articles.json`, governor-veto memo URLs, veto-poll URLs, and generated veto-progress steps. The latest generated set has `1759` bill text URLs, `829` fiscal-note URLs, `26` legal-note URLs, `860` amendment URLs, `1759` requester labels, and `1756` bills marked on the calendar. Bill parity is now diagnostic; current Montana Legislature source data is authoritative where it differs from the archived 2025 tracker.
- Source-derived global MTFP article page data is active in `packages.data.generated_articles`. It normalizes the current `inputs/sessions/2027/articles.json` feed to the same UI shape used by bill pages and writes `.artifacts/generated/pages/articles.json`; an empty article list is valid until coverage is available.
- Source-derived governor page data is active in `packages.data.generated_governor`. It reads the page topper from `inputs/annotations/pages/governor.md`, filters generated article data for the configured governor tag, and writes `.artifacts/generated/pages/governor.json`; the latest generated page contains `40` current-source articles tagged `Greg Gianforte` and is a required immutable-release input.
- Source-derived House/Senate summary page data is active in `packages.data.generated_chambers`. It reads chamber page toppers from `inputs/annotations/pages/`, maps leadership from `inputs/lawmakers/official-roster-2025.csv`, and writes `.artifacts/generated/pages/house.json` and `.artifacts/generated/pages/senate.json`; the latest generated chamber pages match legacy output exactly and are required immutable-release inputs.
- Source-derived static page/component data is active in `packages.data.generated_static_pages`. It reads `inputs/annotations/components/about.md`, `inputs/annotations/pages/participation.md`, `inputs/annotations/process-notes.yml`, and bill-category metadata from `inputs/sessions/2027/bills/`, then writes `contact.json`, `participation.json`, `process-annotations.json`, and `bill-categories.json` under `.artifacts/generated/pages/`. The latest generated static page set matches legacy for `3/4` files; `bill-categories.json` intentionally differs because it now reflects current annotation inputs while categories without explicit `showCategory: true` remain hidden in the UI.
- Source-derived committee collection generation is active in `packages.data.generated_committees`. It reads committee display/config rows from `inputs/committees/committees.csv`, member assignments from `inputs/lawmakers/legislator-roster-2025.json`, and bill buckets from generated actions, then writes `.artifacts/generated/committees/committees.json` and `.artifacts/committee-parity.json`. The latest generated collection contains `40` committees: all `37` legacy committee keys plus `senate-finance-and-claims`, `senate-energy-and-telecommunications`, and `senate-executive-review-committee` from source inputs. Committee release smoke parity now checks existence/chamber only; detailed bill/name/member differences live in the committee parity report.
- Source-derived lawmaker vote analysis is active in `packages.data.generated_vote_analysis`. It reads generated action vote objects, computes chamber-specific floor-vote summaries, computes key-bill last votes, and writes `.artifacts/generated/vote-analysis/lawmakers.json` plus `.artifacts/vote-analysis-parity.json`. The latest generated analysis covers `151` lawmakers, with `146` lawmakers receiving key-bill vote rows. Key-bill vote parity matches legacy for `147/151` lawmakers; `votingSummary` is source-derived and intentionally differs from legacy where current generated action/vote records differ by small amounts from the archived 2025 tracker.
- Source-derived lawmaker collection generation is active in `packages.data.generated_lawmakers`. It reads roster/session/committee assignments from `inputs/lawmakers/legislator-roster-2025.json`, district/election data from `inputs/districts/districts-2025.json`, annotations from `inputs/annotations/lawmakers/`, generated bill sponsorships from `.artifacts/generated/bills/bills.json`, generated article tags from `.artifacts/generated/pages/articles.json`, generated committee display names from `.artifacts/generated/committees/committees.json`, and generated vote analysis from `.artifacts/generated/vote-analysis/lawmakers.json`. It writes `.artifacts/generated/lawmakers/lawmakers.json` and `.artifacts/lawmaker-parity.json`; the latest generated collection contains `151` lawmakers and `17/22` compared fields match legacy exactly. Remaining expected mismatches are current-source `votingSummary`, `keyBillVotes`, `articles`, `committees`, and `sponsoredBills`.
- Source-derived calendar generation is active in `packages.data.generated_calendar`. It reads generated action files, buckets hearings/floor debates/final votes into the existing calendar UI shape, stops the public calendar at `config/session.json` `sineDieDate`, and writes `.artifacts/generated/calendar/calendar.json` plus `.artifacts/calendar-parity.json`. The latest generated calendar has `120` days from `01-01-2025` through `04-30-2025`, `85` active dates, `4,814` day-level hearing entries, `2,457` floor-debate entries, and `2,096` final-vote entries. Legacy `scheduledHearings` remains a report-only mismatch because generated actions currently have committee hearing activity as day events rather than separate scheduled-hearing timestamp records.
- Source-derived progress generation is active in generated bill records. It uses action workflow flags from generated actions, `config/session.json` `sineDieDate`, and configurable bill-type steps from `inputs/procedure/bill-types.json`. Current Montana Legislature source data is the source of truth for progress dates, even when it differs from the archived 2025 tracker. Keep the procedure input flexible; if the Legislature exposes an unexpected procedural state, add or adjust the affected bill-type step list rather than hard-coding it in UI code.
- Editorial subject labels are now explicit in `inputs/subjects/subject-labels.json`; the state API subject description remains the source key, but the UI-facing label uses the editorial wording.
- Editorial lawmaker name aliases are explicit in `inputs/lawmakers/name-aliases.json`; the roster lookup uses them to normalize state API names such as nicknames or formal first names.
- Current local action-normalization comparison is a legacy smoke report, not the source of truth: `1428/1759` bills match the legacy action signature, and `1533/1759` match action count. The remaining differences should be treated as candidates for investigation only when they indicate missing/garbled UI shape or a clear mismatch with the current state site.
- Current local vote acquisition has full source coverage: `1759/1759` bill vote files, `1759/1759` executive-action files, `5570` acquired floor-vote endpoint records, and `5076` executive actions with votes.
- Vote source coverage is complete relative to legacy vote-attached actions: `0` bills have legacy vote actions but no local source vote records. The source streams are `bills/v1/votes/findByBillId` and `committees/v1/executiveActions/findByBillId`.
- Local vote-object generation is active in `packages.data.vote_builder`. It enriches `legislatorId` rows using `packages/interface/state/legislators/lookup.json` plus `inputs/lawmakers/legislator-roster-2025.json`. The current action parity report matches local vote source status IDs to `1717/1726` bills with legacy votes after applying the legacy `Indefinitely Postpone` skip rule.
- Generated source-derived action files are built under `.artifacts/generated/actions/` and now feed the immutable release. The latest generated set has `57056` actions for `1759` bills and `8568` actions with generated vote objects. The generator preserves committee executive-action rows to match the legacy UI, while dropping exact duplicate no-vote display rows with the same date, description, holder, committee, and drafting flag. Generated actions now also carry workflow flags needed for progress/status generation.
- Veto override mail polls are modeled separately from governor vetoes. The UI can now show the governor veto letter, veto mail-poll PDF, and the veto-progress sequence of governor veto, poll, and poll outcome. Local state records inspected so far do not expose vote totals on veto-override mail-poll status rows; if totals are needed later, they should be added from a separate source rather than inferred.
- UI page and shell data access now runs through immutable release/read-model reads in `src/lib/server-data.js`. Layout pages pass `shellData` through `withShellData()`, `_app.js` provides it with `ShellDataProvider`, and shared client shell components (`Header`, `Nav`, and `ContactUs`) consume it from context instead of importing `src/data` directly. The immutable release now includes `navigation.json` as page data for that shell path.
- Release-only UI reads are mandatory, including in local development. `npm run pipeline:e2e:isolated` regenerates and renders in a temporary checkout without `src/data`, either copied legacy adapter directory, or existing releases. It checks all entity routes and configured homepage navigation against the generated release. It uses local source/PDF snapshots and does not test network acquisition.
- Normalization rules now live under `inputs/normalization`; session-specific roster, district, and override paths are validated through `config/session.json`. Header data comes from source acquisition provenance. Current measurements and limitations are recorded in `docs/migration-review.md`.

Remaining migration work before deleting the legacy bridge:

- Continue replacing remaining legacy action/read-model fields, using state source data as truth and legacy output only as a shape reference.
- Finish local action normalization for the remaining date/description/count mismatches. The current largest gaps appear to require vote/action synthesis and careful filtering of state status rows, not just simple field mapping.
- Continue bill detail normalization by investigating remaining report-only source differences. The release now uses the generated bill collection directly, so remaining bill parity mismatches are diagnostic rather than release-blocking legacy dependencies.
- Remove the old generated-data workflows entirely after staging proves the single-repo pipeline.

## Known transition work

The UI/functionality should remain unchanged for users while these internals are replaced:

- Prove full live acquisition in a clean checkout, then retire the optional legacy comparison bridge after preserving representative parity fixtures.
- Retain the Next reference until hosted comparisons, live fonts/analytics and staging gates pass. Local comparisons now cover every migrated route family.
- Keep PDFs out of the main static deploy and deploy them through the document manifest path.
- Continue reducing shared client payloads and generated static size.
- Complete live acquisition/persistence, repeated staging comparisons and deployed rollback design before switching the default deployment renderer or retiring legacy code.

## Troubleshooting

- Missing or stale bills: run `npm run pipeline:update`, then inspect `.artifacts/pipeline-report.json`, `.artifacts/generated/bills/bills.json`, and the current release under `.artifacts/releases/<releaseId>/`.
- Incomplete legacy refresh: run `npm run pipeline:validate:inputs`; it checks required JSON files, entity keys, per-bill action files, calendar shape, and document indexes.
- Montana API snapshot problems: run `npm run pipeline:acquire:bills` directly; this standalone command includes parity checks against current site data.
- Missing PDFs locally: run `npm run pipeline:acquire:documents`, then `python3 scripts/pipeline/link_documents.py`.
- PDF deploy refuses to run: `.documents/` is empty; restore/acquire documents or pass `--allow-empty` only if remote deletion is intentional.
- Unexpected large site deploy: run `python3 scripts/pipeline/deploy.py --dry-run ...` and inspect whether static build files or data release files changed.
- Page parity failures: inspect `.artifacts/page-check-report.json` and the reviewed fixture. Data-release changes require a new reviewed snapshot; renderer-only changes should preserve page semantics and routes. Archived data comparisons are diagnostic and include intentional voting corrections.

## License

New BSD License (“3-clause”). See [LICENSE](LICENSE).

## Full source reconciliation

Run `npm run pipeline:reconcile` for a live full reconciliation. It runs the normal
acquisition, source validation, canonical generation and release-validation phases,
but refetches JSON without ETag/Last-Modified validators, rejects stale-cache
fallback after request failures, and re-downloads every selected PDF even when its
source ID and filename are unchanged. Routine `npm run pipeline:update` retains
conditional JSON requests, stale fallback counters and unchanged-PDF skips.

The report at `.artifacts/pipeline-report.json` records `acquisitionMode` as
`incremental`, `reconcile` or `offline`. Reconciliation cannot be combined with
`--skip-acquire` or `--skip-state-acquire`. Acquisition errors stop the pipeline
before canonical generation and release promotion. Source files already fetched
before an error remain locally updated; source acquisition is not transactional.
A failed PDF replacement preserves the prior file and metadata for that bill/type.

This command performs network acquisition and local release preparation; it does
not deploy. It has unit-test coverage but has not yet passed a live full run.
Nightly scheduling, persistent S3 source/PDF state, real incremental-versus-full
comparisons and hosted validation remain pending. JSON HTTP counters still exclude
document requests.

## Persistent source/PDF snapshots

Install the Python dependencies (`python3 -m pip install -e .`) before using
`npm run pipeline:source-state`. Source snapshots have their own S3 prefix;
never point this command at a site or document deployment prefix.

```sh
# Read the remote pointer and plan uploads without mutating S3.
npm run pipeline:source-state -- publish \
  --bucket projects.montanafreepress.org \
  --prefix _pipeline/capitol-tracker-2027/session-2 --dry-run

# Persist a validated, quiescent source archive after a successful data update.
npm run pipeline:source-state -- publish \
  --bucket projects.montanafreepress.org \
  --prefix _pipeline/capitol-tracker-2027/session-2

# Restore into a new directory; existing destinations are rejected.
npm run pipeline:source-state -- restore \
  --bucket projects.montanafreepress.org \
  --prefix _pipeline/capitol-tracker-2027/session-2 \
  --destination .pipeline-cache/restored-source
```

A restored directory contains `state/` (HTTP cache and normalized source snapshots)
and `documents/` (PDF archive). On a fresh checkout, move these to
`packages/interface/state/` and `.documents/`, respectively, only while those paths
are absent. Then run `npm run pipeline:update` for incremental acquisition or
`npm run pipeline:reconcile` for full acquisition. Fresh acquisition can also start
without a persisted snapshot. Missing snapshots fail restoration; permission,
transport, session mismatch and corruption errors also fail rather than silently
starting over. The report is `.artifacts/source-state-report.json`; use `--report`
to retain separate publish/restore results.

Objects use SHA-256 keys and uploads request AES256 server-side encryption. Files
with identical content share one object. A validated immutable manifest is uploaded
after all new objects; `current.json` is published last and retains the previous
snapshot ID. An unchanged snapshot performs no writes. Prior manifests/objects
are retained; this command does not delete or garbage-collect them. Storage and
request costs accumulate until a separate retention policy is implemented.
Encryption does not change the bucket access policy; this prefix has no special
privacy guarantee beyond that policy.

Restoration verifies the manifest, session identity, object checksums/sizes and
source completeness in a temporary directory, then renames the complete tree into
place. It never merges over an existing archive. Use a single publisher and do not
run acquisition concurrently with snapshot publishing; source directories are
mutable and this is not a distributed locking protocol. Source snapshots are
independent of public site deployment and do not provide atomic site rollback.

The unified runner restores/publishes these snapshots and serializes hosted writers
with an S3 lock. Remote round trips and strict reconciliation through GHA have passed.
Scheduled updates remain explicitly deferred; use the manual workflow for testing.

Compare two complete acquired archives (including JSON content and PDF bytes) with:

```sh
python3 -m scripts.pipeline.compare_sources \
  --left-state packages/interface/state --left-documents .documents \
  --right-state .pipeline-cache/live-acquisition/state \
  --right-documents .pipeline-cache/live-acquisition/documents
```

The command validates both archives first, ignores HTTP cache/provenance files,
normalizes JSON object formatting, reports added/removed/changed paths, and exits
nonzero on differences. It writes `.artifacts/source-comparison.json`. This source
comparison does not substitute for canonical-release, rendered-page or hosted-site
comparisons. HTTP cache metadata is still persisted in source snapshots so restored
incremental acquisition retains ETags and content-change timestamps.

The update pipeline now checks source status vocabulary before generating canonical
entities. Unknown action labels or latest bill-status categories stop the pipeline
and write `.artifacts/source-normalization-report.json`. Review source IDs and
`result` values and update normalization with regression coverage before retrying;
do not treat successful HTTP acquisition as semantic release readiness.

See [2027 lawmaker data](docs/lawmaker-data.md) for the transcription vocabulary and official portrait and contact refresh.
