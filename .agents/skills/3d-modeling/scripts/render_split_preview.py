"""Render assembled + exploded Workbench previews of a split run (parts.glb + report.json).
blender -b --factory-startup --python render_split_preview.py -- <run_dir>"""
import bpy, json, math, os, sys
from mathutils import Vector
run = sys.argv[sys.argv.index("--") + 1]
rep = json.load(open(os.path.join(run, "report.json")))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(run, "parts.glb"))
parts = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
n = Vector(rep["plane"]["normal"]); v = Vector(rep["plane"]["slide_axis"]); u = v.cross(n)
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.color_type = "MATERIAL"
sc.display.shading.show_cavity = True
sc.display.shading.show_object_outline = True
sc.render.resolution_x, sc.render.resolution_y = 900, 700
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.18, 0.18, 0.2)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"

def shoot(name, direction, scale, offsets):
    for k, o in parts.items():
        o.location = offsets.get(k, Vector())
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in parts.values() for c in o.bound_box]
    ctr = sum(pts, Vector()) / len(pts)
    d = direction.normalized()
    cam.location = ctr + d * 400
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = scale
    cam.data.clip_end = 2000
    sc.render.filepath = os.path.join(run, name)
    bpy.ops.render.render(write_still=True)

size = max(max(p["bbox_mm"]) for p in rep["parts"].values())
gap = 25.0
three_q = (n * 0.7 + u * 0.5 + v * 0.9)
ex = {"part_A": n * gap, "pins": n * gap * 0.5}
shoot("preview_assembled.png", three_q, size * 1.9, {})
shoot("preview_exploded.png", three_q, size * 2.3, ex)
if rep["mode"] == "dovetail":
    shoot("preview_profile.png", v + n * 0.0001, size * 1.5, {})  # look down the slide axis: the trapezoid
else:
    shoot("preview_profile.png", u + n * 0.0001, size * 1.5, ex)
print("rendered", run)
