"""Replay browser exports with Blender's own FK and report what Blender measures (Blender, headless).

blender -b mannequin.blend --python-exit-code 1 --python verify_exports.py -- --manifest <exports/manifest.json> --out <results.json>

manifest.json (written by the browser checks):
  {"poses": [{"id": "...", "file": "x.pose.json", "png": "x.png" (optional)}], "clip": "clip.json" (optional)}
Paths are relative to the manifest. For every pose this script sets each pose bone's rotation_quaternion and the
root's location from the file, lets Blender evaluate the armature, and reports:
  * max_joint_error_m: largest distance between a joint as Blender places it and the browser's joints_world;
  * heads: Blender's own world head of every posable bone (so the checks can compare poses with each other);
  * ik: per hand/foot, distance from Blender's wrist/ankle to the stored IK target and the elbow/knee angle,
    and, out of reach, the angle between the limb and the root-to-target line;
  * silhouette_iou (when a PNG is given): Blender's render of the pose from the exported camera at the PNG's
    size, against the PNG's alpha (both thresholded at one half).
Poses and clips are applied with apply_pose.py, the same script a user runs, so these checks cover it too.
For the clip it keys every bone LINEAR on rotation_quaternion (sign made continuous between keys, like the
browser's shorter arc) and reports the largest distance between Blender's wrist/ankle and the browser's motion
path on every frame. Nothing here decides pass or fail; the browser checks apply the thresholds.
"""
import bpy, json, math, os, sys
import numpy as np
from mathutils import Quaternion, Vector

sys.dont_write_bytecode = True  # keep the script folder clean (it may be a shared, read-only copy)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply_pose  # noqa: E402  (the user-facing script; imported so its own code is what gets checked)

argv = sys.argv[sys.argv.index("--") + 1:]
manifest_path = os.path.abspath(argv[argv.index("--manifest") + 1])
out_path = os.path.abspath(argv[argv.index("--out") + 1])
root_dir = os.path.dirname(manifest_path)
man = json.load(open(manifest_path))
arm = bpy.data.objects["Mannequin"]
scene = bpy.context.scene
CHAINS = {f"{e}.{s}": (f"{u}.{s}", f"{l}.{s}") for s in "LR" for (u, l, e) in (("upper_arm", "forearm", "hand"), ("thigh", "shin", "foot"))}


def apply(doc):
    apply_pose.apply_pose(arm, doc)


def head(name):
    return arm.matrix_world @ arm.pose.bones[name].head


def tail(name):
    return arm.matrix_world @ arm.pose.bones[name].tail


def measure(doc):
    err = 0.0
    for name, j in doc["joints_world"].items():
        err = max(err, (head(name) - Vector(j["head"])).length, (tail(name) - Vector(j["tail"])).length)
    ik = {}
    for eff, (up, lo) in CHAINS.items():
        a, b, c = head(up), head(lo), head(eff)
        t = Vector(doc["ik"][eff]["target"])
        bend = math.degrees((b - a).angle(c - b)) if (b - a).length and (c - b).length else 0.0
        ik[eff] = {"state": doc["ik"][eff]["state"], "dist_to_target_m": (c - t).length, "bend_deg": bend,
                   "aim_error_deg": math.degrees((c - a).angle(t - a)) if (t - a).length > 1e-9 else 0.0,
                   # which side the elbow/knee is on, along the body's front (-Y) axis, relative to the root-to-effector line
                   "mid_front_offset_m": -((b - a) - (c - a) * ((b - a).dot(c - a) / (c - a).length_squared)).y}
    return {"max_joint_error_m": err, "heads": {n: list(head(n)) for n in doc["bones"]}, "ik": ik}


def render_mask(doc, w, h):
    cam_data = bpy.data.cameras.new("verify-cam")
    cam = bpy.data.objects.new("verify-cam", cam_data)
    scene.collection.objects.link(cam)
    c = doc["camera"]
    cam.location = Vector(c["position"])
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = Quaternion(c["quaternion_wxyz"])
    cam_data.sensor_fit = "VERTICAL"
    cam_data.angle_y = math.radians(c["yfov_deg"])
    cam_data.clip_start, cam_data.clip_end = 0.05, 50
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "SINGLE"
    scene.display.shading.single_color = (1, 1, 1)
    scene.world = scene.world or bpy.data.worlds.new("w")
    scene.display.shading.background_type = "WORLD"
    scene.world.color = (0, 0, 0)
    scene.display.render_aa = "OFF"  # sample pixel centres, as a WebGL coverage resolve does; no 1.5 px blur filter
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = w, h, 100
    scene.render.image_settings.file_format = "PNG"
    path = os.path.join(root_dir, f"_blender-mask-{w}x{h}.png")
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]  # Blender stores rows bottom-up
    bpy.data.images.remove(img)
    bpy.data.objects.remove(cam)
    return px[..., 0] > 0.5


def png_alpha_mask(path):
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
    bpy.data.images.remove(img)
    return px[..., 3] > 0.5, w, h


results = {"poses": {}, "clip": None}
for entry in man.get("poses", []):
    doc = json.load(open(os.path.join(root_dir, entry["file"])))
    apply(doc)
    r = measure(doc)
    if entry.get("png"):
        browser_mask, w, h = png_alpha_mask(os.path.join(root_dir, entry["png"]))
        blender_mask = render_mask(doc, w, h)
        inter, union = np.logical_and(browser_mask, blender_mask).sum(), np.logical_or(browser_mask, blender_mask).sum()
        r.update(silhouette_iou=float(inter / union) if union else 0.0, png_size=[w, h], mask_pixels=[int(browser_mask.sum()), int(blender_mask.sum())])
    results["poses"][entry["id"]] = r

if man.get("clip"):
    clip = json.load(open(os.path.join(root_dir, man["clip"])))
    results_linear_curves = apply_pose.apply_clip(arm, clip)
    worst, per_eff = 0.0, {}
    for f in range(clip["frame_start"], clip["frame_end"] + 1):
        scene.frame_set(f)
        for eff, pts in clip["paths"].items():
            d = (head(eff) - Vector(pts[f - clip["frame_start"]])).length
            per_eff[eff] = max(per_eff.get(eff, 0.0), d)
            worst = max(worst, d)
    results["clip"] = {"frames": clip["frame_end"] - clip["frame_start"] + 1, "keys": [k["frame"] for k in clip["keys"]],
                       "max_path_error_m": worst, "per_effector_m": per_eff, "linear_curves": results_linear_curves}

json.dump(results, open(out_path, "w"), indent=1)
print("verified", len(results["poses"]), "poses", "clip" if results["clip"] else "no clip")
