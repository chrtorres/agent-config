"""Static checks for the posable-mannequin asset (standard library only).
The 72 browser + Blender checks need Chrome, Blender and the asset's requirements.txt; run
assets/posable-mannequin/reproduce.sh for those."""
import json, re, shutil, subprocess, sys, unittest
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets" / "posable-mannequin"


class PosableMannequinAsset(unittest.TestCase):
    def test_python_files_compile(self):
        files = [p for d in ("tools", "blender", "tests") for p in (ASSET / d).glob("*.py")]
        self.assertGreaterEqual(len(files), 7)
        for f in files:
            compile(f.read_text(encoding="utf-8"), str(f), "exec")

    def test_reproduce_script_syntax(self):
        r = subprocess.run(["bash", "-n", str(ASSET / "reproduce.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    @unittest.skipUnless(shutil.which("node"), "node not on PATH")
    def test_app_module_syntax(self):
        r = subprocess.run(["node", "--input-type=module", "--check"], input=(ASSET / "app" / "app.js").read_text(encoding="utf-8"),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_vendored_three_is_local(self):
        html = (ASSET / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn("./vendor/build/three.module.js", html)
        self.assertNotIn("https://", html)
        self.assertTrue((ASSET / "app" / "vendor" / "LICENSE").exists())

    def test_schemas_agree_between_app_and_blender(self):
        app = (ASSET / "app" / "app.js").read_text(encoding="utf-8")
        apply = (ASSET / "blender" / "apply_pose.py").read_text(encoding="utf-8")
        for schema in ("mannequin-pose/1", "mannequin-clip/1"):
            self.assertIn(schema, app)
            self.assertIn(schema, apply)
        self.assertIn("mannequin-rig/1", (ASSET / "blender" / "make_mannequin.py").read_text(encoding="utf-8"))

    def test_build_review_writes_config(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            fx = Path(tmp) / "fx"
            fx.mkdir()
            (fx / "mannequin.glb").write_bytes(b"glTF")
            (fx / "rig.json").write_text(json.dumps({"schema": "mannequin-rig/1"}))
            dest = Path(tmp) / "review"
            r = subprocess.run([sys.executable, "-B", str(ASSET / "tools" / "build_review.py"), "--app", str(ASSET / "app"),
                                "--fixture", str(fx), "--dest", str(dest), "--frames", "30"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            cfg = json.loads((dest / "mannequin.json").read_text())
            self.assertEqual((cfg["schema"], cfg["frames"], cfg["glb"]), ("mannequin-review/1", 30, "models/mannequin.glb"))
            self.assertTrue((dest / "index.html").exists() and (dest / "models" / "rig.json").exists())


if __name__ == "__main__":
    unittest.main()
