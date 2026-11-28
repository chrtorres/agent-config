"""Shot recipes and the recreate geometry, physics and camera solve, on synthetic data only."""
import copy
import math
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import recipe as R  # noqa: E402
import recreate as RC  # noqa: E402

W, H = 1920, 1080


def camera(**changes):
    return dict(R.DEFAULT["camera"], **changes)


class Recipes(unittest.TestCase):
    def test_default_is_valid_and_round_trips(self):
        recipe = R.new(camera={"height_m": .9})
        with tempfile.TemporaryDirectory() as folder:
            R.save(recipe, Path(folder)/"r.json")
            self.assertEqual(R.load(Path(folder)/"r.json"), recipe)

    def test_source_references_are_refused_at_any_depth(self):
        for section, key in (("camera", "source"), ("performer", "filename"), ("scene", "timecode"),
                             ("light", "url"), ("render", "sha256")):
            recipe = R.new()
            recipe[section][key] = "x"
            with self.assertRaises(ValueError, msg=key):
                R.validate(recipe)
        recipe = R.new()
        recipe["scene"]["blocks"] = [{"x": 0, "y": 5, "w": 1, "d": 1, "h": 2, "path": "/a/b.mp4"}]
        with self.assertRaises(ValueError):
            R.validate(recipe)
        recipe = R.new()
        recipe["notes"] = {}
        with self.assertRaises(ValueError):
            R.validate(recipe)

    def test_motion_shape_is_checked(self):
        recipe = R.new()
        recipe["performer"]["motion"] = {"root": [[0, 4, 1]], "landmarks": [[[0, 0, 0]]*32]}
        with self.assertRaises(ValueError):
            R.validate(recipe)


class Geometry(unittest.TestCase):
    def test_rays_invert_projection_for_both_lenses(self):
        rng = np.random.default_rng(1)
        for lens, fov in (("rectilinear", 70.), ("fisheye_equidistant", 120.), ("fisheye_equidistant", 190.)):
            cam = camera(lens=lens, fov_deg=fov, height_m=.7, pitch_deg=12., roll_deg=3.)
            points = np.column_stack([rng.uniform(-3, 3, 50), rng.uniform(2, 9, 50), rng.uniform(0, 3, 50)])
            pixels = RC.project(points, cam, W, H)
            directions = RC.rays(pixels, cam, W, H)
            expected = points-[0, 0, cam["height_m"]]
            expected /= np.linalg.norm(expected, axis=1, keepdims=True)
            np.testing.assert_allclose(directions, expected, atol=1e-9, err_msg=lens)

    def test_centre_and_horizon(self):
        cam = camera(lens="fisheye_equidistant", fov_deg=120., height_m=1., pitch_deg=10.)
        straight_ahead = RC.project(np.array([[0., 1000., 1.]]), cam, W, H)[0]
        f = W/math.radians(120)
        # Pitching up by 10 degrees drops the horizon 10 degrees' worth of pixels below the centre.
        self.assertAlmostEqual(straight_ahead[1], H/2+f*math.radians(10), delta=.5)
        self.assertAlmostEqual(straight_ahead[0], W/2, delta=1e-6)


class Motion(unittest.TestCase):
    def test_backflip_obeys_gravity_and_lands(self):
        rise, slow, fps, h = .7, 4., 30., 1.8
        motion, frames = RC.backflip(h=h, rise=rise, fps=fps, slow_motion=slow)
        root = np.array(motion["root"])
        body = np.array(motion["landmarks"])
        stand = RC.STAND_HEIGHT["ankle"]*h
        # Feet on the ground at the start and the end; root rises by `rise` at the top.
        self.assertAlmostEqual(root[0, 2]+body[0, 27, 2], stand, places=3)
        self.assertAlmostEqual(root[-1, 2]+min(body[-1, 27, 2], body[-1, 28, 2]), stand, delta=.01*h)
        self.assertAlmostEqual(root[:, 2].max()-root[0, 2], rise, delta=.01)
        air = 2*math.sqrt(2*RC.GRAVITY*rise)/RC.GRAVITY
        airborne = np.flatnonzero(root[:, 2] > root[0, 2]+.02)
        self.assertAlmostEqual(len(airborne)/(fps*slow), air, delta=.03)
        # A full backward turn: upright at the start and the end, head down mid-air.
        top = int(np.argmax(root[:, 2]))
        self.assertGreater(body[0, 0, 2], 0)
        self.assertLess(body[top, 0, 2], 0)
        self.assertGreater(body[-1, 0, 2], 0)

    def test_flips_in_sequence_turn_twice_and_move_smoothly(self):
        # At 16x slow motion real movement is a few centimetres per frame; a discontinuity (a pose that snaps
        # between phases) stays large at any frame rate.
        h, fps, slow = 1.75, 30., 16.
        motion, frames = RC.backflip(h=h, rise=.6, fps=fps, slow_motion=slow, count=2)
        root = np.array(motion["root"])
        body = np.array(motion["landmarks"])
        stand = RC.STAND_HEIGHT["ankle"]*h
        # Two separate flights, each reaching the full rise.
        airborne = root[:, 2] > root[0, 2]+.02
        flights = np.flatnonzero(np.diff(airborne.astype(int)) == 1)
        self.assertEqual(len(flights), 2)
        self.assertAlmostEqual(root[:, 2].max()-root[0, 2], .6, delta=.01)
        # Head down twice; upright with feet on the ground at the end.
        head_down = body[:, 0, 2] < 0
        self.assertEqual(int(np.sum(np.diff(head_down.astype(int)) == 1)), 2)
        self.assertGreater(body[-1, 0, 2], 0)
        self.assertAlmostEqual(root[-1, 2]+min(body[-1, 27, 2], body[-1, 28, 2]), stand, delta=.01*h)
        # No pops: no landmark jumps more than 5 % of the body height between frames.
        step = np.abs(np.diff(body+root[:, None, :], axis=0)).max()
        self.assertLess(step, .05*h)

    def test_left_is_image_right_when_facing_the_camera(self):
        pose = RC.body_pose(1.75)
        self.assertGreater(pose[11, 0], pose[12, 0])   # MediaPipe 11 = performer's left shoulder
        self.assertGreater(pose[23, 0], pose[24, 0])
        self.assertLess(pose[0, 1], 0)                 # nose toward the camera (-Y)

    def test_slow_motion_is_recovered_from_the_fall(self):
        for slow in (1., 4., 8.):
            motion, _ = RC.backflip(h=1.75, rise=.75, fps=30., slow_motion=slow)
            factor, report = RC.slow_motion_factor(motion, 30., 1.75)
            self.assertAlmostEqual(factor, slow, delta=.05*slow, msg=report)


class CameraSolve(unittest.TestCase):
    def synthetic_pose(self, cam, frames=40, height=1.75, noise=.6, seed=0):
        """Ideal 2D landmarks of a performer who stands still, then walks off to the side."""
        rng = np.random.default_rng(seed)
        points, world = [], []
        for k in range(frames):
            body = RC.body_pose(height)
            root = np.array([cam["offset_m"]+max(0, k-20)*.08, cam["distance_m"],
                             RC.STAND_HEIGHT["ankle"]*height+RC.leg_extent(height)])
            pixels = RC.project(body+root, cam, W, H)+rng.normal(0, noise, (33, 2))
            points.append(np.column_stack([pixels, np.full(33, .95)]))
            world.append((body-(body[23]+body[24])/2) @ RC.camera_basis(cam).T)
        return {"width": W, "height": H, "fps": 30., "points": points, "world": world, "times": []}

    def test_standing_performer_recovers_the_camera(self):
        truth = camera(lens="fisheye_equidistant", fov_deg=120., height_m=.5, pitch_deg=9., distance_m=3.,
                       offset_m=.3)
        pose = self.synthetic_pose(truth)
        frames = RC.standing_frames(pose["points"])
        self.assertTrue(frames and max(frames) < 20, frames)
        start = camera(lens="fisheye_equidistant", fov_deg=120.)
        solved, report = RC.solve_camera(pose, start, 1.75)
        self.assertAlmostEqual(solved["pitch_deg"], 9., delta=1.)
        self.assertAlmostEqual(solved["height_m"], .5, delta=.06)
        self.assertAlmostEqual(solved["distance_m"], 3., delta=.1)
        pinned, _ = RC.solve_camera(pose, start, 1.75, fixed_height=.5)
        self.assertAlmostEqual(pinned["pitch_deg"], 9., delta=.5)
        self.assertIn("ROUGH", report["method"])

    def test_body_placement_without_standing(self):
        truth = camera(lens="rectilinear", fov_deg=70., height_m=1.2, pitch_deg=-4., distance_m=4.5, offset_m=0.)
        pose = self.synthetic_pose(truth, noise=.3)
        start = camera(lens="rectilinear", fov_deg=70.)
        horizon = H/2+RC.R.focal_pixels(truth, W)*math.tan(math.radians(-4.))
        solved, report = RC.solve_camera(pose, start, 1.75, horizon_y=horizon, use_standing=False)
        self.assertIn("body placement", report["method"])
        self.assertAlmostEqual(solved["pitch_deg"], -4., delta=.05)
        self.assertAlmostEqual(solved["height_m"], 1.2, delta=.08)
        self.assertAlmostEqual(solved["distance_m"], 4.5, delta=.2)
        pinned, report = RC.solve_camera(pose, start, 1.75, fixed_height=1.2, use_standing=False)
        self.assertAlmostEqual(pinned["pitch_deg"], -4., delta=1.)
        bare, report = RC.solve_camera(pose, start, 1.75, use_standing=False)
        self.assertIn("pitch NOT measured", report["method"])

    def test_a_still_body_in_the_air_is_not_standing(self):
        truth = camera(lens="fisheye_equidistant", fov_deg=120., height_m=.4, pitch_deg=10., distance_m=2.6)
        pose = self.synthetic_pose(truth, frames=10)
        lifted = copy.deepcopy(pose)
        # The clip opens with the body straight but a metre up (the top of a slow-motion jump), then lands.
        for k in range(5):
            body = RC.body_pose(1.75)+[0, 2.6, 1.]+[0, 0, RC.leg_extent(1.75)]
            lifted["points"][k] = np.column_stack([RC.project(body, truth, W, H), np.full(33, .95)])
        self.assertTrue(all(i >= 5 for i in RC.standing_frames(lifted["points"])))


if __name__ == "__main__":
    unittest.main()
