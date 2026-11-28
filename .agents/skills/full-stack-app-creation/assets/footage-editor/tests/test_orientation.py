"""Turned-frame pose search: coordinate mapping, label order and track choice."""
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import orientation as O  # noqa: E402

W, H = 64, 40


def skeleton(cx, cy, size=10., angle=0.):
    """33 landmarks of an upright stick body centred at (cx, cy), turned by angle degrees (image clockwise)."""
    base = np.zeros((33, 2))
    base[0] = (0, -2.2)
    base[1:11] = (0, -2.)
    base[11], base[12] = (-.6, -1.4), (.6, -1.4)
    base[13], base[14] = (-.9, -.7), (.9, -.7)
    base[15:23:2], base[16:23:2] = (-1., 0.), (1., 0.)
    base[23], base[24] = (-.4, 0.), (.4, 0.)
    base[25], base[26] = (-.45, 1.), (.45, 1.)
    base[27:33:2], base[28:33:2] = (-.5, 2.), (.5, 2.)
    a = np.radians(angle)
    rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return (base*size) @ rot.T+[cx, cy]


class Mapping(unittest.TestCase):
    def test_points_round_trip_through_every_turn(self):
        rng = np.random.default_rng(3)
        image = rng.integers(0, 255, (H, W, 3), np.uint8)
        for degrees in O.ROTATIONS:
            turned = O.rotate(image, degrees)
            # Mark a pixel on the original, find it on the turned frame, map it back.
            for x, y in ((5, 7), (60, 2), (31, 39)):
                marked = np.zeros((H, W), np.uint8)
                marked[y, x] = 255
                ty, tx = np.argwhere(O.rotate(marked, degrees))[0]
                back = O.unrotate_points(np.array([[tx, ty]], float), degrees, W, H)[0]
                # Pixel centres: the mapping is exact up to the half-pixel convention of each turn.
                self.assertLessEqual(abs(back[0]-x), 1, (degrees, x, y, back))
                self.assertLessEqual(abs(back[1]-y), 1, (degrees, x, y, back))
            self.assertEqual(O.unrotate_mask(turned[..., 0], degrees).shape, (H, W))

    def test_world_turn_is_undone(self):
        world = np.array([[1., 0., .5], [0., 2., -1.]])
        for degrees in O.ROTATIONS:
            a = np.radians(degrees)
            # A clockwise image turn moves a right-pointing vector to pointing down.
            turned = world.copy()
            turned[:, 0] = world[:, 0]*np.cos(a)-world[:, 1]*np.sin(a)
            turned[:, 1] = world[:, 0]*np.sin(a)+world[:, 1]*np.cos(a)
            np.testing.assert_allclose(O.unrotate_world(turned, degrees), world, atol=1e-9)


class Search(unittest.TestCase):
    def test_upside_down_body_is_found_and_mapped_back(self):
        """A stand-in detector that, like real ones, only recognises upright bodies."""
        frame = np.zeros((120, 160, 3), np.uint8)
        truth = skeleton(80, 60, 12, angle=180)          # performer upside down
        for x, y in truth.round().astype(int):
            cv2.circle(frame, (int(x), int(y)), 1, (255, 255, 255), -1)
        cv2.circle(frame, tuple(truth[0].round().astype(int)), 3, (255, 0, 0), -1)        # head marker
        cv2.circle(frame, tuple(truth[27].round().astype(int)), 3, (0, 0, 255), -1)       # one ankle marker

        def detect(rgb):
            head = np.argwhere((rgb[..., 0] > 200) & (rgb[..., 2] < 50))
            ankle = np.argwhere((rgb[..., 2] > 200) & (rgb[..., 0] < 50))
            if not len(head) or not len(ankle):
                return None
            rise, across = ankle.mean(0)-head.mean(0)
            if rise <= 2*abs(across):
                return None                               # head must be well above the feet
            top = head.mean(0)
            pts = skeleton(top[1], top[0]+2.2*12, 12)   # body centre sits 2.2 sizes below the head
            return np.column_stack([pts[:, 0]/rgb.shape[1], pts[:, 1]/rgb.shape[0], np.full(33, .9)]), None, None

        found = O.candidates(frame, detect)
        self.assertEqual([c["rotation"] for c in found], [180])
        np.testing.assert_allclose(found[0]["points"][:, :2], truth, atol=2.5)

    def test_choice_follows_the_moving_body_and_keeps_labels(self):
        frames = []
        for t in range(12):
            true = np.column_stack([skeleton(100+t*3, 80, 10, angle=t*15), np.full(33, .9)])
            # A confident wrong answer that lands somewhere different every frame.
            decoy = np.column_stack([skeleton(20+(t*37) % 90, 20+(t*53) % 60, 10), np.full(33, .95)])
            options = [{"rotation": 0, "points": decoy, "world": None, "mask": None}]
            # Every third frame the detector returns the body with left and right exchanged.
            shown = true[O.SWAP] if t % 3 == 1 else true
            options.append({"rotation": 90, "points": shown, "world": None, "mask": None})
            frames.append(options)
        chosen = O.choose(frames)
        for t, c in enumerate(chosen):
            self.assertEqual(c["rotation"], 90, t)
            np.testing.assert_allclose(c["points"][:, :2], skeleton(100+t*3, 80, 10, angle=t*15), atol=1e-9)
            self.assertEqual(c["swapped"], t % 3 == 1)

    def test_empty_frames_stay_empty(self):
        self.assertEqual(O.choose([[], []]), [None, None])


if __name__ == "__main__":
    unittest.main()
