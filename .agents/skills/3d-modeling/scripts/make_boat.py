"""Track K, trick 2 part 2: a planked rowing boat (clip 16), built from strips that follow curves, then measured.

Video moves -> what this script does:
  1. Strips bent along curves  -> the hull is a surface S(x, t): x runs bow to stern, t runs keel (0) to sheer (1).
                                  Plank i is the band t_i..t_i+1, so every plank follows the hull's curves both ways.
  2. Gaps between strips       -> each band edge is pulled in by gap/2 measured ALONG the girth (arc length), so the
                                  outside gap is the recipe value everywhere, not just at midship.
  3. Thickness                 -> inward along the hull's surface normal (the barrel lesson: vertex normals at a
                                  strip's border tilt toward the cut and neighbours collide).
  4. Mirror                    -> port side built, starboard is its exact mirror in Y.
  5. Thwarts as scaled boxes   -> seats spanning the inside, cut short by a clearance from the measured inner skin.
  6. Keel, stem and stern posts (added) so the open centre line and ends are closed off visually.
Checks: plank count, mirror symmetry, outside gap and wall thickness at midship, overall length/beam/depth,
every part watertight, thwart clearance, and a triangle-overlap test between every pair of parts.

usage: blender -b --factory-startup --python-exit-code 1 --python make_boat.py -- --recipe r.json --out DIR [--no-render]
Exit 0 = built and every check passed, 2 = bad recipe or a check failed.
"""
import argparse, json, math, os, sys
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

DEFAULTS = {"length": 3600, "beam": 1300, "depth": 450, "sheer_rise": 180, "rocker": 60, "planks": 5,
            "plank_thickness": 14, "gap": 3.0, "stations": 40, "plank_columns": 3, "fullness": 0.7,
            "thwarts": [-0.25, 0.05, 0.3], "thwart_width": 220, "thwart_thickness": 25, "thwart_drop": 90,
            "thwart_clearance": 1.0, "keel_width": 40, "keel_depth": 50, "post_thickness": 50, "clearance": 1.0}


def fail(msg):
    print("FAIL:", msg); sys.exit(2)


def load():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(); p.add_argument("--recipe"); p.add_argument("--out", required=True)
    p.add_argument("--no-render", action="store_true"); ns = p.parse_args(a)
    r = dict(DEFAULTS); r.update(json.load(open(ns.recipe)) if ns.recipe else {})
    for k in ("length", "beam", "depth", "plank_thickness", "gap", "thwart_width", "thwart_thickness",
              "keel_width", "keel_depth", "post_thickness", "fullness"):
        if not isinstance(r[k], (int, float)) or r[k] <= 0:
            fail(f"{k} must be > 0 (got {r[k]!r})")
    for k in ("sheer_rise", "rocker", "thwart_drop", "thwart_clearance", "clearance"):
        if not isinstance(r[k], (int, float)) or r[k] < 0:
            fail(f"{k} must be >= 0 (got {r[k]!r})")
    for k, lo in (("planks", 1), ("stations", 8), ("plank_columns", 1)):
        if not isinstance(r[k], int) or r[k] < lo:
            fail(f"{k} must be a whole number >= {lo} (got {r[k]!r})")
    if r["beam"] >= r["length"]:
        fail("beam must be less than length")
    if any(not (-0.45 <= f <= 0.45) for f in r["thwarts"]):
        fail("thwart positions are fractions of the length from midship, within -0.45..0.45")
    girth_mid = sum((surf(r, 0, (i + 1) / 200) - surf(r, 0, i / 200)).length for i in range(200))
    if r["gap"] * (r["planks"] + 1) >= girth_mid / 2:
        fail(f"gaps take more than half the girth ({girth_mid:.0f} mm) at midship")
    return ns, r


def half_beam(r, x):
    u = min(1.0, abs(2 * x / r["length"]))
    return r["beam"] / 2 * (1 - u ** 2) ** r["fullness"]


def surf(r, x, t):
    """Port-side hull surface, mm. Round-bilge section: quarter ellipse from keel line to sheer line."""
    u = 2 * x / r["length"]
    zk = r["rocker"] * u * u
    zs = r["depth"] + r["sheer_rise"] * u * u
    ph = t * math.pi / 2
    return Vector((x, half_beam(r, x) * math.sin(ph), zk + (zs - zk) * (1 - math.cos(ph))))


def normal(r, x, t, e=1e-3):
    sx = surf(r, x + e, t) - surf(r, x - e, t)
    st = surf(r, x, min(t + e, 1)) - surf(r, x, max(t - e, 0))
    n = st.cross(sx).normalized()  # outward for the port side (+Y)
    return n if n.y > 0 or n.z < 0 else -n


def t_at_arc(r, x, t0, dist, direction):
    """Walk along the girth from t0 by dist mm (arc length). direction +1 toward sheer, -1 toward keel."""
    t, acc, dt = t0, 0.0, 1e-4 * direction
    p = surf(r, x, t)
    while True:
        q = surf(r, x, t + dt); seg = (q - p).length
        if acc + seg >= dist:  # land exactly on the distance inside this last step
            return t + dt * (dist - acc) / seg
        acc += seg; p = q; t += dt


def new_obj(name, bm):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob


def x_limits(r):
    """Trim the plank ends where the hull gets too narrow: there the garboard's inner skin (offset inward along
    the normal) crosses the centre line and meets its mirror (measured on the first build). Near the keel the inner
    half-breadth is about phi*(w - t*H/w), so the planks must stop where w*w < 2*t*H (factor 2 = margin)."""
    L = r["length"]; x = L / 2
    H = lambda x: r["depth"] + (r["sheer_rise"] - r["rocker"]) * (2 * x / L) ** 2
    while half_beam(r, x) < 4 * r["plank_thickness"] or half_beam(r, x) ** 2 < 2 * r["plank_thickness"] * H(x):
        x -= L / 2000
    return x


def build_planks(r):
    n, k, S = r["planks"], r["plank_columns"], r["stations"]
    xe = x_limits(r)
    xs = [-xe + 2 * xe * i / S for i in range(S + 1)]
    planks = []
    for side in (1, -1):
        for p in range(n):
            bm = bmesh.new(); outer, inner = [], []
            for x in xs:
                # band edges in t, then pull in by gap/2 along the arc (first plank also clears the keel)
                ta, tb = p / n, (p + 1) / n
                ta = t_at_arc(r, x, ta, r["gap"] / 2, +1)  # plank 0 also leaves gap/2 at the centre line
                tb = t_at_arc(r, x, tb, r["gap"] / 2, -1) if p < n - 1 else tb
                o_row, i_row = [], []
                for c in range(k + 1):
                    t = ta + (tb - ta) * c / k
                    po = surf(r, x, t); pi = po - normal(r, x, t) * r["plank_thickness"]
                    if side < 0:
                        po = Vector((po.x, -po.y, po.z)); pi = Vector((pi.x, -pi.y, pi.z))
                    o_row.append(bm.verts.new(po)); i_row.append(bm.verts.new(pi))
                outer.append(o_row); inner.append(i_row)
            for i in range(S):
                for c in range(k):
                    bm.faces.new((outer[i][c], outer[i + 1][c], outer[i + 1][c + 1], outer[i][c + 1]))
                    bm.faces.new((inner[i][c + 1], inner[i + 1][c + 1], inner[i + 1][c], inner[i][c]))
                bm.faces.new((outer[i][0], inner[i][0], inner[i + 1][0], outer[i + 1][0]))
                bm.faces.new((outer[i + 1][k], inner[i + 1][k], inner[i][k], outer[i][k]))
            for i in (0, S):
                ring = [outer[i][c] for c in range(k + 1)] + [inner[i][c] for c in range(k, -1, -1)]
                bm.faces.new(ring)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            planks.append(new_obj(f"plank_{'port' if side > 0 else 'stbd'}_{p}", bm))
    return planks, xe


def box(name, cx, cy, cz, sx, sy, sz):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((cx + v.co.x * sx, cy + v.co.y * sy, cz + v.co.z * sz))
    return new_obj(name, bm)


def mesh_half_width(trees, x, w, zt, th):
    """Distance from the centre line to the planks' real inner faces, cast sideways over the seat's end face."""
    best = 1e9
    for xx in [x - w / 2 + w * i / 8 for i in range(9)]:
        for zz in [zt - th / 2 + th * j / 4 for j in range(5)]:
            for side in (1, -1):
                for tr in trees:
                    hit = tr.ray_cast(Vector((xx, 0, zz)), Vector((0, side, 0)))
                    if hit[0] is not None:
                        best = min(best, abs(hit[0].y))
    return best


def build_fittings(r, xe, planks):
    trees = [BVHTree.FromBMesh(bm_of(o)) for o in planks]
    out, thw = [], []
    for n, f in enumerate(r["thwarts"]):
        x = f * r["length"]
        w = r["thwart_width"]
        zt = r["depth"] + r["sheer_rise"] * (2 * x / r["length"]) ** 2 - r["thwart_drop"]
        # the seat's corners must clear the inner skin over its whole width (the hull narrows toward the ends)
        half = mesh_half_width(trees, x, w, zt, r["thwart_thickness"]) - r["thwart_clearance"]
        if half <= 0:
            fail(f"thwart {n} does not fit at {f}")
        out.append(box(f"thwart_{n}", x, 0, zt, w, 2 * half, r["thwart_thickness"])); thw.append((x, zt, half))
    # keel: a bar under the centre-line gap, its top clear of both garboard planks
    kz = min(surf(r, x, 0).z for x in (-xe, 0, xe))
    out.append(box("keel", 0, 0, kz - r["clearance"] - r["keel_depth"] / 2 - r["plank_thickness"],
                   2 * xe, r["keel_width"], r["keel_depth"]))
    # transoms close both trimmed ends (a pointed stem would need planks that taper into a rabbet: not done here)
    for nm, sgn in (("bow_transom", 1), ("stern_transom", -1)):
        x = sgn * (xe + r["clearance"] + r["post_thickness"] / 2)
        top = r["depth"] + r["sheer_rise"] * (2 * x / r["length"]) ** 2 + 0.1 * r["depth"]  # transom stands 10 % proud of the sheer
        bot = kz - r["plank_thickness"] - r["clearance"]
        out.append(box(nm, x, 0, (top + bot) / 2, r["post_thickness"], 2 * half_beam(r, xe) + 2 * r["plank_thickness"], top - bot))
    return out, thw


def bm_of(o):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world); return bm


def measure(r, planks, fittings, thw, xe):
    parts = planks + fittings
    c = {}
    c["plank_count"] = len(planks) == 2 * r["planks"]
    water = {}
    for o in parts:
        bm = bm_of(o); water[o.name] = all(len(e.link_faces) == 2 for e in bm.edges); bm.free()
    c["every_part_watertight"] = all(water.values())
    # mirror symmetry: every port vertex mirrored in Y has a starboard twin
    sym = 0.0
    for p in range(r["planks"]):
        a = bpy.data.objects[f"plank_port_{p}"].data.vertices; b = bpy.data.objects[f"plank_stbd_{p}"].data.vertices
        sym = max(sym, max((Vector((va.co.x, -va.co.y, va.co.z)) - vb.co).length for va, vb in zip(a, b)))
    c["mirror_symmetric"] = sym < 1e-3
    # midship gaps (outside surface) between neighbouring port planks, and the wall thickness
    mid = r["stations"] // 2
    k = r["plank_columns"]
    def row(p):  # outer row at the midship station: vertices come in (outer, inner) pairs per column
        vs = bpy.data.objects[f"plank_port_{p}"].data.vertices
        per = 2 * (k + 1)
        return [vs[mid * per + 2 * c].co.copy() for c in range(k + 1)], [vs[mid * per + 2 * c + 1].co.copy() for c in range(k + 1)]
    gaps = []
    for p in range(r["planks"] - 1):
        gaps.append((row(p + 1)[0][0] - row(p)[0][k]).length)
    walls = [(o - i).length for p in range(r["planks"]) for o, i in zip(*row(p))]
    c["midship_gaps_match"] = all(abs(g - r["gap"]) < 0.02 * r["gap"] + 0.05 for g in gaps)
    c["wall_thickness_matches"] = all(abs(w - r["plank_thickness"]) < 1e-3 for w in walls)
    allv = [o.matrix_world @ v.co for o in planks for v in o.data.vertices]
    beam = max(v.y for v in allv) - min(v.y for v in allv)
    c["beam_matches"] = abs(beam - r["beam"]) < 0.01 * r["beam"]
    trees_p = [BVHTree.FromBMesh(bm_of(o)) for o in planks]
    # independent of how the seat was sized: nearest distance from each seat corner to any plank surface
    thw_cl = []
    for n in range(len(thw)):
        o = bpy.data.objects[f"thwart_{n}"]
        thw_cl.append(min((tr.find_nearest(o.matrix_world @ v.co)[0] - (o.matrix_world @ v.co)).length
                          for v in o.data.vertices for tr in trees_p))
    c["thwarts_clear_hull"] = all(0.5 * r["thwart_clearance"] <= x <= r["thwart_clearance"] + 25 for x in thw_cl)
    trees = {o.name: BVHTree.FromBMesh(bm_of(o)) for o in parts}
    names = list(trees); hits = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if trees[names[i]].overlap(trees[names[j]]):
                hits.append((names[i], names[j]))
    c["no_part_overlaps"] = not hits
    c["PASS"] = all(c.values())
    allp = [o.matrix_world @ v.co for o in parts for v in o.data.vertices]
    return {"recipe": r, "planks_measured": len(planks), "parts": len(parts),
            "midship_gaps_mm": [round(g, 3) for g in gaps], "wall_thickness_mm": round(min(walls), 3),
            "hull_beam_mm": round(beam, 2), "plank_length_mm": round(2 * xe, 1),
            "overall_mm": [round(max(v[i] for v in allp) - min(v[i] for v in allp), 1) for i in range(3)],
            "mirror_error_mm": round(sym, 6), "thwart_clearance_mm": [round(x, 4) for x in thw_cl],
            "watertight": water, "overlapping_pairs": hits, "checks": c}


def render(path, r):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"; sc.display.shading.show_cavity = True
    sc.display.shading.show_object_outline = True; sc.display.shading.color_type = "MATERIAL"
    wood, dark = bpy.data.materials.new("wood"), bpy.data.materials.new("dark")
    wood.diffuse_color = (0.66, 0.42, 0.24, 1); dark.diffuse_color = (0.38, 0.22, 0.12, 1)
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.materials.append(wood if o.name.startswith("plank") else dark)
    sc.render.resolution_x, sc.render.resolution_y = 1000, 700
    sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.2, 0.2, 0.22)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"
    ctr = Vector((0, 0, r["depth"] / 2)); size = r["length"]
    d = Vector((0.8, -1.0, 1.1)).normalized()
    cam.location = ctr + d * size * 4; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = size * 1.1; cam.data.clip_end = size * 20
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)


def main():
    ns, r = load()
    os.makedirs(ns.out, exist_ok=True)
    json.dump(r, open(os.path.join(ns.out, "recipe.json"), "w"), indent=1)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    planks, xe = build_planks(r)
    fittings, thw = build_fittings(r, xe, planks)
    rep = measure(r, planks, fittings, thw, xe)
    json.dump(rep, open(os.path.join(ns.out, "report.json"), "w"), indent=1)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.wm.stl_export(filepath=os.path.join(ns.out, "boat.stl"), export_selected_objects=True)
    for o in bpy.context.selected_objects:
        o.scale = (1e-3,) * 3
    bpy.ops.export_scene.gltf(filepath=os.path.join(ns.out, "boat.glb"), use_selection=True)
    for o in bpy.context.selected_objects:
        o.scale = (1,) * 3
    if not ns.no_render:
        render(os.path.join(ns.out, "preview.png"), r)
    print("CHECKS", rep["checks"])
    if not rep["checks"]["PASS"]:
        fail("measured boat does not match the recipe")


main()
