# 2027 tracker handoff — December 10, 2026

The single-repository pipeline is merged and has completed strict reconciliation
and staging deployment through GitHub Actions. Repository AWS secrets are configured.
Production has not been published. The owner wants manual deployments while testing;
scheduled updates remain off. This hardening branch removes dormant cron triggers.

Staging: https://projects.montanafreepress.org/capitol-tracker-2027-next/

## Current pipeline

The runner restores source/PDF state, acquires official session-3 data, validates it,
builds the private relationship repository, generates/validates page data, saves
sources, uploads changed PDFs separately, builds/checks Astro, retains a recovery
version and uploads changed site/data files. It needs neither the sibling interface
repository nor Next for routine updates. The private SQLite cache is rebuilt on the
runner; AWS serves static HTML, JSON, assets and PDFs.

Public canonical JSON/text objects are shared by checksum across releases. Reports
separate source, PDF and site bytes and preserve recovery outcomes. Invalid sources
or failed builds stop publication; partial publication failures attempt restoration.
Both old/new public storage formats and hosted rollback have been tested. Publication
is recoverable multi-file replacement, not an atomic whole-site switch.

## Latest verified state

- [Owner-dispatched GHA strict reconciliation](https://github.com/mtfreepress/capitol-tracker-2027/actions/runs/48422640261)
  passed from merged `main`: 94.8 seconds of pipeline work, 1.94 MB site/data changes,
  3.82 MB document/index changes and no stale-source fallbacks. The clean Linux runner,
  dependency installation, actual repository secrets, restore and AWS uploads worked.
- Historical checks preserve all 14,076 source views and all 1,759 generated action
  files byte-for-byte, including 8,568 actions with votes. The current suites pass
  280 Python and 166 JavaScript tests; actionlint v1.7.12 validates all workflows.
- Production-mode offline preview restored the latest 1,883-file source/PDF snapshot,
  built 694 HTML pages and checked 1,994 internal URLs with no errors. Metadata checks
  passed for 371 indexable content pages; cards, redirects and errors are excluded
  from the sitemap. Production analytics/social/canonical output is verified locally. All 18 local
  desktop/mobile route/search/PDF checks passed with analytics intercepted.
- The matching staging preview checks all pages remain noindex, with no sitemap or
  analytics. Normal `npm run dev` excludes production builds to avoid local analytics.
- [Ordinary GHA staging update](https://github.com/mtfreepress/capitol-tracker-2027/actions/runs/48598070190)
  passed with `reconcile=false` in 103.7 seconds: 173 numbered bills, 12.51 MB site/data
  changes (including the metadata corrections), 0.63 MB document/index changes and
  no stale-source fallbacks. All 55 hosted desktop/mobile checks then passed, including
  the recovered geocoder and every current canonical object. Staging metadata checks
  covered 702 HTML pages with no sitemap or analytics.
- [PR checks](https://github.com/mtfreepress/capitol-tracker-2027/actions/runs/48597813886)
  passed on GitHub's Linux runner; final-head check results are visible on PR #3.
- The root robots plan adds the production sitemap while preserving the staging
  restriction. It was generated read-only and has not been applied.

See [launch-readiness-verification.json](docs/launch-readiness-verification.json),
[production readiness](docs/production-readiness.md), [deployment.md](deployment.md)
and [todo.md](todo.md). Older reports in `docs/` retain their original dates/counts;
they are historical evidence, not the current setup checklist.

## Local and manual testing

```sh
npm run dev
npm run local:build
npm run local:refresh
```

`dev` serves the most recent successful staging-mode 2027 build; it is a static
preview, so rebuild/restart after source edits. `local:build` uses cached sources;
`local:refresh` fetches current data. Neither writes to AWS. Full instructions and
guarded old-cache cleanup are in [run-local.md](run-local.md).

For a hosted staging test, dispatch **Staging monorepo pipeline** with
`reconcile=false` normally, or `true` to refetch sources/PDF contents strictly.
Deployment workflows are manual-only in this branch. **PR checks** runs tests on
pull requests and main pushes without acquiring live data or deploying.

The prepared **Manual production pipeline** defaults to `preview`, which needs no
AWS credentials and makes no AWS writes. Explicit `publish`/`rollback` choices wait
for an approved cutover. See [production-readiness.md](docs/production-readiness.md)
for the prepared destination, scope, policy and root-robots operation.

## Owner decisions still needed

1. **Confirm the production destination and launch time.** Prepared URL:
   `https://projects.montanafreepress.org/capitol-tracker-2027/`. Review/merge the
   hardening PR, then run its default production preview in GHA before cutover.
2. **Review deployment permissions.** The existing `github-actions` user inherits
   `AdministratorAccess` through `MTFP-Admin`. No IAM changes were made. Scoped
   staging/production policy templates are supplied; adding one does not restrict an
   existing administrator grant. Any permission reduction must consider old consumers.
3. **Review 2027 editorial inputs.** Copy, annotations, featured bills/categories,
   article associations, committee classifications and replacement notes live under
   `inputs/sessions/2027/` and `inputs/session-overrides/session-3.json`. Confirm the
   existing analytics choices and current logo social image, or supply replacements.
4. **Review final state data after cleanup.** IDs/rosters/assignments refresh
   automatically. The latest official source still flags duplicate House speaker
   and House/Senate majority-leader roles. Verify remaining ambiguities before adding
   corrections. Optional city/phone/photo fields can use the existing fallbacks.
5. **Authorize actual production publication and root sitemap declaration** after
   reviewing the results. Automatic live scheduling remains deferred until requested.

## Session-data review

The state website/API is authoritative. The 2025 tracker is archived and is a
historical comparison, not a requirement to reproduce outdated source errors.
HB 10 and HB 176 outcomes were checked against official history. First real 2027
votes/hearings, cancellations/rescheduling and reconsideration still need hosted
spot-checks when published; empty preseason streams do not prove future events.

The 2026 final SOS canvass is integrated: 100 House races, 25 Senate races and 25
holdover Senate seats with 2024 general and primary results.
Pages include the June 12, 2026 primary snapshot for in-cycle seats and the 2024 governor comparison for all districts.
The session end date may remain unknown until officially available.

Internal source identities and relationships are normalized; public sequential
presentation action IDs remain unchanged. Selective regeneration, retention policy
and removal of old runtime/comparison data are subsequent work. Preserve the archived
2025 site and historical election inputs when doing that cleanup.
