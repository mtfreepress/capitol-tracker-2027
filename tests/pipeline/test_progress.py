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


if __name__ == "__main__":
    unittest.main()
