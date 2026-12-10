# Test the 2027 tracker locally

Run commands inside `capitol-tracker-2027/`, where `package.json` lives.
`npm run dev` now opens the **2027 standalone Astro build**, using an isolated
workspace with session 3 data. Production builds with analytics are excluded from
this automatic selection. It does not use the root archived 2025 release.

## This existing checkout

A current 2027 preview has already been prepared:

```sh
npm run dev
```

Open **http://127.0.0.1:3000/capitol-tracker-2027-next/**.
Stop any older process occupying port 3000, or use `PORT=3001 npm run dev`.
The launcher prints the actual address and selects only a successful session-3
workspace whose release matches its Astro build.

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

First check the working 2027 preview above. Then review the dry run:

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
files, including the 2022/2024 canvasses you asked to keep. The cleanup was dry-run
tested; deletion has not been performed automatically.

This is local disk cleanup; it does not change hosted staging, production or the
archived 2025 website. Avoid deleting `.pipeline-cache` or `.artifacts` wholesale:
they also contain the current 2027 preview and its reports.

The tracked `src/data/` collection is a separate legacy comparison dataset (about
577 MB in this checkout). It is not read by the current 2027 pipeline or preview;
older data-shape tests and explicit comparison commands still use it. Removing it
from the repository belongs with retiring those comparison tests/commands. The
cleanup command deliberately leaves tracked comparison data, rules and historical
fixtures intact. Historical renderer instructions are in
[docs/archive-local-2025.md](docs/archive-local-2025.md).

## Election results

The 2027 pages use the 2026 legislative general-election results. The old component
could additionally show a party primary and a 2024 governor comparison; those are
optional historical charts and are omitted from the selected 2026-only data. No
primary file is required, and no governor race is expected in the 2026 canvass.
