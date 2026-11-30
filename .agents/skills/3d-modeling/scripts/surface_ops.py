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
