"""Behavioural tests for scripts/split_with_connectors.py (needs Blender on PATH or $BLENDER).

Run: python3 -m unittest discover -s tests -p test_split_with_connectors.py
Each case splits a synthetic test solid and asserts the CAD checks the script reports:
closed parts, zero overlap, a measured gap equal to the clearance, a clear insertion path,
and retention (dovetail) or location (plug/dowel). Two fault cases must exit 2.
"""
import json, math, os, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "split_with_connectors.py")
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")


def run(args, out):
    cmd = [BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", SCRIPT, "--"] + args + ["--out", out]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    rep = os.path.join(out, "report.json")
    return p.returncode, (json.load(open(rep)) if os.path.exists(rep) else None), p.stdout + p.stderr


@unittest.skipUnless(BLENDER, "Blender not found on PATH and $BLENDER unset")
class SplitWithConnectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="split-connectors-")

    def case(self, name, args, expect_exit=0):
        code, rep, log = run(args, os.path.join(self.tmp, name))
        self.assertEqual(code, expect_exit, log[-2000:])
        return rep

    def common(self, rep, clearance):
        c = rep["checks"]
        self.assertTrue(c["closed_manifold"])
        self.assertTrue(c["no_interference"])
        self.assertTrue(c["gap_matches_clearance"])
        for k, v in c.items():
            if k.startswith("gap_") and k.endswith("_mm"):
                self.assertAlmostEqual(v, clearance, delta=2e-3)
        self.assertEqual(rep["parts"]["part_A"]["components"], 1)
        self.assertEqual(rep["parts"]["part_B"]["components"], 1)
        self.assertTrue(c["PASS"])

    def test_plug_block(self):
        rep = self.case("plug", ["--input", "testblock:60", "--mode", "plug", "--clearance", "0.15"])
        self.common(rep, 0.15)
        self.assertTrue(rep["checks"]["located"])
        self.assertEqual(len(rep["connectors_uv"]), 2)

    def test_dowel_block_has_two_loose_pins(self):
        rep = self.case("dowel", ["--input", "testblock:60", "--mode", "dowel", "--depth", "6", "--clearance", "0.2"])
        self.common(rep, 0.2)
        self.assertEqual(rep["parts"]["pins"]["components"], 2)
        self.assertAlmostEqual(rep["parts"]["pins"]["bbox_mm"][2], 2 * (6 - 0.2), delta=0.05)

    def test_diagonal_dovetail_is_retained_with_predicted_play(self):
        rep = self.case("dovetail45", ["--input", "testblock:60", "--mode", "dovetail", "--size", "12", "--depth", "6",
                                       "--clearance", "0.15", "--plane-normal", "1,0,0", "--plane-rotate-z", "45"])
        self.common(rep, 0.15)
        n = rep["plane"]["normal"]
        self.assertAlmostEqual(abs(n[0]), math.sqrt(0.5), places=4)
        self.assertAlmostEqual(abs(n[1]), math.sqrt(0.5), places=4)
        c = rep["checks"]
        self.assertTrue(c["retained"])
        self.assertAlmostEqual(c["pull_play_mm"], 0.15 / math.sin(math.radians(15)), places=2)

    def test_organic_tilted_hex_plug(self):
        rep = self.case("blob", ["--input", "testblob:60", "--mode", "plug", "--shape", "hexagon", "--size", "6",
                                 "--depth", "4", "--clearance", "0.2", "--plane-tilt", "20"])
        self.common(rep, 0.2)

    def test_volume_bookkeeping(self):
        rep = self.case("vol", ["--input", "testblock:60", "--mode", "dovetail", "--size", "12", "--depth", "6", "--clearance", "0.15"])
        total = sum(p["volume_mm3"] for p in rep["parts"].values())
        lost = rep["original"]["volume_mm3"] - total
        self.assertGreater(lost, 0)  # the clearance shell is removed, nothing is added
        self.assertLess(lost, 0.01 * rep["original"]["volume_mm3"])

    def test_fault_negative_clearance_fails(self):
        rep = self.case("fault-neg", ["--input", "testblock:60", "--mode", "plug", "--clearance", "-0.1"], expect_exit=2)
        self.assertFalse(rep["checks"]["no_interference"])

    def test_fault_flat_dovetail_is_not_retained(self):
        rep = self.case("fault-flat", ["--input", "testblock:60", "--mode", "dovetail", "--size", "12", "--depth", "6",
                                       "--flare", "0.0001"], expect_exit=2)
        self.assertFalse(rep["checks"]["retained"])


if __name__ == "__main__":
    unittest.main()
