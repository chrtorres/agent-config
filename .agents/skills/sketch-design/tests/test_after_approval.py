"""The tools used between an approved sketch and the test print. Set PRUSA_SLICER to a PrusaSlicer 2.6+ program to include the slicing test."""
import os, struct, subprocess, sys, tempfile, unittest, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); SC = os.path.join(ROOT, "scripts"); sys.path.insert(0, SC); sys.dont_write_bytecode = True
import numpy as np
import compare_model as cm, plot_toolpath as pt, support_3mf as s3

def stl(path, tris):
    with open(path, "wb") as f:
        f.write(b" "*80+struct.pack("<I", len(tris)))
        for t in tris:
            a, b, c = map(np.array, t); n = np.cross(b-a, c-a).astype(float); n /= np.linalg.norm(n) or 1; f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
def hull(bottom, top):
    """Closed solid between two 4-corner loops."""
    v = list(bottom)+list(top); return [tuple(v[i] for i in t) for t in s3.CUBE]
def brick(x0, x1, y0, y1, z0, z1): return hull(*[[(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)] for z in (z0, z1)])
def run(script, *a): return subprocess.run([sys.executable, os.path.join(SC, script), *map(str, a)], capture_output=True, text=True)
L_SHAPE = brick(0, 20, 0, 10, 0, 2)+brick(2, 6, 2, 8, 2, 5)          # a step near one corner: any flip or turn shows

class Compare(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = self.t.name; res, x0, y1 = 10, -1, 11; h = np.zeros((120, 220), np.float32)
        box = lambda a, b, c, d, z: h.__setitem__((slice((y1-d)*res, (y1-c)*res), slice((a-x0)*res, (b-x0)*res)), z)
        box(0, 20, 0, 10, 2); box(2, 6, 2, 8, 5); cm.save_heightmap(f"{self.d}/h.npz", h, res, x0, y1)
    def tearDown(self): self.t.cleanup()
    def test_right_model_matches(self):
        stl(f"{self.d}/a.stl", L_SHAPE); r = run("compare_model.py", f"{self.d}/a.stl", f"{self.d}/h.npz"); self.assertEqual(r.returncode, 0, r.stdout+r.stderr); self.assertIn("MATCH", r.stdout)
    def test_other_axes_match_when_named(self):
        turn = [tuple((-p[1], p[0], p[2]) for p in t) for t in L_SHAPE]; stl(f"{self.d}/a.stl", turn)
        self.assertEqual(run("compare_model.py", f"{self.d}/a.stl", f"{self.d}/h.npz", "--sketch-x=y", "--sketch-y=-x").returncode, 0)
        self.assertEqual(run("compare_model.py", f"{self.d}/a.stl", f"{self.d}/h.npz").returncode, 1)
    def test_wrong_depth_is_caught(self):
        stl(f"{self.d}/a.stl", brick(0, 20, 0, 10, 0, 2)+brick(2, 6, 2, 8, 2, 4.5)); self.assertEqual(run("compare_model.py", f"{self.d}/a.stl", f"{self.d}/h.npz").returncode, 1)
    def test_mirrored_export_is_named(self):
        h = np.load(f"{self.d}/h.npz"); g = np.zeros((120, 420), np.float32); g[:, 200:420] = h["h"]; cm.save_heightmap(f"{self.d}/w.npz", g, 10, -21, 11)
        stl(f"{self.d}/a.stl", [tuple((-p[0], p[1], p[2]) for p in t) for t in L_SHAPE]); r = run("compare_model.py", f"{self.d}/a.stl", f"{self.d}/w.npz")
        self.assertEqual(r.returncode, 1); self.assertIn("mirrored left-right", r.stdout)

class SmallDetail(unittest.TestCase):
    def test_small_mirrored_engraving_on_a_big_part_is_caught(self):
        """0.7 % of the area is enough to show a mirrored mark."""
        with tempfile.TemporaryDirectory() as d:
            h = np.zeros((420, 820), np.float32); h[10:410, 10:810] = 3; h[100:140, 100:170] = 4; cm.save_heightmap(f"{d}/h.npz", h, 10, -41, 21)
            ok = brick(-40, 40, -20, 20, 0, 3)+brick(-32+1, -25+1, 7, 11, 3, 4); stl(f"{d}/a.stl", ok); self.assertEqual(run("compare_model.py", f"{d}/a.stl", f"{d}/h.npz").returncode, 0)
            stl(f"{d}/b.stl", [tuple((-p[0], p[1], p[2]) for p in t) for t in ok]); r = run("compare_model.py", f"{d}/b.stl", f"{d}/h.npz"); self.assertEqual(r.returncode, 1); self.assertIn("mirrored", r.stdout)

class Toolpath(unittest.TestCase):
    def test_relative_and_absolute_extrusion_read_the_same(self):
        head = "G1 X0 Y0 E9\n;Z:0.4\n;TYPE:External perimeter\n;WIDTH:0.42\n"; rel = "M83\n"+head+"G1 X10 Y0 E1\nG1 X20 Y0\nG1 X20 Y5 E1\n"; ab = "M82\n"+head+"G92 E0\nG1 X10 Y0 E1\nG1 X20 Y0\nG1 X20 Y5 E2\n"
        with tempfile.TemporaryDirectory() as d:
            for t in (rel, ab):
                with open(f"{d}/a.gcode", "w") as f: f.write(t)
                L = pt.read(f"{d}/a.gcode"); self.assertEqual(len(L[.4]), 2); self.assertAlmostEqual(pt.length_inside(L[.4], (5, 30, -1, 10)), 10, delta=.1)
            r = run("plot_toolpath.py", f"{d}/a.gcode", f"{d}/o.png", 9); self.assertNotEqual(r.returncode, 0); self.assertIn("no such layer", r.stderr)
            r = run("plot_toolpath.py", f"{d}/a.gcode", f"{d}/o.png", .4, "--box", "5,30,-1,10"); self.assertEqual(r.returncode, 0, r.stderr); self.assertTrue(os.path.getsize(f"{d}/o.png") > 1000)

# a block whose lower side edges lean in at 45 degrees: automatic supports skip them
KEEL = hull([(0, 3, 0), (40, 3, 0), (40, 13, 0), (0, 13, 0)], [(0, 0, 3), (40, 0, 3), (40, 16, 3), (0, 16, 3)])+brick(0, 40, 0, 16, 3, 8)
class Supports(unittest.TestCase):
    def test_marker_has_the_parts_bounds_and_stays_inside(self):
        with tempfile.TemporaryDirectory() as d:
            stl(f"{d}/a.stl", KEEL); tri = cm.read_stl(f"{d}/a.stl"); V, T, vols = s3.build(tri, [(0, 40, 0, 4, .3, 4)]); a, b, kind = vols[1]; self.assertEqual(kind, "SupportEnforcer")
            q = np.array([V[i] for t in T[a:b+1] for i in t]); self.assertTrue(np.allclose([q.min(0), q.max(0)], [[0, 0, 0], [40, 16, 8]]))
            r = run("support_3mf.py", f"{d}/a.stl", f"{d}/o.3mf", "0,40,-2,4,.3,4"); self.assertNotEqual(r.returncode, 0); self.assertIn("inside the part", r.stderr); self.assertFalse(os.path.exists(f"{d}/o.3mf"))
            self.assertEqual(run("support_3mf.py", f"{d}/a.stl", f"{d}/o.3mf", "0,40,0,4,.3,4").returncode, 0); 
            with zipfile.ZipFile(f"{d}/o.3mf") as z: self.assertIn("Metadata/Slic3r_PE_model.config", z.namelist())
    @unittest.skipUnless(os.environ.get("PRUSA_SLICER"), "set PRUSA_SLICER to run the slicing test")
    def test_branches_appear_only_on_the_marked_side(self):
        with tempfile.TemporaryDirectory() as d:
            stl(f"{d}/a.stl", KEEL); run("support_3mf.py", f"{d}/a.stl", f"{d}/m.3mf", "0,40,0,4,.3,4"); opt = ["--support-material", "--support-material-style", "organic", "--support-material-contact-distance", "0.3", "--skirts", "0", "--gcode-comments", "--center", "100,100"]
            got = {}
            for n, src in (("auto", "a.stl"), ("marked", "m.3mf")):
                r = subprocess.run([os.environ["PRUSA_SLICER"], *opt, "-g", "-o", f"{d}/{n}.gcode", f"{d}/{src}"], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
                got[n] = [q for z, s in pt.read(f"{d}/{n}.gcode").items() if z > .5 for q in s if q[3].startswith("Support")]
            self.assertEqual(got["auto"], []); self.assertTrue(got["marked"]); ys = [p[1] for q in got["marked"] for p in q[:2]]; self.assertLess(max(ys), 100)      # centre of the part is y = 100
if __name__ == "__main__": unittest.main()
