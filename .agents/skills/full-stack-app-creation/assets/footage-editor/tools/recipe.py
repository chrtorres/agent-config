"""Shot recipes: everything needed to render a shot from code, and nothing about where it came from.

A recipe describes a shot with variables only: frame format, camera (lens,
field of view, height, pitch, distance), performer (height, clothing colours,
motion, and an optional sheer shirt), timing (slow-motion factor), light
(sun direction, sky and ground colours), simple scenery blocks or a flat
studio colour, and optionally a learned recording look.

A recipe can be filled three ways, and all produce the same document:
- measured from a clip with `recreate.py measure` (the clip is read once and
  not kept),
- written from scratch with `recreate.py new` and a move preset,
- typed or edited by hand.

There are deliberately no fields for a source file, a title, a time code or
a frame: `validate` rejects them, so a recipe cannot carry a reference to
the footage it was measured from. Rendering the same recipe twice gives the
same frames to within one level (of 255) on a handful of pixels: seeds and
sample counts are fixed, but Cycles' denoiser and GPU arithmetic are not
bit-reproducible.
"""
import copy
import json
import math
from pathlib import Path

import shirt

VERSION = 1

DEFAULT = {
    "version": VERSION,
    # Neutral defaults: a phone or camera on a tripod at chest height, ordinary lens, real-time speed.
    "frame": {"width": 1920, "height": 1080, "fps": 30., "frames": 120},
    "camera": {
        "lens": "rectilinear",           # or "fisheye_equidistant"
        "fov_deg": 70.,                  # across the frame width
        "height_m": 1.3,
        "pitch_deg": 0.,                 # up is positive
        "roll_deg": 0.,
        "distance_m": 4.,                # horizontal distance to the performer's start point
        "offset_m": 0.,                  # performer start point left (-) or right (+) of the optical axis
    },
    "performer": {
        "height_m": 1.75,
        "colors": {"top": [.18, .30, .55], "bottom": [.12, .12, .14], "shoes": [.85, .85, .85],
                   "skin": [.80, .60, .48], "hair": [.05, .04, .03]},
        # Motion is a track: per-frame root position (world metres, Z up) and 33 body landmarks
        # relative to the root (world metres). `recreate.py measure` and `recreate.py new` both write it.
        "motion": None,
    },
    "timing": {"slow_motion": 1.},
    "light": {"sun_elevation_deg": 60., "sun_azimuth_deg": -40., "sun_strength": 3.5, "sky_turbidity": 2.2,
              "ground_color": [.62, .60, .56]},
    "scene": {"slab_m": .6, "blocks": []},
    "look": None,                        # a recording-style profile from recording_style.py, or None
    "render": {"samples": 24, "seed": 7, "motion_blur": .5},
}

# Field names that would tie a recipe to particular footage. Never allowed, at any depth.
FORBIDDEN = {"source", "file", "filename", "path", "url", "title", "timecode", "start", "end", "clip", "frames_png",
             "thumbnail", "image", "pixels", "hash", "sha256"}

SECTIONS = set(DEFAULT)


def new(**overrides):
    """A default recipe with nested overrides, e.g. new(camera={"height_m": .3})."""
    recipe = copy.deepcopy(DEFAULT)
    for section, values in overrides.items():
        if section not in SECTIONS:
            raise ValueError(f"Unknown recipe section: {section}")
        if isinstance(values, dict) and isinstance(recipe[section], dict):
            recipe[section].update(copy.deepcopy(values))
        else:
            recipe[section] = copy.deepcopy(values)
    return recipe


def _walk(value, where="recipe"):
    if isinstance(value, dict):
        for key, inner in value.items():
            if str(key).lower() in FORBIDDEN:
                raise ValueError(f"{where}.{key}: recipes cannot hold source references")
            yield from _walk(inner, f"{where}.{key}")
    elif isinstance(value, list):
        for index, inner in enumerate(value[:4]):
            yield from _walk(inner, f"{where}[{index}]")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{where}: not a finite number")
    yield where


def validate(recipe):
    """Raise ValueError when the recipe is malformed or holds a source reference. Returns the recipe."""
    if not isinstance(recipe, dict) or recipe.get("version") != VERSION:
        raise ValueError("Not a version 1 shot recipe.")
    unknown = set(recipe)-SECTIONS
    if unknown:
        raise ValueError(f"Unknown recipe sections: {sorted(unknown)}")
    for _ in _walk(recipe):
        pass
    frame, camera = recipe["frame"], recipe["camera"]
    if not (16 <= frame["width"] <= 7680 and 16 <= frame["height"] <= 4320 and 1 <= frame["fps"] <= 1000
            and 1 <= frame["frames"] <= 100000):
        raise ValueError("Frame format out of range.")
    if camera["lens"] not in ("fisheye_equidistant", "rectilinear"):
        raise ValueError("Camera lens must be fisheye_equidistant or rectilinear.")
    if not (1 <= camera["fov_deg"] <= (360 if camera["lens"] != "rectilinear" else 170)):
        raise ValueError("Field of view out of range.")
    motion = recipe["performer"].get("motion")
    if motion is not None:
        root, body = motion.get("root"), motion.get("landmarks")
        if not isinstance(root, list) or not isinstance(body, list) or len(root) != len(body) or not root:
            raise ValueError("Motion needs matching root and landmarks lists.")
        if any(len(frame_points) != 33 for frame_points in body):
            raise ValueError("Each motion frame needs 33 landmarks.")
    # Optional. Absent means the top stays painted on the body, as every older recipe rendered.
    if recipe["performer"].get("shirt") is not None:
        shirt.normalize_shirt(recipe["performer"]["shirt"])
    shirt.studio_color(recipe.get("scene") or {})
    return recipe


def load(path):
    return validate(json.loads(Path(path).read_text()))


def save(recipe, path):
    validate(recipe)
    Path(path).write_text(json.dumps(recipe, separators=(",", ":")))


def focal_pixels(camera, width):
    """Pixels per radian (fisheye) or the pinhole focal length in pixels (rectilinear), across the width."""
    fov = math.radians(camera["fov_deg"])
    if camera["lens"] == "rectilinear":
        return width/2/math.tan(fov/2)
    return width/fov
