from __future__ import annotations

import unittest
from datetime import date

from packages.data.progress import generate_progress


class ProgressTest(unittest.TestCase):
    def test_uses_configured_steps_for_bill_type(self) -> None:
        progress = generate_progress(
            identifier="SR 1",
            bill_type="senate resolution",
            first_chamber="senate",
            actions=[],
            sine_die_date=date.fromisoformat("2025-04-30"),
            bill_type_steps={"senate resolution": ["introduced", "first chamber"]},
            evaluation_date=date.fromisoformat("2025-01-01"),
        )

        self.assertEqual([step["step"] for step in progress], ["introduced", "first chamber"])

    def test_applies_post_sine_die_committee_deadline_logic(self) -> None:
        progress = generate_progress(
            identifier="HB 1",
            bill_type="house bill",
            first_chamber="house",
            actions=[
                {
                    "key": "Introduced",
                    "date": "01/01/2025",
                    "billHolder": "house",
                    "introduction": True,
                }
            ],
            sine_die_date=date.fromisoformat("2025-04-30"),
            bill_type_steps={
                "house bill": ["introduced", "first committee", "first chamber"]
            },
            evaluation_date=date.fromisoformat("2025-05-01"),
        )

        self.assertEqual(progress[1]["status"], "blocked")
        self.assertEqual(progress[1]["statusLabel"], "No committee action before deadline")

    def test_reconciliation_uses_returned_with_amendments_status(self) -> None:
        progress = generate_progress(
            identifier="HB 10",
            bill_type="house bill",
            first_chamber="house",
            actions=[
                {
                    "key": "Introduced",
                    "date": "01/01/2025",
                    "billHolder": "house",
                    "introduction": True,
                },
                {
                    "key": "Committee Report--Bill Passed",
                    "description": "Committee Report--Bill Passed",
                    "date": "01/02/2025",
                    "billHolder": "house",
                    "committee": "House Appropriations",
                    "committeeAction": True,
                    "advanced": True,
                },
                {
                    "key": "3rd Reading Passed",
                    "description": "3rd Reading Passed",
                    "date": "01/03/2025",
                    "billHolder": "house",
                    "firstChamberFloorAction": True,
                    "finalPassage": True,
                    "advanced": True,
                },
                {
                    "key": "3rd Reading Concurred",
                    "description": "3rd Reading Concurred",
                    "date": "01/04/2025",
                    "billHolder": "senate",
                    "secondChamberAction": True,
                    "finalPassage": True,
                    "advanced": True,
                },
                {
                    "key": "Returned to House with Amendments",
                    "description": "Returned to House with Amendments",
                    "date": "01/05/2025",
                    "billHolder": "house",
                },
                {
                    "key": "3rd Reading Passed as Amended by Senate",
                    "description": "3rd Reading Passed as Amended by Senate",
                    "date": "01/06/2025",
                    "billHolder": "house",
                    "reconciliationAction": True,
                    "advanced": True,
                },
            ],
            sine_die_date=date.fromisoformat("2025-04-30"),
            bill_type_steps={
                "house bill": [
                    "introduced",
                    "first committee",
                    "first chamber",
                    "second chamber",
                    "reconciliation",
                ]
            },
            evaluation_date=date.fromisoformat("2025-04-01"),
        )

        self.assertEqual(progress[4]["status"], "passed")
        self.assertEqual(progress[4]["statusDate"], "01/06/2025")

    def test_non_decisive_committee_action_does_not_override_passed_action(self) -> None:
        progress = generate_progress(
            identifier="HB 153",
            bill_type="house bill",
            first_chamber="house",
            actions=[
                {
                    "key": "Introduced",
                    "date": "01/01/2025",
                    "billHolder": "house",
                    "introduction": True,
                },
                {
                    "key": "Committee Executive Action--Bill Passed as Amended",
                    "description": "Committee Executive Action--Bill Passed as Amended",
                    "date": "02/03/2025",
                    "billHolder": "house",
                    "committee": "House Education",
                    "committeeAction": True,
                    "advanced": True,
                },
                {
                    "key": "Taken from Table in Committee",
                    "description": "Taken from Table in Committee",
                    "date": "02/03/2025",
                    "billHolder": "house",
                    "committee": "House Education",
                    "committeeAction": True,
                },
            ],
            sine_die_date=date.fromisoformat("2025-04-30"),
            bill_type_steps={
                "house bill": ["introduced", "first committee", "first chamber"]
            },
            evaluation_date=date.fromisoformat("2025-04-01"),
        )

        self.assertEqual(progress[1]["status"], "passed")
        self.assertEqual(progress[1]["statusLabel"], "Advanced")

    def test_post_session_blast_motion_uses_blast_action_date(self) -> None:
        progress = generate_progress(
            identifier="HB 362",
            bill_type="house bill",
            first_chamber="house",
            actions=[
                {
                    "key": "Introduced",
                    "date": "01/01/2025",
                    "billHolder": "house",
                    "introduction": True,
                },
                {
                    "key": "Tabled in Committee",
                    "description": "Tabled in Committee",
                    "date": "02/12/2025",
                    "billHolder": "house",
                    "committee": "House Judiciary",
                    "committeeAction": True,
                    "failed": True,
                    "tabled": True,
                },
                {
                    "key": "Taken from Table in Committee",
                    "description": "Taken from Table in Committee",
                    "date": "03/01/2025",
                    "billHolder": "house",
                    "committee": "House Judiciary",
                    "committeeAction": True,
                    "vote": {"motionPassed": False},
                },
            ],
            sine_die_date=date.fromisoformat("2025-04-30"),
            bill_type_steps={
                "house bill": ["introduced", "first committee", "first chamber"]
            },
            evaluation_date=date.fromisoformat("2025-05-01"),
        )

        self.assertEqual(progress[1]["statusLabel"], "Blast motion not taken up")
        self.assertEqual(progress[1]["statusDate"], "03/01/2025")


if __name__ == "__main__":
    unittest.main()
