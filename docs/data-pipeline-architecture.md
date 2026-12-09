# Data pipeline architecture and API audit

Reviewed December 9, 2026 against all four supplied Swagger exports in
[state-api-documentation](../state-api-documentation). Measured evidence is in
[api-efficiency-verification.json](api-efficiency-verification.json).

## Current architecture

```mermaid
flowchart TD
    S3[Saved source and PDF snapshot in S3] --> A[Acquire official session data]
    API[Four state API services and committee website directory] --> A
    A --> R[Raw responses and per-bill source files]
    R --> E[Validate and index internal entities and relationships]
    E --> N[Generate and validate UI projections]
    I[2026 SOS canvass, editorial inputs and manual overrides] --> N
    N --> C[Immutable canonical JSON release]
    C --> O[Shared public JSON objects and release manifest]
    O --> W
    C --> V[Compact page and lookup data]
    V --> B[Astro static build and checks]
    B --> W[Changed site files to S3 and CloudFront]
    A --> P[Separate PDF archive and indexes]
    P --> U[Changed PDFs to S3 and CloudFront]
    R --> H[Retain complete source snapshot]
```

One repository owns every stage. The unified runner selects the 2027 profile in an
isolated workspace, restores complete saved sources/PDFs on hosted runs, refreshes
session inputs, and runs acquisition and normalization. Manual additions and editorial
inputs stay separate from refreshable state data. Local runs can use the same saved
workspace sources without making AWS writes.

The source layer contains raw HTTP objects/indexes, the complete bill-search response
including unnumbered drafts, split numbered bill records, vote/action/hearing streams,
roster/committee/reference sources, and document metadata. The new bulk adapters still
write the same per-bill streams, keeping downstream normalization compatible.

Generated actions, bills, committees, lawmakers, calendar and page models become a
validated release under `.artifacts/releases/<releaseId>`. The UI reads this release;
it does not fetch the state API at request time. Compact projections support search,
large tables and deferred action lists. Astro produces static HTML and assets.

PDFs remain outside the site build. They upload independently before publication of
site HTML, using content checksums. Unchanged site files also skip upload. Publication
uploads dependencies before HTML/current pointers, invalidates affected CDN paths,
and retains matching source, site/data, document and code/config versions for recovery.
S3 writer locks serialize hosted publishers. Publication remains a recoverable multi-file
update, not an atomic whole-site swap.

## Verified API changes

| Area | Previous calls | Current calls | Reason |
| --- | --- | --- | --- |
| Bills | One complete scoped search with deprecated `includeCounts=true` | Same complete search, without the unused deprecated count option | Keep drafts and full history; avoid unused aggregation |
| Floor votes | One request per bill | `votes/search` in bounded bill-ID batches, with all pages read | Preserve roll-call details with fewer round trips |
| Committee actions | One request per bill | `executiveActions/search` in bounded bill-ID/session batches | Uses the supported search, not deprecated session-wide action endpoint |
| Hearings | One request per bill | One complete session hearing feed, partitioned locally | Includes schedule changes independently of bill-status changes |
| Document metadata | Five calls per bill | Four calls per bill | Legal and veto records share the same `getBillOther` response |
| PDF content | POST for temporary URL, then GET that URL | One GET to documented `getContent` | Identical bytes verified for all five supported document kinds |
| Document connections | Separate urllib requests | Bounded aiohttp connection pool, same concurrency cap | Reuses TLS connections; handles retries and rate-limit delay |
| Requester references | Repeated current-legislature committee request | Reuse already acquired official committee source | Preserve older requester references without the duplicate call |
| HTTP cache persistence | Every historical response blob traveled with latest snapshot | Keep current indexed blobs; prune superseded blobs locally | Prevent accumulating old full-session responses in every restore |

Bulk pagination validates page numbers, sizes, total counts, unique record IDs,
requested bill IDs, source sessions and ballot-detail fields. On these live APIs,
`offset=1` means **page 1**, not row 1. The executive-action search caps pages at 150.
A truncated or changing paginated result stops acquisition before replacing per-bill
streams. Old bulk-query index keys are retired after successful acquisition so their
blobs can also be pruned. Remote historical snapshots are not deleted by this cleanup.

Document metadata changes now invalidate a cached PDF even if its ID/filename remain
the same. Unchanged metadata/IDs reuse the local PDF; strict nightly reconciliation
still re-downloads content, catching replacements that failed to update metadata.
Unpublished-folder handling is preserved, including failure if a previously published
folder disappears. Failed downloads do not replace working PDF bytes or metadata.

The historical per-bill CLI remains available for diagnosis. Normal automated 2027
runs use bulk acquisition in both incremental and reconciliation modes. Reports expose
`voteReview`, `cacheReview`, source request/byte counts and individual phase timings.

## Measurements and limits

A controlled comparison used the **same 161 numbered bills and existing PDF cache**:

| Acquisition work only | Before | After |
| --- | ---: | ---: |
| HTTP requests | 1,288 | 649 |
| Vote/action/hearing phase | 9.97 seconds | 0.67 seconds |
| Document phase | 23.86 seconds | 10.14 seconds |
| Combined acquisition phases | 33.83 seconds | 10.81 seconds |
| PDFs downloaded | 0 | 0 |

That is 49.6% fewer requests and about 68% less time for these phases. Per-bill vote,
action, hearing and selected document metadata files matched, as did every acquired
PDF's checksum. Preseason streams contain no votes/hearings, so additional nonempty
2025 HB 1/HB 10/HB 176 tests forced multiple pages and verified both raw records and
normalized actions/votes. Direct downloads matched the old temporary-URL method for
bill text, amendments, fiscal notes, legal notes and veto letters.

A full optimized live local run completed in 40.7 seconds: 660 HTTP requests, no stale
fallbacks, and 678 built HTML pages/1,970 internal URL checks without errors. It pruned
61.9 MB of superseded HTTP blobs from the restored working cache. This was a local
acquire/build run, not an AWS deployment benchmark. Full-session volume will differ.

The session-list alternatives were also tested. The bills GET returned the same
3,061-record scope including drafts; the roster GET returned 150 members with the
same required fields. Neither offered a demonstrated request-count advantage over
the existing single scoped searches; the searches retain explicit completeness checks.
No separate ballot/member-detail calls were added because vote/action responses already
contain the required roll-call data.

The hosted staging smoke test subsequently passed in 85.0 seconds with 688 source
requests, 13.4 MB of site/data changes and 4.94 MB of document/index changes (new
bills were acquired from the older hosted snapshot). All 54 desktop/mobile checks
passed. The newly persisted source/PDF snapshot restored and checksum-verified all
1,795 files, with no superseded HTTP blobs left in its cache. Production was not deployed.

The Swagger deprecation of `Vote.billStatus` is also accommodated: normalization can
join the modern `BillStatus.vote.id` relationship when the older backlink is absent.
A regression test covers this without adding any extra API calls.

The current bill response is still a single complete search with a large limit and
an explicit total-count completeness check; a server cap/truncated response fails
validation. No reliable general "modified since" feed is documented. Latest-status
date filters cannot detect every document, schedule or historical correction.
Accordingly, unchanged bill JSON is **not** used as permission to skip all related
sources. Nightly reconciliation stays in place.

Observed source cache records carry no ETag or Last-Modified validators. The HTTP
cache provides persistence, provenance/retry support and content deduplication, but
cannot currently turn normal polls into 304s or eliminate the upstream full bill list.

The roster search already returns the documented city and phone fields, but they are
null for all 150 current legislators. Per-legislator lookups would add requests without
a demonstrated source-data gain; the adapter will populate these fields when supplied.

The documents `/search` endpoint is limited to 500 committee-document results and
is not a replacement bill-document inventory. `findByParameters` exposes a string
body and a template ID without defining the query format or template mapping. It
needs a supported example/contract before safely replacing complete per-bill metadata
reads. Inferring a bulk document query from that incomplete schema could miss records.

The exports identify `api-public.legmt.gov`; the existing `api.legmt.gov` production
alias is working, including the newly audited routes. Direct-content tests verified
identical PDF bytes on both. This audit does not introduce an unrelated host migration.
The WordPress committee directory and browser district/geocoder services are outside
these Swagger exports. The directory supplies website links; browser lookup runs
only on a user's address search, not during acquisition. Legacy comparison scripts
are outside the normal runtime path.

## Next data-model improvements, in priority order

1. **Share immutable canonical entity objects across releases — implemented.** Public
   JSON/text bodies now live at `data/objects/<sha256>.<extension>`, and complete
   manifests live at `data/manifests/<sha256>.json`. `data/current.json` selects the
   release. Local build/validation files keep their existing layout. A controlled
   header-only change against the complete 2025 archive reduced canonical uploads
   from 94,424,388 bytes to 440,562 bytes (99.53%): one 43-byte object, one manifest
   and one pointer. This excludes changed HTML, acquisition and PDFs. See
   [the publication contract](canonical-publication.md) and
   [reproducible measurements](canonical-publication-verification.json).
2. **Store relationships by IDs, materialize small UI views — implemented.** A
   private build-time SQLite repository separates bills/drafts/statuses, votes,
   ballots, legislators, committees/memberships, hearings and document metadata.
   Generators resolve source views through it and preserve the existing UI output.
   All 14,076 historical source views and 1,759 generated action files round-trip
   exactly. Source identities are scoped by session and kind; partial/full records
   remain explicit views of the same identity. This adds indexed local storage and
   generation work; it is not yet a runtime speed improvement. See
   [the model and measurements](internal-relationships.md).
3. **Use stable source identities.** Internal source records now use session/kind/official IDs. Migrate public
   actions to source status/hearing/vote IDs in a separately reviewed contract change. HB numbers/slugs remain display/routing
   fields. Current sequential normalized action IDs can change if an older event is
   inserted; stable IDs would improve change detection and reproducibility.
4. **Add dependency-aware generation when measurements justify it.** Fingerprint a bill's
   raw record, votes, hearings, documents, rules and overrides. Recompute that bill and
   affected lawmaker/committee/calendar projections when dependencies change. Today,
   normalization is only a small portion of runtime and Astro/checks take roughly five
   seconds, so changing the renderer is lower priority than acquisition/storage work.
5. **Remove redundant raw/canonical copies and bound retention deliberately.** The raw
   bill response is stored as HTTP wire JSON, canonical aggregate JSON and split bill
   files. A per-record content-addressed index plus a deterministically compressed raw
   response archive could reduce duplication. Separate working-cache cleanup from an
   agreed retention policy for remote source/hosted snapshots and local test workspaces.
   The present change prunes only superseded local HTTP blobs, preserving history.

A hosted database is not required for these improvements. Content-addressed JSON and
indexed build-time relationships fit the existing S3/static frontend. An internal
SQLite cache could be evaluated if full-session roll-call joins become a measured
bottleneck; it should not become a new public runtime dependency without evidence.
