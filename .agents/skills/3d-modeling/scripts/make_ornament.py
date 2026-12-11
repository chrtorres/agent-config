"""Track K, trick 3b+c: turn traced curves into a 3D wire ornament, and bend a leaf with a lattice (clip 21).

  ornament: curves.json (from trace_drawing.py) -> Blender curves with a round bevel (wire) -> meshes.
            Checks: one closed mesh per curve, every mesh watertight, every vertex at the wire radius from the curve.
  bend:     our own leaf (outline from two arcs, a raised midrib, thickness) inside a lattice; lattice points are
            moved onto a circular arc of the requested angle (the video's "lattice bending a leaf").
            Checks: measured bend angle (tangent at the tip vs the base, from the deformed midrib) within 2 deg,
            the top and bottom of the midrib as long as an exact bend makes them (within 1 %), the leaf still watertight, and its width kept within 2 %.

usage:
  blender -b --factory-startup --python-exit-code 1 --python make_ornament.py -- ornament --curves curves.json --wire 1.2 --out DIR
  blender -b --factory-startup --python-exit-code 1 --python make_ornament.py -- bend --angle 60 [--length 80] [--lattice-u 8] --out DIR
Exit 0 = built and every check passed, 2 = bad input or a check failed.
"""
import argparse, json, math, os, sys
import bpy, bmesh
from mathutils import Vector


def fail(msg):
    print("FAIL:", msg); sys.exit(2)


def args():
    a = sys.argv[sys.argv.index("--") + 1:]
    p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True)
    o = sp.add_parser("ornament"); o.add_argument("--curves", required=True); o.add_argument("--wire", type=float, default=1.2)
    o.add_argument("--out", required=True); o.add_argument("--no-render", action="store_true")
    b = sp.add_parser("bend"); b.add_argument("--angle", type=float, required=True); b.add_argument("--length", type=float, default=80)
    b.add_argument("--lattice-u", type=int, default=0, help="0 = auto: one cell per 10 degrees + padding"); b.add_argument("--out", required=True); b.add_argument("--no-render", action="store_true")
    return p.parse_args(a)


def to_mesh(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    new = bpy.data.objects.new(ob.name + "_mesh", me); bpy.context.scene.collection.objects.link(new)
    new.matrix_world = ob.matrix_world
    return new


def watertight(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    ok = all(len(e.link_faces) == 2 for e in bm.edges); bm.free(); return ok


def render(path, objs, view, res=(900, 700), color=(0.25, 0.25, 0.28)):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"; sc.display.shading.show_cavity = True
    sc.display.shading.color_type = "SINGLE"; sc.display.shading.single_color = color
    sc.display.shading.show_object_outline = True
    for o in bpy.data.objects:
        o.hide_render = o not in objs
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.world = sc.world or bpy.data.worlds.new("w"); sc.world.color = (0.85, 0.85, 0.82)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (lo + hi) / 2; size = max((hi - lo).length, 1)
    d = Vector(view).normalized()
    cam.location = ctr + d * size * 3; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = size * 1.2; cam.data.clip_end = size * 10
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)


def ornament(a):
    data = json.load(open(a.curves))
    if not data.get("curves"):
        fail("no curves in the file")
    if a.wire <= 0:
        fail("wire diameter must be > 0")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    meshes = []
    for n, c in enumerate(data["curves"]):
        pts = c["points_mm"][::5]  # every 0.5 mm is plenty for a smooth wire
        if not c["closed"] and pts[-1] != c["points_mm"][-1]:
            pts.append(c["points_mm"][-1])  # keep the true end point
        if len(pts) < 2:
            continue
        cu = bpy.data.curves.new(f"wire_{n}", "CURVE"); cu.dimensions = "3D"
        cu.bevel_mode = "ROUND"; cu.bevel_depth = a.wire / 2; cu.bevel_resolution = 3; cu.use_fill_caps = True
        sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
        for p, q in zip(sp.points, pts):
            p.co = (q[0], q[1], 0, 1)
        sp.use_cyclic_u = bool(c["closed"])
        ob = bpy.data.objects.new(f"wire_{n}", cu); bpy.context.scene.collection.objects.link(ob)
        m = to_mesh(ob); bpy.data.objects.remove(ob)
        # a round-bevelled curve leaves duplicate vertices where the end caps meet the tube (measured: every
        # open wire had 40 one-sided edges); merge them so the wire is a closed solid
        bm = bmesh.new(); bm.from_mesh(m.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=a.wire * 1e-4); bm.to_mesh(m.data); bm.free()
        m.name = f"wire_{n}"
        meshes.append(m)
    water = {m.name: watertight(m) for m in meshes}
    # The wire must be a true tube around the traced curve: every mesh vertex sits at distance r from the
    # curve (flat end caps included: their rim is the last ring). Bounding boxes don't work here: a flat cap
    # stops at the end point, a round tube bulges past it sideways.
    from mathutils.kdtree import KDTree
    ext_err = 0.0
    for m, c in zip(meshes, data["curves"]):
        P = c["points_mm"]; kd = KDTree(len(P))
        for i, q in enumerate(P):
            kd.insert((q[0], q[1], 0), i)
        kd.balance()
        for v in m.data.vertices:
            ext_err = max(ext_err, abs(kd.find(m.matrix_world @ v.co)[2] - a.wire / 2))
    checks = {"one_mesh_per_curve": len(meshes) == len(data["curves"]),
              "every_wire_watertight": all(water.values()),
              "wire_is_tube_of_radius": ext_err < 0.02 * a.wire + 0.01}
    checks["PASS"] = all(checks.values())
    rep = {"curves": len(data["curves"]), "wire_mm": a.wire, "tube_radius_err_mm": round(ext_err, 4),
           "watertight": water, "checks": checks}
    finish(a, rep, meshes, "ornament", (0.3, -0.6, 1.0))


def leaf_mesh(L):
    """Our own leaf: outline from two circular arcs (pointed ends), 0.06 L wide each side of the midrib,
    a raised midrib, and thickness. x = 0..L along the midrib, y across, z up."""
    W, T, nx, ny = 0.18 * L, 0.03 * L, 64, 8
    bm = bmesh.new()
    def half(x):  # half-width: sine-shaped outline, pointed at both ends
        return W / 2 * math.sin(math.pi * x / L) ** 0.8
    top, bot = [], []
    for i in range(nx + 1):
        x = L * i / nx; h = max(half(x), 1e-4 * L)
        trow, brow = [], []
        for j in range(ny + 1):
            y = -h + 2 * h * j / ny
            rib = 0.6 * T * (1 - abs(y) / h) ** 3  # raised midrib on top
            trow.append(bm.verts.new((x, y, T / 2 + rib))); brow.append(bm.verts.new((x, y, -T / 2)))
        top.append(trow); bot.append(brow)
    for i in range(nx):
        for j in range(ny):
            bm.faces.new((top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]))
            bm.faces.new((bot[i][j + 1], bot[i + 1][j + 1], bot[i + 1][j], bot[i][j]))
        bm.faces.new((top[i][0], bot[i][0], bot[i + 1][0], top[i + 1][0]))
        bm.faces.new((top[i + 1][ny], bot[i + 1][ny], bot[i][ny], top[i][ny]))
    for i in (0, nx):
        bm.faces.new([top[i][j] for j in range(ny + 1)] + [bot[i][j] for j in range(ny, -1, -1)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("leaf"); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("leaf", me); bpy.context.scene.collection.objects.link(ob)
    return ob, nx, ny


def bend(a):
    if not (0 < a.angle < 300):
        fail("angle must be between 0 and 300 degrees")
    if a.lattice_u == 0:  # measured: B-spline cells over ~12 degrees lose >1 % length (table in the README)
        a.lattice_u = max(8, math.ceil(a.angle / 10) + 3)
    if a.lattice_u < 3 or a.length <= 0:
        fail("lattice-u must be >= 3 and length > 0")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    L = a.length
    leaf, nx, ny = leaf_mesh(L)
    # neutral axis: midway between the top and bottom midrib vertices (the top rib sits on the inside of the
    # curl and really does get shorter, by z/R: that is bending, not a modelling error)
    mid_ix = lambda i: (i * 2 * (ny + 1) + 2 * (ny // 2), i * 2 * (ny + 1) + 2 * (ny // 2) + 1)
    axis = lambda vs: [(vs[mid_ix(i)[0]].co + vs[mid_ix(i)[1]].co) / 2 for i in range(nx + 1)]
    rib0 = axis(leaf.data.vertices)
    w0 = max(v.co.y for v in leaf.data.vertices) - min(v.co.y for v in leaf.data.vertices)
    # lattice around the leaf, u along its length
    lat = bpy.data.lattices.new("bend"); lat.points_u = a.lattice_u; lat.points_v = 2; lat.points_w = 2
    lat.interpolation_type_u = "KEY_BSPLINE"  # smooth along the bend
    lat.interpolation_type_v = lat.interpolation_type_w = "KEY_LINEAR"  # 2 points across: linear is exact
    # One extra cell past each end: a B-spline lattice pulls its boundary in (measured: the tip under-bent
    # and the leaf shortened), so the leaf should sit in the lattice's interior.
    pad = L / max(a.lattice_u - 3, 1)
    lo = Vector((-pad, -0.12 * L, -0.06 * L)); hi = Vector((L + pad, 0.12 * L, 0.06 * L))
    lob = bpy.data.objects.new("bend_lattice", lat); bpy.context.scene.collection.objects.link(lob)
    # Setting points_u from Python does not resize the box: the points stay 1 apart in local space, so with
    # u points the lattice spans u-1 local units (measured: u=4 gives -1.5..1.5, three times the leaf).
    # Scale the object by the span / (u-1) so the lattice hugs the leaf, then work in world space.
    nu = a.lattice_u - 1
    lob.location = (lo + hi) / 2; lob.scale = Vector(((hi.x - lo.x) / nu, hi.y - lo.y, hi.z - lo.z))
    m = leaf.modifiers.new("lattice", "LATTICE"); m.object = lob
    # move every lattice point onto an arc: length L along x becomes an arc of the angle, curling up (+z)
    th = math.radians(a.angle); R = L / th
    for p in lat.points:
        P = lob.location + Vector([c * s for c, s in zip(p.co, lob.scale)])  # undeformed world position
        phi = P.x / R; rr = R - P.z
        T = Vector((rr * math.sin(phi), P.y, R - rr * math.cos(phi)))
        p.co_deform = Vector([(t - l) / s for t, l, s in zip(T, lob.location, lob.scale)])
    bent = to_mesh(leaf); leaf.hide_render = True; bent.name = "leaf_bent"
    vs = bent.data.vertices
    rib = axis(vs)
    # end tangents by a second-order one-sided difference: a plain chord leans in by half its own turn
    # (measured: a constant 3 % under-read at every angle with the 2-segment chord)
    tb = (-3 * rib[0] + 4 * rib[1] - rib[2]).normalized(); tt = (3 * rib[-1] - 4 * rib[-2] + rib[-3]).normalized()
    measured = math.degrees(tb.angle(tt))
    if a.angle > 180:  # angle() is 0..180: past a half turn, read the curl direction from the cross product
        if tb.cross(tt).y > 0:
            measured = 360 - measured
    # Length check against the exact bend: a layer at height z (above the lattice's centre plane z=0) lies on
    # radius R - z after bending, so its length must become L * (1 - z / R). Checked for the top and the
    # bottom of the midrib (they sit on opposite sides of the centre plane).
    plen = lambda pts: sum((q - p).length for p, q in zip(pts, pts[1:]))
    layer = lambda vs, k: [vs[mid_ix(i)[k]].co.copy() for i in range(nx + 1)]
    z_top, z_bot = leaf.data.vertices[mid_ix(nx // 2)[0]].co.z, leaf.data.vertices[mid_ix(nx // 2)[1]].co.z
    want = [L * (1 - z_top / R), L * (1 - z_bot / R)]
    got = [plen(layer(vs, 0)), plen(layer(vs, 1))]
    ratio = [g / w for g, w in zip(got, want)]
    len0 = plen(rib0); len1 = plen(rib)
    w1 = max(v.co.y for v in vs) - min(v.co.y for v in vs)
    checks = {"bend_angle_within_2deg": abs(measured - a.angle) <= 2.0,
              "layer_lengths_match_exact_bend_1pct": all(abs(r - 1) <= 0.01 for r in ratio),
              "width_kept_2pct": abs(w1 - w0) / w0 <= 0.02,
              "still_watertight": watertight(bent)}
    checks["PASS"] = all(checks.values())
    rep = {"target_angle_deg": a.angle, "measured_angle_deg": round(measured, 3), "lattice_u": a.lattice_u,
           "midrib_length_mm": [round(len0, 3), round(len1, 3)],
           "top_bottom_length_vs_exact": [round(r, 5) for r in ratio], "width_mm": [round(w0, 3), round(w1, 3)], "checks": checks}
    finish(a, rep, [bent], "leaf", (0.7, -1.0, 0.6), color=(0.35, 0.55, 0.25))


def finish(a, rep, objs, stem, view, color=(0.25, 0.25, 0.28)):
    os.makedirs(a.out, exist_ok=True)
    json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), indent=1)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.wm.stl_export(filepath=os.path.join(a.out, f"{stem}.stl"), export_selected_objects=True)
    for o in objs:
        o.scale = (1e-3,) * 3
    bpy.ops.export_scene.gltf(filepath=os.path.join(a.out, f"{stem}.glb"), use_selection=True)
    for o in objs:
        o.scale = (1,) * 3
    bpy.context.view_layer.update()  # matrix_world is stale after the export's temporary 1/1000 scale
    if not a.no_render:
        render(os.path.join(a.out, "preview.png"), objs, view, color=color)
    print("CHECKS", rep["checks"])
    if not rep["checks"]["PASS"]:
        fail(f"measured {stem} does not match")


a = args()
ornament(a) if a.cmd == "ornament" else bend(a)
