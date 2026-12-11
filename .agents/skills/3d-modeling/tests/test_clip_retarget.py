"""Behavioural tests for scripts/clip_retarget (needs Blender on PATH or $BLENDER, NumPy, and the sibling
full-stack-app-creation skill's posable-mannequin asset, which supplies the figure and apply_pose.py).
Run: python3 -m unittest discover -s tests -p test_clip_retarget.py

Clips authored on the mannequin must land on a Rigify deform rig and on a game rig with other proportions and
rolls; the GLB must agree with the clip JSON in a check made without Blender. Bad recipes are refused, and
mutations of the key steps are caught."""
import json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "scripts", "clip_retarget")
SCRIPT, CHECK = os.path.join(TOOLS, "retarget_clips.py"), os.path.join(TOOLS, "check_retarget.py")
FIX = os.path.join(HERE, "fixtures", "clip-retarget")
FIGURE = os.path.join(HERE, "..", "..", "full-stack-app-creation", "assets", "posable-mannequin", "blender")
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")
try:
    import numpy  # noqa: F401
except ImportError:
    numpy = None


def blender(script, *args):
    p = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", script, "--", *args],
                       capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout[-3000:] + p.stderr[-2000:]


@unittest.skipUnless(BLENDER and numpy and os.path.isdir(FIGURE), "needs Blender, NumPy and the posable-mannequin asset")
class ClipRetarget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="clip-retarget-")
        code, log = blender(os.path.join(FIGURE, "make_mannequin.py"), "--out", os.path.join(cls.tmp, "figure"))
        assert code == 0, log
        cls.out = os.path.join(cls.tmp, "default")
        cls.code, cls.log = cls.retarget(SCRIPT, cls.out, "default")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def retarget(cls, script, out, recipe):
        return blender(script, "--mannequin", os.path.join(cls.tmp, "figure", "mannequin.blend"), "--apply-pose", os.path.join(FIGURE, "apply_pose.py"),
                       "--recipe", os.path.join(FIX, recipe + ".json"), "--out", out, "--no-render")

    def check(self, out):
        return subprocess.run([sys.executable, CHECK, out], capture_output=True, text=True)

    def test_every_bake_matches(self):
        self.assertEqual(self.code, 0, self.log)
        rep = json.load(open(os.path.join(self.out, "report.json")))
        self.assertEqual(set(rep["clips"]), {"walk", "wave", "squat"})
        self.assertTrue(all(rep["checks"].values()), rep["checks"])
        self.assertGreaterEqual(rep["rigify"]["deform_bones"], 20)

    def test_glb_agrees_without_blender(self):
        p = self.check(self.out); self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_one_degree_in_a_clip_is_caught(self):
        out = os.path.join(self.tmp, "tamper"); shutil.copytree(self.out, out)
        path = os.path.join(out, "clips", "walk.clip.json"); c = json.load(open(path))
        for k in c["keys"]:
            k["bones"]["forearm.L"][1] += 0.0087      # about 1 degree
        json.dump(c, open(path, "w"))
        self.assertEqual(self.check(out).returncode, 2)

    def test_faults_refused(self):
        for name in sorted(f[:-5] for f in os.listdir(FIX) if f.startswith("FAULT-")):
            code, log = self.retarget(SCRIPT, os.path.join(self.tmp, name), name)
            self.assertEqual(code, 2, name + log); self.assertIn("REFUSED", log)

    def test_mutations_are_caught(self):
        src = open(SCRIPT).read()
        for name, old, new in (("rest", "src_change(tmap[b]) @ rest_t[b], rest_hips", "world_rot(src, tmap[b]), rest_hips"),
                               ("hips", "rest_hips + src_travel() * ratio if b", "rest_hips + src_travel() if b")):
            self.assertEqual(src.count(old), 1)
            path = os.path.join(self.tmp, name + ".py"); open(path, "w").write(src.replace(old, new))
            code, log = self.retarget(path, os.path.join(self.tmp, "m-" + name), "default")
            self.assertEqual(code, 2, name + log); self.assertIn("CHECKS [", log)


if __name__ == "__main__":
    unittest.main()
