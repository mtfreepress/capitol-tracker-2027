import tempfile
import unittest
from pathlib import Path
from scripts.pipeline.build_astro import finish_compatibility_routes, stabilize_islands


class AstroCompatibilityTest(unittest.TestCase):
    def test_islands_are_stable_and_react_ids_match_hydration_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outputs = []
            for prefix, uid in [('r12', 'randomA'), ('r7', 'randomB')]:
                page = root / 'index.html'
                page.write_text(f'<astro-island uid="{uid}" prefix="{prefix}" props="{{}}"><label for="_{prefix}R0_">Name</label><input id="_{prefix}R0_"></astro-island>')
                stabilize_islands(root)
                outputs.append(page.read_text())
            self.assertEqual(*outputs)
            self.assertIn('prefix="r0"', outputs[0])
            self.assertIn('id="_r0R0_"', outputs[0])
            stabilize_islands(root)
            self.assertEqual(outputs[0], page.read_text())

    def test_preserves_both_error_outputs_without_a_next_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'compat-errors/custom-404/index.html'
            source.parent.mkdir(parents=True)
            source.write_text('<main>Custom error</main>')
            (root / '404.html').write_text('<h1>Generic error</h1>')
            finish_compatibility_routes(root)
            self.assertEqual((root / '404/index.html').read_text(), '<main>Custom error</main>')
            self.assertEqual((root / '404.html').read_text(), '<h1>Generic error</h1>')
            self.assertFalse((root / 'compat-errors').exists())

    def test_missing_astro_output_cannot_be_hidden_by_reference_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'Missing Astro'):
                finish_compatibility_routes(Path(directory))
