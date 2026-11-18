# Normalization inputs

These dictionaries were extracted from the legacy Python transformer without changing their values. They are now owned inputs used by `packages/data/rules.py`, independent of the archived adapter code.

- `actions.json` maps state action descriptions to workflow flags.
- `bill-statuses.json` maps state bill statuses to UI status fields.
- `lawmaker-names.json` preserves known historical spelling/name aliases.
- Manual signing/veto lists and lawmaker replacement notes are session-specific; their paths are selected through `config/session.json` under `inputFiles`. Review or replace these when changing source sessions.

The extraction intentionally excludes executable legacy bill-type rules. Current bill progression uses `inputs/procedure/bill-types.json`.
