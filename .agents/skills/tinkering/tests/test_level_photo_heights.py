"""Synthetic check of scripts/level_photo_heights.py: rows generated from a known level camera are inverted exactly."""
import os, sys, json, subprocess, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import level_photo_heights as lph

C, H = 500.0, 60.0                      # centre row, camera height (mm)
def row(z, s): return C + (H - z) * s   # level camera: row of a point at height z on an object at scale s


class LevelPhoto(unittest.TestCase):
    def setUp(self):
        self.d = {"image_rows": 1000, "centre_row": None,
                  "references": [dict(name='near', top=row(90, 8.0), bottom=row(0, 8.0), height_mm=90),
                                 dict(name='far', top=row(50, 5.0), bottom=row(0, 5.0), height_mm=50)],
                  "targets": [dict(name='box', rows=dict(top=row(70, 10.0), mid=row(55, 10.0), bottom=row(30, 10.0)),
                                   scale=dict(span=['top', 'bottom'], mm=40))]}

    def test_camera_height_and_target_heights(self):
        r = lph.solve(self.d)
        self.assertAlmostEqual(r['camera_height_mm'], 60.0, places=9); self.assertAlmostEqual(r['camera_height_spread_mm'], 0.0, places=9)
        hz = r['targets'][0]['heights_mm']
        for k, z in (('top', 70), ('mid', 55), ('bottom', 30)):
            self.assertAlmostEqual(hz[k][0], z, places=9); self.assertAlmostEqual(hz[k][1], z, places=9)

    def test_scale_range_brackets_the_answer_and_rows_near_centre_are_robust(self):
        self.d['targets'][0]['scale'] = dict(span=['top', 'bottom'], mm=[36, 44])
        hz = lph.solve(self.d)['targets'][0]['heights_mm']
        self.assertLess(hz['bottom'][0], 30); self.assertGreater(hz['bottom'][1], 30)
        self.assertLess(hz['mid'][1] - hz['mid'][0], hz['bottom'][1] - hz['bottom'][0])   # nearer the centre row = tighter

    def test_cli_example_runs(self):
        out = subprocess.run([sys.executable, os.path.join(HERE, '..', 'scripts', 'level_photo_heights.py'), '--example'], capture_output=True, text=True)
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: f.write(out.stdout)
        res = subprocess.run([sys.executable, os.path.join(HERE, '..', 'scripts', 'level_photo_heights.py'), f.name], capture_output=True, text=True)
        os.unlink(f.name); self.assertEqual(res.returncode, 0); self.assertIn('camera height', res.stdout)


if __name__ == '__main__':
    unittest.main()
