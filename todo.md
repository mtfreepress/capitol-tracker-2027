# Capitol Tracker 2027: remaining work

Updated December 10, 2026. This is the active execution checklist; the parent workspace plan.md
contains implementation history and evidence. This file is the application-repository copy of the parent workspace checklist.
See [handoff.md](handoff.md) for evidence, exact inputs and user-dependent steps.

Goal: one repository restores saved state, acquires official data, normalizes and
validates it, uploads new/changed PDFs separately, builds Astro, then uploads only
changed site files. Finish and test this machinery before the state's late-December
data cleanup so the final review can concentrate on source data.

## Already available

- [x] In-repository acquisition, normalization, canonical releases and release-only UI reads.
- [x] Complete standalone Astro renderer, with PDFs excluded from site output.
- [x] Independent PDF and site uploaders that compare file checksums.
- [x] Source/PDF snapshot persistence implementation and reconciliation command.
- [x] Automated roster/committee import from saved JSON or live production APIs.
- [x] Session-3 acquisition tested: 150 legislators, 40 standing committees and 555 assignments.
- [x] Current baseline: 280 Python pipeline tests and 166 JavaScript tests pass; hosted evidence is recorded below and in handoff.md.

## Evidence and remaining dependencies

Hosted staging: https://projects.montanafreepress.org/capitol-tracker-2027-next/

- The unified runner defaults to staging and restores complete source/PDF state from S3. Production has not been deployed.
- Latest ordinary GHA run acquired 173 numbered bills, 150 legislators, 40 committees and 555 assignments. Earlier evidence below retains its original counts.
- Source-state restore verified all 1,176 files byte for byte. Separate PDF tests proved addition, same-filename replacement, unchanged no-op and retention.
- A controlled identical-input hosted replay finished in 11.8 seconds with zero source snapshot, recovery-object, PDF or site upload bytes. This is a no-change benchmark, not a prediction for a full-session update.
- Latest hosted verification passed all 55 desktop/mobile checks after ordinary GHA deployment, including live lookup, PDFs, deferred JSON, cards, fonts, retry, crawler rules, real 404s and every current canonical object. Staging analytics remain absent.
- Acquisition/normalization/build/partial-upload failure checks and remote rollback passed. All 1,466 final hosted site/data objects matched retained checksums. Final reconciliation took 94 seconds, with 12.7 MB site/data and 1.83 MB document/index deltas.
- GitHub AWS secrets and strict manual Actions reconciliation are verified. Scheduled updates are deliberately deferred at the owner’s request. Editorial/source review and production cutover remain open; see `handoff.md` and `docs/production-readiness.md`.

## Local testing update — December 9

`npm run dev` now serves a validated session-3 Astro preview. Use `local:build` for
cached-source regeneration and `local:refresh` for live API acquisition/build without
AWS writes. Current instructions and guarded 2025 local-cache cleanup are in
`run-local.md`. The old local releases and undated 2025 data have been removed.
Production and legacy retirement remain open. Check the June 12 primary snapshot against final certified totals when available.

## 1. Finish the session configuration and input connections

- [x] Select one validated configuration for the whole run; propagate it to every acquisition, generation, build and persistence step.
- [x] Configure session ID `3`, session ordinal `20271`, legislature ID `3`, legislature ordinal `70` and session year `2027` from verified state metadata. Keep session and legislature IDs distinct concepts.
- [x] Support a null/unknown adjournment date throughout validation, calendar generation and bill progress. Use the actual end date once available; do not substitute the 2025 end date or an invented date.
- [x] Connect generated roster, official leadership CSV, committee metadata/IDs, assignments and legislator lookup to the main update command. Remove remaining fixed input paths that prevent selecting a complete session.
- [x] Keep state-derived fields refreshable and manual additions separate in the session override file.
- [x] Select updated 2026 district election results and isolate 2027 editorial inputs. The final SOS canvass now generates 100 House and 25 Senate district totals; the other 25 Senate seats have no 2026 race. The 25 holdover seats use the 2024 legislative general and primary results. Editorial copy/annotations still need the separate review below.
- [x] Verify that valid preseason conditions work: unnumbered drafts, empty votes/hearings, no nonstanding committees and incomplete optional contact details.

## 2. Connect one end-to-end runner

- [x] Add one documented command for restore → acquire → normalize/validate → PDF upload → Astro build/check → changed-site upload → run report.
- [x] Acquire session roster/committee sources along with bills, actions, votes and document metadata/PDFs; reapply manual additions on each refresh.
- [x] Configure AWS credentials before restoration. Restore sources, HTTP cache and PDFs on a fresh runner; distinguish a genuinely missing first snapshot from an access/network failure.
- [x] Persist complete acquired snapshots with session identity/checksum validation and unchanged-object deduplication. Define when snapshots are saved if normalization or rendering fails.
- [x] Test the S3 publish → fresh restore → source/PDF comparison round trip, then repeat it and verify zero unchanged-object uploads.
- [x] Invoke independent PDF deployment before the site build. Upload added/replaced PDFs and matching indexes; keep PDFs out of Astro output and the site upload manifest.
- [x] Prevent document cleanup from deleting PDFs still referenced by the served site or retained rollback version, especially if a later build fails.
- [x] Switch the integrated build/deploy path from Next to standalone Astro. Keep archived renderer comparisons available for diagnostics without requiring two builds on every routine update.
- [x] Stop deployment on invalid/incomplete sources or a failed build; report the failed phase and preserve the last usable hosted site.
- [x] Report acquisition requests/cache hits/stale fallback, timings, release ID, changed/deleted file counts and actual PDF/site/source-state upload bytes separately.

## 3. Finish GitHub Actions

- [x] Commit the tested implementation so a clean checkout and GitHub Actions can run it.
- [x] Replace the current staging workflow's separate update/Next build path with the unified runner.
- [x] Configure an explicit staging destination, source-state prefix, base path, AWS region and CDN distribution. Keep production and archived 2025 destinations separate.
- [x] Serialize writers to the same source snapshot/deployment destination; avoid canceling a run halfway through publication.
- [x] Configure repository AWS secrets, merge the unified workflow and run strict reconciliation through manual Actions dispatch. Owner run `48422640261` passed on merged main.
- [x] Run ordinary `reconcile=false` through GHA and inspect hosted results. Run `48598070190` passed in 103.7 seconds; all 55 hosted checks passed afterward.
- [ ] **Deferred by owner:** enable automatic live scheduling only when explicitly requested. Deployment workflows in the hardening branch are manual-only.
- [x] Prepare PR/main test checks without AWS credentials, live acquisition or deployment; checks passed on GitHub’s Linux runner.
- [x] Prepare a manual production workflow with a read-only preview default and separate explicit publish/rollback choices.
- [x] Add useful failure notifications and retain reports/artifacts for diagnosis.
- [x] Measure the complete fresh-runner duration, including restoring the PDF archive; adjust timeout/scheduling using those measurements.

## 4. Prepare a public staging deployment

Publicly accessible staging is acceptable. Login, private hosting and access-control
setup are not prerequisites. Discourage discovery using crawler rules and no sitemap.

- [x] Use a separate staging prefix/hostname and compile its actual base path into routes, asset URLs, deferred JSON requests and PDF links.
- [x] Configure and verify crawler rules at the hostname's root `/robots.txt`: `Disallow: /` for a dedicated staging hostname, or disallow the staging prefix on a shared hostname without blocking unrelated live projects. A robots file only inside the staging prefix is insufficient.
- [x] Keep staging HTML marked `noindex, nofollow` and verify the deployed result.
- [x] Exclude `sitemap.xml`, `sitemap-*.xml` and any other sitemap outputs from the staging build/package. Remove staged sitemap objects left by earlier deployments and omit staging sitemap declarations from robots rules.
- [x] Verify the package contains no copied production crawler metadata or `_next` assets. Existing `public/` sitemap files currently need explicit exclusion.
- [x] Verify AWS website/CDN directory-index routing, HTTPS, cache headers and real 404 responses under the staging prefix.
- [x] Generate and inspect site/PDF upload plans, then perform the first actual staging deployment.

## 5. Prove operation on hosted staging

- [x] Test a fresh-checkout run using only configured inputs, remote source state and the state APIs—no sibling interface repository or hidden workstation files.
- [x] Check homepage/search, bill/lawmaker/committee pages, leadership, reports, calendar, card/embed routes and deferred table expansion on desktop and mobile.
- [x] Check deployed fonts, live district/address lookup and the intended analytics behavior; local browser tests currently stub/block external services.
- [x] Recheck live district/address lookup after the official GIS service recovers. The later December 9 run passed all 55 hosted checks; the prior HTTP 503 outage remains recorded as historical evidence.
- [x] Verify document downloads/indexes and all asset/data requests remain under the intended staging destination.
- [x] Repeat an unchanged run: confirm zero PDF uploads, stable generated content and zero unnecessary site/source-state uploads. Investigate timestamps or other nondeterministic output.
- [x] Exercise added and replaced PDFs; confirm only changed documents upload and no PDF bytes enter the site build/upload.
- [ ] **Partly proved; needs actual 2027 events:** new bills and updated draft content propagate through source/data/HTML/JSON/CDN. First real 2027 vote/action changes still need a hosted spot-check when the state publishes them; do not mark that coverage complete from empty preseason feeds.
- [x] Inject acquisition/normalization/build/upload failures and verify subsequent recovery, preserved hosted content and useful failure reports.
- [x] Retain a matching prior code/data/site/document version and test remote recovery/rollback. The existing local release-pointer rollback is not a hosted site rollback.
- [x] Complete at least five successful hosted updates and run the strict nightly-reconciliation command; compare source content/counts against full acquisition. Ten publications passed (five live, five controlled replays), including two manual strict reconciliations. Final source and normalized counts both contain 133 bills; the earlier 124 records were unchanged and nine newly published bills were added. Strict Actions reconciliation subsequently passed; scheduling is now explicitly deferred by the owner.
- [x] Record routine upload bytes and runtime. Treat the under-25-MB changed-page target and under-10-minute incremental target as measurements to prove, not promises.

## 6. Review state data in late December

The current state website/API is authoritative. Differences from the frozen 2025
tracker are diagnostic and do not themselves block a release. Preserve distinct
events and derive final status/progress from the complete current history.

- [ ] Review the Dec 28 session-3 report in `.artifacts/runner-report.json` under `inputReview`. The fresh local build has 150 lawmakers, 42 committees and 705 assignments.
- [ ] Resolve duplicate House Speaker and both majority leader roles. Both state feeds still list two people per role. Confirm membership, chairs/vice chairs and any new committees.
- [x] Import all 150 [official portraits](docs/lawmaker-data.md) and verify links on local profile and card pages.
- [x] Show 139 cities and 121 tap-to-call numbers below email on lawmaker pages using Dec 28 state profiles.
- [ ] Apply tracker-specific fiscal/policy committee classifications and review meeting defaults as the state fills them in.
- [ ] Review district/election results, appointments/replacement notes, leadership annotations, homepage/chamber copy, participation content and featured bills/articles.
- [x] Start session-specific manual signing/veto corrections empty; add only justified current-session corrections.
- [x] Verify requester/requestor entities, including agencies/committees. Investigate the existing sponsor fallback and replace it where authoritative requester data is available.
- [x] Resolve `deadlineCodeId` lookup/date mapping and replace legacy `"undefined"` deadline placeholders where supported by the source.
- [ ] Spot-check statuses, progress, reconsideration, committee results and vote thresholds against the current state site/documents, as 2027 events appear. HB 10/HB 176 historical cases have already been verified against a fresh official 2025 response, preserving the distinct HB 10 committee outcomes and HB 176 final death.
- [x] Verified Dec 28 local calendar against all 97 source hearings. All 96 scheduled hearings appeared on the expected dates. SB 48 appeared Jan 18 and its canceled Jan 11 hearing was excluded.

## 7. Production cutover and cleanup

- [ ] Confirm the full staging acceptance checks pass with current 2027 inputs.
- [x] Prepare production policy/workflow and validate production-mode URLs, social metadata, analytics and sitemap locally without publication. Cards, redirects and errors remain noindex.
- [ ] **Needs owner confirmation:** approve the prepared production URL, launch time, analytics/image choices and deployment identity/permissions approach.
- [ ] Apply the reviewed shared-root production sitemap declaration after approved publication; the read-only plan preserves staging restrictions.
- [ ] Deploy production, verify representative pages/PDFs and monitor scheduled updates.
- [ ] Keep a tested rollback version through the initial operating window.
- [ ] Disable superseded workflows and retire legacy runtime paths after the rollback window. Preserve the archived 2025 site as intended.
- [x] Measure before further payload/image work: observed incremental site transfers are below 25 MB and live runs below two minutes for current preseason data. No additional optimization blocks staging; remeasure during the session.

## API audit and next model priorities — December 9

- [x] Audit all four supplied Swagger exports and validate active endpoints. Implement and measure supported bulk vote/action/hearing reads, direct PDF download, shared metadata and pooled connections; retain per-bill output compatibility.
- [x] Prevent superseded HTTP response blobs and obsolete bulk-query indices from accumulating in the latest source snapshot; retain remote history and expose cleanup/request metrics.
- [x] Share canonical entity objects by content hash across releases, with version-aware validation/rollback. Full archived-session header-change test: 94.4 MB → 441 KB of canonical uploads; restored graph passes domain validation. Public storage version 2 preserves local build inputs and legacy recovery. See `docs/canonical-publication.md`.
- [x] Normalize internal bill/draft/status/vote/ballot/legislator/committee/membership/hearing/document relationships by scoped source IDs, retaining compact UI projections. Private indexed SQLite model; all 14,076 historical source views and 1,759 action files match. Profiled build/storage overhead is documented in `docs/internal-relationships.md`.
- [ ] Migrate public sequential action IDs to stable source identities in a separately reviewed compatibility change. Internal IDs are stable now; public IDs remain unchanged.
- [ ] Add dependency-aware generation and an explicit retention policy after current-session measurements identify worthwhile savings.

Architecture, decisions and measured evidence: `docs/data-pipeline-architecture.md` and
`docs/api-efficiency-verification.json` inside the application repository.
