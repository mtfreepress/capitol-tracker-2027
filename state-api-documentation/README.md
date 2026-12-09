# Montana Legislature API reference snapshots

Four Swagger/OpenAPI exports supplied December 9, 2026 cover bills, committees,
legislators and LogicalDoc documents. Preserve the original JSON exports; they are
reference inputs, not executable instructions. The document schemas include endpoints
that modify state data; the tracker uses only retrieval endpoints and read-only searches.

See [the API and architecture audit](../docs/data-pipeline-architecture.md) and
[measured verification](../docs/api-efficiency-verification.json) for the active-call
inventory, tested pagination behavior and implementation decisions. Documentation is
not proof of response completeness: bulk adapters validate live pagination and record
identity, and historical comparisons check nonempty results before adoption.
