# Capitol Tracker agent • Export dated legislative reference data

Work in [mtfreepress/capitol-tracker-2027](https://github.com/mtfreepress/capitol-tracker-2027/tree/deployment-preparation) on deployment-preparation. Inspected at 506cc2a. Check current diff, instructions and source contracts before editing. Preserve unrelated work. Deliver a tested local export and staging integration code. Do not deploy, change production schedules or expose transcripts.

## What already works

The Python pipeline supplies most of F1. Start with packages/interface/session_inputs.py, people.py and the session configuration. It searches legislators by session, loads standing committees by session, nonstanding committees by legislature, committee types and the WordPress directory. Generated legislator-roster.json has sourceId. committee-assignments.csv has committee, lawmaker, role and legislatorId. CH, VC and ME map to chair, vice-chair and member. Existing validation assumes current assignments and rejects duplicate people on one committee. Keep that protection for current site outputs. The generated roster marks active true and the assignment CSV omits intervals. Neither is sufficient for historical work.

packages/data/generated_lawmakers.py derives lawmaker_key from name and groups sponsored bills by name. packages/data/generated_bills.py resolves sponsorId. Join the new export from source IDs before presentation transforms. Preserve existing site outputs and editorial overrides. Derive the profile key from the same effective display name as Astro and verify it against generated routes. Emit null for unresolvable or colliding profiles, especially on historical replacements. Never manufacture a 2025 link using the 2027 siteYear.

## CT1 • Verify source coverage and record a mapping

Inspect state-api-documentation/{legislators,committees,bills}-api-docs.json together with actual cached responses. Record request, field path, scope, join, null rate and discrepancies in a short audit. If caches are absent, support supplied fixture directories and document the exact read-only acquisition command. Distinguish documented fields from observed data.

| Source | Required handling |
| --- | --- |
| Legislator | id, displayName, first/middle/last, prefix/suffix, chamber, district.number, position, startDate/endDate, sessionMemberships[].session. Preserve official and approved alternate spellings. SessionMembership itself supplies session, not personal service dates. Check what position actually means before using it. |
| StandingCommittee and Membership | Use committee id, committeeDetails.committeeCode, membership id, legislatorId, type.code and dates. The checked-in StandingCommittee schema lists staffMemberships but omits the memberships array expected by session_inputs.py. Test actual output and completeness. Missing is different from empty. |
| Missing assignments | If needed use /committees/v1/memberships/findByLegislatorIdAndSessionIdOrLegislatureId with legislatorId and the applicable scope. Cache and deduplicate, measure request count. For nonstanding committees also check /committees/v1/memberships/findByNonStandingCommitteeId. Preserve kind and legislature. Do not turn Committee of the Whole into a standing committee. |
| Staff | Prefer embedded staffMemberships. Otherwise check /committees/v1/staffMemberships/findByStandingCommitteeId and findByNonStandingCommitteeId. Join staffId to StaffMember.id via POST /legislators/v1/staffMembers/search using staffMemberIds and verified pagination. Preserve staffMembershipType.code, dates, title and name. Test whether clerks and attorneys are actually covered. |
| Bill | Inspect existing raw bill acquisition for id, sessionId, billType, billNumber, sponsorId, carrierId and drafterStaffMemberId. Verify reference namespaces. Preserve sponsor versus carrier even if identical. A drafter is not evidence of attendance. Cosponsors are optional via BillCosponsor.cosponsorId if available in existing bulk data. Avoid per-bill calls for optional fields. |
| External people | ExternalMembership.externalPersonId is not proof of lobbying. No lobbyist registry established by these schemas. Defer registry work. |

## CT2 • Build a repeatable export

1. Add a pure Python builder under packages/data and put new acquisition in packages/interface using existing cache, source inventory and validation paths. Read the same successful source generation as the site. Keep a source-to-output audit and omit contact details, addresses, employee identifiers, raw payloads and editorial notes from exports.
2. Offer a documented local command for each config, cached-only mode, explicit output directory and as-of date for tests. Use config/session-2025.json for 2025 and config/session-2027.json for 2027 after verifying values. Support historical export independently of current-site validation. Record genuine vacancies, replacement terms and separate memberships. Never erase a prior assignment on refresh. Keep dated source observations and report unknown start/end semantics. Do not manufacture a January roster from a final session list.
3. Generate a diff with additions, losses, changed districts, roles, membership intervals, unresolved references, duplicate leadership, unexpected codes and staff coverage. Respect inputs/session-overrides/session-3.json within its supported fields. Keep corrections with source, reason and date. Suppress conflicting positions. Quarantine broken optional rows and report partial coverage. Reject truncated core sources, wrong scopes, missing pages or unexplained mass loss before promotion. A failed optional export must not break a valid public site build.
4. Integrate after validated normalization into the pipeline's existing staging artifact flow. Prefer a separate prefix outside Astro public assets, with existing service access or private file transfer. Upload immutable objects first, verify reads, then publish the manifest last under a single writer. Prevent out-of-order rollback. Retain pinned objects across site cleanup and rollback. Implement a tested previous-manifest restore. Use short revalidation for latest and immutable caching for digest paths. Do not add a standing web application for this.
5. Produce the January 10, 2025 House Judiciary meeting 97 reference slice and HB 121 numeric bill crosswalk where evidence permits. Include all session legislators for outside presenters. Report date coverage and actual sponsor from source. Never encode the illustrative examples as facts.

## CT3 • Acceptance and handoff

- Run repository Python tests for session inputs, normalization and publication plus new contract tests. Run npm run local:build with prepared inputs. Report exact commands and dependency gaps. Prove unchanged public outputs and no network in cached mode.
- Test identical second build, same-person rename, duplicate surname, vacant seat then replacement, repeated disjoint terms, multiple vice chairs, conflicting leadership, missing membership array, overlapping IDs across namespaces, partial staff, wrong session, late carrier, missing bill, rollback and interrupted upload. Verify no personal contact fields leak. Compare source counts and spot-check official records by ID.
- Deliver the fixture, schema, commands, audit, staging path/config and change report. Hand the other agent a pinned 2025 pair and the 2027 sample if available. Do not block either team's fixture work on upstream cleanup.
- F6 is a separate private integration test. The transcript service serves the dictionary. Only an authenticated server-side consumer may read it. Never put its bearer token or responses in Astro builds, public JSON, client scripts or shared caches. Resolve verified legislator IDs against the matching session profile key. Missing links leave plain text. Do not implement public rendering in this change.

## Owner exceptions

handoff.md reports duplicate House speaker and House/Senate majority-leader roles in the latest data reviewed there. Recheck fresh data and send only unresolved cases with source rows to the editor. Also escalate uncertain replacement dates, unmatched committee codes that affect real hearings, absent staff categories and conflicting sponsor/carrier relationships. A normal source refresh needs no manual reentry.

## Shared contract • proposed v1

Tracker owns official reference data and profile routing. The transcript service owns private evidence, decisions and transcript responses. Each can run while the other is offline. No shared writable database, public transcript endpoint or per-turn network calls. These are new artifacts. Both agents should use the following identical synthetic fixture for initial integration. All identifiers and names here are invented.

Serve or mirror `reference/v1/sessions/{session_id}/latest.json` under a configurable base. A local directory with the same layout must work first. Example manifest follows. Digests below cover the canonicalized example objects.

```json
{
  "schema_version": 1, "session_id": 3, "session_ordinal": 20271,
  "legislature_id": 3, "legislature_ordinal": 70,
  "checked_at": "2027-01-12T16:00:00Z",
  "roster": {"sha256":"761d8e68ce2d5871527729d65e472cb9d25771060f5422fa36af8fa2e67313bc", "observed_at":"2027-01-12T15:55:00Z"},
  "bills": {"sha256":"917bd15b4d8f04adb566574c3499e728b8cbe6f0d870455f9aa5df08ec762c99", "observed_at":"2027-01-12T15:58:00Z"}
}
```

Fetch siblings `roster/{R}.json` and `bills/{B}.json`. Hash exact uncompressed UTF-8 file bytes. Producer uses stable row order, sorted object keys, compact JSON, no trailing newline. Keep observation times out of content hashes. Refresh checked_at with successful source checks, even for unchanged content. Preserve true per-source observation times on cache reuse. Client stores manifest and both digests with every run.

Roster example

```json
{
  "schema_version":1,"session_id":3,"legislature_id":3,
  "legislators":[{"id":101,"name":"Alex Example","aliases":["A. Example"],"profile_key":"alex-example","terms":[{"chamber":"H","district":39,"position":null,"start":"2027-01-04","end":null,"basis":"effective"}]}],
  "committees":[{"kind":"standing","id":41,"code":"H-TEST","name":"House Test","chamber":"H"}],
  "memberships":[{"id":71,"kind":"standing","committee_id":41,"legislator_id":101,"role_code":"VC","start":null,"end":null,"basis":"observed"}],
  "staff":[{"id":101,"name":"Taylor Example","title":"Analyst","start":null,"end":null,"basis":"observed"}],
  "staff_memberships":[{"id":81,"kind":"standing","committee_id":41,"staff_id":101,"role_code":null,"start":null,"end":null,"basis":"observed"}],
  "coverage":{"standing":"complete","nonstanding":"unavailable","staff":"partial","leadership":"partial"}
}
```

Bills example

```json
{
  "schema_version":1,"session_id":3,
  "bills":[{"id":901,"type":"HB","number":12,"sponsor_id":101,"carrier_id":null,"cosponsor_ids":null}]
}
```

- IDs are positive, safe JSON integers scoped by source entity and session or legislature. Never equate a staff ID to a legislator ID. Committee identity includes kind (standing or nonstanding). Codes, names, district numbers and profile keys are lookup aids. H/S denote chambers, null means unknown or joint on committees. Profile keys, positions, role codes, bill numbers and person references may be null. Empty cosponsor list means known empty, null means unavailable. Coverage values are complete, partial or unavailable. Coverage describes source enumeration only.
- Use Montana civil dates and [start, end) after confirming upstream semantics. Preserve raw values privately. Use basis effective only for documented bounds, null for open bounds. If semantics or dates are missing, use observed with null bounds and retain source observations. Never backdate a snapshot or infer continuous service from current status. Missing history weakens context. Overlaps with competing people remain unresolved.
- Reject wrong scope, unsupported major versions, unsafe IDs, duplicate keys, invalid ranges, dangling non-null references and mismatched hashes. Allow additive fields. Store immutable validated pairs and promote by a single pointer swap. Retry transient errors with bounded backoff. Keep the prior valid pair on failure. Surface last success, age per source, coverage, stale state and error. No cross-session fallback.
- During session, check one small manifest on a configurable 20-minute cadence, conditional GET if available. Fetch changed objects only. At least daily revalidate the roster source if no fresher upstream run exists. On a missing bill queue one coalesced background refresh, never block the transcript read. Flag roster older than 24 hours or bills older than two refresh cycles during active processing. Skip stale sponsor boosts, downgrade stale role evidence, keep anonymous transcripts available. Historical runs pin explicit snapshots and do not chase latest.
- For 2025 use session 2, ordinal 20251, legislature ordinal 69. Derive legislature ID from source metadata. For 2027 use session 3, ordinal 20271, legislature ID 3, ordinal 70. A null-session interim event requires an explicit matching legislature and nonstanding membership. Never substitute the current session by date alone.
- Tracker supplies a JSON Schema, fixture bytes, resolved manifest and invalid cases for both repos. Transcription runs the same fixtures offline. First integration test uses files. HTTP is just transport. No dependency on a live deployment.

