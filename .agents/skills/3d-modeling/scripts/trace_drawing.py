"""Track K, trick 3a: trace the strokes of a line drawing into smooth curves (clip 21 shows tracing by hand).

Two commands:
  make   <out-dir> [--px-per-mm 20] [--seed 0]
         Draws our own test ornament (S-scroll, volute spiral, ring, leaf stem) with a known ground truth,
         adds scan-like blur and noise. Writes drawing.png and truth.json (polylines in mm).
  make   ... [--variant ornament|veins] [--stroke 0.6]   (veins = a stem with side veins: T-junctions)
  trace  <drawing.png> <out-dir> [--px-per-mm 20] [--truth truth.json] [--max-err 0.15] [--mean-err 0.05]
         threshold -> skeleton -> split at ends/junctions into ordered paths (loops kept closed)
         -> smoothing spline per path -> curves.json (mm, y up) + overlay.png. With --truth it measures
         every traced point against the truth and the truth against the trace (both ways), the stroke count,
         and smoothness (largest turn per 0.5 mm vs the truth's), and exits 2 if any is off.
Runs with a Python that has scikit-image, SciPy and OpenCV.
"""
import argparse, json, math, os, sys
import cv2
import numpy as np
from scipy.interpolate import splprep, splev
from scipy.spatial import cKDTree
from skimage.morphology import skeletonize


# ---------- the test drawing (our own; nothing traced from anyone else's art) ----------
def truth_strokes(variant="ornament"):
    """Polylines in mm on a 120 x 90 mm sheet, y up."""
    s = []
    if variant == "veins":  # a leaf stem with side veins: T-junctions the tracer has to split cleanly
        x = np.linspace(15, 105, 500)
        s.append(np.c_[x, 45 + 10 * np.sin((x - 15) / 90 * math.pi)])
        for x0, d in ((30, 1), (50, -1), (70, 1), (90, -1)):
            y0 = 45 + 10 * math.sin((x0 - 15) / 90 * math.pi)
            u = np.linspace(0, 1, 200)
            s.append(np.c_[x0 + 18 * u, y0 + d * (22 * u - 6 * u * u)])
        return s
    # S-scroll: two opposite log spirals joined by their outer ends
    def spiral(cx, cy, a, b, t0, t1, sign):
        ts = np.linspace(t0, t1, 400)
        r = a * np.exp(b * ts)
        return np.c_[cx + sign * r * np.cos(ts), cy + sign * r * np.sin(ts)]
    # lower spiral ends pointing up (2.5 pi); the upper one is its point reflection, joined at the outer ends
    low = spiral(35, 45, 2.0, 0.22, 0.0, 2.5 * math.pi, 1)
    up = spiral(0, 0, 2.0, 0.22, 0.0, 2.5 * math.pi, -1)
    up = up + (low[-1] - up[-1])
    s.append(np.vstack([low, up[::-1][1:]]))
    # volute: a single spiral
    s.append(spiral(95, 60, 1.5, 0.18, 0.0, 4 * math.pi, 1))
    # ring
    th = np.linspace(0, 2 * math.pi, 600)[:-1]
    s.append(np.c_[95 + 9 * np.cos(th), 22 + 9 * np.sin(th)])
    # leaf stem: a gentle sine arc
    x = np.linspace(20, 70, 300)
    s.append(np.c_[x, 12 + 4 * np.sin((x - 20) / 50 * math.pi)])
    return s


def cmd_make(a):
    os.makedirs(a.out, exist_ok=True)
    W, H, k = 120, 90, a.px_per_mm
    img = np.full((H * k, W * k), 255, np.uint8)
    strokes = truth_strokes(a.variant)
    for p in strokes:
        pts = np.round(np.c_[p[:, 0] * k, (H - p[:, 1]) * k] * 16).astype(np.int32)  # 4 fractional bits
        closed = np.linalg.norm(p[0] - p[-1]) < 2.0
        cv2.polylines(img, [pts], closed, 0, thickness=int(a.stroke * k), lineType=cv2.LINE_AA, shift=4)
    rng = np.random.default_rng(a.seed)
    img = cv2.GaussianBlur(img, (0, 0), 0.08 * k)
    img = np.clip(img.astype(np.float32) + rng.normal(0, 12, img.shape), 0, 255).astype(np.uint8)
    cv2.imwrite(os.path.join(a.out, "drawing.png"), img)
    json.dump({"sheet_mm": [W, H], "px_per_mm": k, "strokes": [p.round(4).tolist() for p in strokes]},
              open(os.path.join(a.out, "truth.json"), "w"))
    print("made", len(strokes), "strokes")


# ---------- tracing ----------
NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def skeleton_paths(sk):
    pix = set(zip(*np.nonzero(sk)))
    nbrs = lambda p: [(p[0] + dy, p[1] + dx) for dy, dx in NB if (p[0] + dy, p[1] + dx) in pix]
    deg = {p: len(nbrs(p)) for p in pix}
    nodes = {p for p, d in deg.items() if d != 2}
    used, paths = set(), []

    def walk(start, nxt):
        path = [start, nxt]; used.add(frozenset((start, nxt)))
        prev, cur = start, nxt
        while cur not in nodes:
            cand = [q for q in nbrs(cur) if q != prev and frozenset((cur, q)) not in used]
            if not cand:
                break
            cand.sort(key=lambda q: abs(q[0] - cur[0]) + abs(q[1] - cur[1]))  # prefer 4-neighbours
            prev, cur = cur, cand[0]; used.add(frozenset((prev, cur))); path.append(cur)
            if cur == start:
                break
        return path

    for n in nodes:
        for q in nbrs(n):
            if frozenset((n, q)) not in used:
                paths.append((walk(n, q), False))
    for p in pix:  # what is left are closed loops with no end or junction
        for q in nbrs(p):
            if frozenset((p, q)) not in used:
                pts = walk(p, q)
                paths.append((pts, pts[0] == pts[-1]))
    return paths


def resolve_junctions(paths, sk, ink, min_len):
    """Where strokes meet, a skeleton bends toward the branch and leaves a knot of short pieces (measured: 0.26 mm
    error at T-junctions). Trim every path end that runs into a junction by 1.5 stroke widths, then re-join pieces
    that continue straight through the junction (the stem), and run the remaining branch ends straight to the
    junction centre. Returns [(points (row, col) float list, closed)]."""
    width = 2 * float(np.median(cv2.distanceTransform(ink, cv2.DIST_L2, 5)[sk]))
    deg = np.zeros(sk.shape, np.int32)
    for dy, dx in NB:
        deg += np.roll(np.roll(sk, dy, 0), dx, 1)
    J = (sk & (deg >= 3)).astype(np.uint8)
    J = cv2.dilate(J, np.ones((5, 5), np.uint8))
    nj, jlab, _, jcent = cv2.connectedComponentsWithStats(J)
    out, ends = [], []
    for path, closed in paths:
        if closed:
            out.append(([tuple(map(float, q)) for q in path], True)); continue
        if len(path) < min_len:
            continue
        pts = [tuple(map(float, q)) for q in path]
        tags = [int(jlab[path[0]]), int(jlab[path[-1]])]
        trim = int(round(1.5 * width))
        if tags[0] and len(pts) > 2 * trim + 4:
            pts = pts[trim:]
        if tags[1] and len(pts) > 2 * trim + 4:
            pts = pts[:-trim]
        out.append((pts, False)); ends.append(tags)
    # pair ends through each junction: outward tangents nearly opposite -> one continuous stroke
    def outward(pts, at_end):
        a = np.array(pts[-1] if at_end else pts[0]); b = np.array(pts[-12] if at_end else pts[11]) if len(pts) > 12 else np.array(pts[0 if at_end else -1])
        v = a - b; n = np.linalg.norm(v); return v / n if n else v
    merged = True
    while merged:
        merged = False
        best = None
        for i, (pi, ci) in enumerate(out):
            if ci or i >= len(ends):
                continue
            for ei in (0, 1):
                if not ends[i][ei]:
                    continue
                for j in range(len(ends)):
                    if j == i:
                        continue
                    for ej in (0, 1):
                        if ends[j][ej] != ends[i][ei]:
                            continue
                        d = float(np.dot(outward(pi, ei == 1), outward(out[j][0], ej == 1)))
                        if d < -math.cos(math.radians(35)) and (best is None or d < best[0]):
                            best = (d, i, ei, j, ej)
        if best:
            _, i, ei, j, ej = best
            a = out[i][0] if ei == 1 else out[i][0][::-1]       # a ends at the junction
            b = out[j][0] if ej == 0 else out[j][0][::-1]       # b starts at the junction
            ta = ends[i][0] if ei == 1 else ends[i][1]; tb = ends[j][1] if ej == 0 else ends[j][0]
            keep = [x for x in range(len(out)) if x not in (i, j)]
            out = [out[x] for x in keep] + [(a + b, False)]
            ends = [ends[x] for x in keep if x < len(ends)] + [[ta, tb]]
            # closed paths sit before open ones in 'out' only at the start; re-align ends with out
            opens = [x for x in range(len(out)) if not out[x][1]]
            ends = ends[-len(opens):]
            out = [o for o in out if o[1]] + [o for o in out if not o[1]]
            merged = True
    # remaining junction ends: run straight to the junction centre
    nclosed = sum(1 for o in out if o[1])
    res = [o for o in out if o[1]]
    for (pts, _), tags in zip(out[nclosed:], ends):
        if tags[0]:
            c = jcent[tags[0]]; pts = [(float(c[1]), float(c[0]))] + pts
        if tags[1]:
            c = jcent[tags[1]]; pts = pts + [(float(c[1]), float(c[0]))]
        res.append((pts, False))
    return res, width


def smooth(path_px, closed, k):
    pts = np.array([(c, r) for r, c in path_px], float)
    if closed and np.allclose(pts[0], pts[-1]):
        pts = pts[:-1]
    # drop exact repeats
    keep = np.r_[True, np.any(np.diff(pts, axis=0) != 0, axis=1)]
    pts = pts[keep]
    n = len(pts)
    if n < 6:
        return pts
    tck, _ = splprep([pts[:, 0], pts[:, 1]], s=n * 0.6 ** 2, per=1 if closed else 0)
    length = np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1))
    u = np.linspace(0, 1, max(50, int(length / (0.1 * k))))  # one point per 0.1 mm
    x, y = splev(u, tck)
    return np.c_[x, y]


def cmd_trace(a):
    os.makedirs(a.out, exist_ok=True)
    img = cv2.imread(a.drawing, cv2.IMREAD_GRAYSCALE)
    k = a.px_per_mm; H = img.shape[0] / k
    blur = cv2.GaussianBlur(img, (0, 0), 1.0)
    _, ink = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))  # remove noise specks
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink)
    for i in range(1, n):  # drop blobs smaller than a 1 mm stroke piece
        if stats[i, cv2.CC_STAT_AREA] < 0.6 * k * k:
            ink[lab == i] = 0
    sk = skeletonize(ink > 0)
    raw = skeleton_paths(sk)
    raw.sort(key=lambda pc: not pc[1])  # closed loops first (resolve_junctions keeps that order)
    min_len = 2.0 * k  # spurs shorter than 2 mm are skeleton noise at stroke ends
    joined, width_px = resolve_junctions(raw, sk, ink, min_len)
    curves = []
    for path, closed in joined:
        c = smooth(path, closed, k)
        mm = np.c_[c[:, 0] / k, H - c[:, 1] / k]
        curves.append({"closed": bool(closed), "points_mm": mm.round(4).tolist()})
    json.dump({"px_per_mm": k, "curves": curves}, open(os.path.join(a.out, "curves.json"), "w"))
    over = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    for cv in curves:
        p = np.array(cv["points_mm"]); px = np.round(np.c_[p[:, 0] * k, (H - p[:, 1]) * k]).astype(np.int32)
        cv2.polylines(over, [px], cv["closed"], (40, 40, 230), 2, cv2.LINE_AA)
    cv2.imwrite(os.path.join(a.out, "overlay.png"), over)
    rep = {"curves": len(curves), "closed": sum(c["closed"] for c in curves), "stroke_width_mm": round(width_px / k, 3)}
    ok = True
    if a.truth:
        t = json.load(open(a.truth))
        T = np.vstack([np.array(s) for s in t["strokes"]])
        # densify truth to 0.02 mm so nearest-point distance is the distance to the curve
        dense = []
        for s in t["strokes"]:
            s = np.array(s)
            for p, q in zip(s[:-1], s[1:]):
                m = max(1, int(np.linalg.norm(q - p) / 0.02))
                dense.append(p + (q - p) * np.linspace(0, 1, m, endpoint=False)[:, None])
        T = np.vstack(dense)
        A = np.vstack([np.array(c["points_mm"]) for c in curves])
        d_trace = cKDTree(T).query(A)[0]          # every traced point -> truth (invented strokes show here)
        d_truth = cKDTree(A).query(T)[0]          # every truth point -> trace (missed strokes show here)
        rep.update({"max_err_mm": round(float(d_trace.max()), 4), "mean_err_mm": round(float(d_trace.mean()), 4),
                    "truth_max_gap_mm": round(float(d_truth.max()), 4),
                    "truth_covered_pct": round(float((d_truth < 0.3).mean() * 100), 3),
                    "truth_strokes": len(t["strokes"])})
        # Smoothness: the largest turn between successive 0.5 mm steps. A raw pixel skeleton stair-steps
        # (that is what makes a jaggy wire), so it must not turn much more sharply than the true curve does.
        def max_turn(polys):
            worst = 0.0
            for P in polys:
                P = np.asarray(P, float)
                seg = np.linalg.norm(np.diff(P, axis=0), axis=1); cum = np.r_[0, np.cumsum(seg)]
                if cum[-1] < 2:
                    continue
                q = np.c_[np.interp(np.arange(0, cum[-1], 0.5), cum, P[:, 0]), np.interp(np.arange(0, cum[-1], 0.5), cum, P[:, 1])]
                d = np.diff(q, axis=0); ang = np.arctan2(d[:, 1], d[:, 0])
                turn = np.abs((np.diff(ang) + np.pi) % (2 * np.pi) - np.pi)
                if len(turn):
                    worst = max(worst, float(np.degrees(turn.max())))
            return worst
        rep["max_turn_deg_trace"] = round(max_turn([c["points_mm"] for c in curves]), 2)
        rep["max_turn_deg_truth"] = round(max_turn(t["strokes"]), 2)
        # junctions: split strokes meet at a point, so allow one sharp turn where a branch leaves (none in truth)
        ok = (rep["curves"] == rep["truth_strokes"]  # same stroke topology: nothing split, merged, missed or invented
              and rep["max_err_mm"] <= a.max_err and rep["mean_err_mm"] <= a.mean_err and rep["truth_covered_pct"] >= 99.0
              and rep["max_turn_deg_trace"] <= rep["max_turn_deg_truth"] + 8.0)
        rep["limits"] = {"max_err_mm": a.max_err, "mean_err_mm": a.mean_err, "truth_covered_pct_min": 99.0,
                         "max_turn_over_truth_deg": 8.0}
    rep["PASS"] = ok
    json.dump(rep, open(os.path.join(a.out, "trace_report.json"), "w"), indent=1)
    print("TRACE", rep)
    sys.exit(0 if ok else 2)


def main():
    p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("make"); m.add_argument("out"); m.add_argument("--px-per-mm", type=int, default=20)
    m.add_argument("--seed", type=int, default=0); m.add_argument("--variant", default="ornament", choices=["ornament", "veins"])
    m.add_argument("--stroke", type=float, default=0.6, help="pen width in mm")
    t = sp.add_parser("trace"); t.add_argument("drawing"); t.add_argument("out")
    t.add_argument("--px-per-mm", type=int, default=20); t.add_argument("--truth")
    t.add_argument("--max-err", type=float, default=0.15); t.add_argument("--mean-err", type=float, default=0.05)
    a = p.parse_args()
    cmd_make(a) if a.cmd == "make" else cmd_trace(a)


main()
