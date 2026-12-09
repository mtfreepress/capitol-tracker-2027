# Shared canonical objects

A release is a complete table of contents. Its JSON/text files are stored separately
by SHA-256 of their exact bytes. If HB 10 changes but HB 11 does not, the next manifest
points to a new HB 10 object and reuses the existing HB 11 object. All logical files
still appear in the manifest. Even two logical files in one release share an object
when their bytes and file type match.

Local normalization, validation and Astro reads continue using
`.artifacts/releases/<releaseId>/data/...`. Publication adds references; it does not
change the entity schema or require browser joins. PDFs retain their independent
upload pipeline, and generated HTML/compact browser projections retain their own
content-based deployment checks.

## Public storage contract (version 2)

1. Fetch `data/current.json`. Its existing `releaseId`, `generatedAt` and
   `schemaVersion` fields remain. `storageVersion: 2` identifies the new physical
   layout; `manifest` is `manifests/<manifestSha256>.json`, relative to the pointer URL.
2. Fetch that manifest and verify its SHA-256 against `manifestSha256`. It retains
   the release metadata/counts and logical `files` mapping.
3. Each logical entry retains `sha256` and `bytes`, with an `object` reference such
   as `../objects/<sha256>.json`, relative to the **manifest URL**. Text indexes use
   `.txt` to preserve content type. Verify the downloaded object's checksum and size.

The manifest address also depends on its bytes. This avoids replacing a legacy
immutable manifest when deploying the same logical release with a different storage
layout. Entity `schemaVersion` remains `1.0.0`; storage and entity versions are separate.
Consumers must follow the pointer/manifest references instead of constructing
`data/releases/<id>/...` URLs for new releases.

The deployer verifies local checksums, uploads objects/assets, then manifests, then
HTML, and finally `data/current.json`. Objects/manifests have one-year immutable
caching; the pointer revalidates. Reports include uploaded/reused object counts and
bytes. Private `.artifacts/publication/` contains only pointer/manifest metadata and
an exact local-preview route index; no duplicate entity bodies are created there.

The first migration uploads the shared object set once. Subsequent releases upload
only previously unpublished changed bytes plus a manifest/pointer. A fully unchanged
run uploads none of these. A small change may also affect related generated views
and HTML; this does not make the whole pipeline incremental or atomic.

## Validation, recovery and retention

Hosted snapshots retain the exact public graph and matching source/PDF/config/code
version. Recovery uses `--published-snapshot --force` to restore those exact paths
and bytes, supporting both legacy flat releases and version 2. Forced restoration
rewrites mutable files even if a partial failed upload left stale deployment hashes,
while preserving the inventory of retained immutable objects.

Old objects, manifests and legacy release directories are retained even if a caller
omits `--retain-removed`. Open pages and rollback versions can still reference them.
No automatic remote garbage collection is introduced. A future retention policy
must retain objects reachable from all supported manifests/recovery versions before
removing anything.

For a downloaded public `data/` directory:

```sh
python3 -m packages.data.publication validate --data /tmp/download/data
python3 -m packages.data.publication materialize --data /tmp/download/data --output /tmp/restored-artifacts
python3 -m packages.data.validate --artifacts /tmp/restored-artifacts
```

The first command checks the transport graph, paths, checksums and lengths. The
second reconstructs the existing local release layout in a new directory. The third
checks the entity/relationship contracts. Both public layouts are supported.

## Reproduce the full-session comparison

With the archived 2025 release selected in the supplied artifacts directory:

```sh
python3 scripts/pipeline/benchmark_publication.py --artifacts .artifacts --report /tmp/publication-benchmark.json
```

This changes only a header timestamp in temporary files, computes a genuine new
release identity, compares the old/new upload layouts, reconstructs the public graph
and runs domain validation. It neither deploys nor changes archived entity bytes.
