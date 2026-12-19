"""Build the part saved by relief_shapes.save_relief() in Blender, without booleans: top face, walls and cut floor share their corner points.
Run: blender -b --factory-startup --python build_relief.py -- relief.json part.stl
Prints one JSON line and exits 1 when the mesh has open edges or more than one piece."""
import json
import os
import sys
import bpy
import bmesh
from mathutils import Vector
from mathutils.geometry import tessellate_polygon
src, dst = sys.argv[sys.argv.index("--")+1:][:2]
with open(src) as fh:
    S = json.load(fh)
T, D, rings = S["thickness"], S["depth"], [S["body"]]+S["cut"]


def inside(p, r):
    c = False
    for (x0, y0), (x1, y1) in zip(r, r[1:]+r[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0+(x1-x0)*(p[1]-y0)/(y1-y0):
            c = not c
    return c


box = [(min(x for x, _ in r), -max(x for x, _ in r), min(y for _, y in r), -max(y for _, y in r)) for r in rings]
around = [[j for j in range(len(rings)) if j != i and all(a < b for a, b in zip(box[j], box[i])) and inside(rings[i][0], rings[j])] for i in range(len(rings))]
depth = [len(a) for a in around]                                # even: top face, odd: cut floor, each less what lies directly inside it
bm = bmesh.new()
top = [[bm.verts.new((x, y, T)) for x, y in r] for r in rings]
low = [[bm.verts.new((x, y, T-D if i else 0)) for x, y in r] for i, r in enumerate(rings)]


def fill(ids, rows):
    flat = [v for i in ids for v in rows[i]]
    for t in tessellate_polygon([[Vector((x, y, 0)) for x, y in rings[i]] for i in ids]):
        bm.faces.new([flat[k] for k in t])


for i, r in enumerate(rings):
    fill([i]+[j for j in range(len(rings)) if depth[j] == depth[i]+1 and i in around[j]], low if depth[i] % 2 else top)
    for k in range(len(r)):
        m = (k+1) % len(r)
        bm.faces.new((low[i][k], low[i][m], top[i][m], top[i][k]))
fill([0], low)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
left, pieces = set(bm.verts), 0
while left:
    stack, pieces = [left.pop()], pieces+1
    while stack:
        for e in stack.pop().link_edges:
            for v in e.verts:
                if v in left:
                    left.remove(v)
                    stack.append(v)
rep = dict(open_edges=sum(not e.is_manifold for e in bm.edges), pieces=pieces, volume_mm3=round(bm.calc_volume(signed=True), 2), triangles=len(bm.faces))
me = bpy.data.meshes.new("part")
bm.to_mesh(me)
o = bpy.data.objects.new("part", me)
bpy.context.collection.objects.link(o)
bpy.ops.object.select_all(action="DESELECT")
o.select_set(True)
bpy.context.view_layer.objects.active = o
bpy.ops.wm.stl_export(filepath=os.path.abspath(dst), export_selected_objects=True, global_scale=1.0)
print("RELIEF", json.dumps(rep), flush=True)
os._exit(0 if rep["open_edges"] == 0 and pieces == 1 and rep["volume_mm3"] > 0 else 1)
