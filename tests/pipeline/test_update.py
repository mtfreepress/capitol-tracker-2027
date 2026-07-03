from __future__ import annotations

import sys
import unittest

from scripts.pipeline.update import build_phases


class UpdatePipelineTest(unittest.TestCase):
    def test_default_pipeline_acquires_then_prepares_and_validates(self) -> None:
        phases = build_phases(
            acquire_state=True,
            refresh_legacy_normalized_data=True,
        )

        self.assertEqual(
            phases[0].command,
            (sys.executable, "-m", "packages.interface.acquire", "--no-parity"),
        )
        self.assertEqual(
            phases[1].command,
            (sys.executable, "-m", "packages.interface.people"),
        )
        self.assertEqual(
            phases[2].command,
            (sys.executable, "-m", "packages.interface.votes"),
        )
        self.assertEqual(
            phases[3].command,
            (sys.executable, "-m", "packages.interface.legacy_normalized"),
        )
        self.assertEqual(
            [phase.name for phase in phases],
            [
                "Acquire Montana API source snapshot",
                "Acquire Montana API legislator source",
                "Acquire Montana API vote source",
                "Refresh legacy normalized UI data",
                "Report local source coverage",
                "Compare local action normalization",
                "Build generated local actions",
                "Build generated calendar",
                "Build generated bill preview",
                "Build generated article page data",
                "Build generated governor page data",
                "Build generated chamber page data",
                "Build generated static page data",
                "Build generated committee collection preview",
                "Build generated vote analysis",
                "Build generated lawmaker collection preview",
                "Report vote coverage",
                "Build compact runtime indexes",
                "Build document indexes",
                "Validate normalized UI inputs",
                "Build immutable data release",
                "Validate data release",
                "Compare release with local UI data",
            ],
        )

    def test_offline_pipeline_skips_only_acquisition(self) -> None:
        phases = build_phases(
            acquire_state=False,
            refresh_legacy_normalized_data=False,
        )

        self.assertEqual(len(phases), 19)
        self.assertNotIn(
            (sys.executable, "-m", "packages.interface.legacy_normalized"),
            [phase.command for phase in phases],
        )
        self.assertIn(
            (sys.executable, "-m", "packages.data.normalized"),
            [phase.command for phase in phases],
        )
        self.assertEqual(phases[-3].command, (sys.executable, "-m", "packages.data.release"))

    def test_can_refresh_legacy_data_without_state_acquisition(self) -> None:
        phases = build_phases(
            acquire_state=False,
            refresh_legacy_normalized_data=True,
        )

        self.assertEqual(
            phases[0].command,
            (sys.executable, "-m", "packages.interface.legacy_normalized"),
        )
        self.assertNotIn(
            (sys.executable, "-m", "packages.interface.acquire", "--no-parity"),
            [phase.command for phase in phases],
        )
        self.assertNotIn(
            (sys.executable, "-m", "packages.interface.people"),
            [phase.command for phase in phases],
        )
        self.assertNotIn(
            (sys.executable, "-m", "packages.interface.votes"),
            [phase.command for phase in phases],
        )


if __name__ == "__main__":
    unittest.main()
