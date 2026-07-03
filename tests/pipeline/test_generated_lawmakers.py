from __future__ import annotations

import unittest

from packages.data.generated_lawmakers import (
    build_lawmaker,
    district_number,
    lawmaker_committees,
)


class GeneratedLawmakersTest(unittest.TestCase):
    def test_extracts_district_number(self) -> None:
        self.assertEqual(district_number("HD 28"), 28)
        self.assertEqual(district_number("SD 5"), 5)
        self.assertIsNone(district_number(None))

    def test_merges_committee_assignment_display_data(self) -> None:
        committees = lawmaker_committees(
            [{"committee": "house-judiciary", "role": "chair"}],
            committees_by_key={"house-judiciary": {"name": "House Judiciary"}},
            committee_order=["house-judiciary"],
        )

        self.assertEqual(
            committees,
            [{"key": "house-judiciary", "displayName": "House Judiciary", "role": "Chair"}],
        )

    def test_builds_lawmaker_record_with_generated_vote_fields(self) -> None:
        record = {
            "name": "Jane Doe",
            "last_name": "Doe",
            "district": "HD 1",
            "party": "R",
            "locale": "Helena",
            "phone": "406-555-0000",
            "email": "jane@example.com",
            "active": True,
            "sessions": [{"year": "2025", "chamber": "house"}],
            "committees": [{"committee": "house-judiciary", "role": "member"}],
            "image_path": "portraits/2025/jane-doe.jpg",
        }

        lawmaker = build_lawmaker(
            record,
            districts_by_key={"HD 1": {"key": "HD 1", "locale_description": "Helena"}},
            annotations={"jane-doe": {"leadershipRole": "Leader", "lawmakerPageText": "Text"}},
            articles_by_lawmaker={"Jane Doe": [{"title": "Article"}]},
            committees_by_key={"house-judiciary": {"name": "House Judiciary"}},
            committee_order=["house-judiciary"],
            sponsored_bills_by_name={"Jane Doe": [{"key": "hb-1", "identifier": "HB 1", "title": "Bill"}]},
            vote_analysis_by_key={
                "Jane-Doe": {
                    "votingSummary": {"votes": 2},
                    "keyBillVotes": [{"key": "hb-2"}],
                }
            },
            legacy_by_key={"Jane-Doe": {"votingSummary": {"votes": 1}, "keyBillVotes": [{"key": "hb-1"}]}},
        )

        self.assertEqual(lawmaker["key"], "Jane-Doe")
        self.assertEqual(lawmaker["districtNum"], 1)
        self.assertEqual(lawmaker["leadershipTitle"], "Leader")
        self.assertEqual(lawmaker["articles"], [{"title": "Article"}])
        self.assertEqual(lawmaker["committees"][0]["displayName"], "House Judiciary")
        self.assertEqual(lawmaker["votingSummary"], {"votes": 2})
        self.assertEqual(lawmaker["keyBillVotes"], [{"key": "hb-2"}])


if __name__ == "__main__":
    unittest.main()
