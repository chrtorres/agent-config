"""clip_sheets.py on a made-up clip whose brightness tells the time, so a wrong frame is noticed."""
import importlib.util, subprocess, sys, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "clip_sheets.py"


@unittest.skipUnless(importlib.util.find_spec("cv2"), "OpenCV not installed")
class ClipSheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cv2, numpy as np
        cls.cv2, cls.tmp = cv2, tempfile.TemporaryDirectory(); cls.d = Path(cls.tmp.name); cls.clip = cls.d / "c.avi"; w = cv2.VideoWriter(str(cls.clip), cv2.VideoWriter_fourcc(*"MJPG"), 20, (160, 120))
        for k in range(40): im = np.full((120, 160, 3), 20 + 5 * k, np.uint8); im[:, 80:] = (0, 0, 200); w.write(im)      # 2 s, left half brightens, right half red
        w.release()

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def run_tool(self, *a): return subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True)

    def test_window_takes_the_right_frames(self):
        o = self.d / "w.png"; r = self.run_tool("window", self.clip, o, .5, 1.5, "--count", 3, "--width", 160, "--columns", 3); self.assertEqual(r.returncode, 0, r.stderr); im = self.cv2.imread(str(o)); self.assertEqual(im.shape, (120, 480, 3))
        for i, k in enumerate((10, 20, 30)): self.assertAlmostEqual(float(im[60:110, i * 160 + 10:i * 160 + 60].mean()), 20 + 5 * k, delta=4)

    def test_compare_puts_clip_above_rebuild(self):
        import numpy as np
        self.cv2.imwrite(str(self.d / "t1.00.png"), np.full((240, 320, 3), 250, np.uint8)); o = self.d / "c.png"; r = self.run_tool("compare", self.clip, self.d, o, 1, "--width", 160); self.assertEqual(r.returncode, 0, r.stderr); im = self.cv2.imread(str(o)); self.assertEqual(im.shape, (240, 160, 3)); self.assertAlmostEqual(float(im[60:110, 10:60].mean()), 120, delta=4); self.assertGreater(float(im[180:230, 10:60].mean()), 245)

    def test_colours(self):
        r = self.run_tool("colours", self.clip, 0, "0.6,0.1,0.3,0.8", "--groups", 2); self.assertEqual(r.returncode, 0, r.stderr); red = r.stdout.split()[0]; self.assertGreater(int(red[1:3], 16), 180); self.assertLess(int(red[3:5], 16), 30)

    def test_refuses_bad_requests(self):
        self.assertNotEqual(self.run_tool("window", self.clip, self.d / "x.png", 1, 9).returncode, 0); self.assertNotEqual(self.run_tool("compare", self.clip, self.d, self.d / "x.png", .25).returncode, 0); self.assertNotEqual(self.run_tool("overview", self.d / "none.mp4", self.d / "x.png").returncode, 0)


if __name__ == "__main__":
    unittest.main()
