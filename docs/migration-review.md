# Migration review — updated November 18, 2026

The canonical pipeline now generates and renders the complete local site without `src/data`, copied legacy adapters, or an existing release. Both the default prefix and `/capitol-local` pass an isolated build. Existing source snapshots and PDFs are still required for the offline gate; fresh network acquisition and deployment remain untested in this local-only continuation.


## Source persistence and live acquisition — November 18, 2026

Added `packages/interface/persistence.py` and `npm run pipeline:source-state` for
source/PDF snapshots, independent of public deployment. Objects use SHA-256 keys;
immutable, checksum-verified manifests publish before the current pointer. Prior
snapshots are retained. Unchanged publication performs zero writes; restore rejects
existing destinations, verifies all bytes and source completeness in a temporary
tree, then exposes both roots through one directory rename. A bounded boto3 pool
handles transfers, with AES256 encryption requested on uploads. Operation requires
one publisher and quiescent local sources. This is not public-site rollback or a
distributed lock; bucket access policies are unchanged.

A read-only S3 dry run against
`s3://projects.montanafreepress.org/_pipeline/capitol-tracker-2027/session-2/`
planned 25,834 files, 18,360 distinct objects and 1,787,360,451 bytes. Automatic
approval review rejected the upload pending explicit approval of this payload and
destination. An approval question is pending; no remote writes or remote round-trip
claims are made. README and run-local describe commands, restoration and limits.

Fresh acquisition into `.pipeline-cache/live-acquisition` succeeded for 4,495 API
bill records / 1,759 numbered bills, 238 legislators, 5,570 floor vote records and
5,078 executive actions with votes across all bills. All 5,940 selected PDFs have now been freshly acquired and complete source validation
passes. The incremental check re-read the full bill/legislator lists and HB 2, HB 76
and SB 437 streams: all 20,016 normalized source/PDF files remain identical, all 234
selected PDFs were skipped, and no vote/action streams changed (56.78 seconds).
Strict reconciliation of full bill/legislator lists plus HB 1 streams re-downloaded
all four selected PDFs, skipped none and retained identical content across 20,016
files (49.67 seconds). Both checks recorded zero stale JSON fallbacks. The incremental
sample made eight JSON requests and downloaded 42,767,734 bytes; the upstream did
not return HTTP 304s. Document traffic remains outside these counters. These are
representative checks, not whole-session repeated reconciliation.
Comparison with the old archive reports 3,459 changed JSON files, the HB 831 fiscal
note replacement and 1,759 redundant stable bill-text aliases absent from the fresh
archive; no common-path PDF bytes changed. The working archive is unchanged. Crucially, live upstream status vocabulary has
drifted: new generic action labels now carry separate `result` values, and status
categories have changed. Examples include `2nd Reading` with `BILL_PASSED`, and
`Progress Stopped` replacing the old terminal-category wording. Current legislator
lookup data also differs from the saved archive; session-specific input rosters
must remain authoritative for historical rendering.

Added a normalization preflight before canonical generation. It recognizes the
saved archive and rejects the new unmapped live vocabulary, emitting evidence in
`.artifacts/live-source-normalization-report.json`. The source-comparison command
compares complete source JSON/PDF content while ignoring HTTP cache metadata. A
separate `.artifacts/live-source-json-comparison.json` captures JSON-only differences
before the PDF acquisition completed; the complete comparison is now in
`.artifacts/live-full-source-comparison.json`. No snapshots were recaptured or live data
promoted. Next normalize the changed API vocabulary using source IDs/results and
review status/progress/vote parity before claiming live release readiness.

All 191 Python tests pass, including persistence round trips, zero-write repeats,
failed uploads, corrupt objects/manifests, missing source streams, unsafe paths,
session mismatches, SDK errors/encryption and the normalization gate. The YAML
process-note test now includes its intended terminal newline so PyYAML and the
fallback reader agree. Offline pipeline preparation passes in 21.0 seconds and
retains release `9e210743c9329e8d`. No renderer or deployed workflow changed.
Remote round-trip validation, full incremental/reconciliation comparisons, nightly
scheduling and repeated hosted validation remain open.

## Acquisition reconciliation continuation — November 18, 2026

`npm run pipeline:reconcile` now performs the acquisition/generation pipeline with
unconditional source JSON reads, no stale-cache fallback, and selected-PDF refreshes
regardless of unchanged IDs. An unsolicited HTTP 304 fails reconciliation. Incremental
updates retain their conditional requests and fallback behavior. Pipeline reports record
`acquisitionMode`; offline/reconcile combinations are rejected before any work begins.
Subprocesses receive the selected mode explicitly, overriding an inherited mode.

All 176 Python pipeline tests pass (2.57 seconds), including fresh-response failures,
validator bypass, unchanged-ID PDF replacement, invalid-PDF preservation and mode
propagation. CLI help/conflict checks and whitespace checks pass. No renderer changed.
README and run-local documentation describe the command and limitations. No live
acquisition, AWS operation, scheduling, deployment or cutover was performed. Partial
source writes can survive acquisition failure; the pipeline stops before generation
and promotion, so this is not transactional source acquisition.

Persistent remote source/PDF restoration, live clean-state acquisition, real incremental
versus full comparisons, document HTTP metrics and nightly scheduling remain open.
This local implementation does not satisfy the live or repeated staging acceptance gates.

## Standalone renderer completion — November 9, 2026

All 3,996 HTML routes now render through Astro: the remaining six reports, 1,759 bill cards, 151 lawmaker cards, the archived participation guide and three error variants have joined the earlier families. There are zero Next fallback pages. The local Astro server and browser tests serve only `build-astro/`; packaging copies only that export and contains no `_next` assets. Next remains the reference/default deployment renderer until the separate staging/cutover gates pass.

Progress and article reports render statically using shared presentation components; bill-list reports retain 100 initial rows, generated full lists, expansion/collapse, retry and document dialogs. Report files add 433,990 bytes of generated data. Bill cards render statically except their indexed PDF control; lawmaker cards have no React hydration and preserve initial query/hash embed modes with a small script. Embed-code text, image bytes, card dimensions and body links/text are compared explicitly outside `<main>`, closing an omission in the old semantic gate. No reviewed fixture was recaptured.

Astro reserves underscore page paths and `/404` output. A generated compatibility path retains `/_not-found/`; a deterministic build step relocates the Astro-rendered custom error index to `/404/index.html` while retaining generic `404.html`. It never copies Next output. Tests cover absent compatibility output, complete route inventory, standalone missing assets, card body corruption, and primary-renderer 404 selection. Unknown routes still return actual HTTP 404s. The participation guide remains archived; the red-tape report's empty dataset remains unchanged.

Browser testing exposed a real Next reference hydration mismatch on initial `#embed` navigation: the first browser render hid markup that existed in SSR. The reference now starts with the server state and applies URL mode after hydration; its global embed CSS is emitted as a normal style element. Query/hash card views and 300×450 iframe rendering retain their content and dimensions. No hydration errors are ignored by the tests. All 70 desktop/mobile browser comparisons pass, including all report families, readonly embed-code values, PDF controls, iframe/query/hash modes, archived content and error variants. Long reports use viewport screenshots plus complete semantic/text/row checks. Live fonts, analytics and geocoder accuracy remain outside the blocked-external-request local checks.

Local verification for unchanged release `9e210743c9329e8d`: 170 Python and 150 JavaScript tests pass. Standalone link checks validate 3,996 HTML routes and 12,321 local URLs with zero errors; all routes match Next semantics, including populated cards and their embed text. Largest island props remain 12,121 bytes. The 16 reviewed page snapshots are unchanged. Repeated Astro builds change/delete zero files across all 6,406 outputs.

The complete Astro export is 186,453,361 bytes / 6,406 files versus Next's 202,890,948 bytes / 10,137 files, excluding the separately stored PDFs: 16,437,587 bytes (8.1%) less output. HTML plus route-data savings are 15,589,337 bytes, counting all 2,810,886 bytes of generated indexes/lists. Shared assets are measured separately. This is now a whole-export comparison, not the earlier partial-route comparison; both renderers preserve the complete HTML inventory.

Astro's measured build now includes release validation, runtime-index generation, public-asset preparation, all route rendering, compatibility output and standalone links/documents. The sampled run takes 20.97 seconds (3.66 preparation, 10.26 rendering, 6.78 checks); Next's measured full build takes 27.56 seconds including its own prebuild and link checks. Preparation differs between the commands, so these are local end-to-end command measurements rather than isolated compiler timings. Both satisfy the 300 MB/two-minute local targets. Routine changed-page upload behavior across real data updates remains unproven. Comparing `serve:astro` against `npm run dev` includes development overhead; compare built Next on port 3000 against built Astro on port 3001 with matched cache/browser/network settings instead. Browser artifacts now record navigation timings and HTML byte sizes alongside resource lists; these single local observations are not a production/CDN benchmark.

Content-hashed `_astro/` assets now use the same immutable cache policy as Next hashed assets in the preview and new uploads; HTML still revalidates. Local server and deployment-policy tests cover this alignment.

The standalone package matches the Astro tree byte-for-byte and contains no Next assets. Packaging and upload planning remain local-only. No acquisition, AWS writes, hosted validation, production cutover or legacy retirement was performed. Remaining work is fresh acquisition/persistence, hosted fonts/analytics/address integration, repeated staging updates/reconciliation, atomic remote rollback/cutover and editorial refresh. The sibling interface checkout remains unchanged and no baseline commit was created.

## Landing continuation — November 9, 2026

The homepage, all-bills, House, Senate and governor pages now render through Astro. The migrated inventory is 2,076 HTML routes with 1,920 Next fallback routes. Shared React controls retain bill-number/title search, lawmaker search, address lookup, roster sorting/collapse, process explanations and governor status lists. Data assembly remains behind canonical release reads; acquisition, editorial inputs and release promotion are unchanged.

The homepage's indexes are generated as two content-addressed files: 144,745 bytes for bill search and 15,727 bytes for lawmaker/address lookup. They load when used, with one shared/in-flight request per URL and automatic eviction of failed/invalid responses. Search sequence checks prevent stale results replacing newer queries. Failed searches can retry without clearing the query. The address control loads its roster before invoking the existing geocoder/district matcher and handles failed requests through its existing error display.

All-bills preserves 100 initial HTML rows per type without serializing those rows as island props. A small React island receives the populated static table through Astro's HTML slot, loads that table's generated file, then replaces the static slot with the existing interactive BillTable. Clicks on controls before readiness are retained and replayed after loading; failed loads preserve rows and offer retry. Large initial tables load their data on mount; smaller landing tables load the rest only when expanded. Twelve landing bill-list files total 547,129 bytes, with a largest file of 199,562 bytes. The root canonical URL is normalized to one trailing slash. No Next payloads are emitted by the migrated landings.

Local verification for unchanged release `9e210743c9329e8d`: 165 Python and 146 JavaScript tests pass. All 2,076 migrated pages match Next semantics; the combined preview checks all 3,996 HTML routes and 12,348 local URLs without errors. The 16 reviewed snapshots remain unchanged. All 42 desktop/mobile browser comparisons pass in 120.57 seconds, covering healthy search results, failure/retry, queries changed while loading, shared lookup requests, no-match states, roster sorting/collapse, governor lists, initial 100-row views and early-interaction retry. District tests use fixed geocoder/district responses and contact no external service; live address/geographic accuracy remains outside this gate. Largest island props remain 12,121 bytes. Repeating the Astro build changes/deletes zero files across 4,478 outputs.

The five landing pages save 904,543 bytes across HTML plus all generated search/list data: Next is 2,585,804 bytes and Astro is 1,681,261 bytes including 707,601 bytes of generated data. Total migrated-family savings are 11,720,663 bytes including 2,376,896 bytes of generated data. The partial Astro export is 166,714,317 bytes / 4,478 files, built in 11.91 seconds including preparation; the full Next export is 202,894,481 bytes / 10,137 files, built in 28.72 seconds including checks. These are different route scopes, not a full-renderer speed comparison. Shared renderer assets remain separately measured.

`run-local.md`, `deployment.md` and README now describe landing review URLs, deferred data, failure behavior and the distinction between stubbed district tests and live lookup. The complete mixed-site package passes local checks. No acquisition, remote mutation or deployment was performed; Next remains the default production renderer. Next: reports, card/embed routes and remaining static pages, followed by full-site benchmarking and the separate acquisition/staging/cutover gates.

## Calendar continuation — November 9, 2026

The calendar entry route and all 120 date routes now render through Astro. This brings the migrated inventory to 2,071 HTML routes; 1,925 still use Next fallback. Counts, hearing categories, event sections and initially visible bill rows render statically from canonical release reads. Only the shared sticky heading, compact month navigator and nonempty bill tables hydrate. Navigation props carry date/activity pairs rather than event/vote records. There are 208 generated, content-addressed calendar bill-list files (989,581 bytes); full lists load only on expansion through the existing retryable table control.

The reference and Astro reuse the calendar heading/overview presentation. Entry redirects choose the most recent active day; the browser-safe selector retains reader-local today/nearest-date fallback when no active day exists. Inactive dates retain their initial no-activity HTML and calendar, then redirect to the latest active day with JavaScript. The entry route also has a static refresh for its known most-recent target. No live API requests or legacy inputs are introduced into rendering.

Calendar migration exposed repeated Emotion CSS in standalone table rows: unlike Next, Astro's static shell does not supply a styled React ancestor/context. Giving each table a styled root shares the SSR cache among sibling rows without removing style tags after rendering. On February 3, Astro HTML drops from 282,996 to 192,711 bytes, and inline style bytes fall from 96,701 to 29,052. This also reduces lawmaker/committee output. The parity gate now rejects repeated Emotion style IDs within an island; a regression test verifies that failure.

Local verification for unchanged release `9e210743c9329e8d`: 163 Python and 140 JavaScript tests pass. All 2,071 migrated routes match Next semantics. The combined preview checks 3,996 HTML routes and 12,340 local URLs with zero errors, while the 16 reviewed snapshots remain unchanged. Largest island props remain 12,121 bytes. Repeating the Astro build changes/deletes zero files across 4,453 outputs. All 30 desktop/mobile browser comparisons pass in 85.65 seconds: sparse/busy calendar dates, month selection, previous/next legislative days, sticky heading/back-to-top, anchors, table expansion/collapse, PDFs, entry/inactive redirects, and inactive rendering without JavaScript. Redirect selection and chamber/category assembly also have isolated tests.

Current partial Astro output is 165,027,546 bytes across 4,453 files, built in 11.76 seconds including preparation. Full Next measured output is 202,893,421 bytes across 10,137 files, built in 27.04 seconds including checks. These are different route scopes. Calendar HTML plus all deferred data saves 3,103,011 bytes against Next HTML/JSON. Across all migrated families, savings are 10,803,700 bytes, including 1,669,295 bytes of deferred committee/calendar JSON. Shared renderer assets remain separate; the full-site Astro benchmark is still outstanding.

Local instructions and optional S3 packaging documentation now include calendars. The default renderer/deployment remains Next. No acquisition, upload, hosting change, production cutover or legacy retirement was performed. Next local migration: landing pages/search/filter controls, then remaining reports and static pages, using the same local gates.

## Committee continuation — November 9, 2026

All 40 committee-detail routes now render through Astro, bringing the migrated total to 1,950 HTML pages. The mixed preview retains Next for 2,046 other routes. Shared `committee/Intro.js` preserves membership, chair, summaries and editorial content. Static Astro headings and sections retain the original order/IDs. Each nonempty bill table hydrates independently; empty categories render statically.

Large committee categories cannot fit their entire bill list inside the 16 KiB props budget. `src/lib/committee.js` assembles compact category rows from canonical release reads, and Astro emits 66 content-addressed JSON files. Islands receive only the first 5/10 visible rows, the total count and the generated URL. `BillTable` preserves the full count/fade while deferring fetches until expansion. Failed requests retain initial rows, show an error and allow retry. Full lists remain generated artifacts, not live API or acquisition dependencies. Source acquisition and release generation boundaries are unchanged.

Parity now compares all committee semantics, verifies one island per reference nonempty table, checks deferred URL targets, and validates JSON content hashes/row shapes. Synthetic read-model tests cover scheduled hearings, overlapping categories, normalized identifiers and stable/changing data hashes; the current archived session has no scheduled-hearing days to exercise live in the browser. Browser coverage adds House Judiciary, Senate Public Health, Senate Ethics and Joint Appropriations F at desktop/mobile widths, including initial/expanded visuals, every truncated category, failed-request retry, section anchors, local PDFs and lawmaker navigation. All 20 browser comparisons pass in 47.5 seconds with external requests blocked. The 16 reviewed semantic snapshots remain unchanged.

Local verification: 160 Python and 137 JavaScript tests pass. All 1,950 migrated routes match Next semantics; the combined preview checks 3,996 HTML routes and 12,134 local URLs with no errors. Largest island props remain 12,121 bytes. Repeated Astro builds change/delete zero files across 4,119 output files. Full Next measured output is 202,873,080 bytes, built in 26.52 seconds including checks. The initial committee Astro build took 11.37 seconds including preparation, producing 149,262,803 bytes across 4,119 files. These cover different route scopes and are not a full-renderer speed comparison.

HTML plus route data for all migrated families saves 5,720,527 bytes, including the full 679,714 bytes of deferred committee data. Committee output alone grows 40,678 bytes: 3,426,831 bytes of Next HTML/JSON versus 3,467,509 bytes of Astro HTML/deferred JSON. This is a hydration and initial-payload improvement, not a committee export-size reduction. Shared assets remain separately reported.

`run-local.md` now documents existing-checkout quick start, clean setup, snapshot restoration, offline/live acquisition differences, dual previews, checks, editing, prefixes, rollback and troubleshooting. `deployment.md` documents optional dedicated-prefix S3 review, dry runs, manifests, separate PDFs, nested-route hosting and remote rollback limits. `npm run package:preview` rechecks actual mixed output and copies the Next export with an Astro overlay into an ignored staging directory; deploying the partial Astro output alone would omit remaining routes. Packaging and site/document dry runs were tested locally. No AWS writes, live acquisition or hosted-site validation were performed.

Next local migration: calendar routes, then landing pages and reports. Fresh acquisition/persistence, repeated staging validation, atomic deployed rollback/cutover, editorial updates and legacy retirement remain unfinished.

## Lawmaker continuation — November 9, 2026

The working checkpoint was the September 7 local bill migration, with substantial uncommitted implementation in the tracker checkout. The sibling `legislative-interface-2027` checkout is clean and was not changed. Repository consolidation proceeds inside `capitol-tracker-2027`: `packages/interface` owns source acquisition/cache/PDF handling, `packages/data` owns canonical entities/read models and validation, `packages/contracts` defines the release contract, and the UI reads immutable release files through `src/lib/server-data.js`. `inputs/` owns editorial/session inputs; documents retain a separate archive and deployment path. Local offline independence is proven; clean-state live acquisition and persistent remote source state are still unproven. The original plan's baseline commit and production fixture capture remain outstanding; this continuation does not create a commit or retire either checkout.

All 151 lawmaker routes now render from canonical entity files in Astro. The shared `lawmaker/Intro.js` preserves the reference portrait/contact/header, Markdown annotations, history, article links and committees. Only `BillTable` hydrates with compact entity-scoped sponsored-bill rows. Voting statistics and election charts render statically. Next retains its reference routes and remains the default build/deployment renderer. Source acquisition/data-generation responsibilities do not move into Astro.

`astro:parity` now verifies both complete route families against Next, requires exactly two bill islands and one lawmaker island, caps every island's serialized props at 16 KiB, and rejects Next payloads. Regression tests cover missing lawmaker routes, changed statistics and extra hydration. The immutable snapshot fixture remains unchanged. All 12 desktop/mobile browser comparisons pass in 25.3 seconds with external requests blocked. The cases cover three bills and Greg Hertz (largest sponsored list), Terry Nelson (editorial notes and no sponsored bills) and Chris Pope (Democratic Senate summary). Lawmaker checks exercise initial/expanded visuals, expansion/collapse, section anchors, local bill-text PDFs and fallback navigation. The current lawmaker read model does not expose amendment links; the existing bill cases continue to cover amendment dialogs.

Local verification for unchanged release `9e210743c9329e8d`: 157 Python and 135 JavaScript tests pass. All 1,759 bills and 151 lawmakers pass renderer semantics. The combined preview checks 3,996 HTML routes and 12,069 local URLs with zero errors; 2,086 HTML routes still use Next fallback. The 16 reviewed page snapshots show zero differences. Largest island props are 12,121 bytes. Repeated Astro builds change/delete zero files across 4,012 output files; the latest partial build takes 10.54 seconds including preparation (145,783,618 bytes). Full Next measured build takes 31.13 seconds including checks (202,866,353 bytes). These are different route scopes, not a renderer speed comparison.

Migrated route HTML plus Next JSON falls from 66,896,444 to 61,125,696 bytes, saving 5,770,748 bytes. Lawmaker routes alone grow 9,088 bytes (8,268,262 to 8,277,350); their benefit here is narrower hydration, not a route-output size reduction. Shared assets are separate and the full-site Astro benchmark is still outstanding. Reports remain under `.artifacts/`. No live acquisition, deployment, remote mutation or production cutover was performed.

Next local step: migrate committee details using the same semantic/browser gates, then calendars, landing pages and reports. Fresh acquisition/persistence, repeated staging validation, deployed rollback design, editorial refresh, final full-site measurement and legacy retirement remain separate unfinished gates.

## Astro bill-detail continuation

All 1,759 bill-detail routes render through Astro in a separate `build-astro/` export. The local preview falls back to Next for the remaining 2,237 HTML routes. Only document controls and action history hydrate; the rest of each bill page renders statically from canonical entity data. No production renderer or deployment command has switched.

The implementation reuses shared React components with an explicit Emotion JSX transform, a static image adapter, and an Astro layout. Editorial Markdown must cross the Astro/React boundary as a string prop, because rendered slots otherwise dropped the notes. Styles load in the same order as the reference Next export. Astro's React integration and hydration directives are described in the [official integration guide](https://docs.astro.build/en/guides/integrations-guide/react/) and [directive reference](https://docs.astro.build/en/reference/directives-reference/).

Two existing issues surfaced in browser verification. Article publication dates and the header update timestamp changed during Next hydration for readers in different timezones; both now use `America/Denver`, preserving the reviewed static snapshots. Separately deployed document indexes were absent from local site exports after prebuild. Local servers now serve exactly those two canonical release files alongside the PDF archive, and page verification checks the release index even when no index is copied into the export.

The pilot uses pinned Astro/React integration versions. The direct development dependency on `cookie@2` resolves Astro's prerender import; Express retains its own compatible nested `cookie@0.7` dependency. No package install scripts needed additional approval, and the unused explicit Emotion Babel plugin dependency was removed.

Local gates compare all bill semantics and every combined-site route, require two islands with serialized props below 16 KiB each, and reject Next hydration/data references in bill HTML. Six Chromium comparisons cover HB 2, HB 76 and SB 437 on desktop/mobile, including action/vote expansion, explanations, document dialogs, local PDFs and navigation to Next lawmaker pages. They passed with external requests blocked and matching fallback fonts. Browser coverage is representative, not exhaustive; external-font rendering and analytics integration remain unverified. The canonical snapshot fixture was not recaptured or weakened.

Bill-route output is 52,837,792 bytes of Astro HTML versus 51,692,816 bytes of Next HTML plus 6,935,366 bytes of Next JSON: a net reduction of 5,790,390 bytes (9.9%). Shared renderer assets are measured separately; the partial Astro export includes copied public assets and is not a full-site size benchmark. Build, parity, screenshot and resource reports live under `.artifacts/`. No deployment, API acquisition or remote mutation was run.

Final local verification for release `9e210743c9329e8d`: 155 Python and 135 JavaScript tests pass; Next's 16 reviewed page snapshots show zero differences. The mixed preview validates 3,996 HTML routes and 12,070 local URLs with no errors. Largest serialized island props are 1,034 bytes. The pilot builds in 8.48 seconds including preparation (137,488,652 bytes / 3,859 files); Next's full measured build takes 24.19 seconds including page checks (202,866,199 bytes / 10,137 files). Repeating the Astro build changes or deletes zero files (`.artifacts/astro-repeat-report.json`). These are workstation measurements of different route scopes, not a full-renderer speed comparison.

The final six browser comparisons pass in 12.9 seconds. Initial desktop HB 2 local JavaScript resources total 362,933 bytes for Astro versus 535,122 for Next (32.2% lower), measured by browser resource timing before interactions. Across the eight initial/dialog screenshot pairs, differing pixels stay below 0.011% with equal image dimensions. These measurements use the same cached Chromium executable, viewport, local assets and blocked external requests.

## Changes from this review

- Site deployment rejects a missing build, release pointer, or release manifest, and rejects release IDs containing path separators.
- Remote manifest authentication, permission, transport, and malformed-response failures stop deployment. Only an explicit absent object is treated as an initial deployment.
- Identical site/document manifests cause zero remote mutations, including manifest uploads. Release files upload before the current pointer; deployment manifests publish after invalidation succeeds so failed invalidations remain retryable.
- Document manifest generation hashes the document archive and the two index files directly, eliminating two scans/hashes of unrelated public files.
- JSON parsing happens before cache replacement, preserving the last valid response after invalid upstream JSON. HTTP error response handles are closed.
- Pipeline reports retain failed-phase timing. Source JSON HTTP attempts, downloaded bytes, 304s, and stale-cache fallbacks are recorded. Strict builds and deployment plans have separate timing/size reports.
- Staging performs one measured strict build. Previously it built twice and the deployed second build allowed legacy fallbacks.
- Prebuild now propagates document-unlink errors and limits Finder metadata cleanup to `public/`. Previously `|| true` swallowed failures intended to prevent PDF archives entering the static export.

## Canonical boundary and acquisition continuation

- Normal acquisition includes bills, legislators, votes, executive actions, and PDFs; a source validator checks that per-bill streams, metadata, and referenced PDFs are present before generation.
- Legacy refresh and comparisons are opt-in. Generators use owned normalization inputs and configured roster/district/override paths. Runtime action generation and all UI reads require release data; legacy fallbacks are removed.
- The header uses persisted source content-change timestamps. Identical JSON responses preserve the content-change timestamp, so rebuilding does not invent a fresh update time. Compared with the earlier release, only `data/pages/header.json` changed; entity data stayed identical.
- Candidates validate before local pointer promotion. Pointer writes are atomic, the prior pointer is retained, and local rollback validates the selected release before switching. Tests cover failed candidates and corrupted rollback targets.
- PDF refresh checks source IDs even when filenames repeat, preserves working PDFs on download failure, and rejects path-traversing filenames.
- A validated `CAPITOL_BASE_PATH` override controls Next routing, document indexes, and local serving. Deployment scripts/workflow settings were aligned in code; neither was executed.
- The isolated gate checks 2,077 core/entity routes and homepage navigation, and renders all 3,997 pages. It uses temporary copies/hardlinks of local source inputs and excludes both legacy adapter directories, `src/data`, and pre-existing releases.

## Next migration priorities

1. **Prove fresh acquisition and incremental persistence.** The default command owns acquisition, but no live API run from empty state was performed. Add persistent source/PDF restoration and nightly reconciliation when external work is appropriate. JSON cache counters still exclude document and optional legacy-bridge traffic.
2. **Validate hosted Astro integration before cutover.** All local routes now pass standalone semantic parity. Fonts, analytics, live geocoding and repeated hosted updates remain outside the local browser gate; retain the Next reference until those pass. Keep the Next reference and local fallback until every family passes. External destinations and exhaustive browser coverage remain outside the local gates.
3. **Refresh historical editorial material.** Active UI labels, metadata, and social-image selection now use session configuration. Historical election data remains dated, and the participation guide is explicitly archived from 2023. Its instructions need editorial review before publication.
4. **Design deployed rollback/cutover.** Local release promotion/rollback is implemented. Remote deployment still updates mutable files in place and removes prior release files through manifest diff. It is not an atomic site cutover or remote rollback implementation.
5. **Measure real changed-output updates before cutover.** Complete local Astro output/build measurements now satisfy the size/time targets, but changed-upload measurements over real incremental data updates and nightly reconciliation remain necessary.

## Validation scope

The page-parity continuation fixes canonical URLs for all 1,950 bill/lawmaker/committee detail pages, prefixless URLs for 829 fiscal notes and 26 legal notes, joint-committee summary anchors, malformed article bill tags, and stale annotation paths. Historical article names without a current-session route remain readable without broken links. The disabled key-vote section no longer has a dangling navigation shortcut. Structured metadata is now valid, deterministic JSON with script-closing markup escaped instead of interpolated into malformed JSON.

Active labels use the configured source session (currently 2025), independently of the 2027 migration site path. Legal-note and amendment reports previously displayed 2023. The participation page previously displayed a 2021 heading over material marked as old 2023 language; it now has a neutral heading and a clear archival note. Historical instructions and election dates were preserved.

The local server returns actual 404s for missing pages/assets, serves PDFs directly from `.documents/`, and binds the preview to loopback. Tests use temporary builds and cover root/prefix routing, missing assets/documents, cache headers, and traversal without requiring an existing full build.

The reviewed snapshot is `tests/fixtures/pages/canonical.json`, based on release `9e210743c9329e8d`. The complete 3,996-file HTML route inventory is unchanged from the pre-change local build (Next's build log reports 3,997 generation entries). Sixteen representative pages preserve titles, canonical URLs, headings, main text, links, and images. An ignored pre-change snapshot was retained at `.artifacts/page-parity-before.json`; review confirmed only intentional visible changes and link repairs. Snapshots must be recaptured explicitly after intentional data changes, and capture requires a successful measured build for the active release.

Earlier page continuation checks: 146 Python tests and 129 JavaScript tests passed. The default and isolated `/capitol-local` builds checked 8,753 local URLs with zero errors. The isolated run excluded legacy inputs and existing releases and checked 2,077 core/entity routes. Default output was 202,865,995 bytes; rendering took 16.9 seconds, or 24.0 seconds including link/metadata validation. The checked targets included rendered HTML references, fragments and canonical/social metadata. The Astro continuation discovered that document-index checking was skipped when prebuild excluded the index; current checks explicitly read it from the release. External destinations were not checked, and browser testing was added during the Astro continuation.

The final repeated build and snapshot comparison also pass, with zero changed/deleted files and zero semantic differences. Results are retained in `.artifacts/page-repeat-report.json`. The main workspace is restored to the default `/capitol-tracker-2027` prefix.

The data-integrity continuation fixes four source voter names: Gayle Lammers (extra whitespace), Bruce Gillespie, Chris Pope, and Sidney Fitzpatrick (source alias Chip Fitzpatrick, confirmed by the local official roster's House District 42 entry). Their prior voting summaries incorrectly contained Tom McGillvray's or Frank Smith's statistics because the empty-summary fallback spread a complete chamber member's summary over the defaults. Canonical name matching restores their own statistics and HB 2 key-bill votes; the fallback now copies only chamber averages. Summary-owner validation catches this failure in future releases.

Identical repeated source committee ballots inflated three votes: `HB76-0018` changes from 14–4 to 14–3; `HB86-0017` from 23–0 to 20–0; `SB72-0033` from 42–0 to 21–0. The generator removes 25 redundant ballots while retaining the source archive unchanged, and rejects conflicting options for the same source legislator. The local correction report is `.artifacts/integrity-corrections.json`.

The corrected release is `e12948f83f0a8ad3`, with 1,759 bills, 151 lawmakers, 40 committees, 57,056 actions, and 8,568 actions with votes. Compared with `60b5d5af3c068e61`, changes are confined to bill actions, calendar vote copies, and the four lawmaker records plus their collection. Bill collections, search indexes, documents, and other page models are unchanged. Regression coverage includes conflicting source ballots, missing-summary identity, malformed relationships, and refusal to promote a candidate with an unknown sponsor.

Earlier integrity verification: 135 Python tests and 115 JavaScript tests passed. The full local build rendered 3,997 generation entries in 14.6 seconds, totaling 201,487,408 bytes across 10,137 files. Repeated preparation and rendering preserved the release ID and produced zero changed/deleted files (`.artifacts/integrity-repeat-report.json`). The isolated build also passed without legacy inputs or existing releases and checked 2,077 core/entity routes. No acquisition, deployment, or remote writes were performed.

Earlier September 6 boundary continuation: 118 Python tests and 115 JavaScript tests passed. The default local build rendered 3,997 pages in 13.9 seconds, with 201,498,593 bytes of static output. Repeating preparation and rendering retained release `60b5d5af3c068e61`, with zero changed/deleted files in the local manifest comparison. The alternate-prefix isolated build also passed, checking 2,077 core/entity routes. Optional archived-data smoke parity passed before the voting corrections.

Earlier September 5 baseline: 1,759 bills, 3,997 rendered pages, 19.7 seconds for offline preparation, 13.3 seconds for the strict build, and 201,465,249 bytes of static output (excluding PDFs). The site plus current data release totaled 295,910,841 bytes. These are workstation measurements with existing source state, not CI or live-acquisition timings.

JavaScript HTTP and browser tests require local socket access. No live source acquisition, AWS writes or production parity capture was performed. Visual comparisons now cover the local bill-page pilot as described above. The HTTP counters currently cover `HttpArtifactCache` JSON requests; PDF and legacy bridge traffic remain outside that metric.

See the benchmark commands in `README.md` and the latest ignored reports under `.artifacts/` for repeatable measurements.
