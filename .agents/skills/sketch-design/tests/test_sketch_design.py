import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, os.path.join(ROOT, "scripts")); sys.dont_write_bytecode = True
import cv2, numpy as np
import region as rg
from pencil import Sheet
from view3d import render

class Shapes(unittest.TestCase):
    def setUp(self): rg.set_grid(-10, -10, 10, 10, 40)
    def test_gap_wall_and_size(self):
        a, b = rg.box(-5, -5, 0, 5), rg.box(1.5, -5, 5, 5)
        self.assertAlmostEqual(a.gap(b), 1.5, delta=.06); self.assertAlmostEqual(a.area, 50, delta=.8)
        self.assertAlmostEqual(rg.box(-5, -5, 5, 5).wall_around(rg.box(-3, -3, 3, 3)), 2, delta=.06)
    def test_thin_lines_are_found(self):
        self.assertGreater(rg.box(-5, 0, 5, .3).share_thinner_than(.4), .9); self.assertLess(rg.box(-5, 0, 5, .8).share_thinner_than(.4), .05)
    def test_shape_outside_the_area_is_refused(self):
        with self.assertRaises(ValueError): rg.box(0, 0, 11, 5)
    def test_polygons_keep_holes_and_drop_bumps(self):
        g = rg.box(-5, -5, 5, 5)-rg.disc(0, 0, 2); p = g.polygons(); self.assertEqual((len(p), len(p[0])), (1, 2))
        c = rg.box(-5, -5, 5, 5); y, x = np.where(c.m); c.m[y.min()-1, 400:403] = 1
        self.assertEqual(len(c.polygons()[0][0]), 4)
    def test_lettering_width(self):
        g = rg.lettering("Ab", 8, 0, -2, fatten=.1); b = g.bounds; self.assertAlmostEqual(b[2]-b[0], 8, delta=.1); self.assertAlmostEqual((b[0]+b[2])/2, 0, delta=.06)

class Page(unittest.TestCase):
    def test_label_clashes_are_reported(self):
        s = Sheet(400, 200); s.text(50, 50, "first label"); s.text(60, 55, "second label"); s.text(380, 150, "runs off")
        r = s.check(); self.assertTrue(any("overlap" in x for x in r)); self.assertTrue(any("off the page" in x for x in r))
        t = Sheet(400, 200); t.text(50, 50, "one"); t.text(50, 120, "two"); self.assertEqual(t.check(), [])
    def test_3d_view_draws_the_part_only(self):
        h = np.zeros((200, 200), np.float32); h[60:140, 60:140] = 5; z = np.zeros_like(h)
        im = render(h, (h > 0).astype(np.float32), z, z, -10, 10, 10, (400, 400), 14, -25, 40, (0, 0, 2)); self.assertEqual(im.shape, (200, 200, 4))
        self.assertGreater(im[80:120, 80:120, 3].mean(), 5); self.assertEqual(im[:8, :, 3].max(), 0)

class Tools(unittest.TestCase):
    def test_trace_reference_levels_a_line(self):
        with tempfile.TemporaryDirectory() as d:
            im = np.full((100, 100, 3), 40, np.uint8); cv2.line(im, (20, 30), (80, 60), (0, 0, 255), 3); cv2.imwrite(f"{d}/a.png", im)
            subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "trace_reference.py"), f"{d}/a.png", f"{d}/b.png", "--zoom", "4", "--base", "20,30,80,60", "--colour", "red"], check=True, capture_output=True)
            b = cv2.imread(f"{d}/b.png")[:, 60:340].astype(int).sum(2); rows = [int(b[:, c].argmax()) for c in (100, 190)]; self.assertLess(abs(rows[0]-rows[1]), 8)
    def test_example_runs_and_passes_its_checks(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, os.path.join(ROOT, "assets", "example", "make_sketch.py"), d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout+r.stderr); 
            with open(f"{d}/geometry.json") as f: g = json.load(f)
            self.assertEqual(g["problems"], []); self.assertTrue(g["shapes"]["star"])
            with open(f"{d}/sketch.svg") as f: self.assertIn("<svg", f.read(200))
if __name__ == "__main__": unittest.main()
