"""Behavioural tests for scripts/env_kit.py (needs Blender on PATH or $BLENDER; Cycles CPU renders one small
top view for the material check). Run: python3 -m unittest discover -s tests -p test_environment_kit.py

The synthetic valley recipe must pass every measured check (Poisson spacing, slope mask, settled rigid-body drop
with no overlaps, height/mask material bands read back from a render, snow by up-facing, wet hollow/dry hilltop,
arc-length fence posts, exact catenary sag, swept wall). FAULT recipes must be refused, and two mutations of
the key steps must fail: halving the Poisson distance and dropping the explicit collision margins."""
import json, os, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "env_kit.py")
FIX = os.path.join(HERE, "fixtures", "environment-kit")
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")


def run(script, out, recipe=None):
    cmd = [BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", script, "--", "--out", out, "--no-render"]
    if recipe:
        cmd += ["--recipe", recipe]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    rep = os.path.join(out, "report.json")
    return p.returncode, (json.load(open(rep)) if os.path.exists(rep) else None), p.stdout[-3000:] + p.stderr[-2000:]


@unittest.skipUnless(BLENDER, "Blender not found on PATH and $BLENDER unset")
class EnvironmentKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="env-kit-")
        cls.code, cls.rep, cls.log = run(SCRIPT, os.path.join(cls.tmp, "valley"), os.path.join(FIX, "valley.json"))

    def test_valley_passes_every_check(self):
        self.assertEqual(self.code, 0, self.log)
        self.assertTrue(all(self.rep["checks"].values()), [k for k, v in self.rep["checks"].items() if not v])

    def test_valley_measures(self):
        r = self.rep
        self.assertGreaterEqual(r["scatter"]["min_spacing_m"], 1.2 * 0.999)
        self.assertLessEqual(r["scatter"]["max_slope_under_instance_deg"], 25 + 3)
        self.assertEqual(r["drop"]["prop_prop_overlaps"], 0)
        self.assertLess(r["drop"]["max_speed_end_m_s"], 0.05)
        self.assertLess(r["drop"]["lowest_point_vs_ground_m"][1], 0.03)
        self.assertEqual(r["blend"]["correct"], r["blend"]["samples_checked"])
        self.assertAlmostEqual(r["splines"]["cable_sag_m"], 0.8, delta=1e-3)
        self.assertAlmostEqual(r["splines"]["wall_thickness_m"], 0.4, delta=1e-3)
        self.assertEqual(r["weather"]["wet_on_hilltop"], 0.0)

    def test_faults_refused(self):
        for name in ("FAULT-zero-spacing", "FAULT-slope-over-90", "FAULT-no-sag", "FAULT-snow-cosine"):
            code, _, log = run(SCRIPT, os.path.join(self.tmp, name), os.path.join(FIX, name + ".json"))
            self.assertEqual(code, 2, name + log)

    def mutant(self, old, new, name):
        src = open(SCRIPT).read(); self.assertIn(old, src)
        path = os.path.join(self.tmp, name + ".py"); open(path, "w").write(src.replace(old, new))
        return run(path, os.path.join(self.tmp, name))

    def test_half_poisson_distance_is_caught(self):
        code, rep, log = self.mutant('dist.inputs["Distance Min"].default_value = s["min_distance"]',
                                     'dist.inputs["Distance Min"].default_value = 0.5 * s["min_distance"]', "m-poisson")
        self.assertEqual(code, 2, log)
        self.assertFalse(rep["checks"]["scatter.spacing_at_least_min_distance"])

    def test_default_margins_are_caught(self):
        src = open(SCRIPT).read()
        a = "        p.rigid_body.use_margin = True; p.rigid_body.collision_margin = 0.005"
        b = "    ter.rigid_body.use_margin = True; ter.rigid_body.collision_margin = 0.005"
        self.assertIn(a, src); self.assertIn(b, src)
        path = os.path.join(self.tmp, "m-margin.py"); open(path, "w").write(src.replace(a, "        pass").replace(b, "    pass"))
        code, rep, log = run(path, os.path.join(self.tmp, "m-margin"))
        self.assertEqual(code, 2, log)
        self.assertFalse(rep["checks"]["drop.resting_on_ground"])


if __name__ == "__main__":
    unittest.main()
