"""Check a built model against the approved sketch: the STL's top surface is compared with the sketch's height map. No CAD program needed.
  compare_model.py part.stl heightmap.npz [--sketch-x=x --sketch-y=y] [--tol 0.1] [--max-off 0.003] [--out diff.png]
heightmap.npz holds h (mm, 0 = no part), res (px per mm), x0 (left edge, mm), y1 (top edge, mm), as written by save_heightmap() below.
--sketch-x / --sketch-y say which model axis each sketch axis is: x, y, -x or -y (default x and y). Units are mm and the part sits on z = 0.
Walls are ignored within one pixel. Exit 1 when more than --max-off of the area differs by over --tol; a mirrored export is named."""
import argparse
import sys
import cv2
import numpy as np


def save_heightmap(path, h, res, x0, y1):
    np.savez_compressed(path, h=np.asarray(h, np.float32), res=float(res), x0=float(x0), y1=float(y1))


def read_stl(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    n = int.from_bytes(raw[80:84], "little") if len(raw) >= 84 else -1
    if len(raw) == 84+50*n:
        a = np.frombuffer(raw, np.dtype([("f", "<f4", (12,)), ("a", "<u2")]), n, 84)["f"]
        return a[:, 3:].reshape(-1, 3, 3).astype(float)
    v = [list(map(float, l.split()[1:4])) for l in raw.decode("ascii", "replace").splitlines() if l.strip().startswith("vertex")]
    if not v or len(v) % 3:
        raise SystemExit(f"{path} is not a readable STL")
    return np.array(v).reshape(-1, 3, 3)


def top_surface(tri, shape, res, x0, y1, axes=("x", "y")):
    """Highest surface seen from above on the sketch's grid."""
    ax = {"x": (0, 1), "y": (1, 1), "-x": (0, -1), "-y": (1, -1)}
    (i, si), (j, sj) = ax[axes[0]], ax[axes[1]]
    X, Y, Z = (tri[..., i]*si-x0)*res-.5, (y1-tri[..., j]*sj)*res-.5, tri[..., 2]
    out = np.zeros(shape, np.float32)
    d = (X[:, 1]-X[:, 0])*(Y[:, 2]-Y[:, 0])-(X[:, 2]-X[:, 0])*(Y[:, 1]-Y[:, 0])
    for t in np.flatnonzero(np.abs(d) > 1e-9):                       # vertical walls have no area from above
        a0, a1 = max(int(np.floor(X[t].min())), 0), min(int(np.ceil(X[t].max()))+1, shape[1])
        b0, b1 = max(int(np.floor(Y[t].min())), 0), min(int(np.ceil(Y[t].max()))+1, shape[0])
        if a0 >= a1 or b0 >= b1:
            continue
        u, v = np.meshgrid(np.arange(a0, a1), np.arange(b0, b1))
        w1 = ((u-X[t, 0])*(Y[t, 2]-Y[t, 0])-(X[t, 2]-X[t, 0])*(v-Y[t, 0]))/d[t]
        w2 = ((X[t, 1]-X[t, 0])*(v-Y[t, 0])-(u-X[t, 0])*(Y[t, 1]-Y[t, 0]))/d[t]
        ok = (w1 >= -1e-6) & (w2 >= -1e-6) & (w1+w2 <= 1+1e-6)
        z = Z[t, 0]+w1*(Z[t, 1]-Z[t, 0])+w2*(Z[t, 2]-Z[t, 0])
        s = out[b0:b1, a0:a1]
        s[ok] = np.maximum(s[ok], z[ok])
    return out


def difference(h, m):
    """Height error, forgiving one pixel of wall position in either map."""
    k = np.ones((3, 3), np.uint8)

    def err(a, b):
        lo, hi = cv2.erode(b, k), cv2.dilate(b, k)
        return np.maximum(np.maximum(lo-a, a-hi), 0)
    return np.maximum(err(h, m), err(m, h))


def compare(tri, f, axes=("x", "y"), tol=.1):
    h = f["h"].astype(np.float32)
    m = top_surface(tri, h.shape, float(f["res"]), float(f["x0"]), float(f["y1"]), axes)
    d = difference(h, m)
    area = max(int(((h > 0) | (m > 0)).sum()), 1)
    return float((d > tol).sum()/area), float(d.max()), d


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stl"); p.add_argument("heightmap"); p.add_argument("--sketch-x", default="x"); p.add_argument("--sketch-y", default="y")
    p.add_argument("--tol", type=float, default=.1); p.add_argument("--max-off", type=float, default=.003); p.add_argument("--out")
    o = p.parse_args()
    if {o.sketch_x.strip("-"), o.sketch_y.strip("-")} != {"x", "y"}:
        p.error("--sketch-x and --sketch-y must name different model axes, each x, y, -x or -y")
    tri, f = read_stl(o.stl), np.load(o.heightmap)
    off, worst, d = compare(tri, f, (o.sketch_x, o.sketch_y), o.tol)
    print(f"{off*100:.2f} % of the area differs by more than {o.tol} mm; worst {worst:.2f} mm")
    if o.out:
        cv2.imwrite(o.out, cv2.applyColorMap(np.clip(d/max(worst, 1e-6)*255, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO))
    if off <= o.max_off:
        print("MATCH")
        sys.exit(0)
    flip = lambda a: a[1:] if a[0] == "-" else "-"+a
    for name, axes in (("mirrored left-right", (flip(o.sketch_x), o.sketch_y)), ("mirrored top-bottom", (o.sketch_x, flip(o.sketch_y))), ("turned by 180 degrees", (flip(o.sketch_x), flip(o.sketch_y)))):
        if compare(tri, f, axes, o.tol)[0] <= o.max_off:
            print(f"NO MATCH: the model is {name} compared with the sketch")
            break
    else:
        print("NO MATCH: wrong part, axes, offset or size")
    sys.exit(1)
