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
        self.assertEqual(phases[1].command, ("./refresh-inputs.sh",))
        self.assertEqual(
            [phase.name for phase in phases],
            [
                "Acquire Montana API source snapshot",
                "Refresh legacy normalized UI data",
                "Build compact runtime indexes",
                "Build document indexes",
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

        self.assertEqual(len(phases), 5)
        self.assertNotIn(("./refresh-inputs.sh",), [phase.command for phase in phases])
        self.assertEqual(
            phases[-3].command,
            (sys.executable, "-m", "packages.data.release"),
        )

    def test_can_refresh_legacy_data_without_state_acquisition(self) -> None:
        phases = build_phases(
            acquire_state=False,
            refresh_legacy_normalized_data=True,
        )

        self.assertEqual(phases[0].command, ("./refresh-inputs.sh",))
        self.assertNotIn(
            (sys.executable, "-m", "packages.interface.acquire", "--no-parity"),
            [phase.command for phase in phases],
        )


if __name__ == "__main__":
    unittest.main()
