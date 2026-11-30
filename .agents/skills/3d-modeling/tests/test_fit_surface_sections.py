import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from fit_surface_sections import fit

FIXTURE = ROOT / 'tests/fixtures/synthetic-sections.json'


class SectionFit(unittest.TestCase):
    def test_cli_preserves_envelope_and_recovers_front(self):
        recipe = json.loads(FIXTURE.read_text())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'result.json'
            subprocess.run([sys.executable, str(ROOT / 'scripts/fit_surface_sections.py'),
                            str(FIXTURE), str(path)], check=True)
            result = json.loads(path.read_text())
        self.assertEqual(result[0]['points'], recipe['sections'][0]['current'])
        for row, fitted in zip(recipe['sections'], result):
            self.assertEqual(row['depth'], fitted['depth'])
            for bound in (min, max):
                self.assertAlmostEqual(bound(y for x, y in row['current']),
                                       bound(y for x, y in fitted['points']))
        row = recipe['sections'][-1]
        def normalized(points):
            low = min(y for x, y in points)
            height = max(y for x, y in points) - low
            return [(x, (y-low)/height) for x, y in points]
        for target, actual in zip(normalized(row['donor']), normalized(result[-1]['points'])):
            for expected, observed in zip(target, actual):
                self.assertAlmostEqual(expected, observed)
        self.assertNotEqual(row['current'], result[-1]['points'])

    def test_rejects_broken_correspondence(self):
        recipe = json.loads(FIXTURE.read_text())
        recipe['sections'][-1]['donor'].pop()
        with self.assertRaises(ValueError):
            fit(recipe)
