"""Worked example with made-up data: a luggage tag with an engraved word and star. Copy this file into a version folder and adapt it.
Run: <python> make_sketch.py [out-dir]     -> sketch.svg, sketch.png, geometry.json
Part axes: X across, Y up the page. Units mm."""
import json, math, os, sys
import cv2, numpy as np
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("SKETCH_TOOLS", os.path.join(HERE, "..", "..", "scripts")))
from region import Region, Shape, box, disc, grid, lettering, set_grid, union
from pencil import DARK, INK, LIGHT, MID, NOTE, RED, Sheet, View
from view3d import render
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else HERE
VERSION = "v001"
NOZZLE = 0.4                                             # process limits come first: they decide what can be drawn
MIN_LINE, MIN_GAP = NOZZLE, NOZZLE*.9

# ---------------------------------------------------------------- geometry (mm); everything below is drawn from these numbers
W, H, T, R = 80, 44, 4.0, 6
DEPTH, HOLE = 0.8, 5.0
set_grid(-W/2-4, -H/2-4, W/2+4, H/2+4, res=40)
body = (box(-W/2+R, -H/2, W/2-R, H/2) | box(-W/2, -H/2+R, W/2, H/2-R) | union(disc(sx*(W/2-R), sy*(H/2-R), R) for sx in (1, -1) for sy in (1, -1)))
hole = disc(-W/2+8, 0, HOLE/2)
word = lettering("TAG 7", 40, 6, -2, fatten=.1)
star = Region.poly([(6+r*math.sin(i*math.pi/5), -11+r*math.cos(i*math.pi/5)) for i, r in enumerate([6, 2.6]*5)])
body = body-hole

# ---------------------------------------------------------------- checks: numbers first, drawing second
engraved = word | star
checks = dict(size=[W, H, T], word_mm=[round(b-a, 1) for a, b in zip(word.bounds[:2], word.bounds[2:])], word_to_star=round(word.gap(star), 2),
              edge_wall=round(body.wall_around(engraved), 2), hole_to_word=round(hole.gap(word), 2), too_thin=round(engraved.share_thinner_than(MIN_LINE), 3))
problems = [m for ok, m in ((checks["word_to_star"] >= MIN_GAP, "word and star too close"), (checks["edge_wall"] >= 1.2, "engraving too near the edge"),
                            (checks["too_thin"] <= .03, "lines thinner than the nozzle"), (T-DEPTH >= 1.2, "floor under the engraving too thin")) if not ok]
json.dump(dict(version=VERSION, checks=checks, problems=problems, dims=dict(W=W, H=H, T=T, R=R, depth=DEPTH, hole=HOLE),
               shapes=dict(word=word.polygons(), star=star.polygons())), open(os.path.join(OUT, "geometry.json"), "w"))
print(json.dumps(checks)); print("PROBLEMS:", problems or "none")

# ---------------------------------------------------------------- the sheet
s = Sheet(1500, 1130)
s.text(50, 56, f"Luggage tag {VERSION} - engraved word and star", 32, col=INK, bold=True)
s.text(50, 90, "Pencil sketch for approval. Nothing is modelled yet. Sizes in mm.", 20)
V = View(520, 420, 10)                                   # top view, 10 px per mm
s.shade(V, box(-W/2, -H/2, W/2, -H/2+5) & body, LIGHT); s.edge(V, body, 2.4, passes=3)
s.recess(V, word, .3, 1.4); s.recess(V, star, .3, 1.4, RED)
s.dim(V((-W/2, -H/2-3)), V((W/2, -H/2-3)), f"{W}", (0, 26)); s.dim(V((-W/2-3, H/2)), V((-W/2-3, -H/2)), f"{H}", (-10, 6), "end")
s.text(*V((-31, 14)), f"hole {HOLE:.0f}", anchor="middle"); s.leader(V((-31.5, 13)), V((-32, 3)))
s.text(*V((24, 14.5)), f"cut {DEPTH} deep"); s.leader(V((25, 13.6)), V((19, 8.6)))
g = grid(); Q = 4                                         # 3D view from a height map
m = lambda r: cv2.resize(r.m, None, fx=1/Q, fy=1/Q, interpolation=cv2.INTER_NEAREST).astype(np.float32)
h = np.where(m(engraved) > 0, T-DEPTH, T)*m(body)
s.image(render(h, m(body), m(star), m(word), g["x0"], g["y1"], g["res"]/Q, (1000, 760), 10, -28, 40, (0, 0, 2)), 985, 190, 500, 380)
s.text(50, 790, "CUT THROUGH THE WORD (depth exaggerated)", 22, col=INK, bold=True)
row = word.m[int((g["y1"]-2)*g["res"])]; d = np.flatnonzero(np.diff(row.astype(int))); xs = [(i+1)/g["res"]+g["x0"] for i in d]
prof = [(-W/2, T)]
for a, b in zip(xs[::2], xs[1::2]): prof += [(a, T), (a, T-DEPTH), (b, T-DEPTH), (b, T)]
C = lambda p: (520+p[0]*10, 1010-p[1]*40); sec = Shape(prof+[(W/2, T), (W/2, 0), (-W/2, 0)])
s.shade(C, sec, MID); s.edge(C, sec, 2.2, passes=3); s.dim(C((W/2+2, 0)), C((W/2+2, T)), f"{T:.0f}", (14, 6), "start")
s.text(50, 1095, "Next: approve, or say what to change.", 19)
clashes = s.check(); print("LABELS:", clashes or "ok")
s.save(os.path.join(OUT, "sketch.svg")); print("PNG:", s.render(os.path.join(OUT, "sketch.svg"), os.path.join(OUT, "sketch.png")))
sys.exit(1 if problems or clashes else 0)
