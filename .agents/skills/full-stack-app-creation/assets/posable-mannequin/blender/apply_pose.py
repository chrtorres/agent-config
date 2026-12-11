"""Apply a pose or clip exported by the posable mannequin to a Blender armature.

blender -b <file.blend> --python apply_pose.py -- [--armature NAME] (--pose x.pose.json | --clip clip.json) [--save out.blend]

The armature must use the Rigify basic-human metarig's bone names and rest pose (the mannequin's own rig, or a
metarig added with Add > Armature > Basic > Basic Human). Pose files hold Blender pose-bone rotation_quaternion
values (w, x, y, z) and the root bone's pose location, so they are applied as they are, with no conversion.
A clip becomes an action with LINEAR keys; the quaternion sign is made continuous between keys so Blender takes
the shorter arc, which is what the browser shows. Without --save the file is saved in place only if --save-in-place.
Inside Blender's Text Editor, import this module and call apply_pose(arm, doc) or apply_clip(arm, doc).
"""
import json, sys

import bpy
from mathutils import Quaternion, Vector

POSE_SCHEMA, CLIP_SCHEMA = "mannequin-pose/1", "mannequin-clip/1"


def _check_bones(arm, names):
    missing = [n for n in names if n not in arm.pose.bones]
    if missing:
        raise ValueError(f"armature {arm.name!r} has no bone(s) {', '.join(missing[:5])}; it needs Rigify basic-human names")


def reset(arm):
    """Rest pose, quaternion rotation mode, no action."""
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)


def apply_pose(arm, doc, root=None):
    if doc.get("schema") != POSE_SCHEMA:
        raise ValueError(f"expected schema {POSE_SCHEMA}, got {doc.get('schema')!r}")
    root = root or doc.get("rig", {}).get("root", "spine")
    _check_bones(arm, list(doc["bones"]) + [root])
    reset(arm)
    for name, v in doc["bones"].items():
        arm.pose.bones[name].rotation_quaternion = Quaternion(v["rotation_quaternion_wxyz"])
    arm.pose.bones[root].location = Vector(doc.get("root_location", (0, 0, 0)))
    bpy.context.view_layer.update()


def _curves(action):
    curves = list(getattr(action, "fcurves", []) or [])
    for layer in getattr(action, "layers", []):  # Blender 4.4+ layered actions keep curves in channel bags
        for strip in layer.strips:
            for bag in strip.channelbags:
                curves += [c for c in bag.fcurves if c not in curves]
    return curves


def apply_clip(arm, doc, root=None):
    if doc.get("schema") != CLIP_SCHEMA:
        raise ValueError(f"expected schema {CLIP_SCHEMA}, got {doc.get('schema')!r}")
    root = root or doc.get("rig", {}).get("root", "spine")
    _check_bones(arm, [n for k in doc["keys"] for n in k["bones"]] + [root])
    reset(arm)
    scene = bpy.context.scene
    scene.render.fps = int(round(doc["fps"]))
    scene.frame_start, scene.frame_end = doc["frame_start"], doc["frame_end"]
    prev = {}
    for key in doc["keys"]:
        f = key["frame"]
        for name, q in key["bones"].items():
            q = Quaternion(q)
            if name in prev and prev[name].dot(q) < 0:
                q.negate()  # continuous sign: LINEAR keys then take the shorter arc, as the browser does
            prev[name] = q
            pb = arm.pose.bones[name]
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f)
        arm.pose.bones[root].location = Vector(key["root_location"])
        arm.pose.bones[root].keyframe_insert("location", frame=f)
    curves = _curves(arm.animation_data.action)
    for fc in curves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    return len(curves)


def main(argv):
    opt = lambda k: argv[argv.index(k) + 1] if k in argv else None  # noqa: E731
    arm = bpy.data.objects.get(opt("--armature") or "") or next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if arm is None or arm.type != "ARMATURE":
        raise SystemExit("no armature found; pass --armature NAME")
    if opt("--pose"):
        apply_pose(arm, json.load(open(opt("--pose"))))
        print(f"applied pose to {arm.name}")
    elif opt("--clip"):
        n = apply_clip(arm, json.load(open(opt("--clip"))))
        print(f"keyed clip on {arm.name}: {n} LINEAR curves")
    else:
        raise SystemExit("pass --pose or --clip")
    if opt("--save"):
        bpy.ops.wm.save_as_mainfile(filepath=opt("--save"))
    elif "--save-in-place" in argv:
        bpy.ops.wm.save_mainfile()


if __name__ == "__main__" and "--" in sys.argv:
    main(sys.argv[sys.argv.index("--") + 1:])
