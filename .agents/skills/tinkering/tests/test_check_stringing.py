"""Behavioural tests for scripts/check_stringing.py with synthetic G-code only."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_stringing as cs  # noqa: E402


def square(x0, y0, size, e):
    """Extrude a closed square outline starting at (x0, y0); returns lines and new E."""
    pts = [(x0 + size, y0), (x0 + size, y0 + size), (x0, y0 + size), (x0, y0)]
    out = []
    for x, y in pts:
        e += 0.5
        out.append(f'G1 X{x:.2f} Y{y:.2f} E{e:.4f}')
    return out, e


def two_islands(retract: bool, layers: int = 4, gap: float = 12.0) -> str:
    """Two 10 mm squares `gap` mm apart, hopped between on every layer."""
    g = ['; temperature = 210', '; retract_length = 6', 'M82', 'G92 E0']
    e = 0.0
    for k in range(layers):
        z = 0.2 * (k + 1)
        g.append(f'G1 Z{z:.2f}')
        # the return trip to island 1 on a new layer also crosses the gap
        # (the retract_layer_change case), so it needs its own retraction
        if retract and k:
            e -= 6
            g.append(f'G1 E{e:.4f} F2400')
        g.append('G1 X10 Y10')
        if retract and k:
            e += 6
            g.append(f'G1 E{e:.4f} F2400')
        sq, e = square(10, 10, 10, e)
        g += sq
        if retract:
            e -= 6
            g.append(f'G1 E{e:.4f} F2400')
        g.append(f'G1 X{20 + gap:.2f} Y10 F9000')       # hop across open air
        if retract:
            e += 6
            g.append(f'G1 E{e:.4f} F2400')
        sq, e = square(20 + gap, 10, 10, e)
        g += sq
    return '\n'.join(g) + '\n'


def one_island(layers: int = 4) -> str:
    g = ['M82', 'G92 E0']
    e = 0.0
    for k in range(layers):
        g.append(f'G1 Z{0.2 * (k + 1):.2f}')
        g.append('G1 X10 Y10')
        sq, e = square(10, 10, 10, e)
        g += sq
        g.append('G1 X12 Y12')                           # travel inside the part only
    return '\n'.join(g) + '\n'


class StringingTests(unittest.TestCase):
    def score(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, 't.gcode')
            p.write_text(text)
            return cs.score(p)

    def test_unretracted_gap_hops_are_flagged(self):
        s = self.score(two_islands(retract=False))
        self.assertGreater(s['air_crossings'], 0)
        self.assertEqual(s['unretracted_cross'], s['air_crossings'])
        self.assertGreater(s['air_travel_mm'], 20)

    def test_retracted_gap_hops_counted_but_not_unretracted(self):
        s = self.score(two_islands(retract=True))
        self.assertGreater(s['air_crossings'], 0)
        self.assertEqual(s['unretracted_cross'], 0)

    def test_layer_change_return_without_retract_is_caught(self):
        # retracting only on the in-layer hop still leaves the new-layer return trip bare
        text = two_islands(retract=True).replace('G1 Z0.40\nG1 E', 'G1 Z0.40\n;G1 E', 1)
        text = text.replace('G1 X10 Y10\nG1 E', 'G1 X10 Y10\n;G1 E', 1)
        self.assertGreaterEqual(self.score(text)['unretracted_cross'], 1)

    def test_wider_gap_scores_more_air(self):
        narrow = self.score(two_islands(True, gap=5))['air_travel_mm']
        wide = self.score(two_islands(True, gap=20))['air_travel_mm']
        self.assertGreater(wide, narrow)

    def test_single_island_has_no_air(self):
        s = self.score(one_island())
        self.assertEqual(s['air_crossings'], 0)

    def test_cli_fails_on_unretracted(self):
        with tempfile.TemporaryDirectory() as d:
            bad, good = Path(d, 'bad.gcode'), Path(d, 'good.gcode')
            bad.write_text(two_islands(False))
            good.write_text(two_islands(True))
            run = [sys.executable, str(ROOT / 'scripts/check_stringing.py')]
            self.assertEqual(subprocess.run(run + [str(good)], capture_output=True).returncode, 0)
            self.assertEqual(subprocess.run(run + [str(bad)], capture_output=True).returncode, 1)
            self.assertEqual(subprocess.run(run + [str(good), '--max-air-mm', '1'],
                                            capture_output=True).returncode, 1)


if __name__ == '__main__':
    unittest.main()
