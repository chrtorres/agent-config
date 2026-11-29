"""Reimport both fixture GLBs and verify actual geometry, dimensions and relief."""
import math
import sys
from collections import defaultdict
from pathlib import Path

import bmesh
import bpy


def load(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(folder / "surface.glb"))
    objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    for obj in objects:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-7)
        assert all(e.is_manifold for e in bm.edges), obj.name
        assert bm.calc_volume(signed=True) > 0, obj.name
        bm.free()
    return objects


rim_dir, relief_dir = map(Path, sys.argv[sys.argv.index("--") + 1:])
(rim,) = load(rim_dir)
points = [v.co for v in rim.data.vertices]
directions = {round(math.atan2(y, x), 4) for x, y, z in points if math.hypot(x, y) > .029}
assert len(directions) == 48, f"Expected 24 inset sections with two outer corners, found {len(directions)}"
assert .0298 < max(math.hypot(x, y) for x, y, z in points) < .031, "Missing or overlong extrusions"
objects = {obj.name: obj for obj in load(relief_dir)}
assert set(objects) == {"Smooth control", "Masked relief"}
for name, obj in objects.items():
    rings = defaultdict(list)
    for x, y, z in (v.co for v in obj.data.vertices):
        rings[round(z, 5)].append(math.hypot(x, y))
    assert len(rings) == 57 and max(rings) == .028
    assert all(abs(min(radii) - .0136) < 1e-6 for radii in rings.values())
    assert all(min(radii) <= .013601 and max(radii) >= .015999 for radii in rings.values())
    outer = max(max(radii) for radii in rings.values())
    assert abs(outer - (.01665 if name == "Masked relief" else .016)) < 1e-5
    assert all(abs(max(radii) - .016) < 1e-6 for z, radii in rings.items() if min(z, .028 - z) <= .003 + 1e-8)
print("PASS: separate extrusion caps, closed exported meshes, protected rims and bore, measured relief")
