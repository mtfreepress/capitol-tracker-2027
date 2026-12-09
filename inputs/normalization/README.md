# Normalization inputs

These dictionaries were extracted from the legacy Python transformer without changing their values. They are now owned inputs used by `packages/data/rules.py`, independent of the archived adapter code.

- `actions.json` maps state action descriptions to workflow flags.
- `bill-statuses.json` maps state bill statuses to UI status fields.
- `lawmaker-names.json` preserves known historical spelling/name aliases.
- Manual signing/veto lists and lawmaker replacement notes are session-specific; their paths are selected through `config/session.json` under `inputFiles`. Review or replace these when changing source sessions.

The extraction intentionally excludes executable legacy bill-type rules. Current bill progression uses `inputs/procedure/bill-types.json`.

The current API separates `billStatusCode.name` from an action's `result`.
`packages/data/source_status.py` translates these pairs before looking up action
flags, and prefers the action's own `billProgressCategory` to the status-code
default (which can name the wrong chamber). Unknown required results and unknown
categories stop the normalization preflight. Archived complete descriptions remain
supported. Reconsideration preserves the general wording because the new API no
longer specifies the destination reading; a failed motion to take a bill from
committee does not mark it advanced.

Translation uses the current API result literally. The current state website/API
is authoritative; the frozen 2025 tracker is a historical comparison, not an
acceptance oracle for fresh data. On December 7 the user confirmed HB 10 displays
both a positive committee executive action and a subsequent negative amended
committee report, followed later by concurrence before enrolling. Preserve these
as distinct events. HB 176 ultimately died in process after a failed reconsideration;
an earlier concurrence result does not determine the final bill status.

The November session-2 snapshot differs from archived wording for 273 amended
committee reports and 14 third-reading concurrence actions. These differences
alone are not normalization failures and must not be "corrected" to match the
archive. Check final status and progression against the full current action history.
