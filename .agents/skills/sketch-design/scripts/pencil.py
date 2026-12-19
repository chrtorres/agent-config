"""Pencil-style technical sheet written as SVG, rendered to PNG with a local Chrome/Chromium.
Sheet.check() reports labels that overlap each other or leave the page; look at the PNG as well."""
import base64
import itertools
import math
import os
import random
import shutil
import subprocess
import cv2

INK, NOTE, RED = "#2f2f32", "#46464c", "#b3322b"
DARK = [(-42, 4.2, 1.8, .7), (20, 5.2, 1.6, .5), (-77, 6.5, 1.4, .4)]     # hatch layers: angle, gap px, width px, opacity
MID = [(-45, 5, 1.4, .6)]
LIGHT = [(-40, 8, 1.0, .35)]


class View:
    """Places mm coordinates on the page: origin (x0, y0) in px, scale in px per mm, y up."""
    def __init__(self, x0, y0, scale): self.x0, self.y0, self.S = x0, y0, scale
    def __call__(self, p): return self.x0+p[0]*self.S, self.y0-p[1]*self.S


def cast(g, d):
    """Shadow band under the upper-left walls of a recess."""
    return g-g.move(d, -d)


class Sheet:
    def __init__(self, width=1600, height=1200, seed=1, font='Purisa, "Comic Neue", "Comic Sans MS", cursive'):
        self.w, self.h, self.font, self.o, self.defs, self.labels = width, height, font, [], [], []
        self.rng, self.n = random.Random(seed), itertools.count()

    def stroke(self, pts, w=1.6, col=INK, op=.85, j=.8, passes=2):
        u = self.rng.uniform
        for _ in range(passes):
            d = []
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                n = max(1, int(math.hypot(x1-x0, y1-y0)/45))
                d += [(x0+(x1-x0)*i/n, y0+(y1-y0)*i/n) for i in range(n)]
            d.append(pts[-1])
            t = " ".join(f"{x+u(-j, j):.1f},{y+u(-j, j):.1f}" for x, y in d)
            self.o.append(f'<polyline points="{t}" fill="none" stroke="{col}" stroke-width="{w*u(.8, 1.15):.2f}" stroke-opacity="{op:.2f}" stroke-linecap="round" stroke-linejoin="round"/>')

    def line(self, V, pts, w=1.0, col=NOTE, op=.5): self.stroke([V(p) for p in pts], w, col, op, .8, 1)

    def edge(self, V, g, w=1.8, col=INK, j=.5, passes=2):
        for r in g.rings():
            self.stroke([V(p) for p in r], w, col, .88, j, passes)

    def shade(self, V, g, layers=LIGHT, col=INK):
        """Hatch a region; strokes are clipped to it."""
        if g.empty:
            return
        i, u = next(self.n), self.rng.uniform
        d = " ".join("M"+" L".join("%.1f %.1f" % V(p) for p in r)+"Z" for r in g.rings())
        self.defs.append(f'<clipPath id="c{i}"><path clip-rule="evenodd" d="{d}"/></clipPath>')
        self.o.append(f'<g clip-path="url(#c{i})">')
        x0, y1 = V(g.bounds[:2])
        x1, y0 = V(g.bounds[2:])
        cx, cy, R = (x0+x1)/2, (y0+y1)/2, math.hypot(x1-x0, y1-y0)/2+6
        for ang, gap, w, op in layers:
            a, t = math.radians(ang), -R
            while t < R:
                px, py = cx-math.sin(a)*t, cy+math.cos(a)*t
                self.stroke([(px-math.cos(a)*R, py-math.sin(a)*R), (px+math.cos(a)*R, py+math.sin(a)*R)], w, col, op*u(.7, 1.15), 1.2, 1)
                t += gap*u(.8, 1.2)
        self.o.append("</g>")

    def recess(self, V, g, depth_look=.35, w=1.8, col=INK):
        """An engraved area: dark hatch, a shadow under the upper-left walls, then the outline."""
        self.shade(V, g, DARK, col)
        self.shade(V, cast(g, depth_look), [(-45, 2.2, 1.9, .85), (30, 2.8, 1.7, .7)])
        self.edge(V, g, w)

    def text(self, x, y, t, size=19, anchor="start", col=NOTE, bold=False):
        wide = len(t)*size*.58
        left = x-{"start": 0, "middle": wide/2, "end": wide}[anchor]
        if t:
            self.labels.append((t, (left, y-size*.8, left+wide, y+size*.2)))
        t = t.replace("&", "&amp;").replace("<", "&lt;")
        self.o.append(f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" text-anchor="{anchor}" fill="{col}"{" font-weight=" + chr(34) + "700" + chr(34) if bold else ""}>{t}</text>')

    def _head(self, x, y, a):
        for da in (2.7, -2.7):
            self.stroke([(x, y), (x+11*math.cos(a+da), y+11*math.sin(a+da))], 1.3, NOTE, .9, .4, 1)

    def dim(self, p, q, t, off=(0, -8), anchor="middle"):
        """Dimension arrow between two page points; the label sits at the middle plus off."""
        self.stroke([p, q], 1.1, NOTE, .9, .5, 1)
        a = math.atan2(q[1]-p[1], q[0]-p[0])
        self._head(*q, a)
        self._head(*p, a+math.pi)
        self.text((p[0]+q[0])/2+off[0], (p[1]+q[1])/2+off[1], t, 19, anchor)

    def leader(self, *pts):
        self.stroke(pts, 1.1, NOTE, .9, .6, 1)
        (a, b), (c, d) = pts[-2:]
        self._head(c, d, math.atan2(d-b, c-a))

    def image(self, rgba, x, y, w, h):
        data = base64.b64encode(cv2.imencode(".png", rgba)[1]).decode()
        self.o.append(f'<image x="{x}" y="{y}" width="{w}" height="{h}" href="data:image/png;base64,{data}"/>')

    def check(self):
        """Label problems as text; an empty list means none were found (widths are estimates)."""
        bad = [f'off the page: "{t}"' for t, b in self.labels if b[0] < 0 or b[1] < 0 or b[2] > self.w or b[3] > self.h]
        for (t, a), (s, b) in itertools.combinations(self.labels, 2):
            if min(a[2], b[2])-max(a[0], b[0]) > 2 and min(a[3], b[3])-max(a[1], b[1]) > 2:
                bad.append(f'overlap: "{t}" / "{s}"')
        return bad

    def save(self, path):
        filt = '''<filter id="pencil" x="-2%" y="-2%" width="104%" height="104%"><feTurbulence type="fractalNoise" baseFrequency=".035" numOctaves="2" seed="3" result="n"/>
<feDisplacementMap in="SourceGraphic" in2="n" scale="2.5" result="d"/><feTurbulence type="fractalNoise" baseFrequency=".8" numOctaves="2" seed="8"/>
<feColorMatrix values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 -2.4 2.2" result="g"/><feComposite in="d" in2="g" operator="in"/></filter>'''
        font = self.font.replace('"', "'")
        with open(path, "w") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" font-family="{font}"><defs>{filt}{"".join(self.defs)}</defs>'
                    f'<rect width="{self.w}" height="{self.h}" fill="#f7f5ee"/><g filter="url(#pencil)">'+"\n".join(self.o)+"</g></svg>")

    def render(self, svg, png):
        """PNG through headless Chrome. Returns False, leaving the SVG, when no browser is found (set CHROME to override)."""
        exe = os.environ.get("CHROME") or next((p for p in map(shutil.which, ("google-chrome", "chromium", "chromium-browser", "chrome")) if p), None)
        if not exe:
            return False
        svg, png = os.path.abspath(svg), os.path.abspath(png)
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={self.w},{self.h}", f"--screenshot={png}", "file://"+svg],
                       check=True, capture_output=True, timeout=120)
        return os.path.exists(png)
