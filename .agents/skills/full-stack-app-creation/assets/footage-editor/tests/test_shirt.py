"""Sheer-shirt opacity: absent shirts stay absent, and a study only steps downward."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import recipe as R  # noqa: E402
import recreate as RC  # noqa: E402
import shirt  # noqa: E402


class ShirtRecipe(unittest.TestCase):
    def test_default_recipe_has_no_shirt(self):
        recipe = R.validate(R.new())
        self.assertNotIn("shirt", recipe["performer"])
        self.assertIsNone(shirt.studio_color(recipe["scene"]))
        self.assertIsNone(shirt.frame_opacity(None, 0))

    def test_shirt_opacity_is_checked_and_source_names_stay_forbidden(self):
        recipe = R.new()
        recipe["performer"]["shirt"] = {"opacity": [1, .5, 0], "color": [.9, .9, .9], "trim": [1, 1, 1],
                                        "clearance_m": .008}
        self.assertIs(R.validate(recipe), recipe)
        recipe["performer"]["shirt"] = {"opacity": 1.2}
        with self.assertRaises(ValueError):
            R.validate(recipe)
        recipe["performer"]["shirt"] = {"opacity": .4, "path": "x"}
        with self.assertRaises(ValueError):
            R.validate(recipe)
        recipe = R.new()
        recipe["scene"]["studio"] = [.4, .4, .4]
        R.validate(recipe)
        recipe["scene"]["studio"] = [.4, 2]
        with self.assertRaises(ValueError):
            R.validate(recipe)

    def test_ramp_decreases_and_frame_opacity_holds_and_accepts_zero(self):
        ramp = shirt.opacity_ramp(1, .08, 6)
        self.assertEqual(len(ramp), 6)
        self.assertEqual(ramp[0], 1)
        self.assertEqual(ramp[-1], .08)
        self.assertTrue(all(a > b for a, b in zip(ramp, ramp[1:])))
        self.assertEqual(shirt.frame_opacity({"opacity": ramp}, 100), .08)
        self.assertEqual(shirt.frame_opacity({"opacity": ramp}, 2, 0), 0)
        with self.assertRaises(ValueError):
            shirt.opacity_ramp(.2, .8, 4)
        with self.assertRaises(ValueError):
            shirt.opacity_ramp(0, 0, 1)

    def test_study_is_a_still_body_with_one_opacity_per_frame(self):
        recipe = RC.shirt_recipe(steps=4, start=1, stop=.25, height=1.7, yaw_deg=50)
        opacities = recipe["performer"]["shirt"]["opacity"]
        self.assertEqual(opacities, shirt.opacity_ramp(1, .25, 4))
        self.assertEqual(len(recipe["performer"]["motion"]["root"]), 4)
        self.assertEqual(recipe["frame"]["frames"], 4)
        self.assertTrue(recipe["scene"]["studio"])
        self.assertEqual(recipe["render"]["view_transform"], "Standard")
        self.assertFalse(recipe["render"]["white_balance"])
        roots = recipe["performer"]["motion"]["root"]
        bodies = recipe["performer"]["motion"]["landmarks"]
        self.assertTrue(all(root == roots[0] for root in roots))
        self.assertTrue(all(frame == bodies[0] for frame in bodies))
        self.assertEqual(len(bodies[0]), 33)
        # Three-quarter yaw moves the nose off the centre line.
        self.assertGreater(abs(bodies[0][0][0]), .01)
        self.assertTrue(math.isfinite(recipe["camera"]["height_m"]))
