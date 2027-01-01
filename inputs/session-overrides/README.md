# Session input additions

## Filling in missing cities and phones

Open [session-3-contacts.csv](session-3-contacts.csv) in a spreadsheet or text editor.
The first four columns identify the lawmaker and show gaps as of December 28.
Enter verified public contact details in **city** and **phone**. Leave unknown
values blank. Use a ten-digit number such as `406-555-0123`. Save as UTF-8 CSV
with the same header and run `npm run local:build` followed by `npm run dev`.

The tracker matches by state ID and checks the district. Name and missing
are reference columns. To add another lawmaker, append a row with their
`sourceId`, name and district (for example `HD 1`) from the generated roster.
The missing column is a snapshot and does not control which values are used.
Refreshes leave this file intact. Clear a cell to remove a manual addition.

Each field uses the session roster first, then the official profile, then
this CSV. To correct or suppress a value even when the state supplies it,
use the JSON overrides below. A JSON `null` suppresses a value.

## Explicit overrides

`npm run pipeline:session-inputs -- --session-id 3 --fetch` automatically loads
`session-3.json` here. Use `--overrides FILE` to select another file. Both saved
JSON imports and live refreshes apply the same overrides after source validation.

Keys are **state IDs**, not names or WordPress IDs. The generated roster includes
`sourceId`; the committee CSV includes `sourceId`. The report names conflicting
leaders and lists the IDs with missing fields.

Example syntax (the IDs/values below are illustrative, not current corrections):

```json
{
  "lawmakers": {
    "8": {
      "locale": "Example city",
      "phone": "406-555-0100",
      "image_path": "portraits/2027/example.jpg"
    }
  },
  "committees": {
    "79": {
      "type": "fiscal"
    }
  }
}
```

Allowed lawmaker fields: `name`, `locale`, `phone`, `email`, `image_path`, `note`,
and `position`. A `position` override uses the API enum, such as `MAJORITY_LEADER`,
or `null` to clear a stale position. Multiple majority/minority whips are allowed;
duplicate singular positions such as majority leader are reported and withheld
from generated titles until the source or an explicit override resolves them.
Existing lawmaker page annotations still take precedence over imported leadership
titles in the renderer.

Allowed committee fields: `committeeKey`, `displayName`, `usualDays`, `usualTime`,
`room`, and `type`. The state's standing/nonstanding type is separate from the
tracker's editorial `policy`, `fiscal` or `fiscal-sub` classification. Those
classifications stay blank until supplied; the report lists them for review.
Changing a committee key updates its generated memberships too.

Unknown IDs and fields fail validation. Source session, chamber, district and
membership IDs cannot be overridden here. Images are referenced, not downloaded;
confirm that an image asset exists before publishing. Generated input bundles are
replaced on refresh, so keep this file outside the selected output directory.
