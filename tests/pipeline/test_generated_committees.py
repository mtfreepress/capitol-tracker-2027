from __future__ import annotations

import unittest
from datetime import date

from packages.data.generated_committees import (
    build_committees,
    committee_name_lookup,
    committee_stats,
    stats_record,
)


class GeneratedCommitteesTest(unittest.TestCase):
    def test_maps_action_committee_names_to_committee_keys(self) -> None:
        rows = [
            {
                "committeeKey": "senate-business-labor-and-economic-affairs",
                "displayName": "Senate Business, Labor, and Economic Affairs",
            }
        ]

        lookup = committee_name_lookup(rows)

        self.assertEqual(
            lookup["senate business labor and economic affairs"],
            "senate-business-labor-and-economic-affairs",
        )

    def test_builds_stats_from_generated_actions(self) -> None:
        rows = [
            {
                "committeeKey": "house-judiciary",
                "displayName": "House Judiciary",
            }
        ]
        actions = [
            {
                "bill": "HB 1",
                "committee": "House Judiciary",
                "description": "Hearing",
                "date": "01/01/2025",
            },
            {
                "bill": "HB 1",
                "committee": "House Judiciary",
                "description": "Committee Executive Action--Bill Passed",
                "date": "01/02/2025",
            },
            {
                "bill": "HB 2",
                "committee": "House Judiciary",
                "description": "Referred to Committee",
                "date": "01/03/2025",
            },
        ]

        stats = committee_stats(
            actions,
            name_to_key=committee_name_lookup(rows),
            today=date(2025, 6, 1),
        )
        record = stats_record(stats["house-judiciary"])

        self.assertEqual(record["bills"], ["HB1", "HB2"])
        self.assertEqual(record["billCount"], 2)
        self.assertEqual(record["billsAdvanced"], ["HB1"])
        self.assertEqual(record["billsUnscheduled"], ["HB2"])

    def test_builds_committee_members_from_roster_assignments(self) -> None:
        rows = [
            {
                "committeeKey": "house-judiciary",
                "displayName": "House Judiciary",
                "chamber": "house",
                "usualTime": "morning",
                "type": "policy",
            }
        ]
        roster = [
            {
                "name": "Jane Doe",
                "party": "R",
                "locale": "Helena",
                "committees": [{"committee": "house-judiciary", "role": "chair"}],
            }
        ]

        committees = build_committees(committee_rows=rows, roster=roster, stats={})

        self.assertEqual(committees[0]["name"], "House Judiciary")
        self.assertEqual(committees[0]["members"][0]["role"], "Chair")
        self.assertEqual(committees[0]["members"][0]["name"], "Jane Doe")


if __name__ == "__main__":
    unittest.main()
