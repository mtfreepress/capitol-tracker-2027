# Session input additions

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
