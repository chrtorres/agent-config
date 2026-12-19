"""Split one sliced G-code at a height into two files, so the second colour is a new print on top of the first. For printers without a filament-change command.
  split_colours.py in.gcode <first Z of colour 2> one.gcode two.gcode --park X,Y --prime X,Y0,Y1
Part one ends with the nozzle off and the BED STILL HOT. Part two heats, homes, primes over the old line and continues. The printing moves are not changed.
Needs PrusaSlicer comments, relative extrusion (M83) and retraction at layer changes. Homing must be clear of the part: check that yourself."""
import argparse
import math
import re
import sys


def words(line):
    return {k: float(v) for k, v in re.findall(r"([XYZEF])(-?\d*\.?\d+)", line.split(";")[0])} if line[:3] in ("G1 ", "G0 ") else {}


def setting(lines, name):
    m = next((m for m in (re.match(rf"; {name} = ([\d.]+)", l) for l in lines) if m), None)
    if not m:
        raise SystemExit(f"{name} not found in the file: pass it as an option")
    return float(m.group(1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("source", "z", "one", "two"): ap.add_argument(a)
    ap.add_argument("--park", required=True, help="X,Y beside the part, where waiting plastic may drip")
    ap.add_argument("--prime", required=True, help="X,Y0,Y1 of the priming line, beside the part")
    ap.add_argument("--nozzle", type=float)
    ap.add_argument("--bed", type=float)
    a = ap.parse_args()
    with open(a.source) as fh: L = fh.read().split("\n")
    if not any(l.startswith("M83") for l in L): raise SystemExit("needs relative extrusion (M83)")
    marks = [i for i, l in enumerate(L) if l.startswith(";Z:")]
    k = next((i for i in marks if abs(float(L[i][3:])-float(a.z)) < 1e-6), None)
    if k is None or k == marks[0]: raise SystemExit(f"no layer change at Z {a.z} above the first layer; layers: "+", ".join(L[i][3:] for i in marks))
    z = float(L[k][3:])
    end = next((i for i in range(marks[-1], len(L)) if L[i].startswith(";TYPE:Custom")), None)
    if end is None: raise SystemExit("end block not found (;TYPE:Custom)")
    cut = next((i for i in range(k, end) if "Z" in words(L[i]) and "E" not in words(L[i])), None)
    first = next((i for i in range(k, end) if words(L[i]).get("E", 0) > 0), end)
    if cut is None or cut > first: raise SystemExit("the layer change does not lift before printing: turn on retraction at layer changes")
    back = 0.0
    for l in L[:cut]: back = min(0.0, back+words(l).get("E", 0))
    if back > -.1: raise SystemExit("filament is not retracted at the cut: turn on retraction at layer changes")
    xs, ys, x, y, on = [], [], None, None, False
    for l in L[:end]:
        on = on or (l.startswith(";TYPE:") and "Custom" not in l)
        w = words(l)
        nx, ny = w.get("X", x), w.get("Y", y)
        if on and w.get("E", 0) > 0 and (nx, ny) != (x, y): xs += [x, nx]; ys += [y, ny]
        x, y = nx, ny
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    (px, py), (lx, l0, l1) = ([float(v) for v in s.split(",")] for s in (a.park, a.prime))
    over = lambda X, Ya, Yb: x0-1 < X < x1+1 and max(Ya, Yb) > y0-1 and min(Ya, Yb) < y1+1
    if over(px, py, py): raise SystemExit("the parking place is over the part: drips would land on it")
    if over(lx, l0, l1): raise SystemExit("the priming line crosses the part")
    nozzle, bed = a.nozzle or setting(L, "temperature"), a.bed or setting(L, "bed_temperature")
    go = next(l for l in L[cut:end] if {"X", "Y"} <= set(words(l)))
    gx, gy = words(go)["X"], words(go)["Y"]
    fan = next((l for l in reversed(L[:cut]) if l.startswith(("M106", "M107"))), "M107")
    per = math.pi*(setting(L, "filament_diameter")/2)**2
    prime = abs(l1-l0)*.4*.25*1.1/per                                   # a 0.4 x 0.25 line
    up = z+8
    hold = ["; ---- end of colour 1: nozzle off, BED STILL HOT so that the part does not let go", "G91", "G1 Z15 F600", "G90", f"G1 X{px:g} Y{py:g} F3000 ; beside the part",
            "M106 S0", "M104 S0", "; change the filament without moving or cooling the part, then print the second file", ""]
    start = ["; colour 2: start ONLY with the first part still on the hot bed", "G90", "M83", f"M140 S{bed:g}", f"M104 S{nozzle:g}", f"M190 S{bed:g}", f"M109 S{nozzle:g}", "G28",
             f"G1 Z{up:g} F600", f"G1 X{lx:g} Y{l0:g} F5000", "G1 Z0.7 F600 ; over the old priming line", f"G1 X{lx:g} Y{l1:g} F1200 E{prime*1.6:.2f}", f"G1 X{lx+.4:g} Y{l1:g} F5000",
             f"G1 X{lx+.4:g} Y{l0:g} F1200 E{prime*1.6:.2f}", f"G1 E{back:g} F2100", f"G1 Z{up:g} F600", f"G1 X{gx:g} Y{gy:g} F6000", "G92 E0", fan, ";LAYER_CHANGE", f";Z:{L[k][3:]}"]
    done = ["; ---- end", "G91", "G1 E-2 F2100", "G1 Z10 F600", "G90", f"G1 X{px:g} Y{py:g} F3000", "M106 S0", "M104 S0", "M140 S0", "M84", ""]
    for path, part in ((a.one, L[:cut]+hold), (a.two, start+L[cut:end]+done)):
        with open(path, "w") as fh: fh.write("\n".join(part))
    grams = [sum(words(l).get("E", 0) for l in p)*per*setting(L, "filament_density")/1000 for p in (L[:cut], L[cut:end])]
    print(f"colour 1 up to the layer below Z {z:g}: {grams[0]:.1f} g; colour 2 from Z {z:g}: {grams[1]:.1f} g; part X {x0:.0f}-{x1:.0f} Y {y0:.0f}-{y1:.0f}; nozzle {nozzle:g}, bed {bed:g}")


if __name__ == "__main__":
    sys.exit(main())
