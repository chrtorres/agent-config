"""Hybrid edit: match-move recovers a known moving camera over a synthetic textured floor."""
from fractions import Fraction
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import hybrid_edit as HE  # noqa: E402
import recipe as R  # noqa: E402
import recreate as RC  # noqa: E402

W, H, N = 640, 360, 24


def floor_texture(x, y):
    """Deterministic high-contrast pattern on the ground plane (metres)."""
    rng = np.random.default_rng(5)
    freq = rng.uniform(4, 14, (6, 2)); phase = rng.uniform(0, 6.3, 6)
    v = sum(np.sin(fx*x+fy*y+p) for (fx, fy), p in zip(freq, phase))
    blobs = (np.sin(37*x)*np.sin(41*y) > .6)*1.5
    return np.clip(128+30*v+60*blobs, 0, 255)


def render(camera, C, Rm):
    gx, gy = np.meshgrid(np.arange(W)+.5, np.arange(H)+.5)
    d = np.stack([gx.ravel()-W/2, gy.ravel()-H/2], 1); rho = np.hypot(d[:, 0], d[:, 1])
    th = rho/R.focal_pixels(camera, W); s = np.where(rho > 0, np.sin(th)/np.maximum(rho, 1e-9), 0)
    loc = np.column_stack([d*s[:, None], np.cos(th)]); ray = loc @ Rm
    t = np.where(ray[:, 2] < -1e-3, -C[2]/np.minimum(ray[:, 2], -1e-3), np.nan)
    P = C+ray*t[:, None]
    img = np.where(np.isnan(t), 200., floor_texture(P[:, 0], P[:, 1])).reshape(H, W)
    return np.repeat(img[..., None], 3, -1).astype(np.uint8)


class MatchMove(unittest.TestCase):
    def test_recovers_a_moving_handheld_camera(self):
        cam0 = dict(R.DEFAULT["camera"], lens="fisheye_equidistant", fov_deg=120., height_m=.4, pitch_deg=-12.)
        truth = []
        for k in range(N):
            u = k/(N-1)
            cam = dict(cam0, pitch_deg=-12.+2*u, roll_deg=0.)
            Rm = RC.camera_basis(cam)
            yaw = math.radians(-4*u); c, s = math.cos(yaw), math.sin(yaw)
            Rz = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
            Rm = Rm @ Rz.T                              # turn the camera about the vertical
            C = np.array([.6*u, .5*u, .4+.05*u])          # walk right and forward, rise a little
            truth.append((Rm, C))
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            with av.open(str(work/"floor.mp4"), "w") as out:
                st = out.add_stream("libx264", rate=Fraction(30), options={"crf": "10"})
                st.width, st.height, st.pix_fmt = W, H, "yuv420p"
                for Rm, C in truth:
                    for p in st.encode(av.VideoFrame.from_ndarray(render(cam0, C, Rm), format="rgb24")):
                        out.mux(p)
                for p in st.encode():
                    out.mux(p)
            R.save(R.new(camera=cam0, frame={"width": W, "height": H, "fps": 30., "frames": N}), work/"measured.json")
            np.save(work/"cover.npy", np.zeros((N, H, W), bool))
            note = HE.stage_matchmove(work/"floor.mp4", work, SimpleNamespace(cfg={"floor_top": int(H*.55)}))
            track = json.loads((work/"camera_track.json").read_text())
        self.assertEqual(len(track), N)
        for (Rm, C), got in zip(truth, track):
            np.testing.assert_allclose(got["C"], C, atol=.03, err_msg=note)
            angle = math.degrees(math.acos(np.clip((np.trace(np.array(got["R"]) @ Rm.T)-1)/2, -1, 1)))
            self.assertLess(angle, .5, note)


if __name__ == "__main__":
    unittest.main()
