"""Static checks for the creature-locomotion asset, plus its Node simulation tests when Node is available.
The 17 browser checks need Chrome and the asset's requirements.txt; run assets/creature-locomotion/reproduce.sh for those."""
import shutil, subprocess, unittest
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets" / "creature-locomotion"


class CreatureLocomotionAsset(unittest.TestCase):
    def test_python_compiles(self):
        for f in list((ASSET / "tools").glob("*.py")) + list((ASSET / "tests").glob("*.py")):
            compile(f.read_text(encoding="utf-8"), str(f), "exec")

    def test_reproduce_script_syntax(self):
        r = subprocess.run(["bash", "-n", str(ASSET / "reproduce.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_local_three_and_model(self):
        html = (ASSET / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn("./vendor/build/three.module.js", html)
        self.assertNotIn("https://", html)
        self.assertTrue((ASSET / "app" / "vendor" / "LICENSE").exists())
        self.assertTrue((ASSET / "app" / "model" / "gecko.glb").stat().st_size > 1000)

    @unittest.skipUnless(shutil.which("node"), "node not on PATH")
    def test_simulation_under_node(self):
        r = subprocess.run(["node", str(ASSET / "tests" / "test_locomotion.mjs")], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("4 tests passed", r.stdout)


if __name__ == "__main__":
    unittest.main()
