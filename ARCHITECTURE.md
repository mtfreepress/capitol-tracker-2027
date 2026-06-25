# Capitol Tracker architecture

The repository is being migrated from a coupled two-repository build into three
explicit layers. The existing React pages remain the compatibility UI during
parallel validation.

## Layers

- `packages/interface` owns communication with Montana Legislature systems.
  `HttpArtifactCache` stores source responses by SHA-256 and uses conditional
  requests when the source exposes `ETag` or `Last-Modified`.
- `packages/data` owns canonical validation and read-model generation. It emits
  immutable releases under `.artifacts/releases/<release-id>/`.
- `src` is the UI. It must consume generated read models or compact build-time
  indexes rather than raw state API responses.
- `packages/contracts` owns the versioned boundary between data and UI.

The `legacy` directories contain the proven 2025 adapters copied into the
monorepo without their generated data. They are compatibility references while
endpoint-specific adapters move onto the cache and contract APIs.

## Release publishing

A release is complete only when all files have been generated and validated.
Its ID is derived from sorted file paths and content hashes, so identical input
produces the same release ID. `current.json` is the sole mutable data pointer.

The deploy script compares SHA-256 manifests rather than timestamps. It uploads
only changed files, gives immutable assets a one-year cache lifetime, removes
obsolete generated routes, and invalidates only mutable HTML/manifest paths.

## Pipeline

`pipeline-v2.yml` deploys to the staging prefix
`capitol-tracker-2027-next`. Production remains on the inherited workflow until
staging parity has been observed across repeated scheduled runs.

Local verification:

```bash
npm run pipeline:update
npm run dev
```

To prepare and validate the data already checked out without contacting the
remote source:

```bash
npm run pipeline:update:offline
```

The individual pipeline phases remain available for debugging:

```bash
npm run pipeline:release
npm run pipeline:validate
npm run pipeline:parity
npm run pipeline:test
npm run build
python3 scripts/pipeline/deploy.py --bucket placeholder --dry-run
```

## Cutover

1. Confirm staging routes and document links match production.
2. Compare release counts and representative bill status/progress values.
3. Record build duration, changed file count, and uploaded bytes for several
   active-session updates.
4. Change `CAPITOL_DEPLOY_PREFIX` to `capitol-tracker-2027`.
5. Disable the inherited scheduled UI workflow, retaining its last S3 release
   for rollback.
