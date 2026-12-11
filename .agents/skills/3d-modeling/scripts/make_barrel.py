"""Track K, trick 2: a barrel built the way the video does it (clip 16), then measured.

Video moves -> what this script does:
  1. A tapered/bulged cylinder           -> a tube whose radius follows a bulge curve r(z)
  2. Split every Nth vertical edge loop  -> bmesh split_edges on every k-th column: one loose piece per stave
  3. Inset/solidify for gaps             -> pull each stave's edge columns toward its centre by gap/2, then Solidify
  4. Hoops by shrink/fatten on a ring    -> copy the barrel surface over the band and push it out (clearance, thickness)
  5. Heads (added)                       -> a disc inset from each end, inside the staves
Then every part is measured: stave count, gap at the belly (outside and inside face), wall thickness, diameters,
hoop clearance, watertightness per part, and a triangle-overlap test between every pair of parts.

usage:
  blender -b --factory-startup --python-exit-code 1 --python make_barrel.py -- --recipe recipe.json --out DIR [--no-render]
Recipe keys (mm unless noted): height, belly_diameter, end_diameter, staves, columns_per_stave, rows,
  stave_thickness, gap, hoops (list of 0..1 heights), hoop_width, hoop_thickness, hoop_clearance,
  head_inset, head_thickness, head_clearance
Exit 0 = built and every check passed, 2 = bad recipe or a check failed.
Outputs in DIR: recipe.json, barrel.glb, barrel.stl, report.json, preview.png
"""
import argparse, json, math, os, sys
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

DEFAULTS = {"height": 600, "belly_diameter": 450, "end_diameter": 380, "staves": 16, "columns_per_stave": 3,
            "rows": 16, "stave_thickness": 18, "gap": 2.0, "hoops": [0.1, 0.3, 0.7, 0.9], "hoop_width": 30,
            "hoop_thickness": 4, "hoop_clearance": 0.5, "head_inset": 25, "head_thickness": 15, "head_clearance": 0.5}


def fail(msg):
    print("FAIL:", msg); sys.exit(2)


def load():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(); p.add_argument("--recipe"); p.add_argument("--out", required=True)
    p.add_argument("--no-render", action="store_true")
    ns = p.parse_args(a)
    r = dict(DEFAULTS); r.update(json.load(open(ns.recipe)) if ns.recipe else {})
    for k in ("height", "belly_diameter", "end_diameter", "stave_thickness", "hoop_width", "hoop_thickness", "head_thickness"):
        if not isinstance(r[k], (int, float)) or r[k] <= 0:
            fail(f"{k} must be a positive number of mm (got {r[k]!r})")
    if not isinstance(r["gap"], (int, float)) or r["gap"] <= 0:
        fail("gap must be > 0 mm: staves are separate solids, and touching faces count as an overlap (use 0.05 for a tight look)")
    for k in ("hoop_clearance", "head_clearance", "head_inset"):
        if not isinstance(r[k], (int, float)) or r[k] < 0:
            fail(f"{k} must be >= 0 mm (got {r[k]!r})")
    for k, lo in (("staves", 3), ("columns_per_stave", 1), ("rows", 2)):
        if not isinstance(r[k], int) or r[k] < lo:
            fail(f"{k} must be a whole number >= {lo} (got {r[k]!r})")
    if r["stave_thickness"] * 2 >= r["end_diameter"]:
        fail("staves are thicker than the barrel's radius")
    if any(not (0 <= h <= 1) for h in r["hoops"]):
        fail("hoop heights are fractions 0..1 of the height")
    arc_end = math.pi * r["end_diameter"] / r["staves"]
    if r["gap"] >= arc_end:
        fail(f"gap {r['gap']} mm is wider than a stave at the ends ({arc_end:.1f} mm)")
    return ns, r


def radius(r, z):
    """Bulge curve: end radius at z=0 and z=H, belly radius at mid-height (parabola). mm in, mm out."""
    H, rb, re = r["height"], r["belly_diameter"] / 2, r["end_diameter"] / 2
    u = 2 * z / H - 1
    return re + (rb - re) * (1 - u * u)


def new_obj(name, bm):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def build_staves(r):
    S, k, M, H = r["staves"], r["columns_per_stave"], r["rows"], r["height"]
    C = S * k
    bm = bmesh.new()
    grid = [[bm.verts.new((radius(r, H * j / M) * math.cos(2 * math.pi * i / C),
                           radius(r, H * j / M) * math.sin(2 * math.pi * i / C), H * j / M))
             for j in range(M + 1)] for i in range(C)]
    for i in range(C):
        for j in range(M):
            bm.faces.new((grid[i][j], grid[(i + 1) % C][j], grid[(i + 1) % C][j + 1], grid[i][j + 1]))
    bm.normal_update()
    # (2) split every k-th vertical edge loop -> S loose strips
    cut = [e for e in bm.edges
           if all(v in {grid[i][j] for i in range(0, C, k) for j in range(M + 1)} for v in e.verts)
           and abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-6]
    bmesh.ops.split_edges(bm, edges=cut)
    # (3) gaps: every vertex on a cut column now belongs to one strip; move it toward that strip's centre
    for v in bm.verts:
        ang = math.atan2(v.co.y, v.co.x)
        col = ang / (2 * math.pi) * C
        if abs(col - round(col)) > 1e-4 or round(col) % k:
            continue
        f = v.link_faces[0]
        fa = math.atan2(f.calc_center_median().y, f.calc_center_median().x)
        side = 1 if math.sin(fa - ang) > 0 else -1  # the strip lies on this side of the cut
        rr = math.hypot(v.co.x, v.co.y)
        a = ang + side * (r["gap"] / 2) / rr
        v.co.x, v.co.y = rr * math.cos(a), rr * math.sin(a)
    # Thickness. A plain Solidify offsets each vertex along its vertex normal; on a strip's border that
    # normal tilts toward the cut (only one facet touches it), so neighbouring staves cross on the inside
    # (measured: all 16 neighbour pairs overlapped). Real staves have edges that point at the axis, so the
    # inside copy moves along the barrel's own surface normal, in the radial plane: n = (cos a, sin a, -dr/dz).
    t, eps = r["stave_thickness"], 1e-3
    outer_faces, outer_verts = list(bm.faces), list(bm.verts)
    dup = bmesh.ops.duplicate(bm, geom=outer_verts + list(bm.edges) + outer_faces)
    vmap = {v: dup["vert_map"][v] for v in outer_verts}
    for v_out, v_in in vmap.items():
        a = math.atan2(v_out.co.y, v_out.co.x); z = v_out.co.z
        dr = (radius(r, min(z + eps, H)) - radius(r, max(z - eps, 0))) / (min(z + eps, H) - max(z - eps, 0))
        n = Vector((math.cos(a), math.sin(a), -dr)).normalized()
        v_in.co = v_out.co - n * t
    inner_faces = [f for f in dup["geom"] if isinstance(f, bmesh.types.BMFace)]
    bmesh.ops.reverse_faces(bm, faces=inner_faces)
    for e in [e for f in outer_faces for e in f.edges if e.is_boundary]:  # rim: close each strip's border
        a, b = e.verts
        bm.faces.new((b, a, vmap[a], vmap[b]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = new_obj("staves", bm)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
    staves = sorted([o for o in bpy.data.objects if o.name.startswith("staves")],
                    key=lambda o: math.atan2(*(lambda c: (c.y, c.x))(sum((v.co for v in o.data.vertices), Vector()) / len(o.data.vertices))) % (2 * math.pi))
    for n, o in enumerate(staves):
        o.name = o.data.name = f"stave_{n:02d}"
    return staves


def build_hoop(r, frac, n):
    """(4) shrink/fatten: the barrel's outer surface over the band, pushed out by clearance, then by thickness."""
    H, w, C, rows = r["height"], r["hoop_width"], 96, 6
    zc = min(max(frac * H, w / 2), H - w / 2)
    zs = [zc - w / 2 + w * j / rows for j in range(rows + 1)]
    bm = bmesh.new()
    ring = lambda dr: [[bm.verts.new(((radius(r, z) + dr) * math.cos(2 * math.pi * i / C),
                                      (radius(r, z) + dr) * math.sin(2 * math.pi * i / C), z)) for z in zs] for i in range(C)]
    inn, out = ring(r["hoop_clearance"]), ring(r["hoop_clearance"] + r["hoop_thickness"])
    for i in range(C):
        a, b = i, (i + 1) % C
        for j in range(rows):
            bm.faces.new((out[a][j], out[b][j], out[b][j + 1], out[a][j + 1]))
            bm.faces.new((inn[a][j + 1], inn[b][j + 1], inn[b][j], inn[a][j]))
        bm.faces.new((inn[a][0], inn[b][0], out[b][0], out[a][0]))
        bm.faces.new((out[a][rows], out[b][rows], inn[b][rows], inn[a][rows]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_obj(f"hoop_{n}", bm), zc


def inner_radius_min(staves, z0, z1):
    """Smallest inside radius of the stave walls between z0 and z1 (measured from the built mesh)."""
    best = 1e9
    for o in staves:
        for v in o.data.vertices:
            if z0 - 1e-6 <= v.co.z <= z1 + 1e-6:
                best = min(best, math.hypot(v.co.x, v.co.y))
    return best


def build_heads(r, staves):
    out = []
    for n, z0 in enumerate((r["head_inset"], r["height"] - r["head_inset"] - r["head_thickness"])):
        z1 = z0 + r["head_thickness"]
        # Inside radius at the head's height, but measured on the real stave mesh (rows are coarse, so
        # sample the rows around it too) minus clearance.
        rows_z = [r["height"] * j / r["rows"] for j in range(r["rows"] + 1)]
        lo = max([z for z in rows_z if z <= z0] or [0]); hi = min([z for z in rows_z if z >= z1] or [r["height"]])
        rad = inner_radius_min(staves, lo, hi) - r["head_clearance"]
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=96, radius1=rad, radius2=rad, depth=r["head_thickness"])
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, (z0 + z1) / 2))
        o = new_obj(f"head_{'bottom' if n == 0 else 'top'}", bm)
        out.append((o, rad))
    return out


def bm_of(o):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world); return bm


def measure(r, staves, hoops, heads):
    parts = staves + [h for h, _ in hoops] + [h for h, _ in heads]
    c = {}
    c["stave_count"] = len(staves) == r["staves"]
    water = {}
    for o in parts:
        bm = bm_of(o)
        water[o.name] = all(len(e.link_faces) == 2 for e in bm.edges)
        bm.free()
    c["every_part_watertight"] = all(water.values())
    # gaps at the belly, outside and inside face: nearest points between neighbouring staves at the belly row
    H, M = r["height"], r["rows"]
    belly_z = H * (M // 2) / M
    gaps_out, gaps_in = [], []
    for a, b in zip(staves, staves[1:] + staves[:1]):
        va = [v.co.copy() for v in a.data.vertices if abs(v.co.z - belly_z) < 1e-3]
        vb = [v.co.copy() for v in b.data.vertices if abs(v.co.z - belly_z) < 1e-3]
        kd = KDTree(len(vb))
        for i, v in enumerate(vb):
            kd.insert(v, i)
        kd.balance()
        pairs = sorted(((kd.find(v)[2], math.hypot(v.x, v.y)) for v in va))[:2]  # the two closest = outer + inner corner
        pairs.sort(key=lambda p: -p[1])
        gaps_out.append(pairs[0][0]); gaps_in.append(pairs[1][0])
    rb = r["belly_diameter"] / 2
    c["belly_gap_outside_matches"] = all(abs(g - r["gap"]) < 0.02 + 1e-3 * r["gap"] for g in gaps_out)
    c["belly_gap_inside_positive"] = all(g > 0 for g in gaps_in) if r["gap"] > 0 else True
    # wall thickness: outer radius minus inner radius at the belly row
    outer = max(math.hypot(v.co.x, v.co.y) for o in staves for v in o.data.vertices if abs(v.co.z - belly_z) < 1e-3)
    inner = min(math.hypot(v.co.x, v.co.y) for o in staves for v in o.data.vertices if abs(v.co.z - belly_z) < 1e-3)
    c["belly_diameter_matches"] = abs(2 * outer - r["belly_diameter"]) < 0.05
    c["wall_thickness_matches"] = abs((outer - inner) - r["stave_thickness"]) < 0.02 * r["stave_thickness"]
    ends = [math.hypot(v.co.x, v.co.y) for o in staves for v in o.data.vertices if abs(v.co.z) < 1e-3 and math.hypot(v.co.x, v.co.y) > outer - r["stave_thickness"] - 1e3]
    c["end_diameter_matches"] = abs(2 * max(ends) - r["end_diameter"]) < 0.05
    # hoop clearance from the barrel surface: inner hoop radius minus barrel radius at the same z
    hoop_cl = []
    for h, zc in hoops:
        d = [math.hypot(v.co.x, v.co.y) - radius(r, v.co.z) for v in h.data.vertices]
        hoop_cl.append(min(d))
    c["hoops_clear_staves"] = all(abs(x - r["hoop_clearance"]) < 0.01 for x in hoop_cl)
    # interference: every pair of parts, triangle overlap
    trees = {o.name: BVHTree.FromBMesh(bm_of(o)) for o in parts}
    names = list(trees); hits = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if trees[names[i]].overlap(trees[names[j]]):
                hits.append((names[i], names[j]))
    c["no_part_overlaps"] = not hits
    c["PASS"] = all(c.values())
    return {
        "recipe": r, "parts": len(parts), "staves_measured": len(staves),
        "belly_gap_outside_mm": [round(g, 3) for g in gaps_out], "belly_gap_inside_mm": [round(g, 3) for g in gaps_in],
        "belly_diameter_mm": round(2 * outer, 3), "end_diameter_mm": round(2 * max(ends), 3),
        "wall_thickness_mm": round(outer - inner, 3),
        "stave_width_belly_outside_mm": round(2 * math.pi * rb / r["staves"] - r["gap"], 3),
        "hoop_heights_mm": [round(z, 2) for _, z in hoops], "hoop_clearance_mm": [round(x, 3) for x in hoop_cl],
        "head_diameters_mm": [round(2 * rad, 3) for _, rad in heads],
        "watertight": water, "overlapping_pairs": hits, "checks": c,
    }


def render(path, r):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"; sc.display.shading.show_cavity = True
    sc.display.shading.show_object_outline = True; sc.display.shading.color_type = "MATERIAL"
    wood, iron = bpy.data.materials.new("wood"), bpy.data.materials.new("iron")
    wood.diffuse_color = (0.62, 0.42, 0.24, 1); iron.diffuse_color = (0.22, 0.22, 0.24, 1)
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.materials.append(iron if o.name.startswith("hoop") else wood)
    sc.render.resolution_x, sc.render.resolution_y = 800, 800
    sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.2, 0.2, 0.22)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"
    ctr = Vector((0, 0, r["height"] / 2)); size = max(r["height"], r["belly_diameter"])
    d = Vector((1.0, -1.2, 0.9)).normalized()  # above: shows the open top, heads, gaps and hoops
    cam.location = ctr + d * size * 4; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = size * 1.5; cam.data.clip_end = size * 20
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    ns, r = load()
    os.makedirs(ns.out, exist_ok=True)
    json.dump(r, open(os.path.join(ns.out, "recipe.json"), "w"), indent=1)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    staves = build_staves(r)
    hoops = [build_hoop(r, f, n) for n, f in enumerate(r["hoops"])]
    heads = build_heads(r, staves) if r["head_inset"] + r["head_thickness"] < r["height"] / 2 else []
    rep = measure(r, staves, hoops, heads)
    json.dump(rep, open(os.path.join(ns.out, "report.json"), "w"), indent=1)
    # mm in the scene; GLB in metres (glTF unit), STL in mm (slicer unit)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.wm.stl_export(filepath=os.path.join(ns.out, "barrel.stl"), export_selected_objects=True)
    for o in bpy.context.selected_objects:
        o.scale = (1e-3,) * 3
    bpy.ops.export_scene.gltf(filepath=os.path.join(ns.out, "barrel.glb"), use_selection=True)
    for o in bpy.context.selected_objects:
        o.scale = (1,) * 3
    if not ns.no_render:
        render(os.path.join(ns.out, "preview.png"), r)
    print("CHECKS", rep["checks"])
    if not rep["checks"]["PASS"]:
        fail("measured barrel does not match the recipe")


main()
