import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "scripts/verify_reproduction.py"


class PromptReplayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "recipe"
        shutil.copytree(ROOT / "assets/fold-study", self.source)
        self.dest = self.root / "build"

    def replay(self):
        return subprocess.run([sys.executable, str(VERIFY), str(self.source), "--fresh", str(self.dest)],
                              capture_output=True, text=True)

    def test_modified_input_is_rejected_before_build(self):
        (self.source / "PROMPT.md").write_text("changed")
        self.assertIn("hash mismatch", self.replay().stderr)
        self.assertFalse(self.dest.exists())

    def test_existing_directory_is_preserved(self):
        self.dest.mkdir()
        (self.dest / "note").write_text("keep")
        self.assertNotEqual(self.replay().returncode, 0)
        self.assertEqual((self.dest / "note").read_text(), "keep")

    def test_cannot_borrow_old_output_or_pass_on_marker_after_failure(self):
        manifest_path = self.source / "reproduce.json"
        manifest = json.loads(manifest_path.read_text())
        (self.source / "old.glb").write_bytes(b"stale")
        manifest.update(entrypoint={"cmd": [sys.executable, "-c", "pass"]},
                        artifacts=[{"path": "old.glb", "min_bytes": 1}])
        del manifest["metrics"]
        manifest_path.write_text(json.dumps(manifest))
        result = self.replay()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing", result.stdout)
        self.dest = self.root / "retry"
        manifest["entrypoint"] = {"cmd": [sys.executable, "-c", "open('done','w').write('ok');exit(1)"],
                                  "done_marker": "done", "marker_ok_regex": "ok"}
        manifest_path.write_text(json.dumps(manifest))
        self.assertIn("entrypoint exit 1", self.replay().stdout)

    @unittest.skipUnless(shutil.which("blender"), "requires Blender")
    def test_prompt_dimension_drives_a_fresh_glb_and_surface_checks(self):
        prompt = self.source / "PROMPT.md"
        prompt.write_text(prompt.read_text().replace('80 mm wide', '92 mm wide').replace('"width_mm": 80','"width_mm": 92'))
        path = self.source / "reproduce.json"
        m = json.loads(path.read_text())
        next(i for i in m["inputs"] if i["path"] == prompt.name)["sha256"] = hashlib.sha256(prompt.read_bytes()).hexdigest()
        next(c for c in m["metrics"]["checks"] if c["pointer"] == "width_mm")["equals"] = 92
        path.write_text(json.dumps(m))
        result = self.replay()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.dest / "output/model.glb").read_bytes()[:4], b"glTF")
        data = json.loads((self.dest / "output/measurements.json").read_text())
        self.assertAlmostEqual(data["width_mm"], 92, places=3)
        self.assertGreater(data["covered_front"], data["covered_below"])

    @unittest.skipUnless(shutil.which("blender"), "requires Blender")
    def test_crossing_is_detected_only_at_deformed_pose(self):
        script = self.root / "make_fixture.py"
        script.write_text("""import bpy
from pathlib import Path
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new('patch')
mesh.from_pydata([(-1,-1,0),(1,-1,0),(0,1,0),(0,-.4,1),(0,.4,1),(0,0,2)], [], [(0,1,2),(3,4,5)])
obj = bpy.data.objects.new('Patch', mesh)
bpy.context.collection.objects.link(obj)
obj.shape_key_add(name='Basis')
key = obj.shape_key_add(name='Bend')
key.data[5].co.z = -1
bpy.ops.wm.save_as_mainfile(filepath=str(Path(__file__).with_suffix('.blend')))
""")
        command = ["blender", "-b", "-t", "2", "--python-exit-code", "1"]
        subprocess.run(command + ["--python", str(script)], check=True, capture_output=True)
        recipe, report = self.root / "poses.json", self.root / "audit.json"
        recipe.write_text(json.dumps(dict(object="Patch", shape_key="Bend", weights=[0, 1], frames=[1])))
        result = subprocess.run(command + [str(script.with_suffix(".blend")), "--python",
                                str(ROOT / "scripts/check_surface_poses.py"), "--", str(recipe), str(report)],
                                capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        samples = json.loads(report.read_text())["samples"]
        self.assertEqual([s["crossing_pairs"] for s in samples], [0, 1])
