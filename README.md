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

# Build static output.
npm run build
```

Vote acquisition is resumable. Successful bill files are written as the command progresses; if the state API or local DNS fails mid-run, rerun the same command. The HTTP cache retries transient failures and falls back to cached data for previously acquired responses.

Vote acquisition writes two source streams:

- `packages/interface/state/sessions/<sessionId>/votes/`: `bills/v1/votes/findByBillId`, primarily floor vote records.
- `packages/interface/state/sessions/<sessionId>/executive-actions/`: `committees/v1/executiveActions/findByBillId`, committee executive-action vote records.

`npm run dev` links `.documents/*` into `public/*` for local PDF testing, regenerates `public/document-index.json`, and starts Next. `npm run build` unlinks those directories before production builds so the main site deploy does not upload the PDF archive.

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
8. `packages.data.generated_bills`: builds a source-derived bill collection preview under `.artifacts/generated/bills/` and compares direct/status/progress fields to legacy `src/data/bills.json`.
9. `packages.data.vote_inventory`: reports legacy vote-attached actions and acquired local vote records.
10. `scripts/generate-runtime-indexes.mjs`: creates compact UI indexes used by navigation/calendar pages.
11. `scripts/generate-document-index.mjs`: rebuilds document lookup files, including bill text, amendments, fiscal notes, and legal notes.
12. `packages.data.normalized`: validates the normalized UI inputs after runtime/document indexes are present.
13. `packages.data.release`: builds an immutable release under `.artifacts/releases/<releaseId>/`. The release prefers `.artifacts/generated/actions/` when present and falls back to legacy `src/data/bills/*-actions.json`.
14. `packages.data.validate`: validates the release contract, including generated action/vote shape.
15. `scripts/pipeline/parity.py`: compares the release against current UI data.

The command writes `.artifacts/pipeline-report.json`, `.artifacts/source-coverage.json`, `.artifacts/action-parity.json`, `.artifacts/bill-parity.json`, and `.artifacts/vote-coverage.json`. To print a Markdown summary:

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
- `public/document-index.json` is generated from the files actually present under `.documents/`.
- Bill text links in legacy `src/data/*.json` may be stale because they were shaped around the previous state-site filename scheme. The UI now prefers the generated `document-index.json` bill-text URL when one exists and falls back to the legacy `textUrl` otherwise.
- If amendments work in local dev but bill text does not, check whether `document-index.json` contains `bill-texts` entries and whether `.documents/bill-texts` has PDFs. `npm run dev` prints local PDF counts at startup.

Acquire documents:

```bash
# All configured document types for all acquired bills.
npm run pipeline:acquire:documents

# Examples for smaller checks.
python3 -m packages.interface.documents --bill HB-2
python3 -m packages.interface.documents --types bill-texts --bill HB-105
python3 -m packages.interface.documents --types amendments,fiscal-notes --limit 25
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
5. Builds and deploys changed site files with `build-and-deploy.sh`.
6. Publishes a Markdown pipeline summary.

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
8. Build locally with `npm run build`.
9. Deploy to the `capitol-tracker-2027-next` prefix first.
10. Compare staging against production before moving the deploy prefix.

## Migration status

Current completed migration pieces:

- The repository now has explicit interface, data, contract, pipeline, and UI boundaries.
- The main deploy path uses content-hash manifests and uploads changed files instead of blindly syncing the whole static output.
- PDF acquisition/storage/deploy is separated from the main site deploy through `.documents/` and `scripts/pipeline/deploy_documents.py`.
- The legacy normalized-data bridge is inside `packages.interface.legacy_normalized`; `refresh-inputs.sh` is only a compatibility wrapper.
- Pipeline validation now checks normalized UI inputs, immutable release artifacts, source coverage, action-normalization parity, vote coverage, and release-vs-legacy parity.
- Current local source coverage is complete for bills: `1759/1759` current legacy bills match acquired Montana API bill state, with `0` missing legacy action files.
- Source-derived bill preview generation is active in `packages.data.generated_bills`. It writes `.artifacts/generated/bills/bills.json` and `.artifacts/bill-parity.json`; the release builder now overlays source-derived direct fields onto legacy bill objects while preserving legacy-only read-model fields such as progress, annotations, article links, and document URLs. Current preview parity is `1759/1759` bills compared, with `13/16` generated fields matching legacy semantically. The generated report-only mismatches are `progress=517`, `status=1`, and `hasBeenSentToGovernor=1`. The `status` and `hasBeenSentToGovernor` mismatches are both for `SB 437`, where the state source contains 2026 post-session governor/chapter statuses that would change the current UI.
- Source-derived progress generation is active in report-only mode in `packages.data.progress`. It uses action workflow flags from generated actions, `config/session.json` `sineDieDate`, and configurable bill-type steps from `inputs/procedure/bill-types.json`. Keep this procedure input flexible; if the Legislature exposes an unexpected procedural state, add or adjust the affected bill-type step list rather than hard-coding it in UI code.
- Editorial subject labels are now explicit in `inputs/subjects/subject-labels.json`; the state API subject description remains the source key, but the UI-facing label uses the editorial wording.
- Editorial lawmaker name aliases are explicit in `inputs/lawmakers/name-aliases.json`; the roster lookup uses them to normalize state API names such as nicknames or formal first names.
- Current local action-normalization parity is partial: `1264/1759` bills match the legacy action signature, and `1376/1759` match action count. The action parity report also lists top description mismatches and count-difference distribution.
- Current local vote acquisition has full source coverage: `1759/1759` bill vote files, `1759/1759` executive-action files, `5570` acquired floor-vote endpoint records, and `5076` executive actions with votes.
- Vote source coverage is complete relative to legacy vote-attached actions: `0` bills have legacy vote actions but no local source vote records. The source streams are `bills/v1/votes/findByBillId` and `committees/v1/executiveActions/findByBillId`.
- Local vote-object generation is active in `packages.data.vote_builder`. It enriches `legislatorId` rows using `packages/interface/state/legislators/lookup.json` plus `inputs/lawmakers/legislator-roster-2025.json`. The current action parity report matches local vote source status IDs to `1717/1726` bills with legacy votes after applying the legacy `Indefinitely Postpone` skip rule.
- Generated source-derived action files are built under `.artifacts/generated/actions/` and now feed the immutable release. The latest generated set has `57238` actions for `1759` bills and `8568` actions with generated vote objects. The generator drops redundant no-vote committee/table duplicates when the same bill/date/committee/action already has a vote-bearing source row, while preserving multiple vote-bearing motions. Generated actions now also carry workflow flags needed for progress/status generation.
- The latest generated-action release is `83.8 MiB`, down from the previous legacy-action release size of roughly `132.9 MiB`.

Remaining migration work before deleting the legacy bridge:

- Continue replacing remaining legacy action/read-model fields, using state source data as truth and legacy output only as a shape reference.
- Decide how to handle post-session state corrections such as `SB 437` before overlaying generated `status` and `hasBeenSentToGovernor`.
- Reduce generated `progress` mismatches by improving action workflow flags/status filtering and then decide when generated progress is safe to overlay into releases.
- Finish local action normalization for the remaining date/description/count mismatches. The current largest gaps appear to require vote/action synthesis and careful filtering of state status rows, not just simple field mapping.
- Port bill detail normalization from `legislative-interface-2027` into `packages/data` and compare generated `src/data/bills.json` shape before swapping it.
- Port lawmaker, committee, calendar, vote, and page/read-model generation into `packages/data`.
- Replace UI fallback reads from `src/data` with immutable release/read-model reads once parity is stable.
- Remove the old generated-data workflows entirely after staging proves the single-repo pipeline.

## Known transition work

The UI/functionality should remain unchanged for users while these internals are replaced:

- Port the legacy source-to-UI transformer into `packages/data` so `packages.interface.legacy_normalized` and the `refresh-inputs.sh` compatibility wrapper can be deleted.
- Remove remaining runtime reliance on `src/data` once all pages read immutable release artifacts/read models.
- Keep PDFs out of the main static deploy and deploy them through the document manifest path.
- Continue reducing shared client payloads and generated static size.
- Consider an Astro/static renderer migration after the canonical data boundary is complete.

## Troubleshooting

- Missing or stale bills: run `npm run pipeline:update`, then inspect `.artifacts/pipeline-report.json` and `src/data/bills.json`.
- Incomplete legacy refresh: run `npm run pipeline:validate:inputs`; it checks required JSON files, entity keys, per-bill action files, calendar shape, and document indexes.
- Montana API snapshot problems: run `npm run pipeline:acquire:bills` directly; this standalone command includes parity checks against current site data.
- Missing PDFs locally: run `npm run pipeline:acquire:documents`, then `python3 scripts/pipeline/link_documents.py`.
- PDF deploy refuses to run: `.documents/` is empty; restore/acquire documents or pass `--allow-empty` only if remote deletion is intentional.
- Unexpected large site deploy: run `python3 scripts/pipeline/deploy.py --dry-run ...` and inspect whether static build files or data release files changed.
- Parity failures: compare `.artifacts/releases/<releaseId>/` with `src/data/`; the release builder should not silently diverge from current UI data during the transition.

## License

New BSD License (“3-clause”). See [LICENSE](LICENSE).
