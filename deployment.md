# Running and deploying the 2027 tracker

The supported command restores saved sources → refreshes official session inputs →
acquires bills/actions/votes/hearings/documents → normalizes and validates → persists
complete sources → uploads changed PDFs → builds/checks Astro → retains a recovery
version → uploads changed site files.

```sh
source .venv/bin/activate
npm run pipeline:run                       # acquire/build and produce upload plans
npm run pipeline:run -- --deploy           # publish staging
npm run pipeline:run -- --deploy --reconcile
npm run pipeline:run -- --deploy --rollback
```

Install Node 22, Python 3.13+, dependencies (`npm ci` and `pip install -e .`), and the
AWS CLI first. Publication requires committed code and working AWS credentials.
`build-and-deploy.sh` invokes this same runner. The routine path builds Astro once;
Next and dual-renderer comparisons remain optional diagnostics in [run-local.md](run-local.md).

## Destinations and profiles

For a [local preview](run-local.md), run `npm run local:build` with cached data
or `npm run local:refresh` with fresh data, then `npm run dev`. Open
[the local tracker](http://127.0.0.1:3000/capitol-tracker-2027/). Local previews
use the production URL path with analytics disabled and make no AWS writes.

| Environment | Website/PDF prefix in `projects.montanafreepress.org` | Source/recovery prefix |
| --- | --- | --- |
| Staging, the default | `capitol-tracker-2027-next` | `_pipeline/capitol-tracker-2027/session-3` |
| Production, prepared but not deployed | `capitol-tracker-2027` | `_pipeline/capitol-tracker-2027/production/session-3` |

Region: `us-west-2`; CloudFront: `E1G7ISX2SZFY34`.
Staging: https://projects.montanafreepress.org/capitol-tracker-2027-next/

The runner selects `config/session-2027.json`, copies source code into a fresh ignored
workspace, and writes the validated configuration there. It omits workstation secrets,
legacy adapters/data, source archives and previous builds. Remote restore supplies
HTTP cache, sources and PDFs. Original local archived configuration/releases are
untouched. `.artifacts/runner-report.json` records the workspace, timings, requests,
changed files, bytes, source snapshot and recovery outcome. Use `--report PATH` to
retain distinct reports. Current-session input review is nested under `inputReview`.

Use `--session-config PATH` for a different validated profile. Production requires
`--environment production --deploy`, its own permissions and a completed cutover
review. The runner rejects an environment/prefix mismatch. Separate manual workflows handle staging and production. Production scheduling is off.

## Source state, documents and publication

Complete acquisitions are persisted before rendering. A complete acquisition can
also be saved after normalization fails so an upstream problem is reproducible;
partial acquisitions are never promoted as complete. A genuinely absent first
snapshot permits cold acquisition. Permission and network errors fail the run.
Unchanged source content preserves provenance, enabling unchanged runs with no
source-object uploads. Strict reconciliation refetches sources/PDFs without stale
fallback. It is intended for nightly use alongside ordinary incremental updates.

PDFs/indexes have `.document-deploy-manifest.json`; the website/canonical release
has `.deploy-manifest.json`. Site output excludes PDF directories. Added and
same-filename replaced documents upload by checksum. Superseded documents, hashed
assets and routes are retained to support served references and rollback. Routine
cleanup does not delete them. Site dependencies upload before HTML, then the release
pointer. CloudFront invalidations cover friendly directory URLs and changed files;
large batches use a prefix wildcard. Stable source timestamps and page-local island
identifiers prevent unnecessary page uploads.

The state sometimes returns `FolderNotFoundException` for an unpublished document
folder. Only this precise metadata response with no previously published documents
is accepted as empty. Other 404s and missing downloads remain failures.

## Recovery

Each hosted version retains exact site/data bytes, code revision, effective session
configuration and a matching source/PDF snapshot. Activation happens after successful
publication. A build/upload failure after public mutations attempts restoration of
the last successful version, forcing object restoration even if a partial upload
never updated its manifest. `--rollback` selects the preceding successful version.
Reports distinguish the initiating failure from any recovery failure.

This is mutable static-object publication with recovery, not an atomic whole-site
switch. A failed upload can briefly expose mixed generations. Immutable dependencies
and retained older files reduce that window; automatic recovery and manual rollback
have both been exercised on staging.

An S3 writer lock serializes manual and CI publishers. If a process dies without
releasing the lock, confirm no writer remains before removing `writer-lock.json`
under that environment's source prefix. Locks are never silently stolen.

## Crawlers and AWS hosting

Staging HTML, including cards/redirects, uses `noindex, nofollow`; sitemap outputs
are stripped and old staging sitemaps removed. The shared hostname's root robots
file disallows only `/capitol-tracker-2027-next/`, preserving unrelated projects.
It was installed and verified. The one-time helper is
`python3 scripts/pipeline/staging_robots.py --apply`; routine CI has no root robots
write permission. HTTPS, directory indexes, cache headers and real 404s are verified.
Public staging is accessible without login, as requested.

Before announcement, keep `allowSearchIndexing` false in `config/session-2027.json`.
Production retains analytics and canonical URLs, tags every HTML file with
`noindex, nofollow` and omits sitemaps. At launch set the flag to true, preview and
republish. Eligible content enters the sitemap. Embed cards, calendar redirects
and error pages remain noindex. Both environments validate canonical/social/structured-data URLs, actual
social-image dimensions and analytics selection before site publication. Production
has not been deployed. See [production-readiness.md](docs/production-readiness.md).

## GitHub Actions setup

See [infrastructure/README.md](infrastructure/README.md) for credentials and the
permissions template. Configure repository secrets `AWS_ACCESS_KEY_ID` and
`AWS_SECRET_ACCESS_KEY` for a dedicated deployment principal, or replace that step
with an approved OIDC role. No local personal credentials were copied to GitHub.

Repository secrets are configured. Strict reconciliation through the staging
workflow passed on merged main (run `48422640261`). Dispatch **Staging monorepo
pipeline** with `reconcile=false` for ordinary testing or `true` for strict refresh.
Deployment workflows are manual-only in this branch at the owner's request. The
former dormant cron entries are removed; setting `CAPITOL_STAGING_ENABLED` alone
cannot start a timer. Future scheduling requires a reviewed workflow change and
explicit owner direction.

**PR checks** runs Python/JavaScript tests on pull requests and main pushes without
AWS credentials, live acquisition or deployment. **Manual production pipeline**
defaults to `preview` (no AWS credentials or writes), with explicit `publish` and
`rollback` choices for an approved launch. The production workflow and scoped policy
are prepared; its publish/rollback operations have not been run. The read-only root
robots plan is a separate one-time launch step. See
[production-readiness.md](docs/production-readiness.md) before selecting an operation.

Concurrency waits instead of canceling a publisher. Timeout is 45 minutes; current
preseason live runs take roughly 1–2 minutes, but full-session size is not yet measured.
Reports are retained as Actions artifacts for 14 days. Failures appear in job summaries
and error annotations; email notifications follow repository/account preferences.

The user-dependent acceptance and cutover steps are in [handoff.md](handoff.md)
and [todo.md](todo.md).
