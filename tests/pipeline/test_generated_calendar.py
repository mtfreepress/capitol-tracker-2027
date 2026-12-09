from __future__ import annotations

import unittest
from datetime import date

from packages.data.generated_calendar import build_calendar


class GeneratedCalendarTest(unittest.TestCase):
    def test_builds_calendar_day_buckets_from_generated_actions(self) -> None:
        calendar = build_calendar(
            [
                {
                    "id": "HB1-1",
                    "bill": "HB 1",
                    "date": "01/02/2027",
                    "committee": "House Judiciary",
                    "committeeHearingTime": "01/03/2027",
                    "description": "Hearing",
                    "vote": None,
                },
                {
                    "id": "HB1-2",
                    "bill": "HB 1",
                    "date": "01/04/2027",
                    "committee": None,
                    "committeeHearingTime": None,
                    "description": "Scheduled for 2nd Reading",
                    "scheduledForFloorDebate": True,
                    "vote": None,
                },
                {
                    "id": "HB1-3",
                    "bill": "HB 1",
                    "date": "01/05/2027",
                    "committee": None,
                    "committeeHearingTime": None,
                    "description": "Scheduled for 3rd Reading",
                    "scheduledForFinalVote": True,
                    "vote": None,
                },
            ],
            today=date(2027, 1, 4),
        )

        self.assertEqual(calendar["dateKeys"][0], "01-01-2027")
        self.assertEqual(calendar["dateKeys"][-1], "01-31-2027")
        self.assertEqual(len(calendar["dateMap"]["01-03-2027"]["hearings"]), 1)
        self.assertEqual(len(calendar["dateMap"]["01-04-2027"]["floorDebates"]), 1)
        self.assertEqual(len(calendar["dateMap"]["01-05-2027"]["finalVotes"]), 1)
        self.assertEqual(calendar["dateMap"]["01-03-2027"]["hearings"][0]["data"]["id"], "HB1-1")
        self.assertEqual(calendar["billsOnCalendar"], ["HB 1"])
        self.assertEqual(calendar["mostRecentActiveDay"], "01-04-2027")

    def test_omits_canceled_hearings(self) -> None:
        calendar = build_calendar(
            [
                {
                    "id": "HB1-1",
                    "bill": "HB 1",
                    "date": "01/02/2027",
                    "committee": "House Judiciary",
                    "committeeHearingTime": "01/03/2027",
                    "description": "Hearing",
                    "vote": None,
                },
                {
                    "id": "HB1-2",
                    "bill": "HB 1",
                    "date": "01/02/2027",
                    "committee": "House Judiciary",
                    "committeeHearingTime": "01/03/2027",
                    "description": "Hearing Canceled",
                    "vote": None,
                },
            ],
            today=date(2027, 1, 4),
        )

        self.assertEqual(calendar["dateMap"], {})
        self.assertEqual(calendar["dateKeys"], [])

    def test_ends_calendar_at_sine_die(self) -> None:
        calendar = build_calendar(
            [
                {
                    "id": "HB1-1",
                    "bill": "HB 1",
                    "date": "04/30/2027",
                    "description": "Scheduled for 3rd Reading",
                    "scheduledForFinalVote": True,
                    "vote": None,
                },
                {
                    "id": "HB1-2",
                    "bill": "HB 1",
                    "date": "05/01/2027",
                    "description": "Scheduled for 3rd Reading",
                    "scheduledForFinalVote": True,
                    "vote": None,
                },
            ],
            today=date(2027, 5, 2),
            end_date=date(2027, 4, 30),
        )

        self.assertEqual(calendar["dateKeys"][0], "04-01-2027")
        self.assertEqual(calendar["dateKeys"][-1], "04-30-2027")
        self.assertIn("04-30-2027", calendar["activeDates"])
        self.assertNotIn("05-01-2027", calendar["dateMap"])
        self.assertEqual(calendar["mostRecentActiveDay"], "04-30-2027")
        self.assertEqual(len(calendar["scheduledFinalVotes"]), 1)


if __name__ == "__main__":
    unittest.main()
