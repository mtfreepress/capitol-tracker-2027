from __future__ import annotations

import unittest
import json
import tempfile
from pathlib import Path

from packages.data.generated_vote_analysis import analyze_floor_votes, key_bill_votes
from packages.data.vote_builder import build_vote_object, enrich_legislator_vote, roster_lookup


class VoteBuilderTest(unittest.TestCase):
    def test_aliases_and_whitespace_join_roster_summaries_and_key_votes(self):
        roster = roster_lookup(Path("inputs/lawmakers/legislator-roster-2025.json"))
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

    def test_floor_vote_joins_status_when_deprecated_bill_status_field_is_absent(self):
        from packages.data.vote_builder import source_vote_index, VoteBuildContext
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            path = state / 'sessions/3/votes/HB-1.json'; path.parent.mkdir(parents=True)
            path.write_text(json.dumps([{'id': 7, 'sessionId': 3, 'legislatorVotes': [{'legislatorId': 1, 'voteType': 'YES'}]}]))
            result = source_vote_index(state=state, session_id=3, bill_key='HB-1', bill='HB 1',
                status_by_id={123: {'id': 123, 'vote': {'id': 7}, 'billStatusCode': {'chamber': 'HOUSE'}}},
                action_descriptions_by_status_id={123: '2nd Reading Passed'}, action_dates_by_status_id={123: '01/04/2027'},
                context=VoteBuildContext({'1': {'name': 'Jane Doe', 'party': 'D'}}, {}))
            self.assertEqual(result[123]['count']['Y'], 1)
            self.assertEqual(result[123]['votes'][0]['name'], 'Jane Doe')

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
