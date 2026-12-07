import copy
import json
import tempfile
import unittest
from pathlib import Path

from packages.data.action_normalizer import normalize_actions_for_bill
from packages.data.generated_calendar import build_calendar


class HearingScheduleTest(unittest.TestCase):
    def record(self):
        return {"id": 1372, "billType": {"code": "HB"}, "billNumber": 1,
                "draft": {"billStatuses": []}}

    def hearing(self, identity=1, time="2027-01-07T15:00:00", status=None):
        return {"id": identity, "billId": 1372, "status": status, "committeeMeeting": {
            "meetingTime": time, "location": "Room 102", "standingCommittee": {
                "id": 79, "sessionId": 3, "chamber": "HOUSE",
                "committeeDetails": {"committeeCode": {"name": "(H) Appropriations"}}}}}

    def normalize(self, root, hearings, record=None):
        path = root / "sessions/3/hearings/HB-1.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(hearings))
        return normalize_actions_for_bill(record or self.record(), committee_names={79: "House Appropriations"}, state=root, session_id=3)

    def test_future_hearing_without_status_row_reaches_calendar_with_actual_time(self):
        with tempfile.TemporaryDirectory() as directory:
            actions = self.normalize(Path(directory), [self.hearing()])
            self.assertEqual(actions[0]["committeeHearingTime"], "2027-01-07T15:00:00")
            self.assertEqual(actions[0]["committeeHearingLocation"], "Room 102")
            calendar = build_calendar(actions)
            self.assertIn("01-07-2027", calendar["dateMap"])
            self.assertEqual(len(calendar["dateMap"]["01-07-2027"]["hearings"]), 1)

    def test_links_existing_status_without_duplicating_hearing(self):
        record = self.record()
        record["draft"]["billStatuses"] = [{"id": 10, "timeStamp": "2027-01-06T10:00:00", "scheduledBillHearingId": 1,
            "standingCommitteeId": 79, "billStatusCode": {"name": "(H) Hearing"}}]
        with tempfile.TemporaryDirectory() as directory:
            actions = self.normalize(Path(directory), [self.hearing()], record)
            self.assertEqual(len(actions), 1)
            self.assertEqual(actions[0]["id"], "HB1-0001")
            self.assertEqual(actions[0]["date"], "01/07/2027")

    def test_cancellation_is_retained_in_history_but_not_scheduled(self):
        with tempfile.TemporaryDirectory() as directory:
            actions = self.normalize(Path(directory), [self.hearing(status="CANCELED")])
            self.assertEqual(actions[0]["description"], "Hearing Canceled")
            self.assertFalse(actions[0]["hearing"])
            self.assertEqual(build_calendar(actions)["dateKeys"], [])

    def test_multiple_same_day_hearings_and_rescheduling_are_not_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = self.hearing(); second = self.hearing(2, "2027-01-07T17:00:00")
            self.assertEqual(len(self.normalize(root, [first, second])), 2)
            first["committeeMeeting"]["meetingTime"] = "2027-01-08T10:00:00"
            actions = self.normalize(root, [first])
            self.assertIn("01-08-2027", build_calendar(actions)["dateKeys"])
            self.assertEqual(build_calendar(actions)["dateMap"]["01-07-2027"]["hearings"], [])

    def test_wrong_session_or_unknown_status_blocks_generation(self):
        for edit in ['session', 'status']:
            hearing = self.hearing()
            if edit == 'session': hearing["committeeMeeting"]["standingCommittee"]["sessionId"] = 2
            else: hearing["status"] = "NEW_UNKNOWN_STATUS"
            with self.subTest(edit=edit), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(ValueError):
                    self.normalize(Path(directory), [hearing])
