import tempfile
import unittest
from pathlib import Path
from scripts.pipeline.build_astro import finish_compatibility_routes


class AstroCompatibilityTest(unittest.TestCase):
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
