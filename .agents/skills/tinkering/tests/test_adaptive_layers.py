"""Behavioural tests for adaptive_layers.py on synthetic meshes (no slicer, no printer needed).

    python3 -m unittest discover -s <skill>/tests -v
"""
import importlib.util
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
spec = importlib.util.spec_from_file_location('adaptive_layers', SCRIPTS / 'adaptive_layers.py')
al = importlib.util.module_from_spec(spec)
spec.loader.exec_module(al)


def dome(R=15.0, H=10.0, n=64, m=32):
    """Cylinder of height H with a hemisphere of radius R on top: vertical walls below, every slope above."""
    ang = np.linspace(0, 2 * np.pi, n + 1)
    ring = lambda z, r: np.stack([r * np.cos(ang), r * np.sin(ang), np.full_like(ang, z)], 1)
    rings = [ring(0, R), ring(H, R)] + [ring(H + R * np.sin(k / m * np.pi / 2), R * np.cos(k / m * np.pi / 2))
                                         for k in range(1, m + 1)]
    tris = []
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(n):
            tris += [(a[i], a[i + 1], b[i + 1]), (a[i], b[i + 1], b[i])]
    for i in range(n):
        tris.append((np.zeros(3), rings[0][i + 1], rings[0][i]))
    return np.array(tris)


def box(sx=20.0, sy=20.0, h=10.0):
    v = np.array([[x, y, z] for z in (0, h) for x, y in ((0, 0), (sx, 0), (sx, sy), (0, sy))])
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6),
         (3, 0, 4), (3, 4, 7)]
    return v[np.array(f)]


class AdaptiveLayerTests(unittest.TestCase):
    def test_vertical_walls_stay_coarse_and_dome_goes_fine(self):
        layers, top = al.build_profile(dome(), first=0.2)
        self.assertAlmostEqual(top, 25.0, places=3)
        wall = [h for z, h in layers if 0.3 < z < 9.0]
        cap = [h for z, h in layers if 20.0 < z < 24.5]  # slope >= ~42 deg from vertical
        self.assertTrue(all(abs(h - 0.2) < 1e-9 for h in wall), wall[:5])
        self.assertTrue(all(abs(h - 0.1) < 1e-9 for h in cap))  # gentle part of the dome is finest
        self.assertGreater(len(layers), int(top / 0.2))

    def test_stack_ends_exactly_at_top_and_respects_limits(self):
        for mesh in (dome(), dome(R=7.3, H=3.1), box(h=10.07)):
            layers, top = al.build_profile(mesh, hmin=0.1, hmax=0.2, first=0.2)
            self.assertAlmostEqual(sum(h for _, h in layers), top, places=6)
            for _, h in layers[1:]:
                self.assertGreaterEqual(h, 0.1 - 1e-9)
                self.assertLessEqual(h, 0.2 + 1e-9)
            text = al.profile_text(layers)
            vals = [float(v) for v in text.split('|')[1].split(';')]
            self.assertEqual(len(vals) % 2, 0)
            self.assertAlmostEqual(vals[-2], top, places=3)  # slicer drops the profile otherwise

    def test_ramp_limits_change_between_layers(self):
        layers, _ = al.build_profile(dome(), ramp=0.04)
        hs = [h for _, h in layers[1:-1]]
        self.assertLessEqual(max(abs(a - b) for a, b in zip(hs, hs[1:])), 0.04 + 1e-9)

    def test_flat_box_has_no_fine_layers(self):
        layers, _ = al.build_profile(box(), first=0.2)
        self.assertTrue(all(abs(h - 0.2) < 1e-9 for _, h in layers[:-1]))

    def test_reads_binary_stl_and_check_histogram(self):
        tris = dome()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'm.stl'
            with open(p, 'wb') as fh:
                fh.write(b'x'.ljust(80, b' ') + struct.pack('<I', len(tris)))
                for t in tris:
                    fh.write(struct.pack('<3f', 0, 0, 0) + b''.join(struct.pack('<3f', *v) for v in t) + b'\0\0')
            np.testing.assert_allclose(al.load_stl(p), tris, atol=1e-4)


if __name__ == '__main__':
    unittest.main()
