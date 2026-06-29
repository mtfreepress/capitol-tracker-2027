from __future__ import annotations

import unittest

from packages.interface.people import legislator_lookup


class PeopleAcquisitionTest(unittest.TestCase):
    def test_builds_legislator_lookup(self) -> None:
        lookup = legislator_lookup(
            [
                {
                    "id": 1,
                    "firstName": "Jane",
                    "lastName": "Doe",
                    "politicalParty": {"code": "D"},
                    "district": {"chamber": "HOUSE", "number": 1},
                    "chamber": "HOUSE",
                }
            ]
        )

        self.assertEqual(lookup["1"]["name"], "Jane Doe")
        self.assertEqual(lookup["1"]["party"], "D")
        self.assertEqual(lookup["1"]["district"]["number"], 1)


if __name__ == "__main__":
    unittest.main()
