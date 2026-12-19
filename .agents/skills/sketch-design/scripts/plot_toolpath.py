"""Draw chosen layers of a sliced G-code at their real line width, to see whether fine detail survives slicing.
  plot_toolpath.py in.gcode                                     list the layer heights and what each holds
  plot_toolpath.py in.gcode out.png 2.0 2.6 [--box x0,x1,y0,y1] draw layers; with --box also print the plastic laid inside it
Reads PrusaSlicer-style comments (;Z: ;TYPE: ;WIDTH:) and relative or absolute extrusion. Box is in bed coordinates."""
import argparse
import re
import sys

COL = {"External perimeter": "#d95f30", "Perimeter": "#e8b23a", "Overhang perimeter": "#1f4fff", "Top solid infill": "#4c78a8", "Solid infill": "#7b5ea7",
       "Internal infill": "#8fb58f", "Bridge infill": "#cc00cc", "Gap fill": "#222222", "Skirt/Brim": "#999999", "Support material": "#00a0a0", "Support material interface": "#006060"}


def read(path):
    """{layer z: [((x0, y0), (x1, y1), width, type), ...]}; the start-up prime line is skipped."""
    x = y = z = e = 0.0
    w, typ, rel, out, seen = .45, "", False, {}, False
    with open(path, errors="replace") as fh:
        lines = fh.readlines()
    for line in lines:
        if line.startswith(";TYPE:"): typ = line[6:].strip()
        elif line.startswith(";WIDTH:"): w = float(line[7:])
        elif line.startswith(";Z:"): z, seen = float(line[3:]), True
        elif line.startswith("M83"): rel = True
        elif line.startswith("M82"): rel = False
        elif line.startswith("G92"):
            m = re.search(r"E(-?[\d.]+)", line)
            e = float(m.group(1)) if m else e
        elif line[:3] in ("G1 ", "G0 "):
            v = {k: float(n) for k, n in re.findall(r"([XYE])(-?[\d.]+)", line.split(";")[0])}
            nx, ny = v.get("X", x), v.get("Y", y)
            de = v.get("E", 0 if rel else e)-(0 if rel else e)
            if not rel: e = v.get("E", e)
            if de > 0 and (nx, ny) != (x, y) and typ not in ("", "Custom"):
                out.setdefault(round(z, 3), []).append(((x, y), (nx, ny), w, typ))
            x, y = nx, ny
    if not seen:
        raise SystemExit("no ;Z: comments found: slice with PrusaSlicer-style comments on")
    return out


def length_inside(segs, box, step=.05):
    """Extruded line length in mm whose centre lies inside the box."""
    x0, x1, y0, y1 = box
    total = 0.0
    for (ax, ay), (bx, by), _, _ in segs:
        L = ((bx-ax)**2+(by-ay)**2)**.5
        n = max(int(L/step), 1)
        total += L*sum(x0 <= ax+(bx-ax)*(i+.5)/n <= x1 and y0 <= ay+(by-ay)*(i+.5)/n <= y1 for i in range(n))/n
    return total


def draw(layers, zs, path, box=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    fig, ax = plt.subplots(1, len(zs), figsize=(8*len(zs), 8), dpi=110, squeeze=False)
    for a, z in zip(ax[0], zs):
        s = layers[z]
        xs, ys = [p[0] for q in s for p in q[:2]], [p[1] for q in s for p in q[:2]]
        b = box or (min(xs)-1, max(xs)+1, min(ys)-1, max(ys)+1)
        a.set_aspect("equal"); a.set_xlim(b[0], b[1]); a.set_ylim(b[2], b[3]); a.set_title(f"z {z} mm"); fig.canvas.draw()
        pt = a.get_window_extent().width/(b[1]-b[0])*72/fig.dpi
        a.add_collection(LineCollection([q[:2] for q in s], linewidths=[q[2]*pt for q in s], colors=[COL.get(q[3], "#cc00cc") for q in s], capstyle="round"))
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("gcode"); p.add_argument("out", nargs="?"); p.add_argument("z", nargs="*", type=float); p.add_argument("--box")
    o = p.parse_args()
    L = read(o.gcode)
    if not o.out:
        for z, s in sorted(L.items()): print(z, ", ".join(sorted({q[3] for q in s})))
        sys.exit(0)
    box = tuple(map(float, o.box.split(","))) if o.box else None
    missing = [z for z in o.z if round(z, 3) not in L]
    if missing or not o.z:
        raise SystemExit(f"no such layer: {missing}. Layers: {sorted(L)}")
    draw(L, [round(z, 3) for z in o.z], o.out, box)
    if box:
        for z in o.z: print(f"z {z}: {length_inside(L[round(z, 3)], box):.1f} mm of line inside the box")
