"""Build the mannequin used by the posing app (Blender, headless).

blender -b --factory-startup --python-exit-code 1 --python make_mannequin.py -- --out <dir>

Writes:
  mannequin.glb   armature + wooden-style parts, each part parented to one bone (rigid, like an artist's mannequin)
  mannequin.blend the same scene; verify_exports.py replays browser poses in it with Blender's own FK
  rig.json        rest data in Blender coordinates (Z up, metres): head, tail, rest rotation, parent, IK chains

The skeleton is Rigify's basic-human metarig (built into Blender, free), unchanged, so a pose made in the
browser keeps Rigify bone names and can later drive a generated Rigify rig. Helper bones (pelvis, breast,
heel) stay in the armature for Rigify but get no parts and are not posable in the app.
"""
import bpy, bmesh, addon_utils, json, math, os, sys
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = os.path.abspath(argv[argv.index("--out") + 1]) if "--out" in argv else os.path.abspath("out")
os.makedirs(out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("rigify", default_set=True)
bpy.ops.object.armature_basic_human_metarig_add()
arm = bpy.context.object
arm.name = arm.data.name = "Mannequin"

POSABLE = ["spine", "spine.001", "spine.002", "spine.003", "spine.004", "spine.005", "spine.006"] + [
    f"{b}.{s}" for s in "LR" for b in ("shoulder", "upper_arm", "forearm", "hand", "thigh", "shin", "foot", "toe")]
LABELS = {"spine": "Hips", "spine.001": "Waist", "spine.002": "Chest", "spine.003": "Upper chest",
          "spine.004": "Neck", "spine.005": "Upper neck", "spine.006": "Head"}

# Part shapes: ellipsoid radii across the bone (x = sideways, z = front-back in the bone's frame) and how far
# the part extends beyond the head/tail, in metres. Chosen to read as a wooden artist's mannequin.
SHAPES = {
    "spine":     dict(rx=0.165, rz=0.115, ext=(0.07, 0.03)),
    "spine.001": dict(rx=0.135, rz=0.10, ext=(0.02, 0.02)),
    "spine.002": dict(rx=0.15, rz=0.105, ext=(0.02, 0.03)),
    "spine.003": dict(rx=0.175, rz=0.11, ext=(0.02, 0.0)),
    "spine.004": dict(rx=0.045, rz=0.045, ext=(0.02, 0.0)),
    "spine.005": dict(rx=0.045, rz=0.045, ext=(0.0, 0.0)),
    "spine.006": dict(rx=0.085, rz=0.10, ext=(0.0, 0.01)),
    "shoulder":  dict(rx=0.045, rz=0.045, ext=(0.0, 0.0)),
    "upper_arm": dict(rx=0.048, rz=0.048, ext=(0.0, 0.0)),
    "forearm":   dict(rx=0.040, rz=0.040, ext=(0.0, 0.0)),
    "hand":      dict(rx=0.045, rz=0.02, ext=(0.0, 0.08)),
    "thigh":     dict(rx=0.075, rz=0.075, ext=(0.0, 0.0)),
    "shin":      dict(rx=0.055, rz=0.055, ext=(0.0, 0.0)),
    "foot":      dict(rx=0.045, rz=0.035, ext=(0.03, 0.0)),
    "toe":       dict(rx=0.042, rz=0.025, ext=(0.0, 0.02)),
}
# Ball joints sit at the head of these bones (radius in metres); each sphere is parented to that bone.
JOINTS = {"spine.001": 0.07, "spine.004": 0.05, "spine.006": 0.045, "upper_arm": 0.05, "forearm": 0.042,
          "hand": 0.035, "thigh": 0.07, "shin": 0.055, "foot": 0.045, "toe": 0.03}


def material(name, rgb, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*rgb, 1)
    return m


def srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


MATS = {"Body": material("Body", srgb("#d9b98c"), 0.55), "Joint": material("Joint", srgb("#8a6a48"), 0.45),
        "Accent": material("Accent", srgb("#c0603c"), 0.55)}


def kind(name):
    return name.split(".")[0] if "." in name and name.split(".")[-1] in "LR" else name


def part(bone, shape, radius=None, at_head=False, mat="Body"):
    """Ellipsoid (or sphere at the head) in armature space, parented to `bone` keeping its rest placement."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=1.0)
    rest = bone.matrix_local  # bone frame in armature space: Y runs head -> tail
    if at_head:
        m = Matrix.Translation(bone.head_local) @ Matrix.Scale(radius, 4)
    else:
        e0, e1 = shape["ext"]
        half = (bone.length + e0 + e1) / 2
        centre_y = -e0 + half  # along the bone, from its head
        m = rest @ Matrix.Translation((0, centre_y, 0)) @ Matrix.Diagonal((shape["rx"], half, shape["rz"], 1))
    bm.transform(m)
    me = bpy.data.meshes.new(("joint_" if at_head else "part_") + bone.name)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    ob = bpy.data.objects.new(me.name, me)
    ob.data.materials.append(MATS[mat])
    bpy.context.scene.collection.objects.link(ob)
    ob.parent, ob.parent_type, ob.parent_bone = arm, "BONE", bone.name
    ob.matrix_world = Matrix.Identity(4)  # keep the armature-space placement; Blender solves the parent offset
    return ob


bpy.context.view_layer.update()
for name in POSABLE:
    b = arm.data.bones[name]
    k = kind(name)
    mat = "Accent" if name.endswith(".L") and k not in ("shoulder",) else "Body"
    part(b, SHAPES.get(name) or SHAPES[k], mat=mat)
    r = JOINTS.get(name) or JOINTS.get(k)
    if r:
        part(b, None, radius=r, at_head=True, mat="Joint")
bpy.context.view_layer.update()

# Rest data for the app and the checks. Rotations are quaternions (w, x, y, z) of bone.matrix_local.
bones = []
for b in arm.data.bones:
    q = b.matrix_local.to_quaternion()
    bones.append({"name": b.name, "parent": b.parent.name if b.parent else None, "connected": b.use_connect,
                  "head": list(b.head_local), "tail": list(b.tail_local), "length": b.length,
                  "rest_quaternion_wxyz": list(q), "posable": b.name in POSABLE,
                  "label": LABELS.get(b.name) or (b.name.replace("_", " ").replace(".L", " (left)").replace(".R", " (right)").capitalize())})
rig = {"schema": "mannequin-rig/1", "source": "Rigify basic human metarig (Blender built-in)", "coordinates": "blender: Z up, -Y front, metres",
       "root": "spine", "bones": bones,
       "ik_chains": {f"{e}.{s}": {"upper": f"{u}.{s}", "lower": f"{l}.{s}", "effector": f"{e}.{s}"}
                     for s in "LR" for (u, l, e) in (("upper_arm", "forearm", "hand"), ("thigh", "shin", "foot"))},
       "material_slots": ["Body", "Joint", "Accent"]}
json.dump(rig, open(os.path.join(out, "rig.json"), "w"), indent=1)

bpy.ops.export_scene.gltf(filepath=os.path.join(out, "mannequin.glb"), export_format="GLB", export_yup=True,
                          export_animations=False, export_skins=True, use_selection=False)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "mannequin.blend"))
print("bones", len(bones), "posable", len(POSABLE), "parts", sum(1 for o in bpy.data.objects if o.type == "MESH"))
