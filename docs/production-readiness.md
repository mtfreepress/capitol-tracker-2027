# Production preparation and manual testing

Updated December 31, 2026. Production has not been deployed. Deployment workflows
are manual-only in this branch; automatic PR/main checks run tests without acquiring
live data, AWS credentials or publication. The previous staging workflow's dormant
cron entries are removed so manual testing does not produce skipped scheduled jobs.
Future scheduling requires a reviewed workflow change and the owner's go-ahead.

## Prepared destination

| Item | Value |
| --- | --- |
| Website | `https://projects.montanafreepress.org/capitol-tracker-2027/` |
| Website/PDF S3 prefix | `capitol-tracker-2027` |
| Source/recovery prefix | `_pipeline/capitol-tracker-2027/production/session-3` |
| Region | `us-west-2` |
| CloudFront | `E1G7ISX2SZFY34` |

These are the prepared values, pending owner confirmation before publication. The
production profile is the same session-3/2027 data profile used for staging. The
runner selects the production base path and separate persistence/rollback prefix.
The archived 2025 site is preserved.

## Before announcement

Use the production destination and leave `allowSearchIndexing` false in
`config/session-2027.json`. Only literal true in production enables indexing.
Check that the selected workflow revision includes this setting and the crawler
changes. Preview first. Verify the build report has `indexing: false`, zero
sitemap URLs and matching page and noindex counts. Publish that same revision.
The site is accessible to anyone with the URL.

Leave the shared root robots rules unchanged so crawlers can see the HTML
directive. Skip the root sitemap helper until announcement. PDFs and JSON
cannot carry an HTML meta tag. To cover these files, configure a CloudFront
response header `X-Robots-Tag: noindex` scoped to `/capitol-tracker-2027/*`
before publishing, preserving existing routing and cache settings. Check the
header on a PDF and verify it does not affect other projects.

At announcement set `allowSearchIndexing` to true, preview and publish. Remove
any temporary CloudFront noindex header, verify a content page and the sitemap,
then review the shared sitemap declaration. Staging always remains noindex.

## Manual production workflow

On the revision containing the changes, choose **Actions → Manual production pipeline → Run workflow**.
The `operation` choice defaults to **preview**:

| Operation | Behavior | AWS credentials |
| --- | --- | --- |
| `preview` | Acquire current state data/PDFs, normalize, validate and build production output; report upload plans | None; credential step is skipped |
| `publish` | Restore production sources if present, refresh, upload changed PDFs, build/check and publish production | Existing repository AWS secrets |
| `rollback` | Restore the preceding retained production site/data/PDF version | Existing repository AWS secrets |

Preview produces reports, not a hosted preview site. Its upload counts are plans for
a first deployment, not actual transfers or a comparison with production's current
S3 objects. GitHub retains diagnostic reports for 14 days; the full build and SQLite
cache are not uploaded as diagnostic artifacts. The existing hosted staging site
remains the place for visual review.

`reconcile=true` strictly refreshes sources and PDF contents during preview/publish.
Rollback cannot reconcile; that invalid combination fails before credentials are
configured. Publish/rollback are explicit manual choices and must wait for the owner
to approve the destination and cutover. This work has not selected either operation.
Production scheduling is not configured.

The same preview can be run locally without AWS writes:

```sh
source .venv/bin/activate
npm run pipeline:run -- --environment production --report .artifacts/production-preview-run.json
```

For a reproducible offline preview, add `--offline --seed-state /path/to/state
--seed-documents /path/to/documents`, using matching saved session-3 sources. Its
report identifies the isolated workspace. `npm run dev` keeps selecting staging
builds and ignores production builds that include analytics.

## Publication checks

Both build modes now check the actual generated HTML before site upload:

- Canonical/Open Graph URLs and structured-data URLs match each rendered route.
- Social-image URLs stay under the selected base path. Open Graph dimensions come
  from the real image asset, not the old hard-coded 1920×1080 dimensions.
- Staging has no sitemap or analytics and keeps every page `noindex, nofollow`.
- Production content pages include the existing GA/Parse.ly integration.
  Indexing requires the explicit launch setting. Embed cards, calendar redirects and error pages remain `noindex` and
  are omitted from the sitemap. Calendar date pages remain eligible for indexing.
- When enabled, the production sitemap matches the eligible rendered pages, with no
  duplicate or nonexistent routes.
- Existing internal route, PDF-index and asset checks still run.

The default social image remains `mtfp-logo.png` (593×250). The prepared analytics
configuration uses GA `G-S068DPGXET` and Parse.ly `montanafreepress.org`. Confirm those
existing choices at cutover, or supply a different image/tracking configuration.
Production preview checks script/configuration output without sending test pageviews.
`node scripts/pipeline/verify_production_preview.mjs` additionally runs 18 desktop/mobile
route, search and PDF checks against that local preview, intercepting analytics. It
requires a prepared `.artifacts/production-preview-run.json` and installed Playwright
Chromium; the normal PR checks do not require a browser installation.

## Permissions review

[production-policy.json](../infrastructure/production-policy.json) is the scoped
production counterpart of the staging policy. It allows site/PDF and source/recovery
object operations under the production prefixes plus the existing distribution's
invalidation operation. It excludes staging object writes and root `robots.txt` writes.

A read-only IAM review found that `github-actions` currently inherits AWS's
`AdministratorAccess` policy through group `MTFP-Admin`, with no user permissions
boundary. No IAM permissions were changed. Adding a narrower policy to that user
would not restrict its existing administrator grant. Any reduction of that user's
permissions or selection of a separate deployment identity needs owner/admin review
because older deployments may share the user. This is a policy-attachment review,
not a production write-permission test.

## Shared hostname robots.txt

The current root file disallows staging and does not block the prepared production
path. Publishing a robots file inside the production prefix does not update this
shared hostname root. A separate helper prepares the sitemap declaration while
preserving existing rules and unrelated projects:

```sh
python3 scripts/pipeline/production_robots.py
```

The default reads the current S3 object and writes a local plan at
`.artifacts/production-robots-plan.json`. It makes no AWS writes. The reviewed plan
adds only:

```text
Sitemap: https://projects.montanafreepress.org/capitol-tracker-2027/sitemap.xml
```

After announcement and indexable publication, an administrator can apply the plan using
`--apply`. The helper re-reads the current object, preserves staging restrictions,
fails if current rules block production, and uses an ETag/absence precondition to
avoid overwriting someone else's intervening update. Root-object permission is
intentionally outside routine deployment policies. No root change has been applied.

## Remaining launch decisions

1. Review/merge the hardening PR; confirm the prepared production URL and launch time.
2. Review current editorial inputs and any official-source conflicts that remain
   after the state's late-December cleanup. The latest source flags House speaker
   and House/Senate majority-leader duplicates. Those roles are not guessed.
3. Confirm the analytics/image choices and deployment identity/permissions approach.
4. Run the manual production preview in GHA after merge; inspect its reports.
5. Authorize publish, verify representative live pages/PDFs, defer the root sitemap
   declaration until announcement and retain rollback through the initial operating window.
6. Verify first real 2027 votes/hearings when available. Empty preseason feeds and
   historical cases are covered; future events cannot be checked before publication.

Stable public action IDs, dependency-aware regeneration and retention/legacy cleanup
remain separate follow-ups. Neither live scheduling nor those optimizations is
activated by this work. Measured evidence is in
[launch-readiness-verification.json](launch-readiness-verification.json).
