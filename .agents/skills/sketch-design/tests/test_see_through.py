"""see_through.py on drawn shapes: a ring has a hole, a notch and the outside do not count."""
import subprocess, sys, tempfile, unittest
from pathlib import Path
import cv2, numpy as np

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "see_through.py"


class SeeThrough(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.d = Path(self.t.name)
    def tearDown(self): self.t.cleanup()
    def draw(self, name, hole, clear=True):
        a = np.zeros((200, 300), np.uint8); cv2.rectangle(a, (50, 40), (250, 160), 255, -1); cv2.rectangle(a, (230, 80), (299, 100), 0, -1)
        if hole: cv2.rectangle(a, (100, 80), (119, 99), 0, -1)
        im = np.dstack([np.full((200, 300, 3), 120, np.uint8), a]) if clear else np.where(a[..., None] > 0, np.uint8(60), np.uint8(215)).repeat(3, 2); p = self.d / name; cv2.imwrite(str(p), im); return p
    def run_tool(self, *a): return subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True)

    def test_counts_before_and_after(self):
        r = self.run_tool(self.draw("new.png", False), "--before", self.draw("old.png", True)); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn("before: 400 pixels", r.stdout); self.assertIn("now: 0 pixels", r.stdout)

    def test_open_hole_fails_with_and_without_alpha(self):
        for clear in (True, False): r = self.run_tool(self.draw("h.png", True, clear), "--mark", self.d / "m.png"); self.assertEqual(r.returncode, 1); self.assertIn("now: 400 pixels in 1 holes", r.stdout); self.assertEqual(int((cv2.imread(str(self.d / "m.png")) == (0, 0, 255)).all(2).sum()), 400)

    def test_area_and_missing_file(self):
        self.assertEqual(self.run_tool(self.draw("h.png", True), "--area", "0.6,0,0.4,1").returncode, 0); self.assertNotIn(self.run_tool(self.d / "none.png").returncode, (0,))


if __name__ == "__main__":
    unittest.main()
