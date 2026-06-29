from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.vote_builder import roster_lookup, source_vote_index


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class VoteBuilderTest(unittest.TestCase):
    def test_roster_lookup_normalizes_names_and_applies_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            roster = root / "roster.json"
            aliases = root / "aliases.json"
            write_json(
                roster,
                [
                    {
                        "name": "Chris Pope",
                        "first_name": "Chris",
                        "last_name": "Pope",
                        "locale": "Bozeman",
                    },
                    {
                        "name": "Gayle Lammers",
                        "first_name": "Gayle",
                        "last_name": "Lammers",
                        "locale": "Hardin",
                    },
                ],
            )
            write_json(aliases, {"Christopher Pope": "Chris Pope"})

            lookup = roster_lookup(path=roster, aliases_path=aliases)

            self.assertEqual(lookup[("Christopher", "Pope")]["locale"], "Bozeman")
            self.assertEqual(lookup[("Gayle", "Lammers")]["locale"], "Hardin")

    def test_builds_source_vote_index_with_enriched_vote_objects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            write_json(
                state / "legislators/lookup.json",
                {
                    "1": {
                        "id": 1,
                        "firstName": "Jane",
                        "lastName": "Doe",
                        "name": "Jane Doe",
                        "party": "D",
                        "district": {"chamber": "HOUSE", "number": 1},
                    },
                    "2": {
                        "id": 2,
                        "firstName": "John",
                        "lastName": "Roe",
                        "name": "John Roe",
                        "party": "R",
                        "district": {"chamber": "HOUSE", "number": 2},
                    },
                },
            )
            write_json(
                state / "sessions/2/votes/HB-2.json",
                [
                    {
                        "motion": "Do Pass",
                        "sessionId": 2,
                        "systemId": {"chamber": "HOUSE", "sequence": 1},
                        "billStatus": {"id": 10},
                        "legislatorVotes": [
                            {"legislatorId": 1, "voteType": "YES"},
                            {"legislatorId": 2, "voteType": "NO"},
                        ],
                    },
                    {
                        "motion": "Indefinitely Postpone",
                        "billStatus": {"id": 11},
                        "legislatorVotes": [{"legislatorId": 1, "voteType": "YES"}],
                    },
                ],
            )

            index = source_vote_index(
                state=state,
                session_id=2,
                bill_key="HB-2",
                bill="HB 2",
                status_by_id={
                    10: {"id": 10, "billStatusCode": {"chamber": "HOUSE"}},
                    11: {"id": 11, "billStatusCode": {"chamber": "HOUSE"}},
                },
                action_descriptions_by_status_id={10: "2nd Reading Passed", 11: "2nd Reading Indefinitely Postponed"},
                action_dates_by_status_id={10: "01/01/2027", 11: "01/02/2027"},
            )

            self.assertEqual(set(index), {10})
            vote = index[10]
            self.assertEqual(vote["type"], "floor")
            self.assertEqual(vote["count"], {"Y": 1, "N": 1})
            self.assertEqual(vote["demCount"]["Y"], 1)
            self.assertEqual(vote["gopCount"]["N"], 1)
            self.assertEqual(vote["votes"][0]["name"], "Jane Doe")
            self.assertEqual(vote["votes"][0]["district"], "HD 1")

    def test_builds_committee_vote_from_executive_action(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            write_json(
                state / "legislators/lookup.json",
                {
                    "1": {
                        "id": 1,
                        "firstName": "Jane",
                        "lastName": "Doe",
                        "name": "Jane Doe",
                        "party": "D",
                        "district": {"chamber": "SENATE", "number": 1},
                    }
                },
            )
            write_json(
                state / "sessions/2/executive-actions/SB-2.json",
                [
                    {
                        "billStatusId": 20,
                        "legislatorVotes": [{"legislatorId": 1, "committeeVote": "YES"}],
                    }
                ],
            )

            index = source_vote_index(
                state=state,
                session_id=2,
                bill_key="SB-2",
                bill="SB 2",
                status_by_id={20: {"id": 20, "billStatusCode": {"chamber": "SENATE"}}},
                action_descriptions_by_status_id={20: "Committee Executive Action--Bill Passed"},
                action_dates_by_status_id={20: "01/01/2027"},
            )

            self.assertEqual(index[20]["type"], "committee")
            self.assertEqual(index[20]["voteChamber"], "senate")
            self.assertTrue(index[20]["motionPassed"])


if __name__ == "__main__":
    unittest.main()
