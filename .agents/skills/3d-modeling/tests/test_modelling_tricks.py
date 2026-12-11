"""Behavioural tests for the recipe-driven modelling tricks (needs Blender on PATH or $BLENDER; the trace
cases also need scikit-image, SciPy and OpenCV in the Python running the tests, else they are skipped).

Run: python3 -m unittest discover -s tests -p test_modelling_tricks.py
Every case builds from a synthetic recipe in tests/fixtures/modelling-tricks and asserts the measured values
the scripts report; FAULT recipes must be refused or fail their checks (exit 2). Two mutation tests prove the
key construction steps are load-bearing: plain vertex-normal thickening makes barrel staves collide, and an
unpadded lattice under-bends the leaf.
"""
import importlib.util, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
RUNNER = os.path.join(SCRIPTS, "modelling_tricks", "run_case.py")
FIX = os.path.join(HERE, "fixtures", "modelling-tricks")
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")
HAVE_IMG = all(importlib.util.find_spec(m) for m in ("skimage", "scipy", "cv2"))


def case(trick, name, out):
    env = dict(os.environ, BLENDER=BLENDER or "blender", IMAGE_PY=sys.executable)
    p = subprocess.run([sys.executable, RUNNER, trick, os.path.join(FIX, trick, name + ".json"), out],
                       capture_output=True, text=True, timeout=900, env=env)
    rep = os.path.join(out, "report.json")
    return p.returncode, (json.load(open(rep)) if os.path.exists(rep) else None), p.stdout + p.stderr


@unittest.skipUnless(BLENDER, "Blender not found on PATH and $BLENDER unset")
class ModellingTricks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="modelling-tricks-")

    def run_case(self, trick, name, expect=0):
        code, rep, log = case(trick, name, os.path.join(self.tmp, trick, name))
        self.assertEqual(code, expect, log[-2500:])
        return rep

    # stairs: one bevel with an exact step profile
    def test_stairs_house_flight_has_exact_steps(self):
        rep = self.run_case("stairs", "house-flight")
        self.assertEqual(rep["steps_measured"], 10)
        for x in rep["rise_per_step_mm"]:
            self.assertAlmostEqual(x, 175.0, delta=1e-3)
        for x in rep["run_per_step_mm"]:
            self.assertAlmostEqual(x, 280.0, delta=1e-3)
        self.assertEqual(rep["walk_rule_2rise_plus_run_mm"], 630.0)
        self.assertEqual(rep["faces"], 24)  # treads + risers + floor + back + 2 sides, nothing extra
        self.assertTrue(rep["checks"]["PASS"])

    def test_stairs_float32_edge_size_still_bevels(self):  # 1800 mm missed the edge before the tolerance fix
        rep = self.run_case("stairs", "steep-flight")
        self.assertEqual(rep["steps_measured"], 10)
        self.assertTrue(rep["checks"]["no_degenerate_faces"])

    def test_stairs_faults_refused(self):
        for name in ("FAULT-zero-steps", "FAULT-fractional-steps", "FAULT-negative-width"):
            self.run_case("stairs", name, expect=2)

    # barrel: split staves, gaps, axis-pointing thickness, hoops, heads
    def test_cellar_barrel_measures(self):
        rep = self.run_case("barrel", "cellar-barrel")
        self.assertEqual(rep["staves_measured"], 16)
        for g in rep["belly_gap_outside_mm"]:
            self.assertAlmostEqual(g, 2.0, delta=0.02)
        for g in rep["belly_gap_inside_mm"]:  # gap * (r - t) / r
            self.assertAlmostEqual(g, 2.0 * (225 - 18) / 225, delta=0.02)
        self.assertAlmostEqual(rep["wall_thickness_mm"], 18.0, delta=0.05)
        self.assertEqual(rep["overlapping_pairs"], [])
        self.assertTrue(all(rep["watertight"].values()))

    def test_barrel_vertex_normal_thickening_collides(self):
        src = open(os.path.join(SCRIPTS, "make_barrel.py")).read()
        line = "        n = Vector((math.cos(a), math.sin(a), -dr)).normalized()"
        self.assertIn(line, src)
        mutant = os.path.join(self.tmp, "barrel_mutant.py")
        open(mutant, "w").write(src.replace(line, "        n = v_out.normal.copy()"))
        out = os.path.join(self.tmp, "barrel-mutant")
        p = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", mutant, "--",
                            "--out", out, "--no-render"], capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 2, p.stdout[-1500:])
        self.assertFalse(json.load(open(os.path.join(out, "report.json")))["checks"]["no_part_overlaps"])

    def test_barrel_faults_refused(self):
        for name in ("FAULT-zero-gap", "FAULT-gap-wider-than-stave", "FAULT-two-staves"):
            self.run_case("barrel", name, expect=2)

    # boat: planks along the hull surface, mirrored, with thwarts
    def test_rowboat_measures(self):
        rep = self.run_case("boat", "rowboat")
        self.assertEqual(rep["planks_measured"], 10)
        for g in rep["midship_gaps_mm"]:
            self.assertAlmostEqual(g, 3.0, delta=0.02)
        self.assertEqual(rep["mirror_error_mm"], 0.0)
        self.assertAlmostEqual(rep["hull_beam_mm"], 1300.0, delta=1.0)
        self.assertEqual(rep["overlapping_pairs"], [])
        for c in rep["thwart_clearance_mm"]:
            self.assertGreaterEqual(c, 0.5)

    def test_boat_faults_refused(self):
        for name in ("FAULT-beam-over-length", "FAULT-gaps-eat-girth"):
            self.run_case("boat", name, expect=2)

    # lattice bend
    def test_bend_hits_angle_and_exact_lengths(self):
        for name, ang in (("curl-90", 90.0), ("curl-270", 270.0)):
            rep = self.run_case("bend", name)
            self.assertAlmostEqual(rep["measured_angle_deg"], ang, delta=0.1)
            for r in rep["top_bottom_length_vs_exact"]:
                self.assertAlmostEqual(r, 1.0, delta=0.01)

    def test_bend_coarse_lattice_fails(self):
        self.run_case("bend", "FAULT-too-coarse-270", expect=2)

    def test_bend_unpadded_lattice_underbends(self):
        src = open(os.path.join(SCRIPTS, "make_ornament.py")).read()
        line = "    pad = L / max(a.lattice_u - 3, 1)"
        self.assertIn(line, src)
        mutant = os.path.join(self.tmp, "orn_mutant.py")
        open(mutant, "w").write(src.replace(line, "    pad = 0.0"))
        out = os.path.join(self.tmp, "bend-mutant")
        p = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", mutant, "--",
                            "bend", "--angle", "90", "--out", out, "--no-render"], capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 2, p.stdout[-1500:])

    # trace a drawing into curves, then a wire ornament
    @unittest.skipUnless(HAVE_IMG, "scikit-image, SciPy or OpenCV missing")
    def test_trace_ornament_and_junctions(self):
        for name, strokes in (("ornament-sheet", 4), ("leaf-veins", 5)):
            rep = self.run_case("trace", name)
            tr = json.load(open(os.path.join(self.tmp, "trace", name, "trace_report.json")))
            self.assertEqual(tr["curves"], strokes)
            self.assertLessEqual(tr["max_err_mm"], 0.15)
            self.assertLessEqual(tr["mean_err_mm"], 0.05)
            self.assertTrue(rep["checks"]["PASS"])
            self.assertLess(rep["tube_radius_err_mm"], 0.05)

    @unittest.skipUnless(HAVE_IMG, "scikit-image, SciPy or OpenCV missing")
    def test_trace_detects_moved_truth(self):
        self.run_case("trace", "FAULT-truth-moved-half-mm", expect=2)
        self.run_case("trace", "FAULT-vein-moved", expect=2)


if __name__ == "__main__":
    unittest.main()
