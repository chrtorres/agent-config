#!/usr/bin/env python3
"""Score a sliced G-code for stringing risk before it goes on the SD card.

Strings form when the nozzle travels across OPEN AIR (a gap between walls,
the inside of a channel) with molten plastic in it. This script rebuilds each
layer's printed area from its own extrusion moves, then walks every travel
move and measures how much of it passes over air, and whether a retraction
came first.

Reports, per file:
  air_travel_mm        total travel length over air (lower is better)
  air_crossings        travel moves with >= 1 mm over air
  unretracted_cross    of those, how many had no retraction first (worst case)
  temps / fan / retract settings as found in the G-code

Usage:
  check_stringing.py FILE.gcode [FILE.gcode ...] [--max-air-mm N] [--json]
Exit 1 if any file has unretracted crossings or exceeds --max-air-mm.
Pure numpy; no slicer needed. Works on PrusaSlicer, Cura and Simplify3D output
(relative or absolute E).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

RES = 0.1          # raster cell, mm
HALF_W = 0.25      # half extrusion width painted around each extrusion, mm
MIN_AIR = 1.0      # mm of air in one travel that counts as a crossing

NUM = re.compile(r'([XYZEF])([-+]?[0-9]*\.?[0-9]+)')


def parse(path: Path):
    """Yield layers: list of (kind, x0, y0, x1, y1, retracted_before)."""
    x = y = z = e = 0.0
    rel_e = False
    retracted = False
    layers: dict[float, list] = {}
    settings = {}
    for raw in path.read_text(errors='ignore').splitlines():
        if raw.startswith(';'):
            m = re.match(r'; (temperature|first_layer_temperature|retract_length|retract_lift|'
                         r'avoid_crossing_perimeters|wipe|max_fan_speed|layer_height|'
                         r'retract_before_travel|external_perimeters_first) = (.*)', raw)
            if m:
                settings[m.group(1)] = m.group(2).strip()
            continue
        line = raw.split(';', 1)[0].strip()
        if not line:
            continue
        cmd = line.split()[0]
        if cmd == 'M83':
            rel_e = True
        elif cmd == 'M82':
            rel_e = False
        elif cmd == 'G92':
            for k, v in NUM.findall(line):
                if k == 'E':
                    e = float(v)
        elif cmd in ('G0', 'G1'):
            vals = {k: float(v) for k, v in NUM.findall(line)}
            nx, ny, nz = vals.get('X', x), vals.get('Y', y), vals.get('Z', z)
            de = 0.0
            if 'E' in vals:
                de = vals['E'] if rel_e else vals['E'] - e
                e = e + de if rel_e else vals['E']
            moved = (nx, ny) != (x, y)
            if not moved:
                if de < -0.05:
                    retracted = True
                elif de > 0.05:
                    retracted = False
            elif de > 1e-5:
                layers.setdefault(round(nz, 3), []).append(('ext', x, y, nx, ny, False))
                retracted = False
            else:
                if de < -0.05:
                    retracted = True          # retract while moving (wipe)
                layers.setdefault(round(nz, 3), []).append(('trv', x, y, nx, ny, retracted))
            x, y, z = nx, ny, nz
    return layers, settings


def score(path: Path):
    layers, settings = parse(path)
    air_total = 0.0
    crossings = unretracted = 0
    worst = []
    zs = sorted(layers)
    for li, zk in enumerate(zs):
        moves = layers[zk]
        ext = [m for m in moves if m[0] == 'ext']
        if not ext or li == 0:        # skip first layer (prime line / skirt noise)
            continue
        pts = np.array([[m[1], m[2], m[3], m[4]] for m in ext])
        x0 = pts[:, [0, 2]].min() - 2
        y0 = pts[:, [1, 3]].min() - 2
        w = int((pts[:, [0, 2]].max() + 2 - x0) / RES) + 1
        h = int((pts[:, [1, 3]].max() + 2 - y0) / RES) + 1
        if w * h > 6e6:
            continue
        grid = np.zeros((h, w), bool)
        r = int(round(HALF_W / RES))
        for ax, ay, bx, by in pts:
            n = max(2, int(np.hypot(bx - ax, by - ay) / RES) + 1)
            xs = ((np.linspace(ax, bx, n) - x0) / RES).astype(int)
            ys = ((np.linspace(ay, by, n) - y0) / RES).astype(int)
            grid[np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1)] = True
        # dilate the centre lines by half an extrusion width (square kernel)
        base = grid.copy()
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                grid[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] |= \
                    base[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
        for kind, ax, ay, bx, by, ret in moves:
            if kind != 'trv':
                continue
            L = np.hypot(bx - ax, by - ay)
            if L < 0.5:
                continue
            n = int(L / RES) + 1
            xs = ((np.linspace(ax, bx, n) - x0) / RES).astype(int)
            ys = ((np.linspace(ay, by, n) - y0) / RES).astype(int)
            inside = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
            if not inside.any():
                continue          # travel to/from park, not over the part
            occ = grid[ys[inside], xs[inside]]
            # air = empty cells BETWEEN the first and last occupied sample
            idx = np.flatnonzero(occ)
            if idx.size < 2:
                continue
            span = occ[idx[0]:idx[-1] + 1]
            air = (~span).sum() * L / n
            if air <= 0:
                continue
            air_total += air
            if air >= MIN_AIR:
                crossings += 1
                if not ret:
                    unretracted += 1
                worst.append((round(air, 1), zk))
    worst.sort(reverse=True)
    return dict(file=path.name, layers=len(zs), air_travel_mm=round(air_total, 1),
                air_crossings=crossings, unretracted_cross=unretracted,
                worst=worst[:5], settings=settings)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('gcode', nargs='+', type=Path)
    ap.add_argument('--max-air-mm', type=float, default=None,
                    help='fail if total air travel exceeds this')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    bad = False
    out = []
    for p in a.gcode:
        s = score(p)
        out.append(s)
        fail = s['unretracted_cross'] > 0 or (a.max_air_mm is not None and s['air_travel_mm'] > a.max_air_mm)
        bad |= fail
        if not a.json:
            st = s['settings']
            print(f"{'FAIL' if fail else 'ok  '} {s['file']}: air travel {s['air_travel_mm']} mm, "
                  f"{s['air_crossings']} crossings ({s['unretracted_cross']} unretracted) over {s['layers']} layers"
                  f" | T={st.get('temperature','?')} retract={st.get('retract_length','?')}"
                  f" lift={st.get('retract_lift','?')} avoid_crossing={st.get('avoid_crossing_perimeters','?')}"
                  f" wipe={st.get('wipe','?')}")
    if a.json:
        print(json.dumps(out, indent=1))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
