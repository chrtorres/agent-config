#!/usr/bin/env python3
"""Find background showing through a drawn or rendered object, and compare two versions of the same view.

  see_through.py NEW.png [--before OLD.png] [--area x,y,w,h] [--smallest 40] [--mark OUT.png]

A hole is background fully enclosed by the object. Background is the clear part of a PNG, or the corner colour of an opaque one.
--area limits the search (0..1). Exit code 1 if NEW still has holes."""
import argparse, sys
import cv2, numpy as np


def background(path):
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if im is None: sys.exit(f"cannot read {path}")
    if im.ndim == 3 and im.shape[2] == 4 and im[..., 3].min() < 40: return im, im[..., 3] < 40
    c = im[..., :3].astype(int) if im.ndim == 3 else np.repeat(im[..., None].astype(int), 3, 2); corner = np.median(np.array([c[0, 0], c[0, -1], c[-1, 0], c[-1, -1]]), axis=0); return im, np.abs(c - corner).max(2) < 10


def holes(path, area=None, smallest=40):
    im, bg = background(path); h, w = bg.shape; n, lab, st, mid = cv2.connectedComponentsWithStats(bg.astype(np.uint8), connectivity=4); x0, y0, x1, y1 = (0, 0, w, h) if not area else (area[0] * w, area[1] * h, (area[0] + area[2]) * w, (area[1] + area[3]) * h); out = []
    for i in range(1, n):
        x, y, a, b, size = st[i]
        if x > 0 and y > 0 and x + a < w and y + b < h and size >= smallest and x0 <= mid[i][0] <= x1 and y0 <= mid[i][1] <= y1: out.append((int(size), (int(x), int(y), int(a), int(b)), i))
    return im, lab, sorted(out, reverse=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("new"); p.add_argument("--before"); p.add_argument("--area", type=lambda s: [float(v) for v in s.split(",")]); p.add_argument("--smallest", type=int, default=40); p.add_argument("--mark"); o = p.parse_args(argv)
    if o.before: print("before:", sum(q[0] for q in holes(o.before, o.area, o.smallest)[2]), "pixels")
    im, lab, found = holes(o.new, o.area, o.smallest); print("now:", sum(q[0] for q in found), "pixels in", len(found), "holes")
    for size, (x, y, w, h), _ in found[:10]: print(f"  {size} at x {x}-{x + w}, y {y}-{y + h}")
    if o.mark: m = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR) if im.ndim == 2 else im[..., :3].copy(); m[np.isin(lab, [q[2] for q in found])] = (0, 0, 255); cv2.imwrite(o.mark, m)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
