from __future__ import annotations

import unittest

from packages.data.generated_vote_analysis import (
    analyze_floor_votes,
    key_bill_votes,
)


class GeneratedVoteAnalysisTest(unittest.TestCase):
    def test_analyzes_floor_vote_summary(self) -> None:
        summaries = analyze_floor_votes(
            [
                {
                    "motionPassed": True,
                    "gopSupported": True,
                    "demSupported": False,
                    "votes": [
                        {"name": "Jane Doe", "party": "R", "option": "Y"},
                        {"name": "John Roe", "party": "D", "option": "N"},
                        {"name": "Absent Member", "party": "R", "option": "A"},
                    ],
                }
            ]
        )

        jane = summaries["Jane Doe"]
        absent = summaries["Absent Member"]
        self.assertEqual(jane["numVotesCast"], 1)
        self.assertEqual(jane["numVotesPresent"], 1)
        self.assertEqual(jane["votesOnWinningSide"], 1)
        self.assertEqual(jane["fractionVotesWithGopCaucus"], 1)
        self.assertEqual(absent["numVotesNotPresent"], 1)
        self.assertEqual(absent["fractionVotesOnWinningSide"], 0)

    def test_builds_key_bill_vote_from_last_lawmaker_vote(self) -> None:
        votes = key_bill_votes(
            name="Jane Doe",
            bills=[
                {
                    "key": "HB-1",
                    "identifier": "HB 1",
                    "title": "Major bill",
                    "explanation": "Important",
                    "isMajorBill": True,
                }
            ],
            actions_by_bill={
                "HB-1": [
                    {
                        "vote": {
                            "date": "01/01/2027",
                            "type": "floor",
                            "votes": [{"name": "Jane Doe", "option": "Y"}],
                        }
                    },
                    {
                        "vote": {
                            "date": "01/02/2027",
                            "type": "floor",
                            "votes": [{"name": "Jane Doe", "option": "N"}],
                        }
                    },
                ]
            },
        )

        self.assertEqual(votes[0]["identifier"], "HB 1")
        self.assertEqual(votes[0]["lawmakerVote"], "N")
        self.assertEqual(votes[0]["voteData"]["date"], "01/02/2027")
        self.assertNotIn("votes", votes[0]["voteData"])


if __name__ == "__main__":
    unittest.main()
