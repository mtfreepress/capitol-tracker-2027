from __future__ import annotations

import sys
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.pipeline.update import Phase, build_phases, run_pipeline


class UpdatePipelineTest(unittest.TestCase):
    def test_selected_canvass_is_refreshed_before_lawmaker_generation_even_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            (root / "config/session.json").write_text(json.dumps({"inputFiles": {"electionResults": "inputs/raw-results/2026-general.csv"}}))
            with patch("scripts.pipeline.update.ROOT", root):
                commands = [phase.command for phase in build_phases(acquire_state=False)]
            imported = commands.index((sys.executable, "-m", "packages.data.election_results"))
            self.assertLess(imported, commands.index((sys.executable, "-m", "packages.data.generated_lawmakers")))

    def test_failed_phase_retains_timing_and_http_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report.json"
            def fail(command, **kwargs):
                Path(kwargs["env"]["CAPITOL_HTTP_METRICS"]).write_text('{"requests": 4, "staleFallbacks": 1}\n')
                raise subprocess.CalledProcessError(1, command)
            with (
                patch("scripts.pipeline.update.build_phases", return_value=[Phase("Acquire", ("acquire",)), Phase("Deploy", ("deploy",))]),
                patch("scripts.pipeline.update.subprocess.run", side_effect=fail) as run,
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    run_pipeline(acquire_state=True, refresh_legacy_normalized_data=False, report_path=report)
            self.assertEqual(run.call_count, 1)
            result = json.loads(report.read_text())
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["phases"][0]["status"], "failed")
            self.assertGreaterEqual(result["seconds"], 0)
            self.assertEqual(result["sourceHttp"]["requests"], 4)
            self.assertEqual(result["sourceHttp"]["staleFallbacks"], 1)

    def test_relationship_model_is_activated_only_after_successful_build(self):
        environments = []
        phases = [Phase("Validate source acquisition", ("source",)),
                  Phase("Build normalized relationship repository", ("model",)),
                  Phase("Generate", ("project",))]
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"CAPITOL_RELATIONSHIPS": "stale.sqlite"}), patch(
                "scripts.pipeline.update.build_phases", return_value=phases
            ), patch("scripts.pipeline.update.subprocess.run", side_effect=lambda *args, **kwargs: environments.append(dict(kwargs['env']))):
                run_pipeline(acquire_state=False, report_path=Path(directory) / 'report.json')
        self.assertNotIn('CAPITOL_RELATIONSHIPS', environments[0])
        self.assertNotIn('CAPITOL_RELATIONSHIPS', environments[1])
        self.assertTrue(environments[2]['CAPITOL_RELATIONSHIPS'].endswith('/relationships/model.sqlite'))

    def test_reconciliation_rejects_offline_execution(self) -> None:
        with patch("scripts.pipeline.update.subprocess.run") as run:
            with self.assertRaises(ValueError):
                run_pipeline(acquire_state=False, reconcile=True)
        run.assert_not_called()

    def test_pipeline_propagates_and_records_acquisition_mode(self) -> None:
        for reconcile in (False, True):
            with self.subTest(reconcile=reconcile), tempfile.TemporaryDirectory() as directory:
                report = Path(directory) / "report.json"
                with (
                    patch.dict("os.environ", {"CAPITOL_ACQUISITION_MODE": "reconcile"}),
                    patch("scripts.pipeline.update.build_phases", return_value=[Phase("Acquire", ("acquire",))]),
                    patch("scripts.pipeline.update.subprocess.run") as run,
                ):
                    run_pipeline(acquire_state=True, reconcile=reconcile, report_path=report)
                mode = "reconcile" if reconcile else "incremental"
                self.assertEqual(run.call_args.kwargs["env"]["CAPITOL_ACQUISITION_MODE"], mode)
                self.assertEqual(json.loads(report.read_text())["acquisitionMode"], mode)

    def test_default_pipeline_acquires_documents_without_legacy_bridge(self) -> None:
        phases = build_phases(acquire_state=True)
        commands = [phase.command for phase in phases]
        self.assertIn((sys.executable, "-m", "packages.interface.documents"), commands)
        self.assertFalse(any("legacy" in " ".join(command) for command in commands))
        normalization = next(i for i, command in enumerate(commands) if "packages.data.source_normalization" in command)
        actions = next(i for i, command in enumerate(commands) if "packages.data.generated_actions" in command)
        self.assertLess(normalization, actions)
        relationships = next(i for i, command in enumerate(commands) if "packages.data.relationships" in command)
        self.assertLess(normalization, relationships)
        self.assertLess(relationships, actions)
        release = next(i for i, command in enumerate(commands) if "packages.data.release" in command)
        runtime = next(i for i, command in enumerate(commands) if "scripts/generate-runtime-indexes.mjs" in command)
        self.assertLess(release, runtime)

    def test_offline_pipeline_has_no_acquisition_or_legacy_inputs(self) -> None:
        phases = build_phases(acquire_state=False)
        commands = [phase.command for phase in phases]
        self.assertEqual(
            [command for command in commands if "packages.interface." in " ".join(command)],
            [(sys.executable, "-m", "packages.interface.session_setup", "--offline")],
        )
        self.assertFalse(any("src/data" in " ".join(command) for command in commands))
        self.assertIn((sys.executable, "-m", "packages.data.generated_header"), commands)

    def test_legacy_comparisons_are_explicit(self) -> None:
        phases = build_phases(acquire_state=False, compare_legacy=True)
        self.assertEqual(phases[-1].command, (sys.executable, "scripts/pipeline/parity.py"))
        self.assertFalse(any("packages.interface.legacy_normalized" in phase.command for phase in phases))

    def test_can_refresh_legacy_data_without_state_acquisition(self) -> None:
        phases = build_phases(
            acquire_state=False,
            refresh_legacy_normalized_data=True,
        )

        self.assertIn(
            (sys.executable, "-m", "packages.interface.legacy_normalized"),
            [phase.command for phase in phases],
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
