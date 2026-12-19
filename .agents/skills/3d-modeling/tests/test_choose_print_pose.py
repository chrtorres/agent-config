"""Behavioural tests for scripts/choose_print_pose.py using synthetic meshes only."""
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import choose_print_pose as cpp  # noqa: E402


def box(x0, y0, z0, x1, y1, z1):
    """Outward-wound triangles of an axis-aligned box."""
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return v[np.array(f)]


def c_channel(length=80.0):
    """Synthetic guide as one closed C-profile prism (no internal faces): back wall x0..4,
    floor z0..4, top lip z16..20 cantilevered out to x=20; groove opens toward +x."""
    prof = [(0, 0), (20, 0), (20, 4), (4, 4), (4, 16), (20, 16), (20, 20), (0, 20)]  # (x, z), CCW
    tris = []
    n = len(prof)
    for i in range(n):                       # side walls, outward
        (xa, za), (xb, zb) = prof[i], prof[(i + 1) % n]
        a0, b0 = (xa, 0, za), (xb, 0, zb)
        a1, b1 = (xa, length, za), (xb, length, zb)
        tris += [(a0, b0, b1), (a0, b1, a1)]
    for x0, z0, x1, z1 in [(0, 0, 20, 4), (0, 4, 4, 16), (0, 16, 20, 20)]:   # end caps
        q0 = [(x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1)]          # y=0 faces -y
        q1 = [(x, length, z) for x, _, z in q0]                            # y=L faces +y
        tris += [(q0[0], q0[2], q0[1]), (q0[0], q0[3], q0[2]),
                 (q1[0], q1[1], q1[2]), (q1[0], q1[2], q1[3])]
    t = np.array(tris, float)
    if cpp.signed_volume(t) < 0:             # normalise winding whatever the profile direction
        t = t[:, ::-1]
    return t


def write_stl(path, tris):
    with open(path, 'wb') as fh:
        fh.write(b'\0' * 80 + struct.pack('<I', len(tris)))
        for t in tris:
            fh.write(struct.pack('<3f', 0, 0, 0) + struct.pack('<9f', *t.reshape(-1)) + b'\0\0')


class PoseTests(unittest.TestCase):
    def test_cantilever_lip_is_overhang_as_modelled(self):
        self.assertGreater(cpp.overhang_mm2(c_channel()), 1000)

    def test_channel_stands_on_back_wall_not_on_end(self):
        r = cpp.best_pose(c_channel())
        self.assertEqual(r['pose'][0], '--rotate-y')          # lies on its back wall
        self.assertLess(r['overhang_after'], 0.05 * r['overhang_before'])
        self.assertLessEqual(r['height_after'], 20.01)        # not stood up 80 mm tall

    def test_keep_flat_respected(self):
        r = cpp.best_pose(c_channel(), keep_flat=True)
        self.assertEqual(r['pose'], [])

    def test_plain_box_stays_as_modelled(self):
        self.assertEqual(cpp.best_pose(box(0, 0, 0, 30, 30, 5))['pose'], [])

    def test_inside_out_detected_and_scored_correctly(self):
        good = c_channel()
        bad = good.copy()
        bad[:, :, 0] *= -1                                    # mirror without reversing faces
        self.assertLess(cpp.signed_volume(bad), 0)
        self.assertGreater(cpp.signed_volume(good), 0)
        r = cpp.best_pose(bad)
        self.assertLess(r['overhang_after'], 0.05 * r['overhang_before'])

    def test_cli_exit_code_and_binary_stl(self):
        with tempfile.TemporaryDirectory() as d:
            good, bad = Path(d, 'g.stl'), Path(d, 'b.stl')
            write_stl(good, c_channel())
            m = c_channel()
            m[:, :, 0] *= -1
            write_stl(bad, m)
            ok = subprocess.run([sys.executable, str(ROOT / 'scripts/choose_print_pose.py'), str(good)],
                                capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn('--rotate-y', ok.stdout)
            ko = subprocess.run([sys.executable, str(ROOT / 'scripts/choose_print_pose.py'), str(bad)],
                                capture_output=True, text=True)
            self.assertEqual(ko.returncode, 1)
            self.assertIn('INSIDE OUT', ko.stdout)


if __name__ == '__main__':
    unittest.main()


class FlatUndersides(unittest.TestCase):
    """A thin vane that starts above the bed between two posts: walls are vertical, but its bottom is a bridge."""

    def test_vane_bottom_reported_as_flat_span(self):
        posts = np.concatenate([box(0, 0, 0, 5, 5, 30), box(33, 0, 0, 38, 5, 30)])
        vane = box(5, 1.7, 8, 33, 3.3, 30)                 # 28 mm long, 1.6 mm thick, bottom at z = 8
        flats = cpp.flat_undersides(np.concatenate([posts, vane]))
        self.assertEqual(len(flats), 1)
        self.assertAlmostEqual(flats[0]['z'], 8.0, places=3)
        self.assertAlmostEqual(flats[0]['span_mm'], 28.0, places=3)
        self.assertAlmostEqual(flats[0]['width_mm'], 1.6, places=3)

    def test_parts_resting_on_the_bed_have_no_flat_undersides(self):
        self.assertEqual(cpp.flat_undersides(box(0, 0, 0, 40, 20, 10)), [])

    def test_cli_flat_report(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'vane.stl'
            tris = np.concatenate([box(0, 0, 0, 5, 5, 30), box(33, 0, 0, 38, 5, 30), box(5, 1.7, 8, 33, 3.3, 30)])
            with open(p, 'wb') as f:
                f.write(b'\0' * 80 + struct.pack('<I', len(tris)))
                for t in tris:
                    f.write(struct.pack('<3f', 0, 0, 0) + struct.pack('<9f', *t.reshape(-1)) + b'\0\0')
            out = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'choose_print_pose.py'), str(p), '--flat-report'],
                                 capture_output=True, text=True)
            self.assertIn('flat underside at z 8.0: span 28.0', out.stdout)
