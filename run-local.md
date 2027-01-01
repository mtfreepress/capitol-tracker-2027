# Test the 2027 tracker locally

Run commands inside `capitol-tracker-2027/`, where `package.json` lives.
`npm run dev` now opens the **2027 standalone Astro build**, using an isolated
workspace with session 3 data. Production builds with analytics are excluded from
this automatic selection. The root configuration also selects the 70th Montana Legislature.

## Start a local preview

If your existing preview was built for the staging path, run `npm run local:build`
once to reuse the cached data and rebuild links for `/capitol-tracker-2027/`.
For a fresh checkout, follow the setup instructions below. Once the build finishes, start the preview.

```sh
npm run dev
```

Open **http://127.0.0.1:3000/capitol-tracker-2027/**.
Stop any older process occupying port 3000, or use `PORT=3001 npm run dev`.
The launcher prints the actual address and selects only a successful session-3
workspace whose release matches its Astro build and whose URL matches the local path.
Hosted staging keeps its separate `/capitol-tracker-2027-next/` path.

This serves a built preview, not a hot-reloading editor server. To test source/input
edits, stop the preview with Ctrl+C, rebuild, then restart:

```sh
npm run local:build
npm run dev
```

`local:build` reuses the latest available 2027 source/PDF snapshot without fetching
the state API. It rebuilds from the current source code and inputs in this checkout.
Failed attempts do not replace the last successful local preview.

## Fetch current data, or start from a fresh clone

Install dependencies once if needed:

```sh
npm ci
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
```

Then:

```sh
npm run local:refresh
npm run dev
```

`local:refresh` acquires current session-3 data and PDFs, imports the selected final
2026 election canvass, normalizes/validates, and builds Astro. It reuses an available
2027 cache; a fresh clone starts with a full acquisition. The helper uses `.venv` when
present. These commands make **no AWS writes** and do not need AWS credentials.

The last successful report is `.artifacts/local-preview-report.json`. Its `workspace`
holds the generated data, source state, PDF archive and built site. Individual attempt
reports are also retained so a failed refresh does not discard a usable preview.

## Cleaning old 2025 artifacts

These commands apply only to older checkouts where the root configuration and
release still select 2025. The cleanup refuses the current 2027 configuration.
Check the working 2027 preview first, then review the dry run.

```sh
npm run local:clean:2025
```

To remove exactly the listed ignored local artifacts:

```sh
npm run local:clean:2025 -- --apply
```

The command validates that the root configuration/release belong to archived session
2, and that a successful 2027 preview exists. It refuses tracked files. It targets
confirmed old release directories, the old root PDF/source cache, disposable
2025 clean-checkout test copies, and verified old
build outputs. It retains current 2027 workspaces, runner reports and all raw election
files, including the 2022/2024 canvasses you asked to keep. Run this only on a checkout that still has the old root release.

This is local disk cleanup; it does not change hosted staging, production or the
archived 2025 website. Avoid deleting `.pipeline-cache` or `.artifacts` wholesale:
they also contain the current 2027 preview and its reports.

The 2025 `src/data/` snapshot and undated session inputs have been removed.
The integration data checks use the latest successful 2027 preview and skip
when no preview exists. For historical comparisons, use a checkout from before
the cleanup and follow [the archive instructions](docs/archive-local-2025.md).

## Article coverage

The 2027 preview reads `inputs/sessions/2027/articles.json`. The initial list is
empty. Running `node inputs/coverage/fetch.mjs` replaces it with CMS posts tagged
`2027-legislature`. Run `npm run local:build` to include changes in the preview.

## Election results

All 150 lawmaker pages show the general election and the member’s party primary
for the seat’s last election, plus the 2024 governor vote in that district.
The 25 holdover senators use 2024 legislative results. The other 125 seats use
2026 results. See the [election import guide](inputs/raw-results/README.md)
for the primary snapshot and split-precinct estimates.
