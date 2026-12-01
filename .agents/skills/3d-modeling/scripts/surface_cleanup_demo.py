"""Synthetic end-to-end check of the surface-repair and muscle-groove operators.

Builds a small figure with the four defects these operators fix, repairs it
with surface_ops, measures the result with rays and writes report.json.

    blender -b --python-exit-code 1 --python surface_cleanup_demo.py -- <out-dir>

The figure (all synthetic, metres):
* a head sphere built as two halves whose meridian seam is duplicated,
  not connected (the "cracks on the scalp" case);
* a raised shell over the upper head with a 12 mm step at its edge
  (the "hair-cap ridge" case);
* a neck cylinder whose +x side has collapsed to the midline
  (the "lopsided neck" case);
* a narrow 3.5 mm ridge on the +x side of the lower head only (the
  "line on one temple" case), repaired by copying the clean -x side;
* the rebuilt neck narrowed by relaxing, then restored to its width;
* a limb cylinder that receives one hard-edged muscle groove and one
  broad feature push (the "more chin" case).
Exit status is non-zero when any acceptance check fails.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import surface_ops as S  # noqa: E402

OUT = Path(sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "surface-cleanup-demo")
OUT.mkdir(parents=True, exist_ok=True)
HEAD_C = np.array([0.0, 0.0, 1.62]); HEAD_R = 0.09
CAP_EL, CAP_STEP = 18.0, 0.012
NECK = dict(z_lo=1.44, z_hi=1.56, r=0.045)
LIMB = dict(x=0.40, z_lo=0.9, z_hi=1.3, r=0.05)


def head_halves(bm):
    """Two hemispheres split at x = 0; their seam vertices are duplicated."""
    rings, half = 24, 24
    for side in (1, -1):
        south = bm.verts.new(HEAD_C - (0, 0, HEAD_R)); north = bm.verts.new(HEAD_C + (0, 0, HEAD_R))
        grid = []
        for i in range(1, rings):
            el = -math.pi / 2 + math.pi * i / rings
            grid.append([bm.verts.new(HEAD_C + HEAD_R * np.array([
                math.cos(el) * math.sin(side * math.pi * j / half), -math.cos(el) * math.cos(math.pi * j / half), math.sin(el)]))
                for j in range(half + 1)])
        def face(vs):
            bm.faces.new(vs if side > 0 else list(reversed(vs)))
        for j in range(half):
            face([south, grid[0][j + 1], grid[0][j]])
            face([grid[-1][j], grid[-1][j + 1], north])
        for i in range(len(grid) - 1):
            for j in range(half):
                face([grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]])


def cylinder(bm, x, z_lo, z_hi, r, segs=48, rings=24):
    grid = []
    for i in range(rings + 1):
        z = z_lo + (z_hi - z_lo) * i / rings
        grid.append([bm.verts.new((x + r * math.cos(2 * math.pi * j / segs), r * math.sin(2 * math.pi * j / segs), z))
                     for j in range(segs)])
    for i in range(rings):
        for j in range(segs):
            bm.faces.new([grid[i][j], grid[i][(j + 1) % segs], grid[i + 1][(j + 1) % segs], grid[i + 1][j]])
    bm.faces.new(list(reversed(grid[0]))); bm.faces.new(grid[-1])          # closed ends: no real holes


bpy.ops.wm.read_factory_settings(use_empty=True)
bm = bmesh.new()
head_halves(bm)
cylinder(bm, 0.0, NECK["z_lo"], NECK["z_hi"], NECK["r"])
cylinder(bm, LIMB["x"], LIMB["z_lo"], LIMB["z_hi"], LIMB["r"])
mesh = bpy.data.meshes.new("Figure"); bm.to_mesh(mesh); bm.free()
obj = bpy.data.objects.new("Figure", mesh); bpy.context.collection.objects.link(obj)

co = np.array([v.co for v in mesh.vertices])
# Defect 2: raise a shell over the upper head with a sharp edge at CAP_EL.
d = co - HEAD_C; r = np.linalg.norm(d, axis=1)
on_head = np.abs(r - HEAD_R) < 1e-4
el = np.degrees(np.arcsin(np.clip(d[:, 2] / np.maximum(r, 1e-9), -1, 1)))
shell = on_head & (el > CAP_EL)
co[shell] += (d[shell] / r[shell, None]) * CAP_STEP
# Defect 3: collapse the neck's +x side onto x = 0.005 and shift it right.
neck = (np.abs(co[:, 0]) < 0.06) & (co[:, 2] >= NECK["z_lo"] - 1e-6) & (co[:, 2] <= NECK["z_hi"] + 1e-6) & ~on_head
co[neck & (co[:, 0] > 0.005), 0] = 0.005
co[neck, 0] -= 0.008
# Defect 4: a narrow ridge on the +x side of the lower head, below the cap.
RIDGE_EL, RIDGE_H = -22.5, 0.0035
d = co - HEAD_C; r = np.linalg.norm(d, axis=1)
el = np.degrees(np.arcsin(np.clip(d[:, 2] / np.maximum(r, 1e-9), -1, 1)))
on_head = np.abs(r - HEAD_R) < 1e-4
bump = on_head * np.exp(-((el - RIDGE_EL) / 4.0) ** 2) * S.smoothstep(0.02, 0.05, co[:, 0])
co += (d / np.maximum(r, 1e-9)[:, None]) * (RIDGE_H * bump)[:, None]
mesh.vertices.foreach_set("co", co.ravel()); mesh.update()

report = {"gaps_before": S.boundary_gap_report(obj)}
merged, open_edges = S.weld_seams(obj)
report.update(seam_vertices_merged=merged, open_edges_after_weld=open_edges)

mesh = obj.data
co = np.array([v.co for v in mesh.vertices])
faces = S.face_arrays(mesh); tris = S.triangles(faces)
pairs, counts = S.adjacency(mesh)


def ridge_mm(points):
    """Largest radius jump between neighbouring 2-degree elevation bands on the head."""
    d = points - HEAD_C; r = np.linalg.norm(d, axis=1)
    sel = (r > HEAD_R * 0.7) & (r < HEAD_R * 1.4) & (points[:, 2] > HEAD_C[2])
    e = np.degrees(np.arcsin(d[sel, 2] / r[sel])); rr = r[sel]
    bands = [rr[(e >= a) & (e < a + 2)].mean() for a in range(0, 60, 2) if np.any((e >= a) & (e < a + 2))]
    return float(np.max(np.abs(np.diff(bands))) * 1000)


report["ridge_mm_before"] = round(ridge_mm(co), 2)
head_mask = (np.linalg.norm(co - HEAD_C, axis=1) > HEAD_R * 0.7) & (co[:, 2] > HEAD_C[2] - 0.02)
cap_off, sectors = S.cap_step_offsets(co, head_mask.astype(float), HEAD_C, min_step=0.006, max_step=0.02,
                                      el_range=(5.0, 35.0))
co = co + cap_off
w = S.smoothstep(0, 1, head_mask.astype(float))
co = S.smooth_normal(co, faces, pairs, counts, w, iterations=40)
report.update(cap_sectors=len(sectors), ridge_mm_after=round(ridge_mm(co), 2))

zs = [1.48, 1.50, 1.52]
report["neck_before"] = S.section_extents(co, tris, zs)
column = ((np.abs(co[:, 0]) < 0.07) & (np.abs(co[:, 1]) < 0.07)).astype(float)
band = S.smoothstep(NECK["z_lo"], NECK["z_lo"] + 0.02, co[:, 2]) * (1 - S.smoothstep(NECK["z_hi"] - 0.02, NECK["z_hi"], co[:, 2]))
neck_off, _ = S.column_oval_offsets(co, tris, column * band * (1 - head_mask), NECK["z_lo"], NECK["z_hi"], half_width=0.045)
co = co + neck_off
report["neck_after"] = S.section_extents(co, tris, zs)


def side_gap_mm(points):
    """Largest left-right mismatch (+x extent minus -x extent) across the lower head."""
    got = S.section_extents(points, tris, np.arange(HEAD_C[2] - 0.06, HEAD_C[2] - 0.02, 0.002))
    return max(abs(l + r) for _, l, r in got if l is not None and r is not None) * 1000


report["side_gap_mm_before"] = round(side_gap_mm(co), 2)
dist = np.linalg.norm(co - HEAD_C, axis=1)
side = S.smoothstep(0.004, 0.02, co[:, 0]) * (np.abs(dist - HEAD_R) < 0.02) * (co[:, 2] < HEAD_C[2] - 0.01) * (co[:, 2] > NECK["z_hi"] - 0.01)
# The demo head is coarse (7.5 degrees per ring), so the offset blur stays at one round.
mir, info = S.mirror_offsets(co, faces, tris, S.blur(side.astype(float), pairs, counts, 2), pairs, counts, rounds=1)
co = co + mir
report.update(mirror=info, side_gap_mm_after=round(side_gap_mm(co), 2))

column_w = column * band * (1 - head_mask)
width_zs = np.arange(NECK["z_lo"] + 0.03, NECK["z_hi"] - 0.0399, 0.005)   # away from the ends, which relax shrinks hardest
widths = np.array([w for _, w, _ in S.widest_sections(co, tris, width_zs, y_range=(-0.02, 0.02, 0.005))])
narrowed = S.relax(co, pairs, counts, column_w, iterations=30, lam=0.4)
narrow_w = np.array([w for _, w, _ in S.widest_sections(narrowed, tris, width_zs, y_range=(-0.02, 0.02, 0.005))])
co, _ = S.restore_column_width(narrowed, tris, width_zs, widths, column_w, y_range=(-0.02, 0.02, 0.005))
restored_w = np.array([w for _, w, _ in S.widest_sections(co, tris, width_zs, y_range=(-0.02, 0.02, 0.005))])
report.update(neck_width_mm=[round(float(v) * 1000, 2) for v in widths], narrowed_mm=[round(float(v) * 1000, 2) for v in narrow_w],
              restored_mm=[round(float(v) * 1000, 2) for v in restored_w])

line = np.array([[LIMB["x"] - LIMB["r"], 0.0, z] for z in np.linspace(LIMB["z_lo"] + 0.05, LIMB["z_hi"] - 0.05, 9)])
placed = [("test groove", "L", dict(depth=0.0018, width=0.0045), S.densify(S.smooth_polyline(line)))]
cut = S.groove_offsets(co, placed)
mid = np.argmin(np.linalg.norm(co - np.array([LIMB["x"] - LIMB["r"], 0.0, 1.1]), axis=1))
far = np.argmin(np.linalg.norm(co - np.array([LIMB["x"] + LIMB["r"], 0.0, 1.1]), axis=1))
report.update(groove_centre_mm=round(float(cut[mid]) * 1000, 3), groove_far_mm=round(float(cut[far]) * 1000, 3))
co = co + cut[:, None] * S.vertex_normals(co, faces)
front = np.array([LIMB["x"], -LIMB["r"], 1.1])
gate = S.smoothstep(0.0, -0.02, co[:, 1])                           # front half of the limb only
push = S.feature_push_offsets(co - np.array([LIMB["x"], 0, 0]), (0, 0, 0), (0, -1, 0), 0.006, 0.02,
                              (1.06, 1.09), (1.11, 1.14), gate=gate)
peak_i = np.argmin(np.linalg.norm(co - front, axis=1))
report.update(push_peak_mm=round(float(np.linalg.norm(push[peak_i])) * 1000, 2),
              push_far_mm=round(float(np.abs(push[far]).max()) * 1000, 3),
              push_below_mm=round(float(np.abs(push[co[:, 2] < 1.05]).max()) * 1000, 3))
co = co + push
mesh.vertices.foreach_set("co", co.ravel()); mesh.update()

after = {z: (l, r) for z, l, r in report["neck_after"]}
checks = {
    "seams were all duplicates (no real holes)": report["gaps_before"]["unpaired"] == 0,
    "no open edges after weld": open_edges == 0,
    "cap ridge found and cut by at least 70 %": report["ridge_mm_before"] > 8 and report["ridge_mm_after"] < 0.3 * report["ridge_mm_before"],
    "neck centred within 3 mm": all(abs(l + r) < 0.003 for l, r in after.values()),
    "neck half-width within 4 mm of 45 mm": all(abs((l - r) / 2 - 0.045) < 0.004 for l, r in after.values()),
    "groove cuts about 1.8 mm at its centre": -0.0022 < cut[mid] < -0.0012,
    "groove leaves the far side untouched": abs(cut[far]) < 1e-9,
    "one-sided ridge found and cut by at least 70 % by mirroring": report["side_gap_mm_before"] > 2.5 and report["side_gap_mm_after"] < 0.3 * report["side_gap_mm_before"],
    "mirror rays mostly hit": info["hits"] >= 0.95 * info["rays"],
    "relax narrowed the column (the test is real)": min(n - w for n, w in zip(narrow_w, widths)) < -0.001,
    "column width restored within 1.5 mm": all(abs(a - b) < 0.0015 for a, b in zip(restored_w, widths)),
    "feature push reaches its amount at the centre": abs(report["push_peak_mm"] - 6.0) < 0.3,
    "feature push stays off the back and below its ramp": report["push_far_mm"] < 1e-6 and report["push_below_mm"] < 1e-6,
}
checks = {k: bool(v) for k, v in checks.items()}
report["checks"] = checks
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "surface-cleanup-demo.blend"))
(OUT / "report.json").write_text(json.dumps(report, indent=2, default=float))
print(json.dumps(checks, indent=2))
sys.exit(0 if all(checks.values()) else 1)
