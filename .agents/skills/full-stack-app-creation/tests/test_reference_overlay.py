"""Run the reference-overlay asset's contract tests and syntax checks (standard library only).
The 39 browser checks need Chrome and the asset's requirements.txt; run assets/reference-overlay/reproduce.sh for those."""
import shutil, subprocess, sys, unittest
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets" / "reference-overlay"


class ReferenceOverlayAsset(unittest.TestCase):
    def test_contract_tests_pass(self):
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_validate_review.py"],
                           cwd=ASSET, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])

    def test_python_tools_compile(self):
        for f in list((ASSET / "tools").glob("*.py")) + list((ASSET / "fixture").glob("*.py")) + list((ASSET / "tests").glob("*.py")):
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


if __name__ == "__main__":
    unittest.main()
