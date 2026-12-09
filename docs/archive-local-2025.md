# Archived 2025 renderer comparisons

These are historical migration instructions. Current local testing is documented in [run-local.md](../run-local.md). The old Next command is now `npm run dev:next`.

# Run and review the tracker locally

For the current 2027 pipeline, start with `npm run pipeline:run` and [deployment.md](deployment.md). The runner writes an isolated workspace path to `.artifacts/runner-report.json`; run `npm run serve:astro` from that workspace for a preview. The instructions below retain the archived session and dual-renderer comparison workflow.

This is the way to test the repository consolidation and Astro migration against the archived renderer. No AWS credentials, public bucket, or sibling `legislative-interface-2027` checkout is needed for a local preview. You do need an existing canonical release and PDF archive, or the source snapshots needed to generate them.

Run commands **inside `capitol-tracker-2027/`**, the repository containing `package.json`. From the parent directory that contains `plan.md`:

```sh
cd capitol-tracker-2027
source .venv/bin/activate
```

On a fresh checkout, first create the environment with `python3 -m venv .venv`,
then activate it and run `python3 -m pip install -e .`. Keep it activated when
running npm pipeline commands: those commands invoke `python3` from your PATH.

## 1. Quick start on this existing checkout

The current workspace already has dependencies, acquired sources, a validated release, and PDFs. Start here:

```sh
# Use the configured local prefix and local assets.
unset CAPITOL_BASE_PATH BASE_PATH CAPITOL_ASSET_PREFIX

# Check the existing data; this does not acquire or deploy anything.
npm run pipeline:validate

# Build the Next reference and the complete standalone Astro export.
npm run build:measured
npm run build:astro

# Compare every route against Next and independently validate Astro.
npm run astro:parity

# Start the standalone Astro preview. Leave this terminal running.
npm run serve:astro
```

Open **http://127.0.0.1:3001/capitol-tracker-2027/**. Stop the server with **Ctrl+C**. To choose a different port:

```sh
PORT=3101 npm run serve:astro
```

The preview now serves **all 3,996 HTML routes entirely from Astro**, with no Next fallback or `_next` assets. Next remains available only as a build/behavior reference and the default deployment renderer until staging/cutover gates are complete. The validated `build-astro/` directory is a complete standalone site export. PDFs/indexes remain separate and the local server serves them from the archive/current release.

If an older preview process is still running, stop it with Ctrl+C and restart `npm run serve:astro` to use the standalone server configuration.

Try these pages:

| What to review | Local URL |
| --- | --- |
| Astro homepage with bill/lawmaker/address search | http://127.0.0.1:3001/capitol-tracker-2027/ |
| All bills, preserving 100 initial rows per type | http://127.0.0.1:3001/capitol-tracker-2027/all-bills/ |
| House roster sorting and collapse | http://127.0.0.1:3001/capitol-tracker-2027/house/ |
| Senate roster sorting and collapse | http://127.0.0.1:3001/capitol-tracker-2027/senate/ |
| Governor status lists and coverage | http://127.0.0.1:3001/capitol-tracker-2027/governor/ |
| Bill actions, votes, explanations and amendment dialog | http://127.0.0.1:3001/capitol-tracker-2027/bills/hb-2/ |
| Long sponsored-bill list | http://127.0.0.1:3001/capitol-tracker-2027/lawmakers/Greg-Hertz/ |
| Editorial notes and no sponsored bills | http://127.0.0.1:3001/capitol-tracker-2027/lawmakers/Terry-Nelson/ |
| Large committee and several bill categories | http://127.0.0.1:3001/capitol-tracker-2027/committees/house-judiciary/ |
| Senate committee, including blasted bills | http://127.0.0.1:3001/capitol-tracker-2027/committees/senate-public-health-welfare-and-safety/ |
| Committee with no bills | http://127.0.0.1:3001/capitol-tracker-2027/committees/senate-ethics/ |
| Calendar with hearings, debates and votes | http://127.0.0.1:3001/capitol-tracker-2027/calendar/02-03-2025/ |
| Busy calendar with long vote lists | http://127.0.0.1:3001/capitol-tracker-2027/calendar/04-11-2025/ |
| Calendar entry redirect to latest active date | http://127.0.0.1:3001/capitol-tracker-2027/calendar/ |
| Fiscal-note report (100 initial rows and expansion) | http://127.0.0.1:3001/capitol-tracker-2027/reports/bills-with-fiscal-notes/ |
| Complete static bill-progress report | http://127.0.0.1:3001/capitol-tracker-2027/reports/all-bills-progress/ |
| MTFP article report | http://127.0.0.1:3001/capitol-tracker-2027/reports/mtfp-articles/ |
| Bill card with PDF control and embed code | http://127.0.0.1:3001/capitol-tracker-2027/bill-cards/hb-2/ |
| Lawmaker card, ordinary view | http://127.0.0.1:3001/capitol-tracker-2027/lawmaker-cards/Greg-Hertz/ |
| Lawmaker card in embed mode | http://127.0.0.1:3001/capitol-tracker-2027/lawmaker-cards/Greg-Hertz/?embed=true |
| Archived participation guide | http://127.0.0.1:3001/capitol-tracker-2027/participation/ |
| Joint committee | http://127.0.0.1:3001/capitol-tracker-2027/committees/joint-appropriations-section-f/ |

For the homepage, try bill number `HB 76`, title `General Appropriations Act`, and lawmaker `Hertz`. Confirm title/number searches clear the opposite field. Search indexes load from generated `/lookup-data/<hash>.json` files when used; the lawmaker and address controls share one index request. A failed index request shows “Try again.” Newer queries must retain their results if an older request finishes later.

Address lookup still contacts the existing external geocoding/district proxy and therefore needs internet for a real address. Automated browser tests use fixed responses and contact no live geocoder; they verify the UI integration, not the live service or geographic accuracy.

The all-bills page preserves its 100-row initial HTML view for each type. Its small control island loads the matching `/page-bills/<hash>.json` file after hydration, then enables the existing table interactions. If loading fails, the populated initial rows stay visible and “Try again” retries. A “See all” click made while data is unavailable is retained and applied after successful loading. Governor tables load extra rows only on expansion. Governor lists retain their current status grouping; chamber rosters retain sorting and “See less”/“See full roster.”

For committees, click every “See all”/“See fewer” button and the summary links to hearing/vote sections. Initial bill rows are in the HTML; expanding a long list fetches its generated `/committee-bills/<hash>.json` file. In browser devtools, check that these requests happen on expansion and return 200. A failed expansion should show an error and allow retry without losing the initial rows.

For calendars, open the month picker, choose another month, use previous/next legislative-day arrows, expand a long table, follow House/Senate summary anchors, and use the sticky heading's “Back to top” button. `/calendar/` and an inactive date such as `/calendar/01-01-2025/` redirect to the latest active date with JavaScript enabled. Without JavaScript, inactive-day HTML still shows the no-activity message and calendar. Long calendar tables fetch `/calendar-bills/<hash>.json` on expansion; headers/month navigation and the initial bill rows are rendered in the HTML.

Report bill tables retain 100 initial rows and use `/report-bills/<hash>.json` to enable controls, including retry and amendment dialogs. The full progress table and article report are static. The archived red-tape report currently has no matching bills; that empty state is preserved.

Card pages retain their 300×300 bill and 300×450 lawmaker dimensions, readonly embed-code fields, and local PDF behavior. For lawmaker cards, `?embed=true` and `#embed` on initial navigation hide the embed-code panel and fit a 300×450 iframe. Card links and copied iframe code retain the configured project origin; to test an iframe locally, replace only its hostname with the local preview origin and preserve the path/query/hash.

Astro has three compatibility error outputs matching Next: generic `404.html`, `/_not-found/index.html`, and the custom `/404/index.html`. Build preparation relocates the custom Astro-rendered index to its compatibility path because Astro reserves `/404` for `404.html`. Unknown routes return real HTTP 404s with the generic error page. The custom `/404/` page remains separately addressable. The participation guide remains archived and needs editorial updating before publication.

Also check bill PDFs, navigation between lawmakers/bills/committees, and a narrow mobile viewport. The archive is served directly from `.documents/`; PDFs are intentionally excluded from both site builds.

## 2. Compare against Next

In another terminal, in the same repository:

```sh
npm run serve:build
```

Open **http://127.0.0.1:3000/capitol-tracker-2027/**. Port 3000 is the complete Next reference; port 3001 is the complete Astro preview. Both serve static production builds. `npm run dev` is Next development mode, so comparing it against port 3001 includes development compilation/runtime overhead. For a renderer comparison, use the same route on ports 3000 and 3001, the same browser/viewport/network settings, and comparable cache conditions. Keep cold and warm reload measurements separate. Hashed `_astro/` assets use the same immutable cache policy as Next hashed assets; HTML revalidates. Use the same route in both tabs.

The ports can run together. Restart previews after changing the release or prefix. Navigation timings and resource sizes from the browser comparisons are recorded alongside screenshots as `next-navigation.json`, `astro-navigation.json` and the corresponding resource lists. They are single local observations with external fonts/analytics blocked, not a production/CDN speed benchmark.

Avoid rebuilding while actively comparing pages: a build replaces output files and invalidates prior parity reports.

The configured dataset is still the **2025 legislative session**. The `2027` repository name and URL path are migration destinations; they do not mean the source data has switched to a new session. Review `config/session.json` before changing source-session settings.

## 3. First-time dependency setup

Use Node **22.12 or newer** (the installed Astro package's minimum), npm **9.6.5 or newer**, and Python **3.13** to match CI. The Python package declares support for 3.11+, but CI uses 3.13.

```sh
node --version
npm --version
python3 --version

npm ci
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
```

Activate `.venv` in each terminal that runs Python-backed npm commands. `npm ci` installs the lockfile versions. AWS CLI is only needed for the optional staging workflow below.

Browser verification additionally needs Chromium:

```sh
npx playwright install chromium
```

This downloads a browser. On Linux, Playwright may also require system libraries. If a compatible Chromium is already installed, point the tests at it instead:

```sh
CAPITOL_BROWSER_EXECUTABLE=/absolute/path/to/chromium npm run test:browser:astro
```

## 4. Where local data comes from

These runtime directories are ignored by Git:

| Path | Responsibility | Needed for |
| --- | --- | --- |
| `packages/interface/state/` | Acquired API responses and acquisition state | Offline regeneration |
| `.documents/` | PDF archive: bill texts, amendments, fiscal/legal notes, veto letters | Complete document checks and PDF previews |
| `.artifacts/current.json` | Pointer to the active validated data release | Every build |
| `.artifacts/releases/<releaseId>/` | Immutable canonical entities, read models and document indexes | Rendering and validation |
| `.artifacts/generated/` | Intermediate generated models | Pipeline diagnostics; regenerated offline |
| `build/` | Complete Next reference export | Reference comparison only; never Astro fallback |
| `build-astro/` | Complete Astro export, assets and generated lookup/bill-list JSON | Standalone preview |

A Git clone alone does not contain these snapshots or documents. Choose one of these paths:

### Reuse an existing complete local release

Restore/copy `.artifacts/current.json`, its matching `.artifacts/releases/<releaseId>/` directory, and `.documents/` from a known working checkout. Preserve their relative locations. Then run `pipeline:validate` and the quick-start builds. You do not need source caches just to render an existing release.

Do not copy a pointer without the release directory it names. A release from a different code/schema version may fail validation; use matching code and regenerate from source when necessary.

### Regenerate from existing source snapshots, without network

Restore `packages/interface/state/` and `.documents/` from a working checkout, keeping the repository's owned `inputs/` and `config/`. Then:

```sh
npm run pipeline:update:offline
npm run pipeline:validate
npm run build:measured
npm run build:astro
npm run astro:parity
npm run serve:astro
```

Offline preparation validates source completeness, generates models and document indexes, validates a release, then promotes the local pointer. It does not acquire missing source/PDF files. The optional legacy bridge and sibling repository are not inputs to this path.

### Acquire fresh source data

When you explicitly want to contact the Montana Legislature APIs and download documents:

```sh
npm run pipeline:update
```

This performs acquisition and local generation, **not deployment**. It can download a full session's PDFs and take substantially longer than a build. Fresh acquisition from completely empty state and persistent remote cache restoration remain migration acceptance gates; the demonstrated path so far uses existing local source/PDF snapshots. A successful offline build does not prove that live acquisition gate.

Do not use `pipeline:refresh:legacy` for routine testing. It is an opt-in archived comparison bridge.

## 5. What to run after edits

For an Astro template/shared component change:

```sh
npm run build:measured
npm run build:astro
npm run astro:parity
npm run serve:astro
```

For an annotation, roster, normalization, or source-data change, run `npm run pipeline:update:offline` first, then the same builds/checks. Rebuild both renderers after changing a shared component so the comparison uses current code.

For an interactive change or a migration checkpoint:

```sh
npm run pipeline:test
npm test
npm run pages:parity
npm run test:browser:astro
```

`pages:parity` compares the complete Next route inventory and 16 reviewed semantic snapshots. It requires the same data release as the fixture. With intentionally changed data or a different prefix/release, use `pages:check` and `astro:parity` to assess the outputs; a fixture release mismatch is not permission to overwrite it. `pages:capture` is an explicit baseline update requiring review.

The browser suite starts its own temporary loopback servers. You do not need to start preview servers first. It blocks external requests and compares desktop/mobile local fallback-font rendering and interactions; external fonts, news destinations and analytics are outside that check.

Useful reports:

| File | Contents |
| --- | --- |
| `.artifacts/pipeline-report.json` | Acquisition/generation phases, timings, failure details |
| `.artifacts/build-report.json` | Full Next build timing and size |
| `.artifacts/astro-build-report.json` | Partial Astro build timing and size |
| `.artifacts/astro-parity-report.json` | Migrated-family semantics, all standalone routes/links, props budgets and bytes |
| `.artifacts/page-check-report.json` | Rendered URLs, fragments, metadata and document targets |
| `.artifacts/browser/report.json` | Browser test results |
| `.artifacts/browser/<viewport>/<case>/<state>/` | Paired screenshots, layout/resources, pixel differences |

Astro parity requires successful builds for the current release. Each migrated island's serialized props must remain under 16 KiB. All generated index/list-data bytes are reported separately and included in total route savings; a smaller initial page is not automatically a smaller complete export.

## 6. Faster editing with Next development mode

For normal shared UI editing with hot reload:

```sh
npm run dev
```

Open the terminal's printed URL, normally port 3000 with `/capitol-tracker-2027/`. This is **Next development mode**, not the standalone Astro preview. It links local PDFs into `public/` and generates runtime indexes; it still needs a valid release. Stop it before running reference builds on the same port/output. Use the measured builds and standalone Astro preview for the final renderer comparison.

## 7. Custom local prefixes and root hosting

Use one prefix consistently for generation, both builds, checks, and serving:

```sh
export CAPITOL_BASE_PATH=/capitol-local
unset BASE_PATH CAPITOL_ASSET_PREFIX
npm run pipeline:update:offline
npm run build:measured
npm run build:astro
npm run astro:parity
npm run serve:astro
```

Open `http://127.0.0.1:3001/capitol-local/`. Valid prefixes start with `/`, have no trailing slash, and use letters/numbers/underscore/hyphen path segments. Root hosting uses `export CAPITOL_BASE_PATH=''` and the same preparation/build sequence.

Changing the prefix affects generated document URLs, so rebuilding templates alone is insufficient. Export the variable in each terminal used for this preview. To restore the default:

```sh
unset CAPITOL_BASE_PATH BASE_PATH CAPITOL_ASSET_PREFIX
npm run pipeline:update:offline
npm run build:measured
npm run build:astro
npm run astro:parity
```

No production asset prefix is necessary locally; leave `CAPITOL_ASSET_PREFIX` unset so scripts/styles load from the preview origin.

## 8. Local rollback

If a prior validated release exists:

```sh
npm run pipeline:rollback
npm run build:measured
npm run build:astro
npm run astro:parity
```

Rollback swaps the local current/previous pointers after validation. It does not roll back source inputs, code, or deployed objects. Running generation again chooses the release matching the current inputs, which can undo the selection you just made. Atomic remote rollback remains unfinished.

## 9. Troubleshooting

| Symptom | What to check |
| --- | --- |
| Strict release read failed | Check `.artifacts/current.json` and the named release. Restore a matching release, or regenerate from complete snapshots. |
| Missing source files during offline preparation | Restore `packages/interface/state/`; offline mode cannot download them. |
| Missing PDF or document-index target | Restore/acquire `.documents/`, regenerate the release if indexes changed, then rebuild. Build output intentionally excludes PDFs. |
| Preview says to build/check first | Run `build:measured`, then `build:astro`, then `astro:parity` for the same release/prefix. |
| A built route 404s | Run `build:astro` and `astro:parity` again; the complete Astro export must contain all reference routes. Next is never used as fallback. |
| Scripts/CSS/JSON 404 | Check the prefix and unset `CAPITOL_ASSET_PREFIX`; prepare and rebuild with the same environment. |
| Generated search/table data errors | Check `/lookup-data/`, `/page-bills/`, `/report-bills/`, `/committee-bills/` or `/calendar-bills/` requests in Network. Rebuild Astro and rerun parity; stage the full standalone package, including JSON. |
| Port already in use | Stop the old process with Ctrl+C or use `PORT=3101`. |
| Browser not installed | Run `npx playwright install chromium` or set `CAPITOL_BROWSER_EXECUTABLE`. |
| Tests cannot bind a local port or launch Chromium | Allow loopback sockets/browser execution in your shell or sandbox. These tests need local server access. |
| Snapshot release mismatch after data changes | Review the data difference; compare current Next/Astro with `astro:parity`. Do not auto-recapture the baseline. |
| Source session still says 2025 | This is the configured dataset; migration URL year and source session year are separate. |

## 10. Optional S3 review deployment

See [deployment.md](deployment.md) for packaging the **complete standalone Astro export**, dry-run manifests, a dedicated test prefix, and the separate PDF upload. Local testing is sufficient for the work above; none of these local commands publishes anything.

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

## Persistent source state

See README's “Persistent source/PDF snapshots” for publish, dry-run and restore
commands. Install Python dependencies first; persistence uses boto3. Restore into
an absent `.pipeline-cache/restored-source` directory and verify its `state/` and
`documents/` contents before adopting them in a fresh checkout. Existing local
archives are never overwritten by restoration. Source-state publishing is separate
from the site deployer and needs its own bucket/prefix and serialized writer.
Reports are written to `.artifacts/source-state-report.json` (or `--report`).
