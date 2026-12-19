"""Flat parts cut to one depth, and one sliced file split into two colours. Set BLENDER to include the building test."""
import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); SC = os.path.join(ROOT, "scripts"); sys.path.insert(0, SC); sys.dont_write_bytecode = True
import numpy as np
import compare_model as cm, plot_toolpath as pt, region as rg
from relief_shapes import outlines, save_relief

def layer(z, e=1.0, lift=True):
    back = [f"G1 E-2 F2100", f"G1 Z{z} F9000"] if lift else [f"G1 Z{z} F9000"]
    return [";LAYER_CHANGE", f";Z:{z}", ";HEIGHT:0.2"]+back+["G1 X60 Y60"]+(["G1 E2 F2100"] if lift else [])+[";TYPE:Perimeter", ";WIDTH:0.45", f"G1 X90 Y60 E{e}", f"G1 X90 Y90 E{e}", f"G1 X60 Y60 E{e}"]
def sliced(lift=True, mode="M83"):
    L = ["G90", mode, "G28", "G1 X30 Y60 Z0.3 F5000", "G1 X30 Y160 E10", "M107"]
    for z in (.2, .4, .6, .8): L += layer(z, lift=lift)
    return "\n".join(L+[";TYPE:Custom", "G1 X75 Y75 F3000", "M104 S0", "M84", "; temperature = 210", "; bed_temperature = 60", "; filament_diameter = 1.75", "; filament_density = 1.24", ""])
def text(path):
    with open(path) as f: return f.read()
def split(d, code, z="0.6", park="30,170", prime="30,60,160"):
    with open(f"{d}/in.gcode", "w") as f: f.write(code)
    return subprocess.run([sys.executable, os.path.join(SC, "split_colours.py"), f"{d}/in.gcode", z, f"{d}/1.gcode", f"{d}/2.gcode", "--park", park, "--prime", prime], capture_output=True, text=True)

class Split(unittest.TestCase):
    def test_every_layer_is_printed_once(self):
        with tempfile.TemporaryDirectory() as d:
            r = split(d, sliced()); self.assertEqual(r.returncode, 0, r.stderr); a, b, w = (pt.read(f"{d}/{n}.gcode") for n in ("1", "2", "in"))
            self.assertEqual((sorted(a), sorted(b)), ([.2, .4], [.6, .8])); self.assertEqual({**a, **b}, w)
            one, two = text(f"{d}/1.gcode"), text(f"{d}/2.gcode")
            self.assertNotIn("M140 S0", one); self.assertIn("M104 S0", one); self.assertIn("M140 S0", two)          # the bed stays hot in between, and goes off at the end
            self.assertIn("M190 S60", two); self.assertIn("M109 S210", two); self.assertNotIn("X75 Y75", two)      # the old parking place over the part is gone
    def test_filament_position_carries_over(self):
        with tempfile.TemporaryDirectory() as d:
            split(d, sliced()); two = text(f"{d}/2.gcode").split("\n"); i = two.index(";Z:0.6"); self.assertTrue(any(l.startswith("G1 E-2") for l in two[:i])); self.assertIn("G1 E2 F2100", two[i:i+5])
    def test_unsafe_or_impossible_splits_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for kw, word in ((dict(z="0.5"), "no layer change"), (dict(z="0.2"), "no layer change"), (dict(park="75,75"), "over the part"), (dict(prime="75,50,100"), "crosses the part")):
                r = split(d, sliced(), **kw); self.assertNotEqual(r.returncode, 0); self.assertIn(word, r.stderr); self.assertFalse(os.path.exists(f"{d}/1.gcode"))
            r = split(d, sliced(lift=False)); self.assertNotEqual(r.returncode, 0); self.assertIn("retract", r.stderr)
            r = split(d, sliced(mode="M82")); self.assertNotEqual(r.returncode, 0); self.assertIn("M83", r.stderr)

class Relief(unittest.TestCase):
    def setUp(self):
        rg.set_grid(-22, -12, 22, 12, 30); self.body = rg.box(-20, -10, 20, 10)
        self.cut = (rg.box(-15, -6, 5, 6)-rg.disc(-8, 0, 4)) | rg.disc(-8, 0, 2) | rg.box(9, -1, 15, 1)      # a cut, an island in it, a cut in the island, and one more
    def test_outlines_match_the_measured_mask(self):
        for shape in (rg.box(-3, -.25, 3, .25), rg.disc(4, 2, 3)):
            p = np.array(outlines(shape)[0]); got = [*p.min(0), *p.max(0)]
            for a, b in zip(got, shape.bounds): self.assertAlmostEqual(a, b, delta=.01)
    def test_bad_input_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for body, cut, depth in ((self.body, rg.box(-21, -1, 0, 1), 1), (self.body, self.cut, 3), (self.body-rg.disc(0, 8, 1), self.cut, 1)):
                with self.assertRaises(ValueError): save_relief(f"{d}/r.json", body, cut, 3, depth)
                self.assertFalse(os.path.exists(f"{d}/r.json"))
    @unittest.skipUnless(os.environ.get("BLENDER"), "set BLENDER to run the building test")
    def test_built_part_is_closed_and_matches(self):
        with tempfile.TemporaryDirectory() as d:
            save_relief(f"{d}/r.json", self.body, self.cut, 3, 1)
            r = subprocess.run([os.environ["BLENDER"], "-b", "--factory-startup", "--python", os.path.join(SC, "build_relief.py"), "--", f"{d}/r.json", f"{d}/p.stl"], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
            rep = json.loads(next(l for l in r.stdout.split("\n") if l.startswith("RELIEF"))[7:]); self.assertEqual((rep["open_edges"], rep["pieces"]), (0, 1)); self.assertAlmostEqual(rep["volume_mm3"], self.body.area*3-self.cut.area, delta=8)
            g = rg.grid(); cm.save_heightmap(f"{d}/h.npz", np.where(self.cut.m > 0, 2, 3)*self.body.m, g["res"], g["x0"], g["y1"])
            r = subprocess.run([sys.executable, os.path.join(SC, "compare_model.py"), f"{d}/p.stl", f"{d}/h.npz"], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
if __name__ == "__main__": unittest.main()
