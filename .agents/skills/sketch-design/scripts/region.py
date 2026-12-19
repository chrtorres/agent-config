"""2D shapes on a fine pixel grid: union, cut, grow, gaps and wall thickness, with numpy + OpenCV only.
Call set_grid() once with the drawing area in mm. Axes: x right, y up. Shapes that leave the area raise an error
instead of being cut off silently."""
import math
import cv2
import numpy as np

_G = dict(res=20, x0=-100.0, y1=100.0, w=4000, h=4000)


def set_grid(x0, y0, x1, y1, res=40):
    """Drawing area in mm and pixels per mm. 40 px/mm resolves 0.025 mm; use less for big parts."""
    w, h = int(round((x1-x0)*res)), int(round((y1-y0)*res))
    if w*h > 60_000_000:
        raise ValueError(f"grid {w}x{h} is too large: lower res")
    _G.update(res=res, x0=float(x0), y1=float(y1), w=w, h=h)


def grid():
    return dict(_G)


def _dist(m):
    return cv2.distanceTransform(m, cv2.DIST_L2, 5)/_G["res"]


class Region:
    def __init__(self, m):
        self.m = m

    @classmethod
    def poly(cls, *rings, clip=False):
        """Filled polygon(s); overlapping rings cut holes (even-odd)."""
        r, x0, y1, w, h = (_G[k] for k in ("res", "x0", "y1", "w", "h"))
        px = [np.array([((x-x0)*r, (y1-y)*r) for x, y in ring], float) for ring in rings]
        if not clip and any((p.min() < 0) or (p[:, 0].max() > w) or (p[:, 1].max() > h) for p in px):
            raise ValueError("shape leaves the drawing area: enlarge set_grid() or pass clip=True")
        m = np.zeros((h, w), np.uint8)
        cv2.fillPoly(m, [np.round(p*16).astype(np.int32) for p in px], 1, shift=4)
        return cls(m)

    def __and__(self, o): return Region(self.m & o.m)
    def __or__(self, o): return Region(self.m | o.m)
    def __sub__(self, o): return Region(self.m & (1-o.m))

    def grow(self, d):
        """Offset outwards (d > 0) or inwards (d < 0) by d mm."""
        return Region((_dist(1-self.m) <= d).astype(np.uint8)) if d > 0 else Region((_dist(self.m) > -d).astype(np.uint8))

    def move(self, dx, dy):
        r = _G["res"]
        return Region(cv2.warpAffine(self.m, np.float32([[1, 0, dx*r], [0, 1, -dy*r]]), (_G["w"], _G["h"]), flags=cv2.INTER_NEAREST))

    def smooth(self, mm):
        """Round off facets and corners of a traced shape."""
        return Region((cv2.GaussianBlur(self.m*255, (0, 0), mm*_G["res"]) > 127).astype(np.uint8))

    def gap(self, o):
        """Smallest clear distance to another region."""
        return float(_dist(1-self.m)[o.m > 0].min())

    def wall_around(self, o):
        """Smallest wall this region leaves around o."""
        return float(_dist(self.m)[o.m > 0].min())

    def share_thinner_than(self, w):
        """Share of the area whose local width is under w mm. Use it on lines AND on the gaps between them."""
        return 1-self.grow(-w/2).grow(w/2).area/self.area

    def width(self):
        """Width at the fattest spot."""
        return 2*float(_dist(self.m).max())

    @property
    def empty(self): return not self.m.any()

    @property
    def area(self): return float(self.m.sum())/_G["res"]**2

    @property
    def bounds(self):
        ys, xs, r = np.where(self.m.any(1))[0], np.where(self.m.any(0))[0], _G["res"]
        return xs[0]/r+_G["x0"], _G["y1"]-(ys[-1]+1)/r, (xs[-1]+1)/r+_G["x0"], _G["y1"]-ys[0]/r

    @property
    def centroid(self):
        ys, xs = np.nonzero(self.m)
        return xs.mean()/_G["res"]+_G["x0"], _G["y1"]-ys.mean()/_G["res"]

    def rings(self):
        r = _G["res"]
        for c in cv2.findContours(self.m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0]:
            if len(c) > 12:
                q = [((x+.5)/r+_G["x0"], _G["y1"]-(y+.5)/r) for x, y in cv2.approxPolyDP(c, .9, True)[:, 0].tolist()]
                yield q+[q[0]]

    def polygons(self, tol_px=1.05):
        """[[outer, hole, ...], ...] for a CAD or Blender build. One-pixel bumps are dropped: in mesh booleans they
        become zero-area faces and open edges."""
        r = _G["res"]
        cs, hier = cv2.findContours(self.m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)

        def off(a, b, d):
            return abs((b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0]))/(math.hypot(d[0]-a[0], d[1]-a[1])+1e-9)

        def conv(c):
            q = cv2.approxPolyDP(c, .8, True)[:, 0].astype(float).tolist()
            while len(q) > 4:
                o = [off(q[i-1], q[i], q[(i+1) % len(q)]) for i in range(len(q))]
                i = int(np.argmin(o))
                if o[i] >= tol_px:
                    break
                q.pop(i)
            return [[round((x+.5)/r+_G["x0"], 4), round(_G["y1"]-(y+.5)/r, 4)] for x, y in q]
        out = {i: [conv(c)] for i, c in enumerate(cs) if hier[0][i][3] < 0 and len(c) > 12}
        for i, c in enumerate(cs):
            if hier[0][i][3] in out and len(c) > 12:
                out[hier[0][i][3]].append(conv(c))
        return list(out.values())


class Shape:
    """Plain polygon for side views and sections drawn away from the grid."""
    empty = False

    def __init__(self, pts):
        self.p = list(pts)+[pts[0]]
        xs, ys = zip(*pts)
        self.bounds = (min(xs), min(ys), max(xs), max(ys))

    def rings(self):
        yield self.p


def union(gs):
    gs = list(gs)
    out = gs[0]
    for g in gs[1:]:
        out = out | g
    return out


def box(x0, y0, x1, y1): return Region.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def disc(x, y, r, n=72): return Region.poly([(x+r*math.cos(2*math.pi*i/n), y+r*math.sin(2*math.pi*i/n)) for i in range(n)])


def lettering(text, width, x_mid, y_bottom, font=None, fatten=0.0):
    """Text as a Region, scaled to a total width in mm and centred on x_mid. font: a file path, or a family name.
    fatten widens every stroke by that much per side so hairlines stay printable."""
    import os
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    fp = FontProperties(fname=font) if font and os.path.exists(font) else FontProperties(family=[font or "sans-serif"])
    rings = [np.array(q) for q in TextPath((0, 0), text, size=2000, prop=fp).to_polygons()]   # large size: curves stay smooth
    lo, hi = np.vstack(rings).min(0), np.vstack(rings).max(0)
    s = (width-2*fatten)/(hi[0]-lo[0])
    g = Region.poly(*[(q-lo)*s+[x_mid-width/2+fatten, y_bottom+fatten] for q in rings])
    return g.grow(fatten) if fatten else g
