"""Split a closed mesh at a plane and add plug, dowel or dovetail connectors.

Run with Blender 4.5 (headless):
  blender -b --factory-startup --python-exit-code 1 --python split_with_connectors.py -- \
      --input testblock:60 --mode dovetail --clearance 0.15 --out <dir>

Every connector is built from one key solid K in the cut-plane frame (u, v, n):
  part A (n > 0) = (orig ∩ half_A) ∪ (K ∩ orig)          plug / dovetail
  part B (n < 0) = (orig ∩ half_B) − grow(K, clearance)
  dowel: both halves − grow(K, c); K itself is the loose pin.
grow() offsets every side face outward by exactly `clearance` and the far end by
`clearance`, so the measured gap equals the setting. Units are the mesh's (mm).
"""
import argparse, json, math, os, sys, time
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

BIG = 1000.0
EPS_ROOT = 0.5  # how far a key reaches back into its own half so unions/subtractions are clean


def parse(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True, help="mesh file (.stl/.obj/.glb/.ply) or testblock:<mm> or testblob:<mm>")
    p.add_argument("--mode", choices=["plug", "dowel", "dovetail"], required=True)
    p.add_argument("--plane-point", default="0,0,0")
    p.add_argument("--plane-normal", default="0,0,1")
    p.add_argument("--plane-rotate-z", type=float, default=0.0, help="rotate the plane normal about world Z (deg); 45 gives the diagonal cut")
    p.add_argument("--plane-tilt", type=float, default=0.0, help="tilt the plane normal toward world -Z (deg) before --plane-rotate-z")
    p.add_argument("--slide-angle", type=float, default=0.0, help="in-plane direction of the dovetail slide axis v (deg)")
    p.add_argument("--size", type=float, default=5.0, help="plug/dowel diameter or dovetail root width (mm)")
    p.add_argument("--depth", type=float, default=3.0, help="plug/dowel depth per side or dovetail depth (mm)")
    p.add_argument("--flare", type=float, default=15.0, help="dovetail flare angle per side (deg)")
    p.add_argument("--shape", choices=["circle", "square", "hexagon", "triangle"], default="circle")
    p.add_argument("--clearance", type=float, default=0.15, help="gap on every mating face (mm)")
    p.add_argument("--connectors", default="auto", help="'auto' or u,v;u,v in plane coords (mm)")
    p.add_argument("--out", required=True)
    p.add_argument("--blend", action="store_true", help="also save parts.blend")
    return p.parse_args(argv)


def vec(s):
    return Vector([float(x) for x in s.split(",")])


# ---------- mesh helpers ----------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def obj_from_bmesh(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def prism(name, poly2d, n0, n1, frame):
    """Extrude a CCW polygon given in (u, n) or (u, v) coords. poly2d holds (a, b) and
    `frame` maps local (a, b, t) -> world; the extrusion runs t in [n0, n1]."""
    bm = bmesh.new()
    lo = [bm.verts.new(frame @ Vector((a, b, n0))) for a, b in poly2d]
    hi = [bm.verts.new(frame @ Vector((a, b, n1))) for a, b in poly2d]
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
    k = len(poly2d)
    for i in range(k):
        j = (i + 1) % k
        bm.faces.new([lo[i], lo[j], hi[j], hi[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bmesh(name, bm)


def offset_convex(poly, d):
    """Offset a convex CCW polygon outward by d (every edge moves d along its normal)."""
    k = len(poly)
    lines = []
    for i in range(k):
        a, b = Vector(poly[i]), Vector(poly[(i + 1) % k])
        t = (b - a).normalized()
        nrm = Vector((t.y, -t.x))  # outward for CCW
        lines.append((a + nrm * d, t))
    out = []
    for i in range(k):
        (p1, t1), (p2, t2) = lines[i - 1], lines[i]
        den = t1.x * t2.y - t1.y * t2.x
        s = ((p2.x - p1.x) * t2.y - (p2.y - p1.y) * t2.x) / den
        q = p1 + t1 * s
        out.append((q.x, q.y))
    return out


def regular(shape, r_apothem, cx, cy):
    n = {"circle": 48, "square": 4, "hexagon": 6, "triangle": 3}[shape]
    R = r_apothem / math.cos(math.pi / n)  # size is measured across flats
    rot = math.pi / n if shape in ("square",) else 0.0
    return [(cx + R * math.cos(rot + 2 * math.pi * i / n), cy + R * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]


def boolean(target, cutter, op):
    m = target.modifiers.new("b", "BOOLEAN")
    m.operation = op
    m.solver = "EXACT"
    m.object = cutter
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=m.name)
    return target


def dup(ob, name):
    c = ob.copy()
    c.data = ob.data.copy()
    c.name = name
    c.data.name = name
    bpy.context.scene.collection.objects.link(c)
    return c


def remove(ob):
    me = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)


def bm_world(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    return bm


def stats(ob):
    bm = bm_world(ob)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    vol = bm.calc_volume(signed=True)
    # connected components
    seen, comps = set(), 0
    for v in bm.verts:
        if v.index in seen:
            continue
        comps += 1
        stack = [v]
        while stack:
            x = stack.pop()
            if x.index in seen:
                continue
            seen.add(x.index)
            stack.extend(e.other_vert(x) for e in x.link_edges)
    co = [v.co for v in bm.verts]
    bb = [round(max(c[i] for c in co) - min(c[i] for c in co), 3) for i in range(3)]
    bm.free()
    return {"verts": len(co), "non_manifold_edges": nonman, "volume_mm3": round(vol, 3), "components": comps, "bbox_mm": bb}


def overlap_volume(a, b, offset=Vector()):
    """Positive volume of (a moved by offset) ∩ b."""
    ta = dup(a, "probe")
    ta.location = ta.location + offset
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    ta.select_set(True)
    bpy.context.view_layer.objects.active = ta
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    boolean(ta, b, "INTERSECT")
    v = abs(bm_world(ta).calc_volume()) if ta.data.vertices else 0.0
    remove(ta)
    return v


def min_gap(src, dst, frame_inv, side_sign, band=0.05):
    """Smallest distance from src vertices that sit inside dst's half (connector region) to dst's surface."""
    bm = bm_world(dst)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    best = None
    for v in src.data.vertices:
        w = src.matrix_world @ v.co
        if side_sign * (frame_inv @ w).z <= band:
            continue
        hit = tree.find_nearest(w)
        if hit[0] is not None and (best is None or hit[3] < best):
            best = hit[3]
    return best


# ---------- input ----------

def load_input(spec):
    if spec.startswith("testblock:"):
        s = float(spec.split(":")[1])
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=s)
        return obj_from_bmesh("orig", bm)
    if spec.startswith("testblob:"):
        s = float(spec.split(":")[1])
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=s / 2)
        for v in bm.verts:  # gentle organic bulge so the section is not a circle
            v.co.x *= 1.0 + 0.15 * math.sin(3 * v.co.z / s * math.pi)
            v.co.y *= 0.85
        return obj_from_bmesh("orig", bm)
    ext = os.path.splitext(spec)[1].lower()
    before = set(bpy.data.objects)
    if ext == ".stl":
        bpy.ops.wm.stl_import(filepath=spec)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=spec)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=spec)
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=spec)
    else:
        raise SystemExit(f"unsupported input {spec}")
    meshes = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    ob.name = "orig"
    return ob


# ---------- main ----------

def plane_frame(a):
    n = vec(a.plane_normal).normalized()
    if a.plane_tilt:
        n = (Matrix.Rotation(math.radians(a.plane_tilt), 3, "X") @ n).normalized()
    if a.plane_rotate_z:
        n = (Matrix.Rotation(math.radians(a.plane_rotate_z), 3, "Z") @ n).normalized()
    ref = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()
    r = Matrix.Rotation(math.radians(a.slide_angle), 3, n)
    u, v = r @ u, r @ v
    m = Matrix.Identity(4)
    m.col[0][:3], m.col[1][:3], m.col[2][:3] = u, v, n
    m.translation = vec(a.plane_point)
    return m


def section_extent(orig, frame):
    """In-plane (u, v) bounding box of the section, from vertices within the part's extent."""
    inv = frame.inverted()
    pts = [inv @ (orig.matrix_world @ v.co) for v in orig.data.vertices]
    us, vs = [p.x for p in pts], [p.y for p in pts]
    return min(us), max(us), min(vs), max(vs)


def main():
    a = parse(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    clear_scene()
    orig = load_input(a.input)
    F = plane_frame(a)
    Finv = F.inverted()
    c = a.clearance
    r = a.size / 2

    half = [(-BIG, -BIG), (BIG, -BIG), (BIG, BIG), (-BIG, BIG)]
    hA = prism("halfA", half, 0.0, BIG, F)
    hB = prism("halfB", half, -BIG, 0.0, F)
    A = boolean(dup(orig, "part_A"), hA, "INTERSECT")
    B = boolean(dup(orig, "part_B"), hB, "INTERSECT")
    remove(hA); remove(hB)

    u0, u1, v0, v1 = section_extent(orig, F)
    pin = None
    keys, grown = [], []
    if a.mode == "dovetail":
        # Trapezoid in (u, n); the plane frame's (a, b, t) = (u, n, v) via a swapped frame.
        swap = F @ Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
        uc = 0.5 * (u0 + u1)
        w, h, tf = a.size, a.depth, math.tan(math.radians(a.flare))
        tz = [(uc - w / 2 - h * tf, -h), (uc + w / 2 + h * tf, -h), (uc + w / 2, EPS_ROOT), (uc - w / 2, EPS_ROOT)]
        # (u, n) polygon extruded along v; swap maps (a,b,t)->(u,n,v) but flips handedness, so recalc normals handles it
        keys.append(prism("key", tz, -BIG, BIG, swap))
        grown.append(prism("key_grown", offset_convex(tz, c), -BIG, BIG, swap))
        slide = F.to_3x3() @ Vector((0, 1, 0))
        insertion = slide
        conn_uv = [(uc, None)]
    else:
        if a.connectors == "auto":
            # two connectors on the longer in-plane axis, a third of the way in
            if (u1 - u0) >= (v1 - v0):
                vc = 0.5 * (v0 + v1)
                conn_uv = [(u0 + (u1 - u0) / 3, vc), (u1 - (u1 - u0) / 3, vc)]
            else:
                uc = 0.5 * (u0 + u1)
                conn_uv = [(uc, v0 + (v1 - v0) / 3), (uc, v1 - (v1 - v0) / 3)]
        else:
            conn_uv = [tuple(float(x) for x in p.split(",")) for p in a.connectors.split(";")]
        for i, (cu, cv) in enumerate(conn_uv):
            poly = regular(a.shape, r, cu, cv)
            if a.mode == "plug":
                keys.append(prism(f"key{i}", poly, -a.depth, EPS_ROOT, F))
                grown.append(prism(f"key{i}_grown", offset_convex(poly, c), -(a.depth + c), EPS_ROOT, F))
            else:
                keys.append(prism(f"pin{i}", poly, -a.depth + c, a.depth - c, F))
                grown.append(prism(f"hole{i}", offset_convex(poly, c), -(a.depth + c), a.depth + c, F))
        insertion = F.to_3x3() @ Vector((0, 0, 1))

    if a.mode in ("plug", "dovetail"):
        for k in keys:
            boolean(k, orig, "INTERSECT")  # clip to the part so a through-dovetail follows its outside
            boolean(A, k, "UNION")
        for g in grown:
            boolean(B, g, "DIFFERENCE")
    else:
        for g in grown:
            boolean(A, g, "DIFFERENCE")
            boolean(B, g, "DIFFERENCE")
        for i, k in enumerate(keys[1:], 1):
            boolean(keys[0], k, "UNION")
        pin = keys[0]
        pin.name = "pins"
        pin.data.name = "pins"
        keys = keys[:1]
    for g in grown:
        remove(g)
    if a.mode != "dowel":
        for k in keys:
            remove(k)

    parts = [A, B] + ([pin] if pin else [])
    report = {
        "input": a.input, "mode": a.mode, "shape": a.shape if a.mode != "dovetail" else "trapezoid",
        "clearance_mm": c, "size_mm": a.size, "depth_mm": a.depth,
        "flare_deg": a.flare if a.mode == "dovetail" else None,
        "plane": {"point": list(F.translation), "normal": [round(x, 6) for x in F.col[2][:3]],
                   "slide_axis": [round(x, 6) for x in (F.to_3x3() @ Vector((0, 1, 0)))]},
        "connectors_uv": conn_uv, "original": stats(orig),
        "parts": {p.name: stats(p) for p in parts},
    }
    # ---- checks ----
    chk = {}
    chk["closed_manifold"] = all(s["non_manifold_edges"] == 0 and s["volume_mm3"] > 0 for s in report["parts"].values())
    chk["overlap_A_B_mm3"] = round(overlap_volume(A, B), 4)
    if pin:
        chk["overlap_pin_A_mm3"] = round(overlap_volume(pin, A), 4)
        chk["overlap_pin_B_mm3"] = round(overlap_volume(pin, B), 4)
    # measured gap between the key and its socket
    if a.mode == "dowel":
        chk["gap_pin_to_A_mm"] = round(min_gap(pin, A, Finv, +1, band=-BIG), 4)
        chk["gap_pin_to_B_mm"] = round(min_gap(pin, B, Finv, -1, band=-BIG), 4)
    else:
        chk["gap_key_to_B_mm"] = round(min_gap(A, B, Finv, -1, band=1e-3), 4)
    # insertion path: sample the free move and record the worst overlap along it
    if a.mode == "dovetail":
        span = (v1 - v0) + 2.0
        steps = [span * i / 20 for i in range(21)]
        path = [overlap_volume(A, B, insertion * s) for s in steps]
        chk["slide_path_max_overlap_mm3"] = round(max(path), 4)
        chk["slide_path_samples"] = len(steps)
        # retention: pulling straight apart or sideways must collide
        nrm = F.to_3x3() @ Vector((0, 0, 1))
        side = F.to_3x3() @ Vector((1, 0, 0))
        # a flared wall only touches after c / sin(flare) of straight pull: that is the joint's play
        play = c / math.sin(math.radians(a.flare))
        chk["pull_play_mm"] = round(play, 3)
        chk["pull_apart_overlap_mm3"] = round(overlap_volume(A, B, nrm * (play + 0.3)), 3)
        chk["sideways_overlap_mm3"] = round(overlap_volume(A, B, side * (c + 0.3)), 3)
        chk["retained"] = chk["pull_apart_overlap_mm3"] > 0.01 and chk["sideways_overlap_mm3"] > 0.01
    else:
        steps = [(a.depth + 1.0) * i / 10 for i in range(11)]
        mover = pin if pin else A
        target = B
        sign = 1  # assembly order reversed: part A (or a pin seated in B) lifts off B along +n
        path = [overlap_volume(mover, target, insertion * sign * s) for s in steps]
        chk["pull_path_max_overlap_mm3"] = round(max(path), 4)
        side = F.to_3x3() @ Vector((1, 0, 0))
        chk["sideways_overlap_mm3"] = round(overlap_volume(A, B, side * (c + 0.3)), 3) if not pin else \
            round(overlap_volume(pin, B, side * (c + 0.3)), 3)
        chk["located"] = chk["sideways_overlap_mm3"] > 0.01
    tol = 2e-3
    gaps = [v for k, v in chk.items() if k.startswith("gap_")]
    chk["gap_matches_clearance"] = all(abs(g - c) <= tol for g in gaps)
    ov = [v for k, v in chk.items() if k.startswith("overlap_") or k.endswith("max_overlap_mm3")]
    chk["no_interference"] = all(v <= 1e-3 for v in ov)
    passed = chk["closed_manifold"] and chk["gap_matches_clearance"] and chk["no_interference"] and \
        chk.get("retained", chk.get("located"))
    chk["PASS"] = bool(passed)
    report["checks"] = chk
    report["seconds"] = round(time.time() - t0, 1)
    remove(orig)

    # ---- export ----
    for p in parts:
        mat = bpy.data.materials.new(p.name)
        mat.diffuse_color = {"part_A": (0.85, 0.35, 0.75, 1), "part_B": (0.2, 0.75, 0.75, 1), "pins": (0.95, 0.75, 0.2, 1)}[p.name]
        p.data.materials.append(mat)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(a.out, "parts.glb"), use_selection=True, export_apply=True)
    if a.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, "parts.blend"))
    with open(os.path.join(a.out, "report.json"), "w") as f:
        json.dump(report, f, indent=1, default=lambda o: list(o) if hasattr(o, "__iter__") else str(o))
    print(json.dumps(chk))
    if not passed:
        sys.exit(2)


main()
