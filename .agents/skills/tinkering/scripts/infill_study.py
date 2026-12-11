"""Track B step 2: slice the same parts with every infill pattern and measure time, grams and crossings.

For each part x pattern it runs the PrusaSlicer CLI with one base profile (only fill_pattern changes), then
reads from the G-code itself:
  time_s, grams          the slicer's own estimate lines (footer)
  infill_mm              total length of ';TYPE:Internal infill' extrusion
  crossings_per_layer    mean number of places where a layer's infill path crosses itself (sampled layers).
                         Crossing patterns (grid, honeycomb-ish, cubic) make the nozzle drag over fresh
                         plastic; this is the "line crossings" column from the video, counted not guessed.
and writes infill_table.csv / infill_table.json plus a per-file gcode folder.
usage: python3 infill_study.py --profile base.ini --parts a.stl b.stl --density 20% --out DIR
       [--patterns grid,rectilinear,gyroid,cubic,honeycomb,concentric] [--slicer prusa-slicer]
Exit 2 when a slice fails or a measured value is missing."""
import argparse, csv, json, math, os, re, subprocess, sys
from collections import defaultdict

PATTERNS = "grid,rectilinear,gyroid,cubic,honeycomb,concentric,adaptivecubic,triangles"


def parse_time(s):
    t = 0
    for n, u in re.findall(r"(\d+)\s*([dhms])", s):
        t += int(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u]
    return t


def read_gcode(path):
    """Footer estimates + infill segments per layer (x0, y0, x1, y1)."""
    time_s = grams = None
    layers = defaultdict(list); z = 0.0; x = y = 0.0; e_abs = True; last_e = 0.0; typ = ""
    infill_mm = 0.0
    with open(path, errors="replace") as f:
        for line in f:
            if line.startswith(";"):
                if line.startswith(";TYPE:"):
                    typ = line[6:].strip()
                elif "estimated printing time (normal mode)" in line:
                    time_s = parse_time(line.split("=", 1)[1])
                elif line.startswith("; filament used [g]"):
                    grams = float(line.split("=", 1)[1])
                continue
            c = line.split(";", 1)[0].split()
            if not c:
                continue
            if c[0] == "M83":
                e_abs = False
            elif c[0] == "M82":
                e_abs = True
            elif c[0] == "G92":
                for w in c[1:]:
                    if w[0] == "E":
                        last_e = float(w[1:])
            elif c[0] in ("G0", "G1"):
                nx, ny, ne = x, y, None
                for w in c[1:]:
                    if w[0] == "X": nx = float(w[1:])
                    elif w[0] == "Y": ny = float(w[1:])
                    elif w[0] == "Z": z = float(w[1:])
                    elif w[0] == "E": ne = float(w[1:])
                de = 0.0
                if ne is not None:
                    de = ne - last_e if e_abs else ne
                    if e_abs:
                        last_e = ne
                if de > 0 and typ == "Internal infill" and (nx != x or ny != y):
                    layers[round(z, 3)].append((x, y, nx, ny))
                    infill_mm += math.hypot(nx - x, ny - y)
                x, y = nx, ny
    return time_s, grams, infill_mm, layers


def crossings(segs, cell=2.0):
    """Proper intersections between non-adjacent infill segments of one layer (uniform grid buckets)."""
    grid = defaultdict(list)
    for i, (x0, y0, x1, y1) in enumerate(segs):
        for gx in range(int(min(x0, x1) // cell), int(max(x0, x1) // cell) + 1):
            for gy in range(int(min(y0, y1) // cell), int(max(y0, y1) // cell) + 1):
                grid[(gx, gy)].append(i)

    def cross(a, b):
        (ax, ay, bx, by), (cx, cy, dx, dy) = a, b
        d = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
        if abs(d) < 1e-12:
            return False
        t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / d
        u = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / d
        e = 1e-6
        return e < t < 1 - e and e < u < 1 - e

    seen = set(); n = 0
    for ids in grid.values():
        for p in range(len(ids)):
            for q in range(p + 1, len(ids)):
                i, j = ids[p], ids[q]
                if abs(i - j) <= 1 or (i, j) in seen:
                    continue
                seen.add((i, j))
                if cross(segs[i], segs[j]):
                    n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True); ap.add_argument("--parts", nargs="+", required=True)
    ap.add_argument("--density", default="20%"); ap.add_argument("--out", required=True)
    ap.add_argument("--patterns", default=PATTERNS); ap.add_argument("--slicer", default="prusa-slicer")
    ap.add_argument("--sample-every", type=int, default=5)
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "gcode"), exist_ok=True)
    rows = []; bad = False
    for part in a.parts:
        pn = os.path.splitext(os.path.basename(part))[0]
        for pat in a.patterns.split(","):
            g = os.path.join(a.out, "gcode", f"{pn}__{pat}.gcode")
            p = subprocess.run([a.slicer, "--export-gcode", "--load", a.profile, f"--fill-pattern={pat}",
                                f"--fill-density={a.density}", "--center", "110,110", "-o", g, part],
                               capture_output=True, text=True, timeout=900)
            if p.returncode or not os.path.exists(g):
                print("SLICE FAILED", pn, pat, p.stderr[-500:]); bad = True; continue
            t, grams, inf, layers = read_gcode(g)
            zs = sorted(layers)
            sample = zs[::a.sample_every] or zs
            cr = [crossings(layers[z]) for z in sample]
            row = {"part": pn, "pattern": pat, "density": a.density, "time_s": t, "time": f"{t // 3600}h {t % 3600 // 60}m" if t else None,
                   "grams": grams, "infill_m": round(inf / 1000, 2), "infill_layers": len(zs),
                   "crossings_per_layer": round(sum(cr) / len(cr), 1) if cr else 0.0, "gcode": os.path.relpath(g, a.out)}
            if t is None or grams is None:
                bad = True
            rows.append(row); print(json.dumps(row))
    # relative columns per part
    for pn in {r["part"] for r in rows}:
        rr = [r for r in rows if r["part"] == pn]
        tmin = min(r["time_s"] for r in rr); gmin = min(r["grams"] for r in rr)
        for r in rr:
            r["time_vs_fastest"] = round(r["time_s"] / tmin, 3); r["grams_vs_lightest"] = round(r["grams"] / gmin, 3)
    json.dump(rows, open(os.path.join(a.out, "infill_table.json"), "w"), indent=1)
    with open(os.path.join(a.out, "infill_table.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    sys.exit(2 if bad else 0)


if __name__ == "__main__":
    main()
