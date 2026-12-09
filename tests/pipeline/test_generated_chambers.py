from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from packages.data.generated_chambers import build_generated_chambers, chamber_leadership


class GeneratedChambersTest(unittest.TestCase):
    def test_builds_display_leadership_from_official_roster_titles(self) -> None:
        roster = [
            {
                "First Name": "Brandon",
                "Last Name": "Ler",
                "Display Name": "",
                "City": "Savage",
                "Title": "Speaker of the House",
                "Chamber": "House",
                "Party": "Republican",
            },
            {
                "First Name": "Matt",
                "Last Name": "Regier",
                "Display Name": "",
                "City": "Kalispell",
                "Title": "President of the Senate",
                "Chamber": "Senate",
                "Party": "Republican",
            },
        ]

        house = chamber_leadership(roster, chamber="house")
        senate = chamber_leadership(roster, chamber="senate")

        self.assertEqual(
            house,
            [
                {
                    "role": "Speaker of the House",
                    "key": "Brandon-Ler",
                    "name": "Brandon Ler",
                    "party": "R",
                    "locale": "Savage",
                }
            ],
        )
        self.assertEqual(senate[0]["role"], "Senate President")
        self.assertEqual(senate[0]["key"], "Matt-Regier")

    def test_build_writes_house_and_senate_pages(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            annotations = root / "annotations"
            roster = root / "roster.csv"
            output = root / "generated"
            annotations.mkdir()
            (annotations / "house.md").write_text("House text\n", encoding="utf-8")
            (annotations / "senate.md").write_text("Senate text\n", encoding="utf-8")
            with roster.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(
                    target,
                    fieldnames=[
                        "First Name",
                        "Last Name",
                        "Display Name",
                        "City",
                        "Title",
                        "Chamber",
                        "Party",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "First Name": "Brandon",
                        "Last Name": "Ler",
                        "Display Name": "",
                        "City": "Savage",
                        "Title": "Speaker of the House",
                        "Chamber": "House",
                        "Party": "Republican",
                    }
                )

            summary = build_generated_chambers(
                annotations=annotations,
                roster=roster,
                output=output,
            )
            house = json.loads((output / "house.json").read_text(encoding="utf-8"))
            senate = json.loads((output / "senate.json").read_text(encoding="utf-8"))

            self.assertEqual(summary["houseLeadership"], 1)
            self.assertEqual(summary["senateLeadership"], 0)
            self.assertEqual(house["text"], "House text")
            self.assertEqual(house["leadership"][0]["name"], "Brandon Ler")
            self.assertEqual(senate["text"], "Senate text")


if __name__ == "__main__":
    unittest.main()
