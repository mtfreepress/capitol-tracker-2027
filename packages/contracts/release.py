from __future__ import annotations

SCHEMA_VERSION = "1.0.0"

REQUIRED_RELEASE_KEYS = {
    "schemaVersion",
    "releaseId",
    "generatedAt",
    "files",
    "counts",
}

REQUIRED_BILL_KEYS = {
    "key",
    "identifier",
    "title",
    "type",
    "status",
}

REQUIRED_LAWMAKER_KEYS = {
    "key",
    "name",
    "party",
    "chamber",
}

