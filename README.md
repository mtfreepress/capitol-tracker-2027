# Montana Free Press Capitol Tracker

This repository builds and deploys Montana Free Press’ public Capitol Tracker site. The long-term architecture is a single repository with separated layers:

- `packages/interface/`: acquires raw Montana Legislature API data and document PDFs.
- `packages/data/`: builds validated, immutable data releases consumed by the site.
- `src/`: the public UI. The UI and routes should remain stable while the internals are replaced.

The current transition state still has one explicit bridge: `packages.interface.legacy_normalized` fetches legacy normalized UI JSON from `legislative-interface-2027` until the source-to-UI transformer is fully ported into this repository. `refresh-inputs.sh` remains as a compatibility wrapper. The pipeline reports when that bridge is used so it is visible in CI.

Live staging/prod prefixes are controlled by workflow environment variables. The default public URL is:

https://projects.montanafreepress.org/capitol-tracker-2027/

## Requirements

- Node.js 22 for the current Next.js toolchain.
- Python 3.13+.
- AWS credentials for deploys.
- `GITHUB_TOKEN` for authenticated GitHub raw downloads during the temporary legacy bridge.

Install dependencies:

```bash
npm ci
python3 -m pip install -e .
```

For day-to-day local work, `npm install` is also fine if you are not reproducing CI exactly.

## Common commands

```bash
# Fetch/update data, build indexes, build the immutable release, validate, and run parity checks.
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

# Build source-derived MTFP article page data from inputs/coverage/articles.json.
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

# Validate the normalized src/data and public document-index inputs directly.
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

# Build static output and fail if UI data reads fall back to legacy src/data.
npm run build:strict-release

# Offline single-repo E2E gate: regenerate local data/release, then build with strict release reads.
npm run pipeline:e2e:strict
```

Vote acquisition is resumable. Successful bill files are written as the command progresses; if the state API or local DNS fails mid-run, rerun the same command. The HTTP cache retries transient failures and falls back to cached data for previously acquired responses.

Vote acquisition writes two source streams:

- `packages/interface/state/sessions/<sessionId>/votes/`: `bills/v1/votes/findByBillId`, primarily floor vote records.
- `packages/interface/state/sessions/<sessionId>/executive-actions/`: `committees/v1/executiveActions/findByBillId`, committee executive-action vote records.

`npm run dev` links `.documents/*` into `public/*` for local PDF testing, regenerates `public/document-index.json`, and starts Next. `npm run build` unlinks those directories and writes a local static export that can be tested with `npm run serve:build` at `http://localhost:3000/capitol-tracker-2027/`. Deployment builds set `CAPITOL_ASSET_PREFIX` so exported assets point at the public host; local builds leave it unset so CSS and JS load from the local server.

## Data update flow

The main local/CI update command is:

```bash
npm run pipeline:update
```

That currently runs:

1. `packages.interface.acquire --no-parity`: fetches a raw Montana API bill snapshot into `packages/interface/state/`.
2. `packages.interface.people`: fetches legislator source records used by vote enrichment.
3. `packages.interface.votes`: fetches floor vote records and committee executive-action vote records.
4. `packages.interface.legacy_normalized`: temporary bridge that refreshes legacy normalized UI files in `src/data/`.
5. `packages.data.source_inventory`: reports how much current legacy UI data can be traced to acquired local source state.
6. `packages.data.action_normalizer`: compares locally normalized bill actions against current legacy action files.
7. `packages.data.generated_actions`: builds source-derived action files with generated vote objects and workflow flags under `.artifacts/generated/actions/`.
8. `packages.data.generated_calendar`: builds source-derived calendar page data under `.artifacts/generated/calendar/calendar.json`.
9. `packages.data.generated_bills`: builds the source-derived bill collection under `.artifacts/generated/bills/`, including document URLs, progress/status, requester labels, calendar flags, and editorial annotations.
10. `packages.data.generated_articles`: builds source-derived MTFP article page data under `.artifacts/generated/pages/articles.json`.
11. `packages.data.generated_governor`: builds source-derived governor page data under `.artifacts/generated/pages/governor.json`.
12. `packages.data.generated_chambers`: builds source-derived House/Senate summary page data under `.artifacts/generated/pages/house.json` and `.artifacts/generated/pages/senate.json`.
13. `packages.data.generated_static_pages`: builds source-derived static page/component data under `.artifacts/generated/pages/`.
14. `packages.data.generated_committees`: builds source-derived committee collection data under `.artifacts/generated/committees/committees.json`.
15. `packages.data.generated_vote_analysis`: builds source-derived lawmaker voting summaries and key-bill vote fields under `.artifacts/generated/vote-analysis/lawmakers.json`.
16. `packages.data.generated_lawmakers`: builds source-derived lawmaker collection data under `.artifacts/generated/lawmakers/lawmakers.json`.
17. `packages.data.vote_inventory`: reports legacy vote-attached actions and acquired local vote records.
18. `scripts/generate-runtime-indexes.mjs`: creates compact UI indexes used by navigation/calendar pages.
19. `scripts/generate-document-index.mjs`: rebuilds document lookup files, including bill text, amendments, fiscal notes, legal notes, and veto letters/polls.
20. `packages.data.normalized`: validates the normalized UI inputs after runtime/document indexes are present.
21. `packages.data.release`: builds an immutable release under `.artifacts/releases/<releaseId>/`. Generated action files, generated page data, generated committee/lawmaker/calendar collections, and the generated bill collection are required release inputs. The release no longer uses legacy `src/data/bills.json` as the bill base object.
22. `packages.data.validate`: validates the release contract, including generated action/vote shape.
23. `scripts/pipeline/parity.py`: runs a legacy UI-data smoke check against the release for identity/shape fields that should not drift during the transition.

The command writes `.artifacts/pipeline-report.json`, `.artifacts/source-coverage.json`, `.artifacts/action-parity.json`, `.artifacts/bill-parity.json`, `.artifacts/static-pages-parity.json`, `.artifacts/committee-parity.json`, `.artifacts/vote-analysis-parity.json`, `.artifacts/lawmaker-parity.json`, `.artifacts/calendar-parity.json`, and `.artifacts/vote-coverage.json`. To print a Markdown summary:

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
- Bill text links in legacy `src/data/*.json` may be stale because they were shaped around the previous state-site filename scheme. The UI now prefers the generated `document-index.json` bill-text URL when one exists and falls back to the legacy `textUrl` otherwise.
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

## Deployment

The staging workflow is `.github/workflows/pipeline-v2.yml`.

It runs on schedule and by manual dispatch:

1. Checks out the repository.
2. Installs Node/Python dependencies.
3. Runs `npm run pipeline:update`.
4. Runs `npm run pipeline:test`.
5. Runs `npm run build:strict-release` to prove UI reads come from the immutable release.
6. Builds and deploys changed site files with `build-and-deploy.sh`.
7. Publishes a Markdown pipeline summary.

Manual site deploy:

```bash
CAPITOL_S3_BUCKET=projects.montanafreepress.org \
CAPITOL_DEPLOY_PREFIX=capitol-tracker-2027-next \
CAPITOL_CLOUDFRONT_DISTRIBUTION_ID=E1G7ISX2SZFY34 \
./build-and-deploy.sh
```

If the data has already been prepared in the same job and you do not want `build-and-deploy.sh` to rerun offline preparation:

```bash
CAPITOL_SKIP_PREPARE=1 ./build-and-deploy.sh
```

Deploy behavior:

- `scripts/pipeline/deploy.py` builds a content-hash manifest for `build/` and the current immutable data release.
- It uploads changed files only.
- It deletes remotely managed files no longer present locally.
- It invalidates only HTML/current-data paths that need CloudFront refresh.
- The site deploy manifest is `.deploy-manifest.json` in the S3 prefix.
- The document deploy manifest is `.document-deploy-manifest.json` in the S3 prefix.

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
src/data/                           Legacy normalized UI data during transition.
inputs/                             Manual annotations, rosters, districts, coverage inputs.
public/                             Static public assets and generated document indexes.
.documents/                         Ignored local PDF archive.
.artifacts/                         Ignored generated releases, reports, manifests.
scripts/pipeline/                   Update, parity, deploy, document, report scripts.
```

## Updating for a new session

1. Update `config/session.json` with the Montana API session identifiers:
   - `sessionId`
   - `sessionOrdinal`
   - `legislatureOrdinal`
   - `sessionYear`
   - `siteYear`
   - `sineDieDate`
2. Update session display/config references in `process/config/session.js` and `src/config*` files as needed.
3. Refresh or replace lawmaker, committee, district, procedure, and annotation inputs under `inputs/`. Bill progress steps are configured in `inputs/procedure/bill-types.json`.
4. Run `npm run pipeline:acquire:bills` to verify the Montana API bill search endpoint.
5. Run a limited PDF acquisition, for example `python3 -m packages.interface.documents --bill HB-2`.
6. Run `npm run pipeline:update`.
7. Run `npm run pipeline:test` and `npm test`.
8. Build locally with `npm run build` and verify the static export with `npm run serve:build`.
9. Deploy to the `capitol-tracker-2027-next` prefix first.
10. Compare staging against production before moving the deploy prefix.

## Migration status

Current completed migration pieces:

- The repository now has explicit interface, data, contract, pipeline, and UI boundaries.
- The main deploy path uses content-hash manifests and uploads changed files instead of blindly syncing the whole static output.
- PDF acquisition/storage/deploy is separated from the main site deploy through `.documents/` and `scripts/pipeline/deploy_documents.py`.
- The legacy normalized-data bridge is inside `packages.interface.legacy_normalized`; `refresh-inputs.sh` is only a compatibility wrapper.
- Pipeline validation now checks normalized UI inputs, immutable release artifacts, source coverage, action-normalization smoke reports, vote coverage, and release-vs-legacy smoke parity. Current Montana Legislature source data is authoritative when it conflicts with the archived 2025 tracker.
- Current local source coverage is complete for bills: `1759/1759` current legacy bills match acquired Montana API bill state, with `0` missing legacy action files.
- Source-derived bill collection generation is active in `packages.data.generated_bills`. It writes `.artifacts/generated/bills/bills.json` and `.artifacts/bill-parity.json`; the immutable release now uses this generated collection directly instead of using legacy `src/data/bills.json` as a base. The generator assembles state bill metadata, configurable progress, requester labels, document URLs (`textUrl`, `fiscalNoteUrl`, `legalNoteUrl`, `amendmentsUrl`), calendar flags, editorial bill annotations from `inputs/annotations/bills/`, article links from `inputs/coverage/articles.json`, governor-veto memo URLs, veto-poll URLs, and generated veto-progress steps. The latest generated set has `1759` bill text URLs, `829` fiscal-note URLs, `26` legal-note URLs, `860` amendment URLs, `1759` requester labels, and `1756` bills marked on the calendar. Bill parity is now diagnostic; current Montana Legislature source data is authoritative where it differs from the archived 2025 tracker.
- Source-derived global MTFP article page data is active in `packages.data.generated_articles`. It normalizes the current `inputs/coverage/articles.json` feed to the same UI shape used by bill pages and writes `.artifacts/generated/pages/articles.json`; the latest generated page contains `217/217` coverage articles and is a required immutable-release input.
- Source-derived governor page data is active in `packages.data.generated_governor`. It reads the page topper from `inputs/annotations/pages/governor.md`, filters generated article data for the configured governor tag, and writes `.artifacts/generated/pages/governor.json`; the latest generated page contains `40` current-source articles tagged `Greg Gianforte` and is a required immutable-release input.
- Source-derived House/Senate summary page data is active in `packages.data.generated_chambers`. It reads chamber page toppers from `inputs/annotations/pages/`, maps leadership from `inputs/lawmakers/official-roster-2025.csv`, and writes `.artifacts/generated/pages/house.json` and `.artifacts/generated/pages/senate.json`; the latest generated chamber pages match legacy output exactly and are required immutable-release inputs.
- Source-derived static page/component data is active in `packages.data.generated_static_pages`. It reads `inputs/annotations/components/about.md`, `inputs/annotations/pages/participation.md`, `inputs/annotations/process-notes.yml`, and bill-category metadata from `inputs/annotations/bills/`, then writes `contact.json`, `participation.json`, `process-annotations.json`, and `bill-categories.json` under `.artifacts/generated/pages/`. The latest generated static page set matches legacy for `3/4` files; `bill-categories.json` intentionally differs because it now reflects current annotation inputs while categories without explicit `showCategory: true` remain hidden in the UI.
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
- Strict generated-release mode is active. Set `CAPITOL_TRACKER_STRICT_RELEASE=1` or run `npm run build:strict-release` to fail if any UI read falls back to legacy `src/data`. `npm run pipeline:e2e:strict` runs the offline single-repo E2E gate by regenerating local artifacts/releases and then building in strict mode.
- The latest generated-action/generated-bill/generated-page/generated-static-page/generated-committee/generated-vote-analysis/generated-lawmaker/generated-calendar release is `89.8 MiB` (`c0289cae8a4673b4`), down from the previous legacy-action release size of roughly `132.9 MiB`.

Remaining migration work before deleting the legacy bridge:

- Continue replacing remaining legacy action/read-model fields, using state source data as truth and legacy output only as a shape reference.
- Finish local action normalization for the remaining date/description/count mismatches. The current largest gaps appear to require vote/action synthesis and careful filtering of state status rows, not just simple field mapping.
- Continue bill detail normalization by investigating remaining report-only source differences. The release now uses the generated bill collection directly, so remaining bill parity mismatches are diagnostic rather than release-blocking legacy dependencies.
- Remove the old generated-data workflows entirely after staging proves the single-repo pipeline.

## Known transition work

The UI/functionality should remain unchanged for users while these internals are replaced:

- Port or replace the remaining legacy source-to-UI transformer responsibilities so `packages.interface.legacy_normalized` and the `refresh-inputs.sh` compatibility wrapper can be deleted.
- Remove remaining runtime reliance on `src/data`; page-level and shared shell UI reads now use immutable release artifacts/read models, and release generation now requires generated artifacts, including generated bills.
- Keep PDFs out of the main static deploy and deploy them through the document manifest path.
- Continue reducing shared client payloads and generated static size.
- Consider an Astro/static renderer migration after the canonical data boundary is complete.

## Troubleshooting

- Missing or stale bills: run `npm run pipeline:update`, then inspect `.artifacts/pipeline-report.json`, `.artifacts/generated/bills/bills.json`, and the current release under `.artifacts/releases/<releaseId>/`.
- Incomplete legacy refresh: run `npm run pipeline:validate:inputs`; it checks required JSON files, entity keys, per-bill action files, calendar shape, and document indexes.
- Montana API snapshot problems: run `npm run pipeline:acquire:bills` directly; this standalone command includes parity checks against current site data.
- Missing PDFs locally: run `npm run pipeline:acquire:documents`, then `python3 scripts/pipeline/link_documents.py`.
- PDF deploy refuses to run: `.documents/` is empty; restore/acquire documents or pass `--allow-empty` only if remote deletion is intentional.
- Unexpected large site deploy: run `python3 scripts/pipeline/deploy.py --dry-run ...` and inspect whether static build files or data release files changed.
- Parity failures: compare `.artifacts/releases/<releaseId>/` with `src/data/`; the release builder should not silently diverge from current UI data during the transition.

## License

New BSD License (“3-clause”). See [LICENSE](LICENSE).
