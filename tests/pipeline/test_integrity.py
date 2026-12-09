from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from packages.data.integrity import validate_relationships


class IntegrityTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.bill = {"key": "hb-1", "identifier": "HB 1", "sponsor": {"name": "Jane Doe"}}
        self.person = {
            "key": "Jane-Doe", "name": "Jane Doe", "party": "D",
            "committees": [{"key": "house-test"}],
            "sponsoredBills": [self.bill],
            "keyBillVotes": [{"identifier": "HB 1", "lawmakerVote": "Y"}],
        }
        self.committee = {
            "key": "house-test", "members": [{"name": "Jane Doe"}], "bills": ["HB1"],
        }
        self.action = {"id": "HB1-0001", "bill": "HB 1", "vote": {
            "action": "HB1-0001", "bill": "HB 1",
            "votes": [{"name": "Jane Doe", "party": "D", "option": "Y"}],
            "count": {"Y": 1, "N": 0}, "gopCount": {"Y": 0, "N": 0},
            "demCount": {"Y": 1, "N": 0, "A": 0, "E": 0, "O": 0},
        }}
        self.data = {
            "indexes/bills.json": [{"key": "hb-1", "identifier": "HB 1"}],
            "indexes/lawmakers.json": [{"key": "Jane-Doe", "name": "Jane Doe"}],
            "indexes/committees.json": [{"key": "house-test"}],
            "collections/bills.json": [self.bill],
            "bills/hb-1.json": {**self.bill, "actions": [self.action]},
            "collections/lawmakers.json": [self.person], "lawmakers/Jane-Doe.json": self.person,
            "collections/committees.json": [self.committee], "committees/house-test.json": self.committee,
            "calendar/index.json": {"dateKeys": ["01-01-2027"]},
            "calendar/days/01-01-2027.json": {
                "billsInvolved": ["HB 1"],
                "finalVotes": [{"data": {"id": "HB1-0001", "bill": "HB 1"}, "vote": copy.deepcopy(self.action["vote"])}],
            },
            "documents/index.json": {"bill-texts": {"HB-1": [{"url": "/capitol-local/bill-texts/HB-1/HB-1.pdf"}]}},
        }

    def validate(self):
        for relative, value in self.data.items():
            path = self.root / "data" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value))
        return validate_relationships(self.root)

    def assert_error(self, expected):
        self.assertTrue(any(expected in error for error in self.validate()), expected)

    def test_consistent_read_models_pass(self):
        self.assertEqual(self.validate(), [])

    def test_unknown_sponsor_and_member(self):
        self.bill["sponsor"]["name"] = "Missing Person"
        self.committee["members"][0]["name"] = "Missing Member"
        errors = self.validate()
        self.assertTrue(any("unknown lawmaker 'Missing Person'" in error for error in errors))
        self.assertTrue(any("unknown lawmaker 'Missing Member'" in error for error in errors))

    def test_unknown_committee_and_bill(self):
        self.person["committees"][0]["key"] = "missing"
        self.committee["bills"] = ["HB999"]
        errors = self.validate()
        self.assertTrue(any("unknown committee" in error for error in errors))
        self.assertTrue(any("unknown bill" in error for error in errors))

    def test_sponsorship_must_match_bill(self):
        self.person["name"] = "Different Person"
        self.assert_error("sponsorship disagrees")

    def test_voting_summary_must_belong_to_lawmaker(self):
        self.person["votingSummary"] = {"name": "Another Member", "numVotesCast": 1}
        self.assert_error("voting summary belongs to a different lawmaker")

    def test_vote_names_must_resolve_and_be_unique(self):
        self.action["vote"]["votes"] *= 2
        self.action["vote"]["votes"].append({"name": "Missing Voter", "option": "Y"})
        errors = self.validate()
        self.assertTrue(any("duplicate voter" in error for error in errors))
        self.assertTrue(any("unknown lawmaker 'Missing Voter'" in error for error in errors))

    def test_vote_counts_and_options_are_validated(self):
        self.action["vote"]["count"]["Y"] = True
        self.action["vote"]["demCount"]["Y"] = 2
        self.action["vote"]["votes"][0]["option"] = "invalid"
        errors = self.validate()
        self.assertTrue(any("invalid ballot option" in error for error in errors))
        self.assertTrue(any("count.Y does not match" in error for error in errors))
        self.assertTrue(any("demCount.Y does not match" in error for error in errors))

    def test_action_ids_and_vote_references_are_validated(self):
        self.data["bills/hb-1.json"]["actions"] *= 2
        self.action["vote"]["action"] = "HB2-0001"
        self.action["bill"] = "HB 2"
        errors = self.validate()
        for message in ("duplicate action ID", "action belongs", "vote/action references disagree"):
            self.assertTrue(any(message in error for error in errors))

    def test_collection_and_detail_must_agree(self):
        self.data["bills/hb-1.json"]["title"] = "Different title"
        self.assert_error("collection and detail disagree")

    def test_search_indexes_must_match_collection(self):
        self.data["indexes/bills.json"][0]["identifier"] = "HB 2"
        self.data["indexes/lawmakers.json"] = []
        errors = self.validate()
        self.assertTrue(any("search index and collection disagree" in error for error in errors))
        self.assertTrue(any("search index keys and collection disagree" in error for error in errors))

    def test_orphan_routes_and_duplicate_keys_are_rejected(self):
        self.data["bills/orphan.json"] = self.data["bills/hb-1.json"]
        self.data["collections/bills.json"] *= 2
        errors = self.validate()
        self.assertTrue(any("detail routes disagree" in error for error in errors))
        self.assertTrue(any("duplicate bills key" in error for error in errors))

    def test_calendar_action_and_vote_match_canonical_action(self):
        event = self.data["calendar/days/01-01-2027.json"]["finalVotes"][0]
        event["vote"]["count"]["Y"] = 2
        self.assert_error("vote disagrees with action")
        event["data"]["id"] = "HB2-0001"
        self.assert_error("unknown or mismatched action")

    def test_calendar_routes_must_match_index(self):
        self.data["calendar/index.json"]["dateKeys"] = []
        self.assert_error("calendar date keys and day routes disagree")

    def test_document_references_and_urls(self):
        self.data["documents/index.json"]["bill-texts"]["HB-999"] = []
        self.assert_error("unknown bill 'HB-999'")
        row = self.data["documents/index.json"]["bill-texts"]["HB-1"][0]
        for url in ("https://example.com/bill-texts/HB-1/a.pdf", "/bill-texts/HB-1/%2e%2e/a.pdf", "//example.com/a.pdf", "http://[", "/bill-texts/HB-2/a.pdf"):
            with self.subTest(url=url):
                row["url"] = url
                self.assert_error("invalid local PDF URL")

    def test_malformed_relationships_report_errors(self):
        self.person["committees"] = None
        self.committee["members"] = [None]
        self.action["vote"]["votes"][0]["option"] = []
        self.data["calendar/index.json"]["dateKeys"] = [{}]
        errors = self.validate()
        for message in ("expected array", "expected object", "invalid ballot option", "unsafe calendar key"):
            self.assertTrue(any(message in error for error in errors))


if __name__ == "__main__":
    unittest.main()
