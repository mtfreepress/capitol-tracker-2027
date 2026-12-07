from __future__ import annotations

from pathlib import Path
from typing import Any

from packages.interface.cache import HttpArtifactCache


class MontanaLegislatureClient:
    API_ROOT = "https://api.legmt.gov"

    def __init__(self, cache_root: Path):
        self.cache = HttpArtifactCache(cache_root)

    def fetch_bills(self, session_id: int) -> tuple[dict[str, Any], bool]:
        return self.cache.fetch_json(
            f"sessions/{session_id}/bills",
            (
                f"{self.API_ROOT}/bills/v1/bills/search"
                "?includeCounts=true"
                "&sort=billType.code,desc"
                "&sort=billNumber,asc"
                "&sort=draft.draftNumber,asc"
                "&limit=9999&offset=0"
            ),
            method="POST",
            payload={"sessionIds": [session_id]},
            headers={
                "Origin": "https://bills.legmt.gov",
                "Referer": "https://bills.legmt.gov/",
            },
        )

    def fetch_legislators(self) -> tuple[list[dict[str, Any]], bool]:
        return self.cache.fetch_json(
            "legislators/list",
            f"{self.API_ROOT}/legislators/v1/legislators",
        )

    def fetch_votes(self, session_id: int, bill_id: str) -> tuple[list[dict[str, Any]], bool]:
        return self.cache.fetch_json(
            f"sessions/{session_id}/votes/{bill_id}",
            f"{self.API_ROOT}/bills/v1/votes/findByBillId?billId={bill_id}",
        )

    def fetch_executive_actions(
        self,
        session_id: int,
        bill_id: str,
    ) -> tuple[list[dict[str, Any]], bool]:
        return self.cache.fetch_json(
            f"sessions/{session_id}/executive-actions/{bill_id}",
            f"{self.API_ROOT}/committees/v1/executiveActions/findByBillId?billId={bill_id}",
        )

    def fetch_hearings(self, session_id: int, bill_id: str):
        return self.cache.fetch_json(
            f"sessions/{session_id}/hearings/{bill_id}",
            f"{self.API_ROOT}/committees/v1/standingCommitteeMeetingBillHearings/findByBillId?billId={bill_id}")

    def fetch_bill_versions(
        self,
        session_id: int,
        legislature_ordinal: int,
        session_ordinal: int,
        bill_type: str,
        bill_number: int,
    ) -> tuple[list[dict[str, Any]], bool]:
        query = (
            f"legislatureOrdinal={legislature_ordinal}"
            f"&sessionOrdinal={session_ordinal}"
            f"&billType={bill_type}"
            f"&billNumber={bill_number}"
        )
        return self.cache.fetch_json(
            f"sessions/{session_id}/documents/{bill_type}-{bill_number}/versions",
            f"{self.API_ROOT}/docs/v1/documents/getBillVersions?{query}",
        )
