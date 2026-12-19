"""Swarm shape-shift asset: runs its Node checks, proves they reject planted faults, and checks the page is self-contained."""
import shutil, subprocess, tempfile, unittest
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets" / "swarm-shapeshift"
FAULTS = [  # file, text, replacement, test that must fail
    ("app/shapes.js", "Math.max(touch(pitch, turn), ", "(", "shapes.test.mjs"),
    ("app/shapes.js", "points: 5,", "points: 5.5,", "shapes.test.mjs"),
    ("app/swarm.js", "(1 - s.height[i]) * SWARM.release", "s.height[i] * SWARM.release", "swarm.test.mjs"),
    ("app/swarm.js", "s.lag[i] * (.18 + .82 * fast)", "s.lag[i] * 0", "swarm.test.mjs"),
]


@unittest.skipUnless(shutil.which("node"), "node not on PATH")
class SwarmShapeshift(unittest.TestCase):
    def run_test(self, root, name):
        return subprocess.run(["node", str(Path(root) / "tests" / name)], capture_output=True, text=True, timeout=180)

    def test_simulation_and_shapes(self):
        for name in ("swarm.test.mjs", "shapes.test.mjs"):
            r = self.run_test(ASSET, name)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("PASS", r.stdout)

    def test_planted_faults_are_caught(self):
        for file, old, new, name in FAULTS:
            with self.subTest(old), tempfile.TemporaryDirectory() as d:
                root = Path(d) / "a"; shutil.copytree(ASSET, root); p = root / file; text = p.read_text(encoding="utf-8")
                self.assertEqual(text.count(old), 1, old); p.write_text(text.replace(old, new), encoding="utf-8")
                self.assertNotEqual(self.run_test(root, name).returncode, 0, "fault not caught: " + old)

    def test_page_is_local(self):
        html = (ASSET / "app" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("http", html.replace("http-equiv", "")); self.assertIn("./swarm.js", html); self.assertIn("prefers-reduced-motion", html)


if __name__ == "__main__":
    unittest.main()
