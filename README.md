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

# Acquire PDFs into the ignored .documents archive.
npm run pipeline:acquire:documents

# Refresh the temporary legacy normalized UI-data bridge directly.
npm run pipeline:refresh:legacy

# Report how current legacy UI data maps to acquired local source state.
npm run pipeline:source:inventory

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

`npm run dev` links `.documents/*` into `public/*` for local PDF testing. `npm run build` unlinks those directories before production builds so the main site deploy does not upload the PDF archive.

## Data update flow

The main local/CI update command is:

```bash
npm run pipeline:update
```

That currently runs:

1. `packages.interface.acquire --no-parity`: fetches a raw Montana API bill snapshot into `packages/interface/state/`.
2. `packages.interface.legacy_normalized`: temporary bridge that refreshes legacy normalized UI files in `src/data/` and document indexes in `public/`.
3. `packages.data.normalized`: validates the normalized UI inputs before generating derived files.
4. `packages.data.source_inventory`: reports how much current legacy UI data can be traced to acquired local source state.
5. `scripts/generate-runtime-indexes.mjs`: creates compact UI indexes used by navigation/calendar pages.
6. `scripts/generate-document-index.mjs`: rebuilds document lookup files.
7. `packages.data.release`: builds an immutable release under `.artifacts/releases/<releaseId>/`.
8. `packages.data.validate`: validates the release contract.
9. `scripts/pipeline/parity.py`: compares the release against current UI data.

The command writes `.artifacts/pipeline-report.json` and `.artifacts/source-coverage.json`. To print a Markdown summary:

```bash
npm run pipeline:report
```

If you only want to work with the data already on disk:

```bash
npm run pipeline:update:offline
```

## Document/PDF workflow

PDFs are intentionally managed separately from the main static build because they dominate repository/build size.

Acquire documents:

```bash
# All configured document types for all acquired bills.
npm run pipeline:acquire:documents

# Examples for smaller checks.
python3 -m packages.interface.documents --bill HB-2
python3 -m packages.interface.documents --types amendments,fiscal-notes --limit 25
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
2. Update session display/config references in `process/config/session.js` and `src/config*` files as needed.
3. Refresh or replace lawmaker, committee, district, and annotation inputs under `inputs/`.
4. Run `npm run pipeline:acquire:bills` to verify the Montana API bill search endpoint.
5. Run a limited PDF acquisition, for example `python3 -m packages.interface.documents --bill HB-2`.
6. Run `npm run pipeline:update`.
7. Run `npm run pipeline:test` and `npm test`.
8. Build locally with `npm run build`.
9. Deploy to the `capitol-tracker-2027-next` prefix first.
10. Compare staging against production before moving the deploy prefix.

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
