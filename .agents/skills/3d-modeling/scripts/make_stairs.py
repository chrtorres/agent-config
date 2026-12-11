"""Track K, trick 1: a straight flight of stairs from ONE bevel with a custom step profile.

The video trick (clip 14): take a box, bevel its top-front edge across the whole box, set
Profile type = Custom, Preset = Steps, and raise Segments until the steps look right.

What this script adds:
  * The Steps preset cannot be applied from Python (setting CurveProfile.preset does not rebuild
    the points), so the profile is written point by point: N exact stair corners, vector handles,
    segments = 2N, "sample straight edges" on. Step count is then exact, not "raise until it looks ok".
  * Every result is measured: tread heights, riser positions, step rise/run, volume, watertightness,
    and the walking-comfort rule 2*rise + run (600-650 mm is the usual comfortable range).

usage:
  blender -b --factory-startup --python-exit-code 1 --python make_stairs.py -- --recipe recipe.json --out DIR
  blender -b ... -- --width 900 --run 2500 --rise 1800 --steps 10 --out DIR      (all mm)
Exit 0 = built and every check passed, 2 = bad recipe or a check failed.
Outputs in DIR: recipe.json (what was built), stairs.glb, stairs.stl, report.json, preview.png
"""
import argparse, json, math, os, sys
import bpy, bmesh
from mathutils import Vector

TOL = 1e-3  # mm


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--recipe")
    p.add_argument("--width", type=float); p.add_argument("--run", type=float)
    p.add_argument("--rise", type=float); p.add_argument("--steps", type=int)
    p.add_argument("--out", required=True)
    p.add_argument("--no-render", action="store_true")
    ns = p.parse_args(a)
    r = json.load(open(ns.recipe)) if ns.recipe else {}
    for k in ("width", "run", "rise", "steps"):
        if getattr(ns, k) is not None:
            r[k] = getattr(ns, k)
    return ns, r


def fail(msg):
    print("FAIL:", msg); sys.exit(2)


def step_profile(cp, n):
    """Stair corners from (1,0) to (0,1): up then back, n times. (1,0) is the front-bottom end."""
    while len(cp.points) > 2:  # start from the 2-point line
        cp.points.remove(cp.points[1])
    x, y = 1.0, 0.0
    for _ in range(n):
        y += 1.0 / n; cp.points.add(x, y)
        x -= 1.0 / n
        if x > 1e-9:
            cp.points.add(x, y)
    for p in cp.points:
        p.handle_type_1 = p.handle_type_2 = "VECTOR"
    cp.use_sample_straight_edges = True
    cp.update()


def build(r):
    W, R, H, N = r["width"] / 1000, r["run"] / 1000, r["rise"] / 1000, int(r["steps"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    me = bpy.data.meshes.new("stairs")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    # Square cross-section first (y 0..H, z 0..H; y=0 is the front): a full-width bevel on a square
    # corner is exact. A 100 % bevel on an unequal corner is silently skipped by Blender (measured),
    # so the run is set afterwards by scaling Y, which keeps treads flat and risers vertical.
    for v in bm.verts:
        v.co = Vector(((v.co.x + .5) * W, (v.co.y + .5) * H, (v.co.z + .5) * H))
    bw = bm.edges.layers.float.new("bevel_weight_edge")
    eps = H * 1e-5  # mesh coordinates are float32: an exact compare silently misses the edge
    for e in bm.edges:  # the top-front edge is the one the video bevels
        e[bw] = 1.0 if all(abs(v.co.y) < eps and abs(v.co.z - H) < eps for v in e.verts) else 0.0
    if sum(e[bw] for e in bm.edges) != 1.0:
        fail("could not find the single top-front edge to bevel")
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("stairs", me); bpy.context.scene.collection.objects.link(ob)
    m = ob.modifiers.new("one_bevel", "BEVEL")
    m.limit_method = "WEIGHT"
    m.offset_type = "OFFSET"; m.width = H  # the whole corner, as in the video
    m.use_clamp_overlap = False
    m.profile_type = "CUSTOM"
    step_profile(m.custom_profile, N)
    m.segments = 2 * N
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)
    # Clean-up: where the last step meets the back/floor the full-width bevel leaves coincident
    # vertices and, for some sizes, a zero-area face (measured on 900x2500x1800/10). Merge and dissolve.
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=H * 1e-6)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=H * 1e-6)
    for v in bm.verts:
        v.co.y *= R / H
    bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()
    return ob


def measure(ob, r):
    N = int(r["steps"]); W, R, H = r["width"], r["run"], r["rise"]
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bm.normal_update()  # the run was set by scaling Y after the bevel; recompute before reading normals
    mm = lambda x: x * 1000
    treads = sorted({round(mm(f.calc_center_median().z), 4) for f in bm.faces if f.normal.z > 0.999})
    risers = sorted({round(mm(f.calc_center_median().y), 4) for f in bm.faces if f.normal.y < -0.999})
    degenerate = [f for f in bm.faces if f.calc_area() < 1e-12]
    other = [f for f in bm.faces if f not in degenerate and not (abs(f.normal.z) > 0.999 or abs(f.normal.y) > 0.999 or abs(f.normal.x) > 0.999)]
    step_tops = [t for t in treads if t > TOL]  # z=0 tread-facing faces would be the floor, which faces down
    rises = [b - a for a, b in zip([0.0] + step_tops[:-1], step_tops)]
    runs = [b - a for a, b in zip(risers, risers[1:] + [R])]
    manifold = all(e.is_manifold for e in bm.edges) and all(len(e.link_faces) == 2 for e in bm.edges)
    vol = bm.calc_volume(signed=False) * 1e9
    exp_vol = W * (R / N) * (H / N) * N * (N + 1) / 2
    rr, tt = H / N, R / N
    c = {
        "step_count": len(step_tops) == N and len(risers) == N,
        "equal_rise": all(abs(x - rr) < TOL for x in rises),
        "equal_run": all(abs(x - tt) < TOL for x in runs),
        "top_at_full_height": abs(step_tops[-1] - H) < TOL if step_tops else False,
        "first_riser_at_front": abs(risers[0]) < TOL if risers else False,
        "no_sloped_faces": not other,
        "no_degenerate_faces": not degenerate,
        "watertight": manifold,
        "volume_matches": abs(vol - exp_vol) / exp_vol < 1e-6,
    }
    c["PASS"] = all(c.values())
    bb = [mm(max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts)) for i in range(3)]
    comfort = 2 * rr + tt
    rep = {
        "recipe": r, "bbox_mm": [round(x, 3) for x in bb],
        "steps_measured": len(step_tops), "tread_heights_mm": step_tops, "riser_positions_mm": risers,
        "rise_per_step_mm": [round(x, 4) for x in rises], "run_per_step_mm": [round(x, 4) for x in runs],
        "volume_mm3": round(vol, 1), "volume_expected_mm3": round(exp_vol, 1),
        "faces": len(bm.faces), "verts": len(bm.verts),
        "sloped_faces": len(other), "degenerate_faces": len(degenerate),
        "walk_rule_2rise_plus_run_mm": round(comfort, 2),
        "walk_rule_note": "comfortable" if 600 <= comfort <= 650 else "outside 600-650 mm (fine for props, not for real stairs)",
        "checks": c,
    }
    bm.free()
    return rep


def render(ob, path):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"; sc.display.shading.show_cavity = True
    sc.display.shading.show_object_outline = True
    sc.display.shading.color_type = "SINGLE"; sc.display.shading.single_color = (0.78, 0.55, 0.82)
    sc.render.resolution_x, sc.render.resolution_y = 800, 600
    sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.2, 0.2, 0.22)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    ctr = sum(pts, Vector()) / 8
    size = max((p - ctr).length for p in pts) * 2
    d = Vector((1.0, -1.3, 0.9)).normalized()  # front-right, above: shows treads and risers
    cam.location = ctr + d * size * 3
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = size * 1.15; cam.data.clip_end = size * 10
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    ns, r = args()
    for k, lo in (("width", 0), ("run", 0), ("rise", 0)):
        if not isinstance(r.get(k), (int, float)) or r[k] <= lo:
            fail(f"{k} must be a positive number of mm (got {r.get(k)!r})")
    if not isinstance(r.get("steps"), int) or r["steps"] < 1:
        fail(f"steps must be a whole number >= 1 (got {r.get('steps')!r})")
    os.makedirs(ns.out, exist_ok=True)
    json.dump(r, open(os.path.join(ns.out, "recipe.json"), "w"), indent=1)
    ob = build(r)
    rep = measure(ob, r)
    json.dump(rep, open(os.path.join(ns.out, "report.json"), "w"), indent=1)
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(ns.out, "stairs.glb"), use_selection=True)
    bpy.ops.wm.stl_export(filepath=os.path.join(ns.out, "stairs.stl"), export_selected_objects=True, global_scale=1000.0)
    if not ns.no_render:
        render(ob, os.path.join(ns.out, "preview.png"))
    print("REPORT", json.dumps({k: rep[k] for k in ("steps_measured", "rise_per_step_mm", "run_per_step_mm", "walk_rule_2rise_plus_run_mm")}))
    print("CHECKS", rep["checks"])
    if not rep["checks"]["PASS"]:
        fail("measured stairs do not match the recipe")


main()
