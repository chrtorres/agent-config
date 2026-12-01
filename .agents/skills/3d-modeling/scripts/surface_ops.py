"""Reusable surface-repair and muscle-groove operators for Blender meshes.

Run inside Blender's Python (needs numpy, bmesh and mathutils). Every array
operator works on (N, 3) vertex arrays plus edge pairs, so the same edit can be
applied to the Basis and to each shape key; compute an offset once from the
Basis and add it to every key so a morph keeps working.

Typical use (see references/surface-cleanup-and-muscle-definition.md):

    import sys; sys.path.insert(0, "<skill-dir>/scripts")
    import surface_ops as S
    merged, open_edges = S.weld_seams(obj)
    pairs, counts = S.adjacency(obj.data)
    faces = S.face_arrays(obj.data); tris = S.triangles(faces)
    off, sectors = S.cap_step_offsets(base, read_mask, center, apply=apply_mask)
    off2, slices = S.column_oval_offsets(base, tris, column_mask, z_lo, z_hi, half_width)
    cut = S.groove_offsets(co, [(name, side, dict(depth=..., width=...), polyline)])
    off3, info = S.mirror_offsets(co, faces, tris, left_side_mask, pairs, counts)   # copy the clean side
    co = S.unfold(co, S.edge_faces(obj.data), pairs, counts, protect=1 - seam_ring, limit=40)
    co, scale = S.restore_column_width(co, tris, zs, widths_before, column_mask)
    push = S.feature_push_offsets(base, centre, (0, -0.97, -0.24), 0.006, 0.024, (z0, z1), (z2, z3), gate)
    fill = S.shelf_blend_offsets(co, tris, normals, (z0, z1), z_top, x_max, (x_full, x_zero))   # ease a top shelf
    fold = S.underside_end_heights(co, tris, xs, (z_lo, z_hi))          # where to put a crease
    cut2 = S.crease_line_offsets(co, normals, line, 0.003, 0.012, 0.002, (x0, x1, x2, x3))
    cleft = S.midline_channel_offsets(co, 0.008, 0.018, (z_a, z_b), (z_c, z_d))
    keel = S.midline_keel_offsets(co, weight, centre, lower_only=True)

Distances are in the mesh's units (metres for glTF imports).
"""
import math

import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def adjacency(mesh):
    edges = np.zeros(len(mesh.edges) * 2, dtype=np.int64)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    n = len(mesh.vertices)
    both = np.concatenate([edges, edges[:, ::-1]])
    order = np.argsort(both[:, 0], kind="stable")
    both = both[order]
    counts = np.bincount(both[:, 0], minlength=n)
    return both, np.maximum(counts, 1)


def face_arrays(mesh):
    by_size = {}
    for poly in mesh.polygons:
        by_size.setdefault(poly.loop_total, []).append(tuple(poly.vertices))
    out = []
    for size, faces in by_size.items():
        faces = np.array(faces)
        if size in (3, 4):
            out.append(faces)
        else:                                # fan-triangulate n-gons
            for k in range(1, size - 1):
                out.append(faces[:, [0, k, k + 1]])
    return out


def triangles(faces):
    tris = []
    for f in faces:
        if f.shape[1] == 3:
            tris.append(f)
        else:
            tris.append(f[:, [0, 1, 2]]); tris.append(f[:, [0, 2, 3]])
    return np.concatenate(tris)


def vertex_normals(co, faces):
    normals = np.zeros_like(co)
    for face in faces:                       # faces grouped by vertex count
        p = co[face]
        if face.shape[1] == 3:
            fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        else:
            fn = np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1])
        n = len(co)
        for k in range(face.shape[1]):
            for axis in range(3):
                normals[:, axis] += np.bincount(face[:, k], fn[:, axis], minlength=n)
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    return normals / np.maximum(length, 1e-12)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def laplacian(co, pairs, counts):
    n = len(co)
    total = np.stack([np.bincount(pairs[:, 0], co[pairs[:, 1], a], minlength=n) for a in range(3)], axis=1)
    return total / counts[:, None] - co


def smooth_normal(co, faces, pairs, counts, weight, iterations=24, lam=0.5, mu=-0.53):
    """Taubin smoothing restricted to the vertex normal, scaled per vertex.

    Moving only along the normal removes bumps and creases without sliding
    vertices across the surface or shrinking limbs.
    """
    co = co.copy()
    w = weight[:, None]
    for _ in range(iterations):
        for step in (lam, mu):
            n = vertex_normals(co, faces)
            d = laplacian(co, pairs, counts)
            co += step * w * n * np.sum(d * n, axis=1, keepdims=True)
    return co


def blur(values, pairs, counts, rounds):
    """Average a per-vertex scalar with its neighbours `rounds` times."""
    for _ in range(rounds):
        values = 0.5 * values + 0.5 * np.bincount(pairs[:, 0], values[pairs[:, 1]], minlength=len(values)) / counts
    return values


def relax(co, pairs, counts, weight, iterations=15, lam=0.3):
    """Plain Laplacian smoothing in all directions, used to unfold pinched faces.

    Unlike the normal-only pass it lets vertices slide, which untwists folds.
    It is kept short because it also shrinks the surface slightly.
    """
    co = co.copy()
    w = weight[:, None]
    for _ in range(iterations):
        co += lam * w * laplacian(co, pairs, counts)
    return co


def fold_mask(co, faces, pairs, counts, rings=3):
    """Vertices on or near faces whose neighbour faces point the opposite way."""
    tris = triangles(faces)
    p = co[tris]
    fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    vn = vertex_normals(co, faces)
    bad = np.zeros(len(co))
    flipped = np.einsum("ij,ij->i", fn, vn[tris].mean(1)) < 0.0
    for k in range(3):
        bad[tris[flipped, k]] = 1.0
    for _ in range(rings):
        bad = np.maximum(bad, np.bincount(pairs[:, 0], bad[pairs[:, 1]], minlength=len(co)) / counts > 0)
    return bad.astype(float)


def edge_faces(mesh):
    """Arrays for dihedral angles: edge vertex pairs and the two faces per edge."""
    import bmesh
    bm = bmesh.new(); bm.from_mesh(mesh)
    rows = [(e.verts[0].index, e.verts[1].index, e.link_faces[0].index, e.link_faces[1].index)
            for e in bm.edges if len(e.link_faces) == 2]
    polys = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    rows = np.array(rows)
    first = np.array([p[0] for p in polys]); second = np.array([p[1] for p in polys])
    third = np.array([p[2] for p in polys]); last = np.array([p[-1] for p in polys])
    return dict(ev=rows[:, :2], fa=rows[:, 2], fb=rows[:, 3], p=(first, second, third, last))


def crease_degrees(co, ef):
    """Largest dihedral angle (degrees) on any edge touching each vertex."""
    a, b, c, d = ef["p"]
    fn = np.cross(co[c] - co[a], co[d] - co[b])          # diagonal cross: valid for tris and quads
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", fn[ef["fa"]], fn[ef["fb"]]), -1, 1)))
    out = np.zeros(len(co))
    np.maximum.at(out, ef["ev"][:, 0], ang); np.maximum.at(out, ef["ev"][:, 1], ang)
    return out


def weld_seams(obj, dist=0.0012):
    """Join coincident duplicate vertices along every open seam.

    Imported character meshes are often stitched from separate patches (face,
    scalp, ears) whose shared edges are duplicated rather than connected.
    Smoothing then moves each copy on its own and opens visible cracks, so merge
    the copies first. Check beforehand that every boundary vertex has a partner
    within `dist` (see `boundary_gap_report`); real holes must not be closed.
    Shape-key layers follow the kept vertex. Returns (merged, open edges left).
    """
    import bmesh
    bm = bmesh.new(); bm.from_mesh(obj.data)
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=[v for v in bm.verts if v.is_boundary], dist=dist)
    after = len(bm.verts)
    open_edges = sum(1 for e in bm.edges if e.is_boundary)
    bm.to_mesh(obj.data); bm.free(); obj.data.update()
    return before - after, open_edges


def cap_step_offsets(co, weight, center, az_step=5.0, el_bin=2.5, window=5.0, min_step=0.004, max_step=0.02,
                     el_range=(5.0, 45.0), crown=(45.0, 80.0), apply=None):
    """Radial offsets that lower a raised shell (for example a removed hair cap) onto a dome.

    Around `center`, each azimuth sector's outer radius is read against
    elevation. A ridge is a jump in radius over `window` degrees well above the
    sector's typical change. Everything above the ridge in that sector is lowered
    by the jump, fading in across the ridge and blending to the mean drop
    toward the crown so neighbouring sectors meet. `weight` selects the
    vertices read; `apply` (default `weight`) scales the drop per vertex.
    Jumps above `max_step` are features (ears, brow), not the cap. Returns (offsets (N, 3),
    per-sector [(azimuth, ridge elevation, step m)]).
    """
    v = co - center
    r = np.linalg.norm(v, axis=1)
    d = v / r[:, None]
    az = np.degrees(np.arctan2(v[:, 0], -v[:, 1]))
    el = np.degrees(np.arcsin(np.clip(d[:, 2], -1, 1)))
    live = weight > 0.05
    sectors = np.arange(-180.0, 180.0, az_step)
    found = []
    steps = np.zeros(len(sectors)); ridges = np.full(len(sectors), np.nan)
    edges = np.arange(el_range[0] - window, el_range[1] + window + el_bin, el_bin)
    for k, a in enumerate(sectors):
        m = live & (np.abs(((az - a + 180) % 360) - 180) < az_step)
        prof = np.array([r[m & (el >= e) & (el < e + el_bin)].max() if np.any(m & (el >= e) & (el < e + el_bin)) else np.nan
                         for e in edges])
        lag = int(round(window / el_bin))
        jump = prof[lag:] - prof[:-lag]
        typical = np.nanmedian(jump) if np.any(np.isfinite(jump)) else 0.0
        excess = jump - max(typical, 0.0)
        mids = edges[:-lag] + window / 2
        ok = np.isfinite(excess) & (mids >= el_range[0]) & (mids <= el_range[1])
        if not np.any(ok):
            continue
        i = np.nanargmax(np.where(ok, excess, -np.inf))
        if min_step <= excess[i] <= max_step:
            steps[k], ridges[k] = excess[i], mids[i]
            found.append((float(a), round(float(mids[i]), 1), round(float(excess[i]), 4)))
    # Spread over neighbouring sectors so the cut does not stair-step around the head.
    def circ_blur(x, n=3):
        for _ in range(n):
            x = 0.25 * np.roll(x, 1) + 0.5 * x + 0.25 * np.roll(x, -1)
        return x
    has = steps > 0
    ridge_fill = np.where(has, ridges, np.nanmean(ridges) if np.any(has) else 90.0)
    steps_s, ridges_s = circ_blur(steps), circ_blur(ridge_fill)
    mean_step = steps_s.mean()
    pos = (az + 180.0) / az_step
    i0 = np.floor(pos).astype(int) % len(sectors); i1 = (i0 + 1) % len(sectors); t = pos - np.floor(pos)
    s_v = steps_s[i0] * (1 - t) + steps_s[i1] * t
    e_v = ridges_s[i0] * (1 - t) + ridges_s[i1] * t
    k_crown = smoothstep(crown[0], crown[1], el)
    drop = (s_v * (1 - k_crown) + mean_step * k_crown) * smoothstep(e_v - 3.0, e_v + 7.0, el) * (weight if apply is None else apply)
    return -drop[:, None] * d, found


def column_oval_offsets(co, tris, weight, z_lo, z_hi, half_width, step=0.005, mid_y=0.0, reach=0.5):
    """Offsets that rebuild a collapsed or lopsided vertical column as a centred oval.

    Use for a neck, wrist or similar column whose one side has fallen in.
    For each height slice, rays find the current left, right, front and back of
    the column (rays, not vertex extents: a sparse side can have no vertex at a
    given height). Every vertex is then placed on an ellipse centred on x = 0,
    `half_width` across and keeping the measured front-to-back depth, at the
    same angle it had around the old centre. `weight` blends the result in so
    the band fades into neighbouring forms. `mid_y` is a starting guess for the
    column's front-to-back centre; `reach` must exceed the distance from the
    column to the outside of the model. Returns ((N, 3) offsets,
    [(z, old width, depth)]).
    """
    from mathutils import Vector
    bvh = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tris], all_triangles=True)
    zs = np.arange(z_lo - 4 * step, z_hi + 4 * step + 1e-9, step)
    cx, cy, ry, width = [], [], [], []
    for z in zs:
        y = mid_y
        for _ in range(2):
            l = bvh.ray_cast(Vector((reach, y, z)), Vector((-1, 0, 0)), 2 * reach)[0]
            r = bvh.ray_cast(Vector((-reach, y, z)), Vector((1, 0, 0)), 2 * reach)[0]
            x0 = (l.x + r.x) / 2 if l and r else 0.0
            f = bvh.ray_cast(Vector((x0, y - reach, z)), Vector((0, 1, 0)), 2 * reach)[0]
            b = bvh.ray_cast(Vector((x0, y + reach, z)), Vector((0, -1, 0)), 2 * reach)[0]
            if f and b:
                y = (f.y + b.y) / 2
        cx.append(x0); cy.append(y); ry.append((b.y - f.y) / 2 if f and b else 0.05)
        width.append((l.x - r.x) if l and r else 0.0)
    cx, cy, ry = map(np.array, (cx, cy, ry))
    vz = co[:, 2]
    c_x = np.interp(vz, zs, cx); c_y = np.interp(vz, zs, cy); r_y = np.interp(vz, zs, ry)
    theta = np.arctan2(co[:, 1] - c_y, co[:, 0] - c_x)
    target = np.stack([half_width * np.cos(theta), c_y + r_y * np.sin(theta), vz], axis=1)
    off = (target - co) * weight[:, None]
    return off, [(round(float(z), 3), round(float(w), 4), round(float(2 * d), 4)) for z, w, d in zip(zs, width, ry)]


def densify(points, step=0.001):
    out = []
    for p, q in zip(points[:-1], points[1:]):
        n = max(1, int(np.linalg.norm(q - p) / step))
        out.extend(p + (q - p) * k / n for k in range(n))
    out.append(points[-1])
    return np.array(out)


def smooth_polyline(points, samples=8):
    """Catmull-Rom through the guide points, so lines curve instead of kinking."""
    if len(points) < 3:
        return points
    pts = np.vstack([points[0], points, points[-1]])
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for s in np.linspace(0, 1, samples, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s * s
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * s ** 3))
    out.append(points[-1])
    return np.array(out)


def groove_offsets(co, placed, scale_width=1.0, scale_depth=1.0, taper=0.15):
    """Signed offset along the normal for every vertex (negative = into the skin).

    The ends of each line fade over `taper` of its length so lines start and
    stop cleanly instead of ending in a pit.
    """
    cut = np.zeros(len(co))
    rise = np.zeros(len(co))
    for name, side, strength, pts in placed:
        w = strength["width"] * scale_width
        depth = strength["depth"] * scale_depth
        length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        fade = np.minimum(1, np.minimum(length, length[-1] - length) / max(taper * length[-1], 1e-6))
        tree = KDTree(len(pts))
        for i, p in enumerate(pts):
            tree.insert(p, i)
        tree.balance()
        lo, hi = pts.min(0) - 3 * w, pts.max(0) + 3 * w
        near = np.where(np.all((co > lo) & (co < hi), axis=1))[0]
        for i in near:
            _, j, d = tree.find(co[i])
            if d > 3 * w:
                continue
            cut[i] = min(cut[i], -depth * max(0.0, 1 - d / w) ** 1.4 * fade[j])            # hard V at the centre
            rise[i] = max(rise[i], 0.35 * depth * math.exp(-((d - 1.5 * w) / (0.6 * w)) ** 2) * fade[j])  # muscle edge
    # Where lines cross, the cut wins over a neighbouring line's rise.
    return np.where(cut < -1e-7, cut, rise)


def section_extents(co, tris, zs, y=0.0, reach=0.5):
    """Ray-cast the left and right surface x at each height `zs` through plane y.

    Measure widths with rays, never vertex slices: on a sparse side there may
    be no vertex near a given height, which makes a collapsed column look
    narrower or lopsided in the wrong way. Returns [(z, left x, right x) or
    (z, None, None)] where left is +x.
    """
    from mathutils import Vector
    bvh = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tris], all_triangles=True)
    out = []
    for z in zs:
        l = bvh.ray_cast(Vector((reach, y, z)), Vector((-1, 0, 0)), 2 * reach)[0]
        r = bvh.ray_cast(Vector((-reach, y, z)), Vector((1, 0, 0)), 2 * reach)[0]
        out.append((float(z), l.x if l else None, r.x if r else None))
    return out


def boundary_gap_report(obj, dist=0.001):
    """Count open-boundary vertices with and without a non-adjacent partner within `dist`.

    Run before `weld_seams`: if every boundary vertex has a partner, the open
    edges are duplicated seams; vertices without one are real holes or rims.
    """
    import bmesh
    bm = bmesh.new(); bm.from_mesh(obj.data)
    verts = [v for v in bm.verts if v.is_boundary]
    tree = KDTree(len(verts))
    for i, v in enumerate(verts):
        tree.insert(v.co, i)
    tree.balance()
    paired = 0
    for i, v in enumerate(verts):
        linked = {e.other_vert(v) for e in v.link_edges}
        if any(j != i and verts[j] not in linked for _, j, d in tree.find_range(v.co, dist)):
            paired += 1
    bm.free()
    return dict(boundary_vertices=len(verts), paired=paired, unpaired=len(verts) - paired)


def mirror_offsets(co, faces, tris, weight, pairs, counts, reach=0.015, rounds=2, normal_rounds=12, min_facing=0.3):
    """Offsets that move weighted vertices onto the X-mirrored surface.

    Use when one side of a symmetric form is clean and the other carries
    narrow ridges, seams or ripples. Each vertex moves along a heavily blurred
    normal (so a ridge's own tilted normals do not steer it) to the outermost
    mirrored surface within `reach`. The offset is blurred only lightly: a
    ridge cancels only when each vertex lands on the mirrored surface itself,
    and a strongly blurred offset leaves the kink in place. Rays that miss, or
    hit a surface facing away by more than `min_facing`, take their neighbours'
    value instead of leaving a spike. Exclude tight features (eyes, lips,
    ears) from `weight`; they rarely match their mirror. Returns ((N, 3)
    offsets, dict(rays, hits, max_mm)).
    """
    from mathutils import Vector
    mirrored = co * np.array([-1.0, 1.0, 1.0])
    bvh = BVHTree.FromPolygons([tuple(v) for v in mirrored], [tuple(t) for t in tris], all_triangles=True)
    n = vertex_normals(co, faces)
    for _ in range(normal_rounds):
        n = 0.5 * n + 0.5 * np.stack([np.bincount(pairs[:, 0], n[pairs[:, 1], a], minlength=len(co))
                                      for a in range(3)], 1) / counts[:, None]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    off = np.zeros(len(co)); ok = np.zeros(len(co))
    for i in np.where(weight > 1e-3)[0]:
        d = Vector(n[i])
        hit, hn, _, dist = bvh.ray_cast(Vector(co[i]) + d * reach, -d, 2 * reach)
        if hit is not None and abs(hn.dot(d)) > min_facing:
            off[i] = reach - dist; ok[i] = 1.0
    w_ok = ok * weight
    num = blur(off * w_ok, pairs, counts, rounds); den = blur(w_ok, pairs, counts, rounds)
    fill = np.where(den > 1e-4, num / np.maximum(den, 1e-4), 0.0)
    return fill[:, None] * n * weight[:, None], dict(rays=int((weight > 1e-3).sum()), hits=int(ok.sum()),
                                                     max_mm=round(float(np.abs(fill * weight).max()) * 1000, 2))


def unfold(co, ef, pairs, counts, protect, limit=100.0, rounds=6, rings=2, iterations=20, lam=0.5):
    """Relax (in all directions) around edges whose dihedral angle exceeds `limit` degrees.

    Normal-only smoothing cannot untwist a fold. Use a low `limit` (about 40)
    on a sparse seam ring, where slivers fold sharply but stay small, and keep
    `protect` = 1 everywhere else. Relaxing shrinks the region slightly; restore
    widths afterwards with `restore_column_width`.
    """
    for _ in range(rounds):
        bad = (crease_degrees(co, ef) > limit).astype(float) * (1 - protect)
        if bad.sum() == 0:
            break
        for _ in range(rings):
            bad = np.maximum(bad, (np.bincount(pairs[:, 0], bad[pairs[:, 1]], minlength=len(co)) > 0) * (1 - protect))
        co = relax(co, pairs, counts, bad, iterations=iterations, lam=lam)
    return co


def widest_sections(co, tris, zs, y_range=(-0.05, 0.04, 0.005), cap=None, reach=0.5):
    """Widest left-right ray section through a column at each height.

    A column's front-to-back centre drifts with height (a neck leans forward),
    so one fixed plane under-reads it. Scan planes y over `y_range` (from, to,
    step) and keep the widest hit. `cap` drops sections wider than a column can
    be (a jaw or shoulder caught by the ray). Returns [(z, width, centre x)].
    """
    from mathutils import Vector
    bvh = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tris], all_triangles=True)
    out = []
    for z in zs:
        best = (0.0, 0.0)
        for y in np.arange(y_range[0], y_range[1] + 1e-9, y_range[2]):
            l = bvh.ray_cast(Vector((reach, y, z)), Vector((-1, 0, 0)), 2 * reach)[0]
            r = bvh.ray_cast(Vector((-reach, y, z)), Vector((1, 0, 0)), 2 * reach)[0]
            if l and r and l.x - r.x > best[0] and (cap is None or l.x - r.x < cap):
                best = (l.x - r.x, (l.x + r.x) / 2)
        out.append((float(z), best[0], best[1]))
    return out


def restore_column_width(co, tris, zs, target_widths, weight, max_step=1.06, passes=4, **section_kw):
    """Scale a column's x about the midline, height by height, back to `target_widths`.

    Mirroring, relaxing and smoothing all narrow a column by a few millimetres.
    Measure the widths before those passes (`widest_sections`), then call this.
    Each pass clamps the ratio to `max_step` and averages it over neighbouring
    heights, so it never adds a step; several passes are needed because a
    blurred `weight` under-applies each one. Only widens. Returns (co, total
    scale applied at the most-scaled height).
    """
    co = co.copy(); total = np.ones(len(zs))
    for _ in range(passes):
        now = np.array([w for _, w, _ in widest_sections(co, tris, zs, **section_kw)])
        ratio = np.clip(np.where(now > 0, target_widths / np.maximum(now, 1e-9), 1.0), 1.0, max_step)
        ratio = np.convolve(np.pad(ratio, 1, mode="edge"), np.ones(3) / 3, mode="valid")
        co[:, 0] *= 1 + (np.interp(co[:, 2], zs, ratio) - 1) * weight
        total *= ratio
    return co, float(total.max())


def feature_push_offsets(co, centre, direction, amount, half_width, z_ramp, z_fade, gate=None, flatness=4):
    """A smooth, broad push of one feature (for example more chin projection).

    `direction` is a unit vector (a chin goes forward and slightly down).
    The push peaks between `z_ramp[1]` and `z_fade[0]`, ramps in from
    `z_ramp[0]` and fades to zero at `z_fade[1]`; end the fade before the next
    feature (the lower lip). Across x it falls off as exp(-(dx/half_width)^flatness):
    a flatness of 4 gives a broad front, while 2 (Gaussian) gives a point.
    `gate` (0..1 per vertex) keeps it off surfaces behind the feature, such
    as the throat. The same offset is added to every shape key.
    """
    z = co[:, 2]
    f = smoothstep(z_ramp[0], z_ramp[1], z) * (1 - smoothstep(z_fade[0], z_fade[1], z))
    f = f * np.exp(-(np.abs(co[:, 0] - centre[0]) / half_width) ** flatness)
    if gate is not None:
        f = f * gate
    return amount * f[:, None] * np.asarray(direction, dtype=float)[None, :]


# --- profile reshaping: shelf blend, crease line, midline channel and keel ---
# Captured from a lower-rear pass (blend a steep top shelf into the form above it,
# cut a fold where an underside meets the next form, deepen a midline cleft)
# and a forehead pass (remove a narrow midline keel). Heightfield operators
# assume a surface seen along one axis: `facing=+1` casts rays from +y toward
# -y (a back surface in glTF imports), `facing=-1` from -y (a front surface).

def view_heightfield(co, tris, xs, zs, facing=1, reach=2.0):
    """y of the first surface hit by rays along -facing*y on an (x, z) grid; NaN on a miss."""
    from mathutils import Vector
    bvh = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tris], all_triangles=True)
    out = np.full((len(xs), len(zs)), np.nan)
    for i, x in enumerate(xs):
        for j, z in enumerate(zs):
            h = bvh.ray_cast(Vector((float(x), facing * reach / 2, float(z))), Vector((0, -facing, 0)), reach)[0]
            if h is not None:
                out[i, j] = h.y
    return out


def grid_lookup(field, xs, zs, px, pz):
    """Bilinear lookup of a regular (x, z) grid at points; NaN cells read as 0."""
    f = np.nan_to_num(field)
    fx = np.clip((px - xs[0]) / (xs[1] - xs[0]), 0, len(xs) - 1.001)
    fz = np.clip((pz - zs[0]) / (zs[1] - zs[0]), 0, len(zs) - 1.001)
    i, j = fx.astype(int), fz.astype(int)
    a, b = fx - i, fz - j
    return (f[i, j] * (1 - a) * (1 - b) + f[i + 1, j] * a * (1 - b)
            + f[i, j + 1] * (1 - a) * b + f[i + 1, j + 1] * a * b)


def shelf_blend_offsets(co, tris, normals, z_peak, z_top, x_max, x_fade, strength=0.6,
                        facing=1, step=0.005, on_surface=0.003):
    """Ease an abrupt shelf between a bulging form and the surface above it (fill only).

    In each vertical column of the surface seen along y, a cubic Hermite runs
    from the form's peak (searched in z_peak, slope 0 there) up to z_top (with
    the slope measured there). Where the surface lies inside that curve, it is
    moved out toward it by `strength` (0..1) along facing*y. Only vertices on
    the visible surface whose normals face the viewer move; columns fade out
    between x_fade = (full, zero) in |x|. Returns (N, 3) offsets.
    """
    xs = np.arange(-x_max, x_max + 1e-9, step)
    zs = np.arange(z_peak[0], z_top + step + 1e-9, step)
    hf = view_heightfield(co, tris, xs, zs, facing) * facing     # depth toward the viewer
    fill = np.zeros_like(hf)
    jt = int(round((z_top - zs[0]) / step))
    for i in range(len(xs)):
        col = hf[i]
        win = (zs >= z_peak[0]) & (zs <= z_peak[1]) & ~np.isnan(col)
        if not win.any() or np.isnan(col[jt]) or np.isnan(col[jt - 1]):
            continue
        jp = np.where(win)[0][np.nanargmax(col[win])]
        y0, y1, span = col[jp], col[jt], zs[jt] - zs[jp]
        m1 = (col[jt] - col[jt - 1]) / step * span
        t = np.clip((zs - zs[jp]) / span, 0, 1)
        h = y0 * (2 * t**3 - 3 * t**2 + 1) + y1 * (-2 * t**3 + 3 * t**2) + m1 * (t**3 - t**2)
        live = (zs > zs[jp]) & (zs < zs[jt]) & ~np.isnan(col)
        fill[i, live] = np.maximum(0, h[live] - col[live])
    px, pz = co[:, 0], co[:, 2]
    surf = grid_lookup(hf, xs, zs, px, pz)
    facing_n = normals[:, 1] * facing
    w = ((np.abs(px) <= x_max) & (pz > z_peak[0]) & (pz < z_top)
         & (co[:, 1] * facing > surf - on_surface) & (facing_n > 0.15)).astype(float)
    w *= smoothstep(x_fade[1], x_fade[0], np.abs(px)) * smoothstep(0.15, 0.45, facing_n)
    off = np.zeros_like(co)
    off[:, 1] = facing * strength * grid_lookup(fill, xs, zs, px, pz) * w
    return off


def underside_end_heights(co, tris, xs, z_range, facing=1, steep=0.8, flat=0.5, step=0.0025):
    """For each x, the z where a form's underside meets the surface below it.

    Walks down each column from the form's peak: once the depth slope
    d(depth)/dz has exceeded `steep` (the underside), the first height where
    it falls below `flat` is the fold. Returns [(x, z or NaN)]. Place a crease
    here, not partway up the underside: a crease cut into the sloped underside
    shades as jagged wedges on a coarse mesh.
    """
    zs = np.arange(z_range[0], z_range[1] + 1e-9, step)
    hf = view_heightfield(co, tris, xs, zs, facing) * facing
    out = []
    for x, col in zip(xs, hf):
        d = np.gradient(col, step)
        if np.all(np.isnan(col)):
            out.append((float(x), float("nan"))); continue
        i = int(np.nanargmax(col)); seen = False; z = float("nan")
        while i > 0:
            i -= 1
            if np.isnan(d[i]):
                break
            if d[i] > steep:
                seen = True
            elif seen and d[i] < flat:
                z = float(zs[i]); break
        out.append((float(x), z))
    return out


def crease_line_offsets(co, normals, line, depth, width, rise, x_fade, facing=1, mirror=True):
    """A fold along z = line(x): a crease cut along the normal, with a rounded lip
    above it (the overhanging form) and nothing below.

    `line` is [(x, z), ...] with x increasing (one side; mirrored in |x| when
    `mirror`). x_fade = (inner start, inner full, outer full, outer end). Keep
    `width` at least about the mesh's edge length; the crisp edge belongs in a
    baked groove line run along the same path.
    """
    lx, lz = np.array(line).T
    ax = np.abs(co[:, 0]) if mirror else co[:, 0]
    s = co[:, 2] - np.interp(ax, lx, lz)
    a, b, c, d = x_fade
    lat = smoothstep(a, b, ax) * smoothstep(d, c, ax)
    vis = smoothstep(0.1, 0.4, normals[:, 1] * facing)
    prof = -depth * np.exp(-(s / width) ** 2) + rise * np.exp(-((s - 1.8 * width) / (1.1 * width)) ** 2) * (s > 0)
    return (prof * lat * vis)[:, None] * normals


def midline_channel_offsets(co, depth, half_width, z_full, z_end, facing=1):
    """Deepen a channel along x = 0 (for example a midline channel between two rounded forms): push into the
    form along -facing*y, flat-bottomed across x, full between z_full and
    fading to zero at z_end = (bottom, top)."""
    across = np.clip(1 - (np.abs(co[:, 0]) / half_width) ** 2, 0, 1) ** 2
    along = smoothstep(z_end[0], z_full[0], co[:, 2]) * smoothstep(z_end[1], z_full[1], co[:, 2])
    off = np.zeros_like(co)
    off[:, 1] = -facing * depth * across * along * (co[:, 1] * facing > 0)
    return off


def midline_keel_offsets(co, weight, centre, x_fit=(0.012, 0.035), x_blend=(0.004, 0.016), bin_deg=2.0,
                         window_deg=4.0, max_move=0.002, quartic=True, lower_only=False):
    """Remove a narrow ridge (keel) or groove along the x = 0 midline of a round form.

    In polar coordinates about an axis along x through `centre`, each angle
    bin fits the radius just off the midline (|x| in x_fit) with an even curve
    r = a + b x^2 (+ c x^4) + d dtheta and moves the band nearer than x_fit
    radially onto it. With lower_only a ridge is cut but nothing is raised (a
    raising fit can put a bump on a flatter crown). Run one pass only: a second
    fit reads the blended band back in and drifts.
    """
    rel = co - centre
    r = np.hypot(rel[:, 1], rel[:, 2])
    th = np.degrees(np.arctan2(rel[:, 2], rel[:, 1]))
    ax = np.abs(co[:, 0])
    blend = smoothstep(x_blend[1], x_blend[0], ax) * weight
    fit_pts = (ax >= x_fit[0]) & (ax <= x_fit[1])
    off = np.zeros(len(co))
    todo = blend > 1e-3
    if not todo.any():
        return np.zeros_like(co)
    for t0 in np.arange(th[todo].min(), th[todo].max() + bin_deg, bin_deg):
        here = todo & (np.abs(th - t0) <= bin_deg / 2)
        src = fit_pts & (np.abs(th - t0) <= window_deg)
        if not here.any() or src.sum() < 8:
            continue
        x2 = ax[src] ** 2
        A = np.stack([np.ones(src.sum()), x2, x2 * x2 * quartic, th[src] - t0], axis=1)
        coef = np.linalg.lstsq(A, r[src], rcond=None)[0]
        x2h = ax[here] ** 2
        target = coef[0] + coef[1] * x2h + coef[2] * x2h * x2h + coef[3] * (th[here] - t0)
        off[here] = np.clip(target - r[here], -max_move, 0.0 if lower_only else max_move)
    radial = np.zeros_like(co)
    radial[:, 1] = rel[:, 1] / np.maximum(r, 1e-9); radial[:, 2] = rel[:, 2] / np.maximum(r, 1e-9)
    return (off * blend)[:, None] * radial
