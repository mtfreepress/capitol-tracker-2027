import unittest

from packages.data.action_normalizer import normalize_action
from packages.data.source_status import UnknownSourceStatus, action_name, bill_status_key


def status(name, result=None, category="First Chamber Committee Process", chamber="HOUSE"):
    return {"result": result, "billProgressCategory": {"description": category},
            "billStatusCode": {"name": name, "chamber": chamber,
                               "billProgressCategory": {"description": "Progress Stopped"}}}


class SourceStatusTest(unittest.TestCase):
    def test_separate_result_drives_workflow_flags(self):
        for result, advanced, failed in [("BILL_PASSED", True, False), ("BILL_NOT_PASSED", False, True)]:
            with self.subTest(result=result):
                action = normalize_action(identifier="HB 1", index=1, committee_names={},
                                          status=status("(H) Committee Executive Action", result))
                self.assertEqual(bool(action.get("advanced")), advanced)
                self.assertEqual(bool(action.get("failed")), failed)

    def test_failed_blast_does_not_advance_or_mark_bill_dead(self):
        action = normalize_action(identifier="HB 1", index=1, committee_names={},
                                 status=status("(H) Take from Committee; Place on 2nd Reading", "MOTION_FAILED"))
        self.assertFalse(action.get("advanced"))
        self.assertFalse(action.get("failed"))
        self.assertEqual(action["description"], "Take from Committee Motion Failed")

    def test_negative_amended_committee_report_is_not_a_positive_report(self):
        action = normalize_action(identifier="HB 1", index=1, committee_names={},
                                 status=status("(S) Committee Report", "BILL_NOT_CONCURRED_AS_AMENDED"))
        self.assertTrue(action["failed"])
        self.assertFalse(action.get("advanced"))

    def test_reconsideration_does_not_invent_destination_reading(self):
        self.assertEqual(action_name(status("(S) Reconsidered Previous Action", "REVOTE_ON_PREVIOUS_ACTION")),
                         "(S) Reconsidered Previous Action")

    def test_unknown_results_and_missing_required_results_are_rejected(self):
        for name, result in [("(H) 2nd Reading", "UNKNOWN"), ("(H) 2nd Reading", None),
                             ("(H) Tabled in Committee", "BILL_PASSED"), ("(H) Introduced", "UNKNOWN")]:
            with self.subTest(name=name, result=result), self.assertRaises(UnknownSourceStatus):
                action_name(status(name, result))

    def test_per_action_category_overrides_incorrect_code_default(self):
        s = status("(S) Referred to Committee", category="Second Chamber Committee Process", chamber="SENATE")
        self.assertEqual(bill_status_key({"billType": {"code": "HB"}, "draft": {"billStatuses": [s]}}),
                         "In Second House Committee--Nontabled")

    def test_table_in_second_chamber_and_failed_veto_are_distinct(self):
        for s, expected in [
            (status("(S) Tabled in Committee", "BILL_TABLED", "Progress Stopped", "SENATE"),
             "In Second House Committee--Tabled"),
            (status("(H) Veto Override", "VETO_NOT_OVERRIDDEN", "Governor's Veto Process"), "Probably Dead"),
            (status("(H) Signed by Governor", category="Law Finalization Process"), "Became Law"),
        ]:
            with self.subTest(expected=expected):
                self.assertEqual(bill_status_key({"billType": {"code": "HB"}, "draft": {"billStatuses": [s]}}), expected)

    def test_legacy_complete_labels_remain_unchanged(self):
        s = {"billStatusCode": {"name": "(S) 2nd Reading Concurred",
                                "billProgressCategory": {"description": "In Second House--Through 2nd Reading"}}}
        self.assertEqual(action_name(s), "(S) 2nd Reading Concurred")
        self.assertEqual(bill_status_key({"draft": {"billStatuses": [s]}}), "In Second House--Through 2nd Reading")

    def test_failed_readings_do_not_advance(self):
        for name, result, category, expected in [
            ("(H) 2nd Reading", "BILL_NOT_PASSED", "First Chamber 2nd Reading Process", "In First House--Out of Committee"),
            ("(H) 3rd Reading", "BILL_NOT_PASSED", "First Chamber 3rd Reading Process", "Probably Dead"),
            ("(S) 2nd Reading House Amendments", "BILL_NOT_CONCURRED_AS_AMENDED", "Second Chamber 2nd Reading Process", "In Second House--Out of Committee"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(bill_status_key({"draft": {"billStatuses": [status(name, result, category)]}}), expected)
