# Using the 2027 roster

The tracker posts `{"sessionIds":[3]}` to
`https://api.legmt.gov/legislators/v1/legislators/search?limit=2000`.
It validates session membership, combines committee assignments and applies
name rules and editorial overrides before generating the public index.

## Missing contact information

Use the [contact CSV](../inputs/session-overrides/session-3-contacts.csv) for
cities and phone numbers missing from both state sources.
See [editing instructions](../inputs/session-overrides/README.md).

## Transcription

Use [the standalone Python reader](../scripts/pipeline/lawmaker_names.py)
from a backend service. It uses only the standard library. From this repo run

```sh
python3 scripts/pipeline/lawmaker_names.py --base https://projects.montanafreepress.org/capitol-tracker-2027-next
```

The result is a JSON array of unique active display names. Add
`--chamber senate` or `--chamber house` to narrow the vocabulary.
Use the names as spelling hints and preserve punctuation. Avoid automatic
surname substitutions because different people can share a surname.

For more context, import `load_index(base)` to get rows including `key`,
`name`, `lastName`, `title`, `district`, `chamber`, `party` and `isActive`.
The key is a tracker URL slug and may change after a spelling correction.
For committee hearings use the committee membership to prioritize speakers
while keeping other names available for visiting sponsors.

The reader fetches `data/current.json`, resolves its manifest relative to
that pointer, and resolves `files["data/indexes/lawmakers.json"].object`
relative to the manifest. It verifies both checksums. Cache by `releaseId`,
refresh once per transcription batch, and retain the last successful list if
a refresh fails. The published roster changes only on deployment. Switch the
base to the approved production URL after launch.

For unpublished builds use `--index PATH` pointing to
`<workspace>/.artifacts/releases/<releaseId>/data/indexes/lawmakers.json`.
Find `workspace` and `build.releaseId` in `.artifacts/runner-report.json`.

## Refreshing official portraits and contacts

With dependencies installed and the Python environment active, run

```sh
npm run pipeline:session-inputs -- --session-id 3 --fetch
node scripts/pipeline/import-portraits.mjs
npm run local:refresh
```

The importer joins [state profiles](https://www.legmt.gov/wp-json/legmt/v1/people/legislators)
by `lawsId` to the session roster's `id`, checking both names. It downloads
the state's selected photo, which may be from an earlier term. It checks
image decoding before writing files. Review and commit
`inputs/sessions/2027/portraits.json` and `public/images/portraits/2027/`
together. Regular builds reuse those assets. An unmatched new member gets
the placeholder until the next import. Profile cities and phone numbers fill gaps in the session roster.
Manual `locale`, `phone` and `image_path` overrides take precedence.
The importer excludes street addresses. Pages omit missing cities and
show available numbers as tap-to-call links below email.
