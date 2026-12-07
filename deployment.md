# Staging deployment

The supported end-to-end entry point is now `npm run pipeline:run -- --deploy`.
The detailed manual packaging recipe below is retained for renderer diagnostics;
normal staging runs build Astro once and do not require Next parity on every run.

## Unified runner

```sh
source .venv/bin/activate
npm run pipeline:run -- --deploy
npm run pipeline:run -- --deploy --reconcile
npm run pipeline:run -- --deploy --rollback
```

Publication requires a committed working tree, working AWS credentials and the
reviewed staging destination `s3://projects.montanafreepress.org/capitol-tracker-2027-next`.
Source state and hosted recovery objects live separately under
`_pipeline/capitol-tracker-2027/session-3/`. The public base path is compiled into
all routes, data requests and documents. Other deployment prefixes are rejected
until production cutover is explicitly implemented/reviewed.

The runner copies source code into a fresh ignored workspace, omitting secrets,
legacy adapters/data, source archives and previous builds. It selects the 2027
profile there and restores sources/PDFs from S3. The original local release and
archived configuration are untouched. Each run's workspace and phase results are
recorded in `.artifacts/runner-report.json`.

A complete acquired snapshot is saved before rendering; a complete acquisition
can also be saved after a normalization failure, so upstream problems can be
reproduced. Partial acquisition is never published as complete. An actual missing
first snapshot permits cold acquisition; permission/network failures do not.
Unchanged cached content retains stable provenance to avoid timestamp-only writes.

PDFs and their indexes deploy separately before the website build. Superseded
documents/routes/assets are retained for recovery, not immediately garbage-collected.
Large invalidation batches use a staging-prefix wildcard; directory URLs are also
invalidated when their index.html changes. A single-writer S3 lock serializes manual
and CI publishers. An interrupted process that cannot release its lock requires an
operator to confirm no writer remains before removing `writer-lock.json` under the
source prefix; locks are never silently stolen.

Hosted content is retained by checksum with its code revision, exact configuration
and matching immutable source/PDF snapshot. Publication activates a hosted version
only after successful upload. If a subsequent build/upload fails, the runner attempts
to restore the previously successful website/data/PDF version and reports recovery
failures explicitly. This is recovery from mutable static-object publication, not
an atomic multi-object cutover; a failed upload can briefly expose mixed content.

Staging exports have no sitemap and every HTML route, including cards/redirects,
has `noindex, nofollow`. Shared-host root crawler rules are installed once with
`python3 scripts/pipeline/staging_robots.py --apply`, which adds only the staging
path and preserves unrelated rules. That script requires root robots permissions
that are deliberately excluded from the routine CI policy.

The state sometimes returns an explicit `FolderNotFoundException` before publishing
a document. This is recorded as an empty/unpublished folder only when no prior
documents exist; unrelated 404s, missing PDF downloads and disappearance of a
previously published folder remain failures.

## GitHub setup

The workflow `.github/workflows/pipeline-v2.yml` uses this runner. Configure repository
secrets `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (or replace the credential step
with your preferred OIDC role). A reviewable permissions template is in
`infrastructure/staging-policy.json`. This session found no repository secrets and
does not copy workstation credentials into GitHub.

Manual dispatch works without enabling schedules. After manual incremental and
reconciliation dispatches pass, set repository variable `CAPITOL_STAGING_ENABLED=true`
to enable hourly runs during the existing active-hours window plus daily reconciliation
at 06:40 UTC. Concurrency waits for an active publisher instead of canceling it.
The timeout is 45 minutes; reports are retained for 14 days and failures surface in
the job summary/error annotations. GitHub's normal run notifications follow your
account/repository notification preferences.

## Archived manual review recipe

Use [run-local.md](run-local.md) first. The supported default deployment still builds Next; Astro now has a complete local renderer, with all 3,996 HTML routes validated without Next fallback. This guide packages the standalone Astro export for a **dedicated review bucket/prefix** without changing production or the scheduled workflow.

All commands run inside `capitol-tracker-2027/`. These instructions have been checked against the local CLI implementations; no AWS deployment was performed during this continuation.

## What gets deployed

| Layer | Local source | Remote destination under the chosen prefix |
| --- | --- | --- |
| Complete Astro website | `.deploy-stage/mixed-preview/` | HTML, `_astro/`, images, runtime JSON, `committee-bills/`, `calendar-bills/`, `page-bills/`, `report-bills/` and `lookup-data/` |
| Current canonical data release | `.artifacts/current.json` and its release directory | `data/current.json`, `data/releases/<releaseId>/...` |
| Legislative PDFs | `.documents/` | `bill-texts/`, `amendments/`, `fiscal-notes/`, `legal-notes/`, `veto-letters/` |
| Document indexes | Generated from the current canonical release | `document-index.json`, `bills-with-amendments.txt` |

The site and documents have independent manifests, `.deploy-manifest.json` and `.document-deploy-manifest.json`. They share a URL prefix but are managed by separate commands. The site command also uploads the canonical release, so its upload total exceeds the website directory alone.

An “unlisted” public URL can still be accessed by anyone who learns it. S3 website endpoints require public-readable content and support HTTP; a private S3 origin behind CloudFront supports a different access model and HTTPS. Choose the review access you intend; these commands do not change bucket policy or public-access settings. See [AWS website endpoint behavior](https://docs.aws.amazon.com/AmazonS3/latest/userguide/WebsiteEndpoints.html).

## 1. Choose the destination and build prefix

Use a test bucket you control and an isolated prefix. Do not reuse a production prefix for this review.

```sh
export AWS_PROFILE=your-review-profile
export AWS_REGION=us-west-2
export CAPITOL_REVIEW_BUCKET=your-review-bucket
export CAPITOL_REVIEW_PREFIX=capitol-preview-testing
export CAPITOL_BASE_PATH="/$CAPITOL_REVIEW_PREFIX"
unset BASE_PATH CAPITOL_ASSET_PREFIX
```

Replace the example bucket/profile before running any AWS command. The base path is compiled into routes, client fetch URLs and document indexes. Uploading a build made for `/capitol-tracker-2027` under `/capitol-preview-testing` does not rewrite those URLs.

Use a nonempty prefix for these deploy scripts. For root-hosted public URLs, an origin-path configuration would need separate review; the simple recipe here keeps the public URL path and S3 key prefix identical.

Check the selected credentials with a read-only call:

```sh
aws sts get-caller-identity
```

The uploader needs access to read the deployment manifests, upload managed objects and remove objects retired by the previous manifest. Reading an absent manifest must return a recognizable missing-key response; permission/authentication/transport errors abort deployment. CloudFront invalidation additionally requires the relevant distribution permission.

## 2. Prepare and validate locally

This assumes complete local source/PDF snapshots, as described in `run-local.md`:

```sh
npm run pipeline:update:offline
npm run pipeline:validate
npm run pipeline:test
npm test
npm run build:measured
npm run build:astro
npm run astro:parity
npm run test:browser:astro
```

A different prefix can produce a different release ID. The reviewed `pages:parity` fixture belongs to the default-prefix baseline; use current-release renderer parity and full link checking here rather than recapturing that baseline for staging.

Optionally run `npm run serve:astro` and visit `http://127.0.0.1:3001/capitol-preview-testing/` before packaging. Keep the same exported prefix in the server terminal.

## 3. Package the standalone Astro website

```sh
npm run package:preview
```

This rechecks actual Astro output against all Next reference routes, verifies populated card/report content and standalone links/assets, then replaces the ignored `.deploy-stage/mixed-preview/` directory with a copy of **Astro only**. The directory name is retained for command compatibility; it no longer combines renderers. No `_next` assets or reference pages are included, and no upload occurs. `build-astro/` itself is now complete; the packaging command adds the local parity gate before preparing the upload directory.

The PDF archive and document indexes remain separate. Generate the two deployable indexes from the active release after both builds:

```sh
npm run generate-docs
```

## 4. Produce upload plans without AWS writes

```sh
python3 scripts/pipeline/deploy.py \
  --bucket "$CAPITOL_REVIEW_BUCKET" \
  --prefix "$CAPITOL_REVIEW_PREFIX" \
  --site .deploy-stage/mixed-preview \
  --dry-run \
  --manifest-output .artifacts/review-site-manifest.json \
  --report .artifacts/review-deploy-plan.json

python3 scripts/pipeline/deploy_documents.py \
  --bucket "$CAPITOL_REVIEW_BUCKET" \
  --prefix "$CAPITOL_REVIEW_PREFIX" \
  --dry-run \
  --manifest-output .artifacts/review-document-manifest.json
```

Without `--remote-manifest`, dry run assumes an empty destination and reports a first upload. It does **not** read the remote bucket. The document command refuses an empty archive; restore/acquire the PDFs instead of passing `--allow-empty` for a normal review.

For a realistic update plan on a previously deployed review prefix, fetch the existing manifests (read-only), then pass them to the dry runs:

```sh
aws s3 cp \
  "s3://$CAPITOL_REVIEW_BUCKET/$CAPITOL_REVIEW_PREFIX/.deploy-manifest.json" \
  .artifacts/review-remote-site-manifest.json
aws s3 cp \
  "s3://$CAPITOL_REVIEW_BUCKET/$CAPITOL_REVIEW_PREFIX/.document-deploy-manifest.json" \
  .artifacts/review-remote-document-manifest.json

python3 scripts/pipeline/deploy.py \
  --bucket "$CAPITOL_REVIEW_BUCKET" \
  --prefix "$CAPITOL_REVIEW_PREFIX" \
  --site .deploy-stage/mixed-preview \
  --remote-manifest .artifacts/review-remote-site-manifest.json \
  --dry-run \
  --report .artifacts/review-deploy-plan.json

python3 scripts/pipeline/deploy_documents.py \
  --bucket "$CAPITOL_REVIEW_BUCKET" \
  --prefix "$CAPITOL_REVIEW_PREFIX" \
  --remote-manifest .artifacts/review-remote-document-manifest.json \
  --dry-run
```

For a new prefix those manifest downloads will be absent: use the first-upload dry runs instead. For an existing prefix, investigate access errors before proceeding. Inspect changed bytes, changed-file counts and deletions before applying.

## 5. Upload to the chosen review destination

These commands **write AWS objects**. They use the explicit test destination above, not the workflow's production defaults. Upload documents first so document targets exist when the site becomes visible:

```sh
python3 scripts/pipeline/deploy_documents.py \
  --bucket "$CAPITOL_REVIEW_BUCKET" \
  --prefix "$CAPITOL_REVIEW_PREFIX"

python3 scripts/pipeline/deploy.py \
  --bucket "$CAPITOL_REVIEW_BUCKET" \
  --prefix "$CAPITOL_REVIEW_PREFIX" \
  --site .deploy-stage/mixed-preview \
  --report .artifacts/review-deploy-report.json
```

For these real uploads, omit `--remote-manifest`: let each command read the current remote manifest. Files changed since that manifest are uploaded; previously managed files absent locally are removed. Unmanaged objects are not included in the manifest diff. An identical deployment produces zero remote mutations.

If using CloudFront, add the **review distribution's** `--distribution-id YOUR_REVIEW_DISTRIBUTION_ID` to both commands. The scripts request invalidation for changed/deleted HTML, pointers/manifests, text indexes and document-index JSON. They publish their deployment manifest after successful invalidation submission. They do not wait for CloudFront propagation.

## 6. Ensure nested routes resolve

The export uses directory indexes, e.g. `committees/house-judiciary/index.html`. A raw S3 object URL is not a full website preview.

For an S3 website endpoint, configure `index.html` as the index document. S3 applies that index filename to subfolders; use the endpoint shown in the bucket's website configuration, then append `/capitol-preview-testing/`. See [AWS index-document configuration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/IndexDocumentSupport.html).

For CloudFront with a private S3 REST origin, route requests such as `/capitol-preview-testing/committees/house-judiciary/` to the corresponding `index.html` object. CloudFront's default root object alone does not implement all subdirectory indexes. Use a viewer-request rewrite for trailing-slash/extensionless routes; preserve JSON, PDFs, scripts and other explicit filenames. AWS supplies an [index.html rewrite example](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/example_cloudfront_functions_url_rewrite_single_page_apps_section.html). Keep the viewer prefix mapped to the same S3 prefix; avoid an origin path that doubles it.

The deploy commands upload content; they do not configure bucket website hosting, CloudFront origins/functions, DNS, HTTPS or viewer access.

## 7. Review the hosted result

Use the actual bucket website or CloudFront hostname with your configured prefix. Check:

- Astro homepage search, all-bills initial/expanded lists, House/Senate roster controls, and governor status lists.
- All six reports, bill/lawmaker card routes, the archived participation page and error pages from Astro.
- Embedded lawmaker cards using both query and hash modes, plus the copied iframe code. For a review hostname, replace the configured project hostname in the iframe URL while preserving its path/query/hash.
- Calendar entry/inactive-date redirects, month picker, previous/next days, sticky heading, section anchors and deferred calendar lists.
- HB 2 actions/votes, explanations and proposed-amendment dialog.
- Greg Hertz and Terry Nelson lawmaker pages.
- House Judiciary, a Senate committee, an empty committee and a joint committee.
- Generated lookup-data retries and every bill-table category's expansion/collapse and its JSON requests.
- PDF downloads and document-index requests under the test prefix.
- Navigation, fragment links and mobile layout.
- A nonexistent URL returning an error rather than a successful homepage.

Astro pilot pages omit analytics. Existing canonical/social URLs retain the configured project origin for parity; inspect navigation and network requests separately from canonical metadata. `noindex` on pilot pages does not make the entire review site private or prevent every remaining Next page from being indexed. Use actual access controls if that matters for your review.

The automated suite verifies local assets/fallback fonts with external requests blocked. District lookup uses fixed geocoder/district responses in tests; live address lookup remains unverified. Live fonts, analytics, actual CDN routing/cache behavior, upstream acquisition and repeated scheduled updates require hosted validation.

## 8. Repeat, restore local defaults, and rollback limits

After edits, rebuild both renderers, rerun parity/browser checks, repackage, regenerate document indexes, inspect upload plans, then apply to the same review prefix. Repackaging replaces the previous local package; it does not retain remote rollback versions.

To return to the normal local prefix:

```sh
unset CAPITOL_BASE_PATH BASE_PATH CAPITOL_ASSET_PREFIX
npm run pipeline:update:offline
npm run build:measured
npm run build:astro
npm run astro:parity
```

Do not run `build-and-deploy.sh` merely to preview Astro: it remains the default Next deployment path and can target configured AWS destinations. The scheduled pipeline has not switched renderers.

`pipeline:rollback` changes only the local canonical pointer. Remote deployment currently replaces mutable site objects and deletes retired managed files; it is **not an atomic site cutover or a remote rollback mechanism**. Preserve a matching prior code/data/site/document snapshot yourself if you need to redeploy it to this review prefix. Production cutover, rollback design, repeated staging updates and legacy retirement remain separate unfinished gates.
