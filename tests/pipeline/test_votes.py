from __future__ import annotations

import unittest

from packages.interface.votes import bill_file_key, parse_bill_filter


class VoteAcquisitionHelpersTest(unittest.TestCase):
    def test_parses_bill_filters(self) -> None:
        self.assertEqual(parse_bill_filter(["hb 2", "SB-1"]), {"HB-2", "SB-1"})

    def test_builds_bill_file_key(self) -> None:
        self.assertEqual(bill_file_key({"billType": "HB", "billNumber": 2}), "HB-2")


if __name__ == "__main__":
    unittest.main()
