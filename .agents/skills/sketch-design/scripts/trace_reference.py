"""Enlarge part of a reference picture so its shapes can be traced, with a pixel ruler; optionally straighten it or isolate one colour.
  trace_reference.py in.png out.png --crop x,y,w,h --zoom 8
  trace_reference.py in.png out.png --crop x,y,w,h --zoom 8 --base x0,y0,x1,y1     turn the picture so this line is level
  trace_reference.py in.png out.png --crop x,y,w,h --zoom 8 --colour red           show how red each pixel is
Ruler labels are in source pixels along the crop, so traced points can be read straight off."""
import argparse
import math
import cv2
import numpy as np

a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("src"); a.add_argument("out"); a.add_argument("--crop"); a.add_argument("--zoom", type=float, default=6)
a.add_argument("--base", help="two source points that should end up level"); a.add_argument("--colour", choices=["red", "green", "blue", "dark", "light"])
o = a.parse_args()
im = cv2.imread(o.src)
if im is None:
    raise SystemExit(f"cannot read {o.src}")
h, w = im.shape[:2]
x, y, cw, ch = [float(v) for v in o.crop.split(",")] if o.crop else (0, 0, w, h)
M = np.eye(3)
if o.base:
    x0, y0, x1, y1 = [float(v) for v in o.base.split(",")]
    t = math.atan2(y1-y0, x1-x0)
    c, s, mx, my = math.cos(-t), math.sin(-t), (x0+x1)/2, (y0+y1)/2
    M = np.array([[c, -s, mx-c*mx+s*my], [s, c, my-s*mx-c*my], [0, 0, 1]])
Z = np.array([[o.zoom, 0, -x*o.zoom], [0, o.zoom, -y*o.zoom], [0, 0, 1]])
W, H = int(cw*o.zoom), int(ch*o.zoom)
src = im.astype(np.float32)
if o.colour:
    b, g, r = cv2.split(src)
    v = {"red": r-(g+b)/2, "green": g-(r+b)/2, "blue": b-(r+g)/2, "dark": 255-src.mean(2), "light": src.mean(2)}[o.colour]
    v = np.clip(v, 0, None)
    src = cv2.applyColorMap((v/max(float(v.max()), 1e-6)*255).astype(np.uint8), cv2.COLORMAP_INFERNO).astype(np.float32)
res = np.clip(cv2.warpAffine(src, (Z@M)[:2], (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), 0, 255).astype(np.uint8)
step = max(1, int(round(80/o.zoom)))
for v in range(int(x), int(x+cw)+1, step):
    p = int((v-x)*o.zoom); cv2.line(res, (p, 0), (p, 10), (0, 255, 255), 1); cv2.putText(res, str(v), (p+2, 22), 0, .42, (0, 255, 255), 1, cv2.LINE_AA)
for v in range(int(y), int(y+ch)+1, step):
    p = int((v-y)*o.zoom); cv2.line(res, (0, p), (10, p), (0, 255, 255), 1); cv2.putText(res, str(v), (12, p+4), 0, .42, (0, 255, 255), 1, cv2.LINE_AA)
cv2.imwrite(o.out, res)
print(f"{o.out}: {W}x{H}")
