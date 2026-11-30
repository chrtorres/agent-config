"""Fast orthographic clay renders of one region, for judging surface repairs.

    blender -b <file.blend> --python render_clay_views.py -- \
        --center 0 -0.06 1.6 --scale 0.36 --views left right front back top \
        --out <dir>/head [--hide Plane Eyes] [--size 600]
    blender -b --python render_clay_views.py -- --glb model.glb ...

Workbench with studio light and cavity shading exaggerates ridges, cracks
and lumps that soft path-traced lighting hides, and renders in seconds. So
preview a cleanup this way before a full build. Shape keys and the armature
pose evaluate as saved; other modifiers are kept unless --base-only is given.
Writes <out>-<view>.png per view.
"""
import argparse
import math
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--glb")
p.add_argument("--center", nargs=3, type=float, required=True)
p.add_argument("--scale", type=float, default=0.4, help="orthographic width in scene units")
p.add_argument("--views", nargs="+", default=["left", "right", "front", "back"])
p.add_argument("--out", required=True)
p.add_argument("--size", type=int, default=600)
p.add_argument("--hide", nargs="*", default=[])
p.add_argument("--base-only", action="store_true", help="drop modifiers other than Armature")
a = p.parse_args(argv)

if a.glb:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.glb, merge_vertices=True)
for obj in bpy.data.objects:
    if obj.name in a.hide:
        obj.hide_render = True
    if a.base_only and obj.type == "MESH":
        for m in list(obj.modifiers):
            if m.type != "ARMATURE":
                obj.modifiers.remove(m)
    if obj.type == "MESH":
        for poly in obj.data.polygons:
            poly.use_smooth = True

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
shading = scene.display.shading
shading.light = "STUDIO"; shading.color_type = "SINGLE"; shading.single_color = (0.75, 0.75, 0.75)
shading.show_cavity = True; shading.cavity_type = "BOTH"
scene.render.resolution_x = scene.render.resolution_y = a.size
cam = bpy.data.objects.new("ClayCam", bpy.data.cameras.new("ClayCam"))
scene.collection.objects.link(cam); scene.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = a.scale
cx, cy, cz = a.center
VIEWS = {  # camera location offset and rotation; -y is the model's front
    "front": ((0, -1, 0), (math.pi / 2, 0, 0)),
    "back": ((0, 1, 0), (math.pi / 2, 0, math.pi)),
    "left": ((1, 0, 0), (math.pi / 2, 0, math.pi / 2)),      # the model's left (+x) side
    "right": ((-1, 0, 0), (math.pi / 2, 0, -math.pi / 2)),
    "top": ((0, 0, 1), (0, 0, 0)),
}
for name in a.views:
    (dx, dy, dz), rot = VIEWS[name]
    cam.location = (cx + 2 * dx, cy + 2 * dy, cz + 2 * dz); cam.rotation_euler = rot
    cam.data.clip_end = 10
    scene.render.filepath = f"{a.out}-{name}.png"
    bpy.ops.render.render(write_still=True)
print("CLAY VIEWS", " ".join(f"{a.out}-{n}.png" for n in a.views))
