"""Tests for scripts/infill_study.py.

The crossing counter is checked on synthetic segments (no slicer needed). When PrusaSlicer is on PATH (or $PRUSA_SLICER
is set), a small synthetic block is sliced with grid and rectilinear infill: grid paths must cross themselves inside
a layer, rectilinear must not, and both rows must carry the slicer's own time and gram estimates.
Run: python3 -m unittest discover -s tests -p test_infill_study.py
"""
import csv, importlib.util, json, os, shutil, struct, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "infill_study.py")
spec = importlib.util.spec_from_file_location("infill_study", SCRIPT)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
SLICER = os.environ.get("PRUSA_SLICER") or shutil.which("prusa-slicer")


def box_stl(path, sx, sy, sz):
    """Binary STL of an axis-aligned box (12 triangles), synthetic."""
    v = [(x, y, z) for x in (0, sx) for y in (0, sy) for z in (0, sz)]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    tris = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    with open(path, "wb") as f:
        f.write(b"\0" * 80 + struct.pack("<I", len(tris)))
        for t in tris:
            f.write(struct.pack("<3f", 0, 0, 0))
            for i in t:
                f.write(struct.pack("<3f", *v[i]))
            f.write(b"\0\0")


class Crossings(unittest.TestCase):
    def test_plus_sign_crosses_once(self):
        self.assertEqual(mod.crossings([(0, 5, 10, 5), (20, 20, 21, 21), (5, 0, 5, 10)]), 1)

    def test_zigzag_never_crosses(self):
        segs = [(0, y, 10, y) if y % 2 == 0 else (10, y - 1, 10, y) for y in range(10)]
        self.assertEqual(mod.crossings(segs), 0)

    def test_adjacent_segments_sharing_an_end_do_not_count(self):
        self.assertEqual(mod.crossings([(0, 0, 5, 5), (5, 5, 10, 0)]), 0)

    def test_grid_of_lines(self):  # 4 horizontal x 4 vertical lines, not adjacent in path order -> 16 crossings
        h = [(0, y, 10, y) for y in (2, 4, 6, 8)]
        v = [(x, 0, x, 10) for x in (2, 4, 6, 8)]
        self.assertEqual(mod.crossings(h + [(50, 50, 51, 51)] + v), 16)

    def test_durations(self):
        self.assertEqual(mod.parse_time("1h 19m 14s"), 4754)
        self.assertEqual(mod.parse_time("2d 1m"), 172860)


@unittest.skipUnless(SLICER, "PrusaSlicer not found (set $PRUSA_SLICER)")
class SliceStudy(unittest.TestCase):
    def test_grid_crosses_rectilinear_does_not(self):
        d = tempfile.mkdtemp(prefix="infill-study-")
        stl = os.path.join(d, "block.stl"); box_stl(stl, 30, 30, 8)
        ini = os.path.join(d, "base.ini")
        open(ini, "w").write("bed_shape = 0x0,200x0,200x200,0x200\nnozzle_diameter = 0.4\nfilament_diameter = 1.75\n"
                             "filament_density = 1.24\nlayer_height = 0.2\nfirst_layer_height = 0.2\nperimeters = 2\n"
                             "top_solid_layers = 3\nbottom_solid_layers = 3\ngcode_flavor = marlin2\n")
        out = os.path.join(d, "out")
        p = subprocess.run([sys.executable, SCRIPT, "--profile", ini, "--parts", stl, "--density", "20%", "--out", out,
                            "--patterns", "grid,rectilinear", "--slicer", SLICER], capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout[-1500:] + p.stderr[-1500:])
        rows = {r["pattern"]: r for r in json.load(open(os.path.join(out, "infill_table.json")))}
        self.assertGreater(rows["grid"]["crossings_per_layer"], 0)
        self.assertEqual(rows["rectilinear"]["crossings_per_layer"], 0)
        for r in rows.values():
            self.assertGreater(r["time_s"], 0)
            self.assertGreater(r["grams"], 0)
            self.assertGreater(r["infill_m"], 0)
        with open(os.path.join(out, "infill_table.csv")) as f:
            self.assertEqual(len(list(csv.DictReader(f))), 2)


if __name__ == "__main__":
    unittest.main()
