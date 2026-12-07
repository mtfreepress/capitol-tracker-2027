import unittest
from unittest.mock import patch

from packages.interface.references import build_lookup
from packages.data.generated_bills import requestor_name
from scripts.pipeline.deploy import upload_changed


class OfficialReferenceTest(unittest.TestCase):
    def sources(self):
        return {"standing": [{"id": 77, "committeeDetails": {"committeeCode": {"id": 5, "name": "House Committee"}}}],
                "requesterCommittees": [{"id": 2, "committeeDetails": {"committeeCode": {"id": 6, "name": "Interim Committee"}}}],
                "organizations": [{"id": 135, "name": "Agency requester"}], "elected": [],
                "calendarDays": [{"session": {"id": 3}, "calendarDay": 48, "calendarDate": "2027-03-11"},
                                 {"session": {"id": 3}, "calendarDay": 73, "calendarDate": "2027-04-12"}],
                "deadlineCodes": [{"id": 3, "description": "General Bills", "transmitOffsetDay": 48, "returnOffsetDay": 73}]}

    def test_resolves_requesters_by_type_and_id_instead_of_sponsor(self):
        refs = build_lookup(self.sources(), [{"sourceId": 8, "name": "Official requester"}], 3)
        for kind, identity, expected in [("AGENCY", 135, "Agency requester"), ("NON_STANDING_COMMITTEE", 2, "Interim Committee"),
                                         ("LEGISLATOR", 8, "Official requester"), ("AGENCY", 999, None)]:
            with self.subTest(kind=kind, identity=identity):
                record = {"draft": {"requesterType": kind, "requesterId": identity}}
                self.assertEqual(requestor_name(record, {"name": "Different sponsor"}, refs), expected)
        self.assertEqual(refs["requesters"]["NON_STANDING_COMMITTEE"]["6"], "Interim Committee")

    def test_uses_official_calendar_mapping_and_rejects_wrong_sessions(self):
        data = self.sources()
        refs = build_lookup(data, [], 3)
        self.assertEqual(refs["deadlines"]["3"]["transmittalDeadline"], "2027-03-11")
        self.assertEqual(refs["deadlines"]["3"]["secondHouseReturnIfAmendedDeadline"], "2027-04-12")
        data["calendarDays"][0]["session"]["id"] = 2
        with self.assertRaises(ValueError):
            build_lookup(data, [], 3)

    def test_sdk_uploads_complete_dependencies_before_pointer(self):
        manifest = {key: {"source": key, "contentType": "application/json"}
                    for key in ("index.html", "data/releases/abc/data.json", "data/current.json")}
        with patch.dict("os.environ", {"CAPITOL_SDK_UPLOADS": "1"}), patch("boto3.client") as factory:
            upload_changed(manifest, list(manifest), "bucket", "staging")
        calls = factory.return_value.upload_file.call_args_list
        self.assertEqual(calls[-1].args[2], "staging/data/current.json")
        self.assertEqual(calls[-1].kwargs["ExtraArgs"]["ServerSideEncryption"], "AES256")
