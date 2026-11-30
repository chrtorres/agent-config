"""Ray-measure a mesh's left/right extents at a range of heights and print JSON.

    blender -b <file.blend> --python measure_sections.py -- --object Body \
        --z 1.46 1.58 0.01 --y -0.03 -0.01 [--out sections.json]
    blender -b --python measure_sections.py -- --glb model.glb --object Body --z ...

Measures the evaluated mesh (modifiers and shape keys applied), so the numbers
match what renders. Rays are cast through the plane(s) y = value, from +x and
-x toward the midline. Use this instead of vertex slices: a sparse or collapsed
side can have no vertex at a given height. A column centred on x = 0 gives
left ≈ -right; a lopsided one shows it immediately.
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import surface_ops as S  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--glb")
p.add_argument("--object", required=True)
p.add_argument("--z", nargs=3, type=float, metavar=("FROM", "TO", "STEP"), required=True)
p.add_argument("--y", nargs="+", type=float, default=[0.0])
p.add_argument("--reach", type=float, default=0.5)
p.add_argument("--out")
a = p.parse_args(argv)

if a.glb:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.glb, merge_vertices=True)
obj = bpy.data.objects[a.object]
mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
mw = np.array(obj.matrix_world)
co = np.array([v.co for v in mesh.vertices]) @ mw[:3, :3].T + mw[:3, 3]
tris = np.array([tuple(t.vertices) for t in mesh.loop_triangles] if mesh.loop_triangles else
                [tuple(pl.vertices) for pl in mesh.polygons if len(pl.vertices) == 3])
if not len(tris):
    mesh.calc_loop_triangles(); tris = np.array([tuple(t.vertices) for t in mesh.loop_triangles])
zs = np.arange(a.z[0], a.z[1] + 1e-9, a.z[2])
rows = []
for y in a.y:
    for z, left, right in S.section_extents(co, tris, zs, y=y, reach=a.reach):
        width = None if left is None or right is None else round(left - right, 5)
        centre = None if width is None else round((left + right) / 2, 5)
        rows.append(dict(y=y, z=round(z, 4), left=left, right=right, width=width, centre=centre))
text = json.dumps(rows, indent=1)
if a.out:
    Path(a.out).write_text(text)
print("SECTIONS " + json.dumps(rows))
