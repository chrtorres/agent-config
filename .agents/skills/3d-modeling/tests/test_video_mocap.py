"""Behavioural tests for scripts/video_mocap (synthetic rig, no footage).

Run with an environment that has NumPy and SciPy (for example the footage editor's):
    python -m unittest discover -s tests -p test_video_mocap.py
"""
import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "scripts" / "video_mocap"
sys.path.insert(0, str(TOOLS))
import retarget  # noqa: E402
from rig import CORE, Rig, mat_q, q_mat  # noqa: E402

# Synthetic humanoid: joint -> (parent, local translation). Bones point along +Y like Blender exports.
LAYOUT = {
    "root": (None, [0, 0, 0]), "hips": ("root", [0, .95, 0]), "spine": ("hips", [0, .1, 0]),
    "chest": ("spine", [0, .1, 0]), "neck": ("chest", [0, .3, 0]), "head": ("neck", [0, .08, 0]),
    "thigh.L": ("hips", [.1, 0, 0]), "shin.L": ("thigh.L", [0, .44, 0]), "foot.L": ("shin.L", [0, .43, 0]),
    "toe.L": ("foot.L", [0, .1, 0]), "thigh.R": ("hips", [-.1, 0, 0]), "shin.R": ("thigh.R", [0, .44, 0]),
    "foot.R": ("shin.R", [0, .43, 0]), "toe.R": ("foot.R", [0, .1, 0]),
    "shoulder.L": ("chest", [.05, .25, 0]), "upper_arm.L": ("shoulder.L", [0, .15, 0]),
    "forearm.L": ("upper_arm.L", [0, .28, 0]), "hand.L": ("forearm.L", [0, .25, 0]),
    "shoulder.R": ("chest", [-.05, .25, 0]), "upper_arm.R": ("shoulder.R", [0, .15, 0]),
    "forearm.R": ("upper_arm.R", [0, .28, 0]), "hand.R": ("forearm.R", [0, .25, 0]),
}
ROT = {"thigh.L": [1, 0, 0, 0], "thigh.R": [1, 0, 0, 0],
       "shoulder.L": [0, 0, -.7071068, .7071068], "shoulder.R": [0, 0, .7071068, .7071068],
       "upper_arm.L": [0, 0, .7071068, .7071068], "upper_arm.R": [0, 0, -.7071068, .7071068]}


def synthetic_glb(path):
    names = list(LAYOUT)
    nodes = [dict({"name": n, "translation": LAYOUT[n][1]}, **({"rotation": ROT[n]} if n in ROT else {})) for n in names]
    for i, n in enumerate(names):
        kids = [j for j, m in enumerate(names) if LAYOUT[m][0] == n]
        if kids:
            nodes[i]["children"] = kids
    nodes.append({"name": "Rig", "children": [0]})
    doc = {"asset": {"version": "2.0"}, "nodes": nodes, "scenes": [{"nodes": [len(nodes) - 1]}],
           "skins": [{"joints": list(range(len(names)))}], "animations": [], "accessors": [],
           "bufferViews": [], "buffers": [{"byteLength": 0}]}
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8) +
                     struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", 0, b"BIN\x00"))


class MathTests(unittest.TestCase):
    def test_align_maps_frame_exactly(self):
        rng = np.random.default_rng(1)
        a0, b0, a, b = (rng.normal(size=3) for _ in range(4))
        R = retarget.align(a0, b0, a, b)
        self.assertTrue(np.allclose(R @ R.T, np.eye(3), atol=1e-9))
        self.assertTrue(np.allclose(R @ retarget.unit(a0), retarget.unit(a), atol=1e-9))

    def test_swing_is_minimal(self):
        R = retarget.swing(np.array([0, 1., 0]), np.array([1., 1, 0]))
        self.assertTrue(np.allclose(R @ [0, 1., 0], retarget.unit(np.array([1., 1, 0]))))
        self.assertTrue(np.allclose(R @ [0, 0, 1.], [0, 0, 1]))

    def test_quaternion_round_trip_and_slerp(self):
        q = retarget.unit(np.array([.2, -.4, .1, .9]))
        self.assertTrue(np.allclose(np.abs(mat_q(q_mat(q))), np.abs(q), atol=1e-9))
        mid = retarget.qslerp(np.array([0, 0, 0, 1.]), np.array([0, 0, math.sin(.5), math.cos(.5)]), .5)
        self.assertAlmostEqual(2 * math.atan2(mid[2], mid[3]), .5, places=6)

    def test_lift_never_exceeds_seen_bone_length(self):
        F = 40
        px = np.zeros((F, 33, 2))
        W = np.zeros((F, 33, 3))
        px[:, 23] = px[:, 24] = [100, 100]
        for f in range(F):
            ang = f / F * math.pi / 2
            px[f, 25] = [100 + 100 * math.cos(ang), 100]
        W[:, 25, 2] = .9                            # the tracker claims a large depth everywhere
        out = retarget.lift(px, W, s=100., fps=30.)
        self.assertLessEqual(np.linalg.norm(out[:, 25] - out[:, 23], axis=1).max(), 1.0 + 1e-6)
        self.assertLess(abs(out[0, 25, 2]), .2)    # a bone lying across the view gains almost no depth

    def test_spike_ratio_flags_single_frame_pop(self):
        steps = [np.full(3, .01) for _ in range(20)]
        self.assertLess(retarget.spike_ratio(steps), 1.5)
        steps[10] = np.full(3, .1)
        self.assertGreater(retarget.spike_ratio(steps), 5)


class InjectTests(unittest.TestCase):
    def test_inject_appends_in_place_clip_with_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            glb = tmp / "rig.glb"
            synthetic_glb(glb)
            rig = Rig(glb)
            self.assertAlmostEqual(rig.rest_world["foot.L"][1, 3], .08, places=6)
            names = [n for n in CORE if n != "root"]
            frames = 12
            clip = {"name": "walk", "rate": 60.0, "frames": frames, "joints": names,
                    "rotations": [[list(rig.rest_q[n]) for n in names] for _ in range(frames)],
                    "hips": [[0, .95, 0]] * frames, "contacts": {"L": [[0, .1]], "R": []}, "loop": True,
                    "measured": {"speed_mps": 1.2}}
            (tmp / "walk.json").write_text(json.dumps(clip))
            subprocess.run([sys.executable, str(TOOLS / "inject.py"), "--rig", str(glb), "--out", str(tmp / "out.glb"),
                            "--manifest", str(tmp / "m.json"), str(tmp / "walk.json")], check=True, capture_output=True)
            raw = (tmp / "out.glb").read_bytes()
            doc = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
            anim = doc["animations"][-1]
            self.assertEqual(anim["name"], "Mocap walk")
            self.assertTrue(anim["extras"]["inPlace"] and anim["extras"]["loop"])
            self.assertEqual(len(anim["channels"]), len(names) + 1)
            self.assertEqual(doc["accessors"][anim["samplers"][0]["input"]]["count"], frames + 1)
            self.assertNotIn("http", json.dumps(anim))


class InspectionToolTests(unittest.TestCase):
    def test_contact_sheet_and_ruler_from_synthetic_clip(self):
        import cv2
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            clip = tmp / "clip.mp4"
            out = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
            for i in range(20):
                frame = np.zeros((240, 320, 3), np.uint8)
                cv2.circle(frame, (20 + i * 14, 120), 10, (255, 255, 255), -1)
                out.write(frame)
            out.release()
            run = lambda *a: subprocess.run([sys.executable, str(TOOLS / "inspect_footage.py"), *map(str, a)],
                                            check=True, capture_output=True, text=True)
            self.assertIn("6 frames", run("sheet", clip, tmp / "s.jpg", "--count", "6").stdout)
            self.assertEqual(cv2.imread(str(tmp / "s.jpg")).shape[1], 4 * 480)
            self.assertIn("320x240", run("ruler", clip, 1.0, tmp / "r.jpg").stdout)

    def test_plot_retarget_from_synthetic_dump(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            glb = tmp / "rig.glb"
            synthetic_glb(glb)
            rig = Rig(glb)
            names = [n for n in CORE if n != "root"]
            F = 10
            np.savez(tmp / "d.npz", P=np.zeros((F, 33, 3)), feet=np.zeros((F, 2)), hips_y=np.full(F, .95),
                     grid=np.arange(F) / 60., Q=np.array([[rig.rest_q[n] for n in names]] * F))
            subprocess.run([sys.executable, str(TOOLS / "plot_retarget.py"), str(glb), str(tmp / "d.npz"),
                            str(tmp / "p.png"), "--frames", "4"], check=True, capture_output=True)
            self.assertGreater((tmp / "p.png").stat().st_size, 10000)


if __name__ == "__main__":
    unittest.main()
