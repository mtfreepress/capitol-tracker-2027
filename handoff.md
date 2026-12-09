# 2027 staging handoff — December 7, 2026

The single-repository pipeline and public staging deployment work. Production has
not been deployed. The remaining account, editorial and late-December source reviews
are unchecked in [todo.md](todo.md).

Staging: https://projects.montanafreepress.org/capitol-tracker-2027-next/

## Local testing — updated December 9

`npm run dev` now selects and serves a successful 2027 Astro build, normally at
http://127.0.0.1:3000/capitol-tracker-2027-next/. Use `local:build` to rebuild from
cached sources, or `local:refresh` to fetch current sources and rebuild without AWS
writes. Stop/restart the preview after rebuilding; this is a static build preview.
The old Next command is explicitly named `dev:next`.

[run-local.md](run-local.md) has the current instructions and the guarded
`local:clean:2025` dry-run/apply command. Cleanup has not been applied automatically;
the tracked `src/data` comparison dataset remains a separate retirement task. Primary
and governor results are optional old charts and are not prerequisites for 2027.

## API efficiency audit — December 9

The four Swagger exports are now audited and versioned. Normal 2027 acquisition uses
validated bulk votes/actions, the session hearing feed, shared document metadata,
direct PDF downloads and a bounded connection pool. Superseded HTTP blobs are pruned
from the current working snapshot while remote historical snapshots remain intact.
For the same 161 bills/PDF cache, acquisition fell from 1,288 to 649 requests and
33.8 to 10.8 seconds. Historical nonempty data and all five document kinds were checked.
A full live local run completed in 40.7 seconds with no AWS writes. Hosted staging
also passed an 85-second update, 54 browser checks and a checksum-verified restore
of the new 1,795-file source/PDF snapshot. Current suites pass 246 Python and 161 JS tests.
See [the architecture/audit](docs/data-pipeline-architecture.md) and
[verification evidence](docs/api-efficiency-verification.json). Larger model changes
remain documented follow-ups. Sharing canonical objects by hash is the first priority
for the full-session upload budget: the representative 2025 canonical release is 94.2 MB.

## What a run does

```sh
source .venv/bin/activate
npm run pipeline:run -- --deploy
```

One command selects the validated session-3 profile in an isolated workspace,
restores source/cache/PDF state from S3, refreshes official roster/committees and
acquires bills/actions/votes/hearings/documents. It normalizes and validates, saves
complete source state, uploads only added/changed PDFs and indexes, builds Astro,
retains an exact recovery version, and uploads changed site/data files. PDFs are
excluded from the website build. Neither the sibling interface repo nor archived
normalized data is needed. `--reconcile` strictly refreshes everything;
`--rollback` restores a matching earlier site/data/document version.

[deployment.md](deployment.md) contains setup, commands, destinations, scheduling,
lock recovery and rollback details. The main report is `.artifacts/runner-report.json`;
its `workspace` points to generated inputs and detailed reports. Manual additions
survive refreshes in [session-3.json](inputs/session-overrides/session-3.json).

## What has actually been proved

- Eleven successful staging publications: six live API acquisitions, including two
  strict reconciliations, plus five controlled replays. These were run locally
  against hosted AWS staging; GitHub Actions dispatch and cron are still pending.
- Latest live acquisition: 133 numbered bills, 150 legislators, 40 committees and
  555 assignments. Nine bills appeared between earlier incremental data and the
  final reconciliation; the 124 previously numbered bill records were unchanged.
- Latest strict reconciliation: 94 seconds, 12.7 MB site/data changes and 1.83 MB
  document/index changes. Initial deployment: about 209 seconds, 69.8 MB site/data
  and 19.5 MB document/index uploads. These are preseason measurements, not full-session
  guarantees. They are comfortably below the 10-minute and 25-MB incremental targets
  for the inputs available now.
- Identical-input replay after fixes: 11.8 seconds; zero PDF, site, source-state or
  recovery-object bytes uploaded. Advancing only the header timestamp changed zero
  website files. The small current-data pointer supplies the live update timestamp.
- Source snapshot restored all 1,176 tested files byte for byte. Document tests
  covered addition, replacement under the same filename, unchanged no-op and retaining
  a removed document for existing references. The final deployment added new real PDFs.
- 232 Python tests and 156 JavaScript tests pass, including a clean committed
  archive with no generated state/releases or workstation files. The latest build checked 622 HTML
  pages and 1,884 internal URLs with no errors. Hosted browser checks passed all 54
  desktop/mobile checks: routes, search failure/retry, lawmaker lookup, live address
  lookup, deferred tables, PDFs, card embeds/fonts, crawler rules and real 404s.
  No browser errors, failed HTTP requests or requests escaping the staging prefix
  were recorded in that final pass.
- Deliberate acquisition and unknown-status normalization failures stopped before
  public changes. Deliberate build and partial-upload failures restored the preceding
  hosted version and its homepage checksum. Manual remote rollback also succeeded.
  Afterward, reconciliation restored current official data. Every one of the final
  1,466 site/data objects was read from S3 and matched its retained version checksum.
- Requester entities now resolve from official legislator/agency/committee references;
  all current numbered bills resolve. Deadline categories/dates use official deadline
  and legislative-calendar tables. Their current gap reports are empty.
- Fresh official historical checks confirmed HB 10 preserves both the April 16
  concurrence and April 17 nonconcurrence events and ultimately became law. HB 176
  preserves the failed reconsideration and final House death; earlier actions do not
  override its final status. These are source checks, not frozen-tracker parity.
- Hearing acquisition is connected to the separate bill-hearing feed, including
  time, location, cancellation and rescheduling normalization. Fixtures and a real
  historical hearing response were checked. Actual 2027 schedules/votes still need
  review when published; empty preseason feeds cannot prove their live presentation.
- Root robots disallows only the staging prefix. Staging HTML is `noindex, nofollow`,
  sitemaps return 404, and shared-host projects retain their existing routes/rules.

[docs/staging-verification.json](docs/staging-verification.json) preserves compact
machine-readable evidence. Detailed local reports are under `.artifacts/` and are
not committed. Routine Actions runs will retain reports for 14 days.

Live address lookup now uses the current official Montana State Library geocoder
and 2024–2033 House district layer directly; the shared older proxy was not changed.
The replacement service is documented in the
[State Library migration notice](https://www.msl.mt.gov/geoinfo/GISWebServiceChanges).

## 2026 canvass integration follow-up

The final SOS import is connected and deployed to staging. All 150 lawmaker pages
were checked: 125 show 2026 legislative results and 25 correctly omit results for
seats outside the 2026 cycle. The supplied 2022/2024 files remain archived and
unselected. A fresh live staging run took 82 seconds, uploaded 6.37 MB of site/data
changes and zero PDF bytes. All 54 hosted checks passed, including new election and
holdover-seat checks. The updated 232 Python and 156 JS tests also pass from a clean
committed archive. See [docs/election-import-verification.json](docs/election-import-verification.json).

## What I need from you

### 1. Enable GitHub deployment credentials and review the branch

Repository: https://github.com/mtfreepress/capitol-tracker-2027

No repository secrets or usable organization secrets were configured when checked.
Local AWS access is enough for the staging work above; unattended Actions needs its
own approved deployment identity.

1. Have the AWS administrator create/choose a dedicated staging deployment principal
   using [infrastructure/staging-policy.json](infrastructure/staging-policy.json).
   In repository **Settings → Secrets and variables → Actions**, supply secrets
   `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. Do not paste secrets into chat.
   If you prefer OIDC, provide the approved role ARN instead; I can adapt the workflow.
2. Review and merge the implementation branch/PR so the workflow is available on
   the default branch. I have not merged it or enabled its schedule.
3. Tell me **“the deployment credentials are configured and the workflow is merged.”**
   I can then run both manual Actions dispatches, inspect their reports, and address
   runner-specific issues. You can also dispatch **Staging monorepo pipeline** yourself,
   first with `reconcile=false`, then `true`.
4. After those pass, confirm the desired update hours and enable repository variable
   `CAPITOL_STAGING_ENABLED=true`. The prepared schedule is hourly at minute 10 during
   `12–23,00–05 UTC`, plus strict reconciliation at `06:40 UTC` daily. Scheduled runs
   use the default branch. Confirm your GitHub failure-notification preferences too.

This is the immediate dependency for unattended deployment testing. No new hosting
account, database or server needs provisioning.

### 2. Review 2027 editorial content; general-election data is connected

The final 2026 Montana SOS canvass is now imported from
[inputs/raw-results/2026-general.csv](inputs/raw-results/2026-general.csv). The
2027 profile regenerates district totals automatically: 100 House races, 25 Senate
races, with the other 25 Senate seats outside the 2026 cycle. The 2022/2024 raw files
are retained for possible later use but are not imported. No additional general-election
file or hand-built JSON is needed from you.

Only 2026 legislative general results are displayed. The file contains no primary or
governor results, so those charts are omitted. Holdover senators retain their correct
2024 cycle label but show no historical results. Supply a 2026 primary canvass only if
you want primary results added later. See [the import guide](inputs/raw-results/README.md).

Review the deliberately separate 2027 content under
[inputs/sessions/2027](inputs/sessions/2027): home/House/Senate/governor/participation
copy, bill and lawmaker annotations, featured bills/categories, article associations,
and appointments/replacement notes. The starting annotation/article/manual-correction
files are empty so 2025 bill numbers cannot accidentally inherit editorial content.
The current feature image is the existing MTFP logo; provide a session image if desired.
Tell me **“the 2027 editorial inputs are ready”** when available;
I can import them and run another staging review.

### 3. Review official source gaps after the state's cleanup

There is no need to manually collect new roster/assignment/committee IDs. The pipeline
refreshes those sources, joins them by official IDs and validates session identity.
No new calendar dates should be calculated by incrementing last session's dates.

After the late-December cleanup, refresh and review `inputReview` in the run report.
Outstanding source gaps at this check:

| Item | Current finding | Needed decision/data |
| --- | --- | --- |
| House majority leader | IDs 16 Steve Fitzpatrick and 241 Tom Millett both carry the singular role | Confirm the current leader if the state has not corrected the source |
| Senate majority leader | IDs 8 Tom McGillvray and 37 Sue Vinton both carry the singular role | Same; conflicting titles are omitted pending resolution |
| City, phone, portrait | Missing for all 150 legislators | An approved contact/photo source or additions you want to publish; placeholders/omitted optional fields already work |
| Fiscal/policy classification | Blank for all 40 committees | Tracker-specific `policy`, `fiscal` or `fiscal-sub` classifications |
| Committee meeting defaults | Many remain `tbd` | Verify as published; actual hearing times come from the hearing feed |
| Actual 2027 hearings/votes | No current events to exercise | Representative scheduled, canceled/rescheduled hearings and floor/committee votes once available |

Only add corrections that remain necessary. Use
[inputs/session-overrides/session-3.json](inputs/session-overrides/session-3.json), keyed
by state ID; the [override guide](inputs/session-overrides/README.md) lists allowed
fields. `position: null` clears a stale role. Do not pick a leader from the duplicate
source records without verification. Portrait files must also be supplied as real
assets under `public/`, using paths matching `image_path`.

Let me know **“the state has cleaned up session 3”** and point out any remaining
corrections. I can refresh, compare reports, and perform current-site/document checks,
including first 2027 votes/hearings. The historical cases have already been rechecked against a fresh official 2025 API response: HB 10 retains both distinct committee outcomes and ultimately became law; HB 176 retains the failed reconsideration and final House “Died in Process” outcome. The current
state website is authoritative; differences from the frozen 2025 tracker do not by
themselves indicate an error.

Session-specific overrides mean contacts/photos, leadership corrections, committee
presentation/classification, editorial annotations and justified signing/veto or
replacement notes—not just the end date. `sineDieDate` remains null until known.
The runner adopts a valid official adjournment date when it becomes available;
only pin an explicit date when justified. Manual signing/veto corrections start empty.

### 4. Approve production when staging inputs and unattended runs are accepted

Confirm the desired production URL/prefix and launch timing, then tell me
**“staging is accepted; production can be deployed.”** Prepared defaults are the
existing `capitol-tracker-2027` prefix with separate production source/recovery state.
Production needs separately reviewed AWS permissions and scheduled workflow setup;
the staging policy cannot publish production.

At cutover I can deploy, verify canonical URLs/PDFs, remove staging crawler directives
from production, generate/verify its sitemap, and monitor the initial updates. Keep
staging undiscoverable and the 2025 archive intact. Retain a known-good rollback
version through the agreed operating window, then disable superseded workflows and
retire legacy runtime paths. Production cutover, monitoring and legacy retirement
remain unchecked until authorized and actually completed.

## Remaining limits

The current data is preseason data. Full-session runtime/volume and newly published
2027 status/result/hearing variations still need observation. Unknown source vocabulary
blocks normalization with a report rather than silently inventing a mapping. Static
publication is not atomic across all S3 objects; dependency-first uploads, retained
older objects and tested recovery reduce the impact of a partial failure. CI operation
cannot be claimed complete until the account setup and manual dispatches above pass.

## Shared canonical publication — December 9

Canonical JSON/text publication now shares content-addressed objects across releases.
Local build inputs remain unchanged; new public consumers follow the version-2 pointer
and manifest references. The full archived-session header-change benchmark reduced
canonical upload bytes from 94.4 MB to 441 KB, with domain validation after restoration.
The first deployment uploads the object set once; remote history is retained.
See [the contract and recovery commands](docs/canonical-publication.md) and
[measured evidence](docs/canonical-publication-verification.json).

Staging migration, an unchanged replay, rollback to the legacy public layout and
restoration of the shared layout all passed. A controlled partial-upload failure
recovered the homepage to its retained checksum; the next replay uploaded zero
site/data and document bytes and reused all 369 current objects. Production is unchanged.

Final hosted checks: 53/55 passed, including checksums/cache headers for all 369
shared objects and the complete manifest. Both live address-lookup checks failed
because the official GIS geocoder returned HTTP 503 (December 9, 18:43 UTC); the UI
displayed its existing failure message. Recheck when that external service recovers.
This does not block the shared-object implementation; do not treat the whole hosted
acceptance suite as green while that external check is failing.


## Internal relationships — December 9

The runner now builds a private SQLite source repository before page generation.
Official entity IDs connect votes/ballots, legislators, memberships, bills/statuses,
hearings and document metadata. Existing public schemas and local commands remain.
Historical source/action parity and exact 2027 release parity passed. This adds a
local indexed cache and build cost; it is not claimed as a speedup. See
[the model, costs and inspection commands](docs/internal-relationships.md) and
[verification evidence](docs/relationship-verification.json). No owner setup is required.

The staging replay passed in 17.0 seconds with the same canonical release
`6d2771d2545a7898`, all 369 objects reused and zero site/data/PDF upload bytes.
The selected 2027 relationship cache is 9.38 MB and built in 1.16 seconds. This
verification used identical saved sources; it does not replace the existing pending
live GIS-service recheck or tests of future 2027 votes/hearings.
