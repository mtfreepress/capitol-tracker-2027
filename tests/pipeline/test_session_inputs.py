from __future__ import annotations

import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from packages.data.generated_chambers import chamber_leadership
from packages.data.generated_committees import build_committees
from packages.data.generated_lawmakers import build_lawmaker
from packages.interface.session_inputs import build_inputs, export_inputs, fetch_sources, read_contacts


def sources():
    session = {"id": 3, "ordinals": "20271", "startDate": "2027-01-04T07:00:00", "sineDieDate": None,
               "legislature": {"id": 9, "ordinals": "70"}}
    people = [
        {"id": 1, "firstName": "Jane", "lastName": "Doe", "chamber": "HOUSE",
         "district": {"number": 1, "chamber": "HOUSE"}, "politicalParty": {"code": "R", "name": "Republican"},
         "emailAddress": "jane@example.com", "position": "SPEAKER", "city": None, "phoneNumber": None,
         "sessionMemberships": [{"session": session}, {"session": {"id": 2}}]},
        {"id": 2, "firstName": "John", "lastName": "Roe", "chamber": "SENATE",
         "district": {"number": 2, "chamber": "SENATE"}, "politicalParty": {"code": "D", "name": "Democrat"},
         "sessionMemberships": [{"session": copy.deepcopy(session)}]},
    ]
    committees = [{"id": 77, "sessionId": 3, "chamber": "HOUSE",
                   "committeeDetails": {"committeeCode": {"name": "(H) Judiciary", "committeeType": {"id": 6, "description": "Standing Committee"}},
                                        "defaultTime": "8:00 AM", "defaultRoom": "tbd"},
                   "defaultDays": [{"dayOfWeek": "MONDAY"}],
                   "memberships": [{"id": 100, "legislatorId": 1, "type": {"code": "CH"}}]}]
    return {"legislators": {"content": people, "totalElements": 2, "totalPages": 1, "last": True},
            "standing": committees, "nonstanding": [], "types": [{"id": 6}],
            "directory": {"content": [
                {"id": 111, "lawsId": 77, "lawsSessionId": 2, "committeeType": "StandingCommittee", "link": "old"},
                {"id": 112, "lawsId": 77, "lawsSessionId": None, "committeeType": "StandingCommittee", "link": "unscoped"},
                {"id": 113, "lawsId": 77, "lawsSessionId": 3, "committeeType": "StandingCommittee", "link": "current"},
            ], "recordCount": 3}}


class SessionInputsTest(unittest.TestCase):
    def test_manual_contacts_fill_only_missing_fields_across_refreshes(self):
        data = sources()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "contacts.csv"
            path.write_text("sourceId,name,district,missing,city,phone\n"
                            "1,Jane Doe,HD 1,city + phone, Helena ,(406) 555-0123\n"
                            "2,John Roe,SD 2,phone,,\n")
            output = Path(directory) / "bundle"
            def refresh(edits=None):
                export_inputs(data, 3, output, edits, contacts_path=path)
                return json.loads((output / "legislator-roster.json").read_text())
            jane, john = refresh()
            self.assertEqual((jane["locale"], jane["phone"]), ("Helena", "406-555-0123"))
            self.assertIsNone(john["phone"])
            data["legislators"]["content"][0]["city"] = "Butte"
            self.assertEqual(refresh()[0]["locale"], "Butte")
            with patch("packages.interface.session_inputs.profile_fields", return_value=(None, None, "406-555-0199")):
                self.assertEqual(refresh()[0]["phone"], "406-555-0199")
            self.assertIsNone(refresh({"lawmakers": {"1": {"phone": None}}})[0]["phone"])

    def test_rejects_invalid_manual_contacts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "contacts.csv"
            for row in ["1,Jane,HD 1,phone,,123", "1,Jane,SD 1,city,Butte,",
                        "99,Jane,HD 1,city,Butte,", "1,Jane,HD 1,city,,\n1,Jane,HD 1,city,Butte,"]:
                path.write_text("sourceId,name,district,missing,city,phone\n" + row)
                with self.subTest(row=row), self.assertRaises(ValueError):
                    build_inputs(sources(), 3, contacts=read_contacts(path))

    def test_profile_contacts_fill_roster_gaps_before_editorial_overrides(self):
        data = sources()
        with patch("packages.interface.session_inputs.profile_fields", return_value=(None, "Helena", "406-555-0123")):
            def jane(edits=None):
                return next(row for row in build_inputs(data, 3, edits)["roster"] if row["sourceId"] == 1)

            self.assertEqual(jane()["locale"], "Helena")
            self.assertEqual(jane()["phone"], "406-555-0123")
            data["legislators"]["content"][0]["city"] = "Butte"
            self.assertEqual(jane()["locale"], "Butte")
            self.assertIsNone(jane({"lawmakers": {"1": {"phone": None}}})["phone"])

    def test_prior_service_follows_member_across_chambers_and_gaps(self):
        data = sources()
        person = data["legislators"]["content"][1]
        person.update(firstName="Llew", lastName="Jones")
        def senate_history():
            roster = build_inputs(data, 3)["roster"]
            return next(r["sessions"] for r in roster if r["sourceId"] == 2)
        terms = senate_history()
        self.assertEqual([s["year"] for s in terms], [str(y) for y in range(2005, 2028, 2)])
        self.assertEqual([s["year"] for s in terms if s["chamber"] == "senate"],
                         ["2011", "2013", "2015", "2017", "2027"])
        person.update(firstName="Wayne", lastName="Rusk")
        self.assertEqual(senate_history(), [{"year": "2023", "chamber": "house"},
                                            {"year": "2027", "chamber": "senate"}])
        person.update(firstName="Unrelated", lastName="Jones")
        self.assertEqual(senate_history(), [{"year": "2027", "chamber": "senate"}])

    def test_service_before_archived_rosters_is_scoped_to_the_member(self):
        data = sources()
        person = data["legislators"]["content"][1]
        person.update(id=1864, firstName="Kathleen", lastName="Williams")
        roster = build_inputs(data, 3)["roster"]
        terms = next(r["sessions"] for r in roster if r["sourceId"] == 1864)
        self.assertEqual(terms[:-1], [{"year": year, "chamber": "house"} for year in ("2011", "2013", "2015")])
        person["firstName"] = "Other"
        with self.assertRaisesRegex(ValueError, "Historical service ID"):
            build_inputs(data, 3)

    def test_imports_scoped_data_into_existing_renderer_shapes(self):
        bundle = build_inputs(sources(), 3)
        self.assertEqual(bundle["session"]["sessionOrdinal"], 20271)
        self.assertEqual(bundle["session"]["legislatureOrdinal"], 70)
        self.assertIsNone(bundle["session"]["sineDieDate"])
        jane = next(p for p in bundle["roster"] if p["sourceId"] == 1)
        self.assertEqual(jane["district"], "HD 1")
        self.assertEqual(jane["committees"], [{"committee": "house-judiciary", "role": "chair"}])
        self.assertEqual(bundle["directory"][0]["link"], "current")
        self.assertEqual(bundle["directory"][0]["id"], 113)
        self.assertEqual(bundle["directory"][0]["committee_id"], "77")
        self.assertEqual(bundle["report"]["ignoredDirectoryEntries"], 2)
        self.assertEqual(chamber_leadership(bundle["official"], chamber="house")[0]["name"], "Jane Doe")
        committees = build_committees(committee_rows=bundle["committees"], roster=bundle["roster"], stats={})
        self.assertEqual(committees[0]["members"][0]["role"], "Chair")
        lawmaker = build_lawmaker(jane, districts_by_key={}, annotations={}, articles_by_lawmaker={},
                                  committees_by_key={c["key"]: c for c in committees},
                                  committee_order=[c["key"] for c in committees], sponsored_bills_by_name={},
                                  vote_analysis_by_key={})
        self.assertEqual(lawmaker["leadershipTitle"], "Speaker of the House")
        self.assertEqual(lawmaker["committees"][0]["key"], "house-judiciary")
        self.assertEqual(bundle["report"]["missingLawmakerFields"]["image_path"], [1, 2])

    def test_rejects_pagination_and_wrong_sessions_instead_of_importing_partial_data(self):
        variants = []
        data = sources(); data["legislators"]["totalElements"] = 3; variants.append(data)
        data = sources(); data["legislators"]["last"] = False; variants.append(data)
        data = sources(); data["standing"][0]["sessionId"] = 2; variants.append(data)
        data = sources(); data["legislators"]["content"][0]["sessionMemberships"] = [{"session": {"id": 2}}]; variants.append(data)
        data = sources(); data["directory"]["recordCount"] = 10; variants.append(data)
        data = sources(); data["nonstanding"] = [{"id": 5, "legislatureId": 2}]; variants.append(data)
        for index, data in enumerate(variants):
            with self.subTest(index=index), self.assertRaises(ValueError):
                build_inputs(data, 3)

    def test_rejects_broken_memberships_and_duplicate_identifiers(self):
        variants = []
        data = sources(); data["standing"][0]["memberships"][0]["legislatorId"] = 999; variants.append(data)
        data = sources(); data["standing"].append(copy.deepcopy(data["standing"][0])); variants.append(data)
        data = sources(); data["standing"][0]["memberships"][0]["type"]["code"] = "UNKNOWN"; variants.append(data)
        data = sources(); data["standing"][0]["memberships"] *= 2; variants.append(data)
        data = sources(); data["legislators"]["content"][1]["district"] = {"chamber": "HOUSE", "number": 1}; variants.append(data)
        for index, data in enumerate(variants):
            with self.subTest(index=index), self.assertRaises(ValueError):
                build_inputs(data, 3)

    def test_keeps_manual_overrides_separate_and_refreshable(self):
        data = sources()
        edits = {"lawmakers": {"1": {"locale": "Helena", "phone": "406-555-1234", "image_path": "portraits/2027/jane.jpg"}},
                 "committees": {"77": {"type": "policy", "room": "Room 1"}}}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "bundle"
            export_inputs(data, 3, output, edits)
            data["legislators"]["content"][0]["emailAddress"] = "new@example.com"
            export_inputs(data, 3, output, edits)
            roster = json.loads((output / "legislator-roster.json").read_text())
            jane = next(p for p in roster if p["sourceId"] == 1)
            self.assertEqual(jane["locale"], "Helena")
            self.assertEqual(jane["email"], "new@example.com")
            self.assertEqual(json.loads((output / "raw/legislators.json").read_text())["content"][0]["city"], None)
            self.assertEqual(json.loads((output / "state/legislators/lookup.json").read_text())["1"]["name"], "Jane Doe")
            with (output / "committee-assignments.csv").open() as handle:
                self.assertEqual(list(csv.DictReader(handle))[0]["lawmaker"], "Doe, Jane")
            before = (output / "session-inputs-report.json").read_bytes()
            data["standing"][0]["sessionId"] = 2
            with self.assertRaises(ValueError):
                export_inputs(data, 3, output, edits)
            self.assertEqual((output / "session-inputs-report.json").read_bytes(), before)

    def test_conflicting_leadership_is_reported_without_arbitrary_first_match(self):
        data = sources()
        data["legislators"]["content"][1].update({"chamber": "HOUSE", "position": "SPEAKER", "district": {"number": 2, "chamber": "HOUSE"}})
        bundle = build_inputs(data, 3)
        self.assertEqual(len(bundle["report"]["leadershipConflicts"]), 1)
        self.assertEqual(chamber_leadership(bundle["official"], chamber="house"), [])
        bundle = build_inputs(data, 3, {"lawmakers": {"2": {"position": None}}})
        self.assertEqual(bundle["report"]["leadershipConflicts"], [])
        self.assertEqual(chamber_leadership(bundle["official"], chamber="house")[0]["name"], "Jane Doe")

    def test_unknown_override_ids_and_fields_fail(self):
        for edits in [{"lawmakers": {"999": {"locale": "Helena"}}},
                      {"lawmakers": {"1": {"district": "HD 99"}}},
                      {"committees": {"77": {"committeeKey": "../unsafe"}}}]:
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                build_inputs(sources(), 3, edits)

    def test_empty_committees_are_explicit_not_backfilled_from_old_session(self):
        data = sources(); data["standing"] = []
        bundle = build_inputs(data, 3)
        self.assertEqual(bundle["committees"], [])
        self.assertEqual(bundle["roster"][0]["committees"], [])
        self.assertTrue(any("not ready" in warning for warning in bundle["report"]["warnings"]))

    def test_refuses_unmanaged_output(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                export_inputs(sources(), 3, Path(directory))

    def test_fetch_uses_minimal_post_and_distinct_legislature_id(self):
        data = sources()
        with tempfile.TemporaryDirectory() as directory, patch("packages.interface.session_inputs.HttpArtifactCache") as cls:
            cache = cls.return_value
            cache.metrics = {"staleFallbacks": 0}
            cache.fetch_json.side_effect = [(data[name], True) for name in ("legislators", "standing", "nonstanding", "types", "directory")]
            result, origins = fetch_sources(3, "https://bearbeta.legmt.gov", Path(directory))
            self.assertEqual(len(result), 5)
            first = cache.fetch_json.call_args_list[0]
            self.assertEqual(first.kwargs["method"], "POST")
            self.assertEqual(first.kwargs["payload"], {"sessionIds": [3]})
            self.assertTrue(origins["nonstanding"].endswith("legislatureId=9"))
            cache.fetch_json.side_effect = [(data["legislators"], False)]
            cache.metrics = {"staleFallbacks": 1}
            with self.assertRaises(ValueError):
                fetch_sources(3, "https://api.legmt.gov", Path(directory))


if __name__ == "__main__":
    unittest.main()
