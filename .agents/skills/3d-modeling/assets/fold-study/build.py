"""Generate a synthetic soft surface from the resolved dimensions in its prompt."""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
spec = json.loads((ROOT / "PROMPT.md").read_text().split("```json\n")[1].split("```")[0])
width, height, depth, sag = (float(spec[key]) / 1000 for key in
                           ("width_mm", "height_mm", "projection_mm", "return_mm"))
if min(width, height, depth) <= 0 or sag < 0:
    raise ValueError("Expected positive dimensions and a nonnegative return")

bpy.ops.wm.read_factory_settings(use_empty=True)
segments, rings = 96, 36
verts = [(0, -depth, 0)]
offsets = [0.]
faces = []
for row in range(1, rings + 1):
    theta = math.pi * row / (2 * rings)
    for col in range(segments):
        angle = 2 * math.pi * col / segments
        verts.append((width/2 * math.sin(theta) * math.cos(angle), -depth * math.cos(theta),
                      height/2 * math.sin(theta) * math.sin(angle)))
        offsets.append(-sag * math.sin(2 * theta) * max(0, -math.sin(angle)) ** 2)
        idx = 1 + (row - 1) * segments + col
        nxt = 1 + (row - 1) * segments + (col + 1) % segments
        faces.append((0, idx, nxt) if row == 1 else (idx-segments, idx, nxt, nxt-segments))

mesh = bpy.data.meshes.new("Cushion surface")
mesh.from_pydata(verts, [], faces)
mesh.update()
obj = bpy.data.objects.new("Cushion", mesh)
bpy.context.collection.objects.link(obj)
for face in mesh.polygons:
    face.use_smooth = True
obj.shape_key_add(name="Basis")
key = obj.shape_key_add(name="Lower return")
for point, offset in zip(key.data, offsets):
    point.co.z += offset
key.value = 1
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
bpy.ops.object.camera_add(location=(width, -depth * 4, -height))
camera = bpy.context.object
camera.rotation_euler = (Vector((0, -depth/3, 0)) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.type = "ORTHO"
camera.data.ortho_scale = max(width, height) * 1.3
camera.data.clip_start = .0001
scene.camera = camera
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.render.resolution_x = scene.render.resolution_y = 360
scene.render.resolution_percentage = 100
scene.render.filepath = str(OUT / "underside.png")
bpy.ops.render.render(write_still=True)
scene.render.filepath = "//underside.png"
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "study.blend"))
bpy.ops.export_scene.gltf(filepath=str(OUT / "model.glb"), export_cameras=False)

# Sample the delivered GLB at both shape extremes. Cast from the rim toward
# each camera along orthographic rays. The small advance skips the rim itself.
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(OUT / "model.glb"))
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
key = obj.data.shape_keys.key_blocks["Lower return"]
def surface():
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]

key.value = 0
rest = surface()
rim = [i for i, v in enumerate(rest) if abs(v.y) < depth * 1e-5]
arc = sorted((i for i in rim if rest[i].z < -height/3), key=lambda i: rest[i].x)
if len(arc) < 3:
    raise RuntimeError("Missing lower rim samples after import")
key.value = 1
full = surface()
tree = BVHTree.FromPolygons(full, [p.vertices[:] for p in obj.data.polygons])
def coverage(degrees):
    angle = math.radians(degrees)
    direction = Vector((0, -math.cos(angle), math.sin(angle)))
    covered = total = 0.
    for left, right in zip(arc, arc[1:]):
        a, b = full[left], full[right]
        length = (a-b).length
        origin = (a+b)/2 + direction * depth * .001
        if tree.ray_cast(origin, direction)[0] is not None:
            covered += length
        total += length
    return covered / total

result = dict(width_mm=(max(p.x for p in full)-min(p.x for p in full))*1000,
              projection_mm=-min(p.y for p in full)*1000,
              return_height_mm=(min(rest[i].z for i in rim)-min(p.z for p in full))*1000,
              rim_travel_mm=max((full[i]-rest[i]).length for i in rim)*1000,
              covered_front=coverage(0), covered_below=coverage(-55))
(OUT / "measurements.json").write_text(json.dumps(result, indent=2) + "\n")
