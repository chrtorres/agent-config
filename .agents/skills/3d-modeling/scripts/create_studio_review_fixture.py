"""Build a synthetic GLB for the studio graphics viewer and its browser checks.

    blender -b --python-exit-code 1 --python create_studio_review_fixture.py -- <review-dir>

Writes <review-dir>/model.glb and metadata.json: a 1.7 m capsule figure with a
"Skin" material carrying baked colour, normal, roughness and occlusion images,
one shape key ("Fullness", set to 1) and an armature with a swaying bone and
two clips ("Sway", "Bounce"). The images are small generated patterns, not
real bakes; they only prove the viewer binds and switches maps.
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

out = Path(sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "studio-review-fixture")
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)

bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=0.5)
for v in bm.verts:                                     # stretch into a standing capsule
    v.co.z = v.co.z * 1.7 + 0.85; v.co.x *= 0.45; v.co.y *= 0.3
mesh = bpy.data.meshes.new("Figure"); bm.to_mesh(mesh); bm.free()
mesh.uv_layers.new(name="UVMap")
body = bpy.data.objects.new("Figure", mesh); bpy.context.collection.objects.link(body)
bpy.context.view_layer.objects.active = body; body.select_set(True)
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(); bpy.ops.object.mode_set(mode="OBJECT")
for p in mesh.polygons:
    p.use_smooth = True

body.shape_key_add(name="Basis")
key = body.shape_key_add(name="Fullness")
for i, v in enumerate(mesh.vertices):
    if 1.1 < v.co.z < 1.35 and v.co.y < 0:
        key.data[i].co.y -= 0.03
key.value = 1.0


def image(name, rgb, noise=0.0, colorspace="sRGB"):
    img = bpy.data.images.new(name, 64, 64, alpha=False)
    img.colorspace_settings.name = colorspace
    px = np.ones((64, 64, 4), dtype=np.float32)
    rng = np.random.default_rng(len(name))
    px[..., :3] = np.array(rgb, dtype=np.float32) + noise * rng.standard_normal((64, 64, 1)).astype(np.float32)
    img.pixels.foreach_set(np.clip(px, 0, 1).ravel())
    img.pack()
    return img


mat = bpy.data.materials.new("Skin"); mat.use_nodes = True
nt = mat.node_tree; bsdf = nt.nodes["Principled BSDF"]
def tex(img):
    node = nt.nodes.new("ShaderNodeTexImage"); node.image = img; return node
nt.links.new(tex(image("albedo", (0.62, 0.42, 0.36), 0.03)).outputs["Color"], bsdf.inputs["Base Color"])
rough = tex(image("roughness", (0.55, 0.55, 0.55), 0.05, "Non-Color"))
nt.links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
nmap = nt.nodes.new("ShaderNodeNormalMap")
nt.links.new(tex(image("normal", (0.5, 0.5, 1.0), 0.02, "Non-Color")).outputs["Color"], nmap.inputs["Color"])
nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
# glTF occlusion comes from a custom "glTF Material Output" group with an Occlusion socket.
group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
gnode = nt.nodes.new("ShaderNodeGroup"); gnode.node_tree = group
ao = tex(image("occlusion", (0.9, 0.9, 0.9), 0.05, "Non-Color"))
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(ao.outputs["Color"], sep.inputs["Color"]); nt.links.new(sep.outputs["Red"], gnode.inputs["Occlusion"])
mesh.materials.append(mat)

arm = bpy.data.armatures.new("Rig"); rig = bpy.data.objects.new("Rig", arm)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
root = arm.edit_bones.new("Root"); root.head = (0, 0, 0); root.tail = (0, 0, 0.9)
sway = arm.edit_bones.new("Sway"); sway.head = (0, 0, 0.9); sway.tail = (0, 0, 1.7); sway.parent = root
bpy.ops.object.mode_set(mode="OBJECT")
body.parent = rig
mod = body.modifiers.new("Armature", "ARMATURE"); mod.object = rig
lower = body.vertex_groups.new(name="Root"); upper = body.vertex_groups.new(name="Sway")
for v in mesh.vertices:
    t = min(1.0, max(0.0, (v.co.z - 0.7) / 0.4))
    lower.add([v.index], 1 - t, "REPLACE"); upper.add([v.index], t, "REPLACE")
rig.animation_data_create()
pb = rig.pose.bones["Sway"]; pb.rotation_mode = "XYZ"
for name, axis, amp in (("Sway", 1, 0.25), ("Bounce", 0, 0.15)):
    act = bpy.data.actions.new(name); rig.animation_data.action = act
    for f, s in ((1, 0), (13, 1), (25, -1), (37, 0)):
        pb.rotation_euler = (0, 0, 0); pb.rotation_euler[axis] = amp * s
        pb.keyframe_insert("rotation_euler", frame=f)
    track = rig.animation_data.nla_tracks.new(); track.name = name
    track.strips.new(name, 1, act); rig.animation_data.action = None

bpy.ops.export_scene.gltf(filepath=str(out / "model.glb"), export_format="GLB", export_animations=True,
                          export_animation_mode="NLA_TRACKS", export_morph=True, export_skins=True)
(out / "metadata.json").write_text(json.dumps({
    "title": "Synthetic studio fixture", "status": "Fixture · unapproved", "skinMaterial": "Skin",
    "facts": {"Surface": "Generated 64 px maps", "Motion": "Sway, Bounce"},
    "note": "Synthetic fixture for automated viewer checks.",
    "links": [{"label": "Fixture README", "href": "metadata.json"}]}, indent=2))
print("FIXTURE", out / "model.glb")
