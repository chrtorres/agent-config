"""Outlines of a flat engraved part for build_relief.py: one body outline and the areas cut into its top, all to one depth.
  from relief_shapes import save_relief;  save_relief("relief.json", body, cut, thickness, depth)      # body and cut are region.Region
Outlines are found between pixels, so they match the pixel mask that the sketch's checks measured. That mask is up to one pixel wider
than the numbers drawn; Region.polygons() follows pixel centres and is one pixel narrower than the mask.
tol is the simplification in pixels. If build_relief.py reports open edges, save again with another tol, for example .19 or .25."""
import json
import cv2
import numpy as np
from contourpy import contour_generator
from region import grid


def outlines(reg, tol=.22, blur=.8, smallest=.02):
    """Closed rings as [[x, y], ...] in mm; rings under `smallest` mm2 are dropped."""
    g = grid()
    r = g["res"]
    f = np.pad(cv2.GaussianBlur(reg.m.astype(np.float32), (0, 0), blur), 1)
    out = []
    for c in contour_generator(z=f).lines(.5):
        q = cv2.approxPolyDP(c[:-1].astype(np.float32).reshape(-1, 1, 2), tol, True)[:, 0].astype(float)
        if len(q) < 4:
            continue
        p = np.c_[(q[:, 0]-.5)/r+g["x0"], g["y1"]-(q[:, 1]-.5)/r]
        if abs(np.sum(p[:, 0]*np.roll(p[:, 1], -1)-np.roll(p[:, 0], -1)*p[:, 1]))/2 > smallest:
            out.append(np.round(p, 4).tolist())
    return out


def save_relief(path, body, cut, thickness, depth, tol=.22):
    if not 0 < depth < thickness:
        raise ValueError("depth must be between 0 and the thickness")
    if body.wall_around(cut) <= 0 or not (cut-body).empty:
        raise ValueError("the cut reaches the edge of the body: leave a rim")
    rim = outlines(body, tol)
    if len(rim) != 1:
        raise ValueError("the body must be one piece without holes")
    with open(path, "w") as fh:
        json.dump(dict(thickness=thickness, depth=depth, body=rim[0], cut=outlines(cut, tol)), fh)
