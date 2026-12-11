"""A stylised gecko from simple shapes, exported as a GLB whose parts are separate named nodes (Blender, headless).

blender -b --factory-startup --python-exit-code 1 --python make_gecko.py -- --out <dir>

Nodes (glTF names): body, head, tail_0..tail_7, thigh_FL/FR/RL/RR, shin_*, foot_*.
Every limb and tail segment is modelled along Blender +Z from its own origin (its pivot), which the glTF exporter
turns into +Y, so the app can place a segment by putting its origin on the joint and turning +Y toward the next
joint. Body and head are modelled around the body pivot facing +X. The sizes match the app's rig and are written
to gecko.json, which the app loads, so geometry and simulation cannot drift apart.
"""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector

out = sys.argv[sys.argv.index("--out") + 1]; os.makedirs(out, exist_ok=True)
RIG = {"bodyHeight": 0.06, "thigh": 0.07, "shin": 0.07, "tailSegments": 8, "tailSegment": 0.035,
       "hips": {"FL": [0.08, 0, -0.05], "FR": [0.08, 0, 0.05], "RL": [-0.08, 0, -0.05], "RR": [-0.08, 0, 0.05]}}
bpy.ops.wm.read_factory_settings(use_empty=True)
mats = {}


def mat(name, rgb):
    if name not in mats:
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = 0.6
        mats[name] = m
    return mats[name]


def obj(name, bm, material):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); me.materials.append(material)
    return o


def ellipsoid(rx, ry, rz, seg=24):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * rx, v.co.y * ry, v.co.z * rz))
    return bm


def segment(length, r0, r1):
    """Tapered capsule along +Z from 0 to length."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=r0, radius2=r1, depth=length)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, length / 2))
    for z, r in ((0, r0), (length, r1)):
        s = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=r)
        bmesh.ops.translate(bm, verts=s["verts"], vec=(0, 0, z))
    return bm


skin, belly, dark = mat("skin", (0.35, 0.6, 0.2)), mat("belly", (0.75, 0.8, 0.5)), mat("eye", (0.05, 0.05, 0.05))
# Blender axes for the body: forward +X, up +Z, right -Y (glTF: forward +X, up +Y, right +Z)
obj("body", ellipsoid(0.13, 0.055, 0.03), skin)
h = ellipsoid(0.045, 0.035, 0.022); bmesh.ops.translate(h, verts=h.verts, vec=(0.15, 0, 0.005))
for side in (-1, 1):
    e = bmesh.ops.create_uvsphere(h, u_segments=8, v_segments=4, radius=0.008)
    bmesh.ops.translate(h, verts=e["verts"], vec=(0.165, side * 0.022, 0.018))
obj("head", h, skin)
for i in range(RIG["tailSegments"]):
    r0 = 0.018 * (1 - i / RIG["tailSegments"]) + 0.003; r1 = 0.018 * (1 - (i + 1) / RIG["tailSegments"]) + 0.003
    obj(f"tail_{i}", segment(RIG["tailSegment"], r0, r1), skin)
for k in RIG["hips"]:
    obj(f"thigh_{k}", segment(RIG["thigh"], 0.012, 0.009), skin)
    obj(f"shin_{k}", segment(RIG["shin"], 0.009, 0.006), skin)
    f = ellipsoid(0.016, 0.016, 0.004, 12); obj(f"foot_{k}", f, belly)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "gecko.glb"), use_selection=True)
json.dump(RIG, open(os.path.join(out, "gecko.json"), "w"), indent=1)
print("gecko written", len(bpy.data.objects), "nodes")
