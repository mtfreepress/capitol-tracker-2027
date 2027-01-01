import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from packages.data.reference import apply_review, build, digest, encode
from packages.data import reference_store as store
from packages.interface.reference_sources import acquire
from packages.interface.cache import HttpArtifactCache

FIXTURE = Path(__file__).parents[1] / "fixtures/reference-v1"
SESSION = Path("reference/v1/sessions/3")
CONFIG = dict(sessionId=3, sessionOrdinal=20271, legislatureOrdinal=70, legislatureId=3, sessionYear=2027, siteYear=2027)


def source():
    session = dict(id=3, ordinals="20271", startDate="2027-01-04", legislature=dict(id=3, ordinals="70"))
    return dict(legislators=[dict(id=i, chamber="HOUSE", firstName=name, lastName="Example",
                                  district=dict(number=i), position="SPEAKER", emailAddress="secret",
                                  sessionMemberships=[dict(session=session)]) for i, name in [(1, "A"), (2, "B")]],
                standing=[dict(id=41, sessionId=3, chamber="HOUSE",
                               committeeDetails=dict(committeeCode=dict(name="Test", code="TEST")),
                               memberships=[dict(id=i, legislatorId=i, type=dict(code="VC")) for i in (1, 2)],
                               staffMemberships=[dict(id=1, staffId=1), dict(id=2, staffId=8)])],
                staff=[dict(id=1, firstName="Other", lastName="Person", phoneNumber="secret")],
                bills=[dict(id=901, sessionId=3, billType=dict(code="HB"), billNumber=12, sponsorId=1)],
                observations={})


def pair():
    path = FIXTURE / SESSION
    m = store.parse((path / "latest.json").read_bytes())
    r, b = store.read_pair(path, m, 3)
    return m, r, b, {"source_dates": {}}


class ReferenceTest(unittest.TestCase):
    def test_contract(self):
        manifest, roster, bills, _ = pair()
        self.assertEqual(encode(manifest), (FIXTURE / SESSION / "latest.json").read_bytes())
        for case in json.loads((FIXTURE / "invalid.json").read_text()):
            with self.subTest(case=case):
                docs = copy.deepcopy(dict(manifest=manifest, roster=roster, bills=bills))
                target = docs
                for k in case["path"][:-1]:
                    target = target[k]
                target[case["path"][-1]] = case["value"]
                kind = case["path"][0]
                if kind != "manifest":
                    docs["manifest"][kind]["sha256"] = digest(docs[kind])
                with self.assertRaises(ValueError):
                    store.validate(**docs, sid=3)
        with self.assertRaises(ValueError):
            store.parse('{"id":1,"id":2}')
        roster["memberships"] *= 2
        manifest["roster"]["sha256"] = digest(roster)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            store.validate(manifest, roster, bills, 3)

    def test_observation(self):
        data = source()
        data["standing"][0]["memberships"].append(dict(id=3, legislatorId=1, type=dict(code="CH")))
        _, r, b, a = build(CONFIG, data, overrides={"lawmakers": {"1": {"name": "New Example", "note": "secret"}}},
                           profiles={(1, "New Example"): "same", (2, "B Example"): "same"})
        first = r["legislators"][0]
        self.assertEqual(first["aliases"], ["A Example"])
        self.assertIsNone(first["profile_key"])
        self.assertIsNone(first["terms"][0]["position"])
        self.assertEqual(len(a["issues"]["duplicate_leadership"]), 1)
        self.assertEqual([m["role_code"] for m in r["memberships"]], ["VC", "VC", "CH"])
        self.assertEqual(r["coverage"]["staff"], "partial")
        self.assertEqual(r["staff"][0]["name"], "Other Person")
        self.assertNotIn(b"secret", encode([r, b]))
        self.assertEqual(b["bills"][0]["sponsor_id"], 1)
        self.assertIsNone(b["bills"][0]["carrier_id"])
        data["bills"][0]["carrierId"] = 1
        self.assertEqual(build(CONFIG, data)[2]["bills"][0]["carrier_id"], 1)

    def test_disjoint_terms_and_vacancy(self):
        _, r, _, a = build(CONFIG, source())
        def record(pid, start, end):
            return dict(source="Minutes", date="2027-03-02", reason="Seat change", entity="term" if pid else "vacancy",
                        id=pid, chamber="H", district=1, start=start, end=end)
        apply_review(r, dict(session_id=3, records=[
            record(1, "2027-01-04", "2027-01-10"), record(None, "2027-01-10", "2027-01-12"),
            record(2, "2027-01-12", "2027-02-01"), record(1, "2027-02-01", None)]), a)
        self.assertEqual(len(r["legislators"][0]["terms"]), 2)
        self.assertEqual(r["legislators"][1]["terms"][0]["district"], 1)
        self.assertEqual(a["review"][1]["entity"], "vacancy")

    def test_sources(self):
        for label in ("standing", "bills"):
            d = source()
            d[label][0]["sessionId"] = 4
            with self.assertRaises(ValueError):
                build(CONFIG, d)
        d = source()
        d["bills"] = dict(content=d["bills"], last=False)
        with self.assertRaises(ValueError):
            build(CONFIG, d)
        d = source()
        del d["standing"][0]["memberships"]
        with self.assertRaisesRegex(ValueError, "missing memberships"):
            build(CONFIG, d)
        d["standing"][0]["memberships"] = []
        self.assertEqual(build(CONFIG, d)[1]["memberships"], [])
        with self.assertRaisesRegex(ValueError, "mass loss"):
            store.changes({"bills": [{"id": i} for i in range(10)]}, {**build(CONFIG, d)[1], "bills": []})

    def test_offline_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen", side_effect=AssertionError):
            root = Path(tmp)
            cache = HttpArtifactCache(root)
            d = source()
            del d["standing"][0]["memberships"]
            for key, value in [("3/legislators", d["legislators"]), ("3/standing", d["standing"]),
                               ("3/nonstanding", []), ("sessions/3/bills", d["bills"]),
                               ("3/person/1", [dict(id=1, standingCommittee=dict(id=41, sessionId=3),
                                                    legislatorId=1, type=dict(code="CH"))]), ("3/person/2", [])]:
                if key in ("3/legislators", "sessions/3/bills"):
                    value = dict(content=value, number=0, last=True, totalElements=len(value))
                cache._store(key, encode(value), source_url=None, etag=None, last_modified=None)
            data = acquire(3, root)
            self.assertEqual(data["requests"], 0)
            self.assertEqual(len(build(CONFIG, data)[1]["memberships"]), 1)

    def test_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = pair()
            first = store.publish(root, 3, original)
            self.assertEqual(store.publish(root, 3, pair()), first)
            m, r, b, a = pair()
            b["bills"][0]["carrier_id"] = 101
            m["checked_at"] = "2027-01-14T16:00:00Z"
            m["bills"]["sha256"] = digest(b)
            latest = root / SESSION / "latest.json"
            with patch.object(store, "read_pair", side_effect=[original[1:3], OSError("interrupted")]):
                with self.assertRaises(OSError):
                    store.publish(root, 3, (m, r, b, a))
            self.assertEqual(latest.read_bytes(), encode(first))
            store.publish(root, 3, (m, r, b, a))
            self.assertEqual(store.publish(root, 3), first)
            self.assertEqual(latest.read_bytes(), encode(first))
            m["checked_at"] = "2027-01-13T16:00:00Z"
            with self.assertRaisesRegex(ValueError, "out of order"):
                store.publish(root, 3, (m, r, b, a))
            (root / SESSION / "bills" / (first["bills"]["sha256"] + ".json")).write_bytes(encode(b))
            with self.assertRaisesRegex(ValueError, "corrupt"):
                store.read_pair(root / SESSION, first, 3)

    def test_fixture_command_repeats_without_network(self):
        from scripts.pipeline.reference import main
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = source()
            data["observations"] = dict.fromkeys(("legislators", "standing", "bills"), "2027-01-12T12:00:00Z")
            for label, value in data.items():
                (root / (label + ".json")).write_bytes(encode(value))
            args = ["reference", "--config", "config/session-2027.json", "--output", str(root),
                    "--fixtures", str(root), "--as-of", "2027-01-12T13:00:00Z"]
            with patch("sys.argv", args), patch("socket.socket", side_effect=AssertionError), patch("builtins.print"):
                main()
                latest = root / SESSION / "latest.json"
                first = latest.read_bytes()
                main()
                self.assertEqual(first, latest.read_bytes())
                args[-1] = "2027-01-12T13:20:00Z"
                main()
                second = store.parse(latest.read_bytes())
                self.assertNotEqual(first, latest.read_bytes())
                self.assertEqual(store.parse(first)["roster"], second["roster"])
                data["bills"][0]["sessionId"] = 2
                (root / "bills.json").write_bytes(encode(data["bills"]))
                with self.assertRaises(ValueError):
                    main()
                self.assertEqual(second, store.parse(latest.read_bytes()))

    def test_kinds_missing_bill_and_history(self):
        data = source()
        data["nonstanding"] = [dict(data["standing"][0], legislatureId=3)]
        data["nonstanding"][0].pop("sessionId")
        data["standing"].append(dict(data["standing"][0], id=77,
                                     committeeDetails=dict(committeeCode=dict(code="CWH", name="Committee of the Whole"))))
        _, roster, bills, audit = build(dict(CONFIG, siteYear=2029), data,
                                        profiles={(1, "A Example"): "A-Example"})
        self.assertIsNone(roster["legislators"][0]["profile_key"])
        self.assertEqual([c["kind"] for c in roster["committees"]], ["standing", "nonstanding"])
        self.assertEqual(audit["issues"]["whole_excluded"], [77])
        changed = store.changes(bills, {**roster, "bills": []})
        self.assertEqual(changed["bills"]["lost"], ["/901"])
        data["nonstanding"][0]["legislatureId"] = 5
        with self.assertRaises(ValueError):
            build(CONFIG, data)
