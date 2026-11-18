from __future__ import annotations

import unittest

from packages.data.generated_vote_analysis import analyze_floor_votes, key_bill_votes
from packages.data.vote_builder import build_vote_object, enrich_legislator_vote, roster_lookup


class VoteBuilderTest(unittest.TestCase):
    def test_aliases_and_whitespace_join_roster_summaries_and_key_votes(self):
        roster = roster_lookup()
        for source, canonical, district in (
            ("Gayle  Lammers", "Gayle Lammers", "SD 21"),
            ("Chip Fitzpatrick", "Sidney Fitzpatrick", "HD 42"),
            ('Bruce "Butch" Gillespie', "Bruce Gillespie", "SD 9"),
            ("Christopher Pope", "Chris Pope", "SD 33"),
        ):
            with self.subTest(source=source):
                first, last = source.rsplit(" ", 1)
                ballot = enrich_legislator_vote(
                    {"legislatorId": 1, "voteType": "YES"}, roster=roster,
                    legislators={"1": {"firstName": first, "lastName": last, "name": source}},
                )
                self.assertEqual(ballot["name"], canonical)
                self.assertEqual(ballot["district"], district)
                vote = {"votes": [ballot], "motionPassed": True}
                self.assertEqual(analyze_floor_votes([vote])[canonical]["numVotesPresent"], 1)
                votes = key_bill_votes(name=canonical,
                    bills=[{"key": "hb-1", "identifier": "HB 1", "isMajorBill": True}],
                    actions_by_bill={"HB-1": [{"vote": vote}]})
                self.assertEqual(votes[0]["lawmakerVote"], "Y")

    def build(self, votes):
        return build_vote_object(
            bill="HB 1", date="01/01/2027", action_description="Committee Executive Action",
            status={"id": 123}, source={"legislatorVotes": votes}, source_type="executive-action",
            session_id=2, roster={}, legislators={"1": {"name": "Jane Doe", "party": "D"}},
        )

    def test_identical_duplicate_source_members_count_once(self):
        ballot = {"membership": {"legislatorId": 1}, "committeeVote": "YES"}
        vote = self.build([ballot, ballot.copy()])
        self.assertEqual(vote["count"], {"Y": 1, "N": 0})
        self.assertEqual(vote["demCount"]["Y"], 1)
        self.assertEqual(len(vote["votes"]), 1)

    def test_conflicting_ballots_stop_generation(self):
        with self.assertRaisesRegex(ValueError, "Conflicting ballots.*HB 1, status 123"):
            self.build([
                {"membership": {"legislatorId": 1}, "committeeVote": "YES"},
                {"membership": {"legislatorId": 1}, "committeeVote": "NO"},
            ])


if __name__ == "__main__":
    unittest.main()
