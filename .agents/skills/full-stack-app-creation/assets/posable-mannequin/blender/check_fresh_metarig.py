"""Apply a browser pose to a brand-new Rigify basic-human metarig and report how far its joints land from the
browser's (Blender, headless). Shows the pose files work on a user's own metarig, not only on the mannequin file.

blender -b --factory-startup --python-exit-code 1 --python check_fresh_metarig.py -- --pose x.pose.json --out result.json
"""
import addon_utils, bpy, json, os, sys

sys.dont_write_bytecode = True  # keep the script folder clean (it may be a shared, read-only copy)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply_pose  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
doc = json.load(open(argv[argv.index("--pose") + 1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("rigify", default_set=True)
bpy.ops.object.armature_basic_human_metarig_add()
arm = bpy.context.object
bpy.ops.object.mode_set(mode="OBJECT")
apply_pose.apply_pose(arm, doc)
err = max(max(((arm.matrix_world @ arm.pose.bones[n].head) - __import__("mathutils").Vector(j["head"])).length,
              ((arm.matrix_world @ arm.pose.bones[n].tail) - __import__("mathutils").Vector(j["tail"])).length)
          for n, j in doc["joints_world"].items())
json.dump({"armature": arm.name, "bones": len(arm.pose.bones), "max_joint_error_m": err}, open(argv[argv.index("--out") + 1], "w"))
print("fresh metarig max joint error (m):", err)
