#!/usr/bin/env python3
"""Pick a print pose for each STL before slicing, and catch inside-out meshes.

For every STL this scores six candidate poses (as modelled, X +/-90, X 180,
Y +/-90) by DOWN-FACING OVERHANG AREA: triangles whose normal points more than
about 45 degrees below horizontal and that do not sit on the bed. A large
number means the slicer will lay plastic into air (a cantilever lip, a
floating feature), which prints as spaghetti that looks like stringing.

Choice rule:
  * among poses within 10 % of the lowest overhang, the LOWEST part wins;
  * a pose may not stand the part taller than max(modelled height, --max-height);
  * stay as modelled unless the best pose removes > 25 % and > --min-gain mm2;
  * --keep-flat NAME... keeps plates whose joints were designed flat (laps, tongues).

It also reports the signed volume: a negative value means the mesh is inside
out (typically a mirror applied without reversing the faces). Slicers often
repair that silently, but every overhang/normal check on it is wrong.

Usage:
  choose_print_pose.py part.stl [more.stl ...] [--json] [--keep-flat GLOB ...]
Prints one line per file with the slicer flags to apply (PrusaSlicer/Orca CLI:
--rotate-x / --rotate-y). Exit 1 if any mesh is inside out.
Pure numpy; binary and ASCII STL.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import struct
import sys
from pathlib import Path

import numpy as np

POSES = [(), ('--rotate-x', '90'), ('--rotate-x', '-90'), ('--rotate-x', '180'),
         ('--rotate-y', '90'), ('--rotate-y', '-90')]
DOWN_NZ = -0.7      # normal z below this = overhang steeper than ~45 deg
BED_TOL = 0.3       # mm; faces this close to the lowest point rest on the bed


def load_stl(path: Path) -> np.ndarray:
    """Return (n, 3, 3) float triangles."""
    b = path.read_bytes()
    if len(b) >= 84:
        n = struct.unpack('<I', b[80:84])[0]
        if 84 + n * 50 == len(b):
            a = np.frombuffer(b[84:84 + n * 50],
                              dtype=np.dtype([('n', '<3f4'), ('v', '<9f4'), ('a', '<u2')]))
            return a['v'].reshape(-1, 3, 3).astype(float)
    verts = [list(map(float, ln.split()[1:4])) for ln in b.decode(errors='ignore').splitlines()
             if ln.strip().startswith('vertex')]
    return np.array(verts, float).reshape(-1, 3, 3)


def rotation(pose) -> np.ndarray:
    if not pose:
        return np.eye(3)
    ax, deg = pose[0][-1], np.radians(float(pose[1]))
    c, s = np.cos(deg), np.sin(deg)
    if ax == 'x':
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def signed_volume(tris: np.ndarray) -> float:
    return float(np.einsum('ij,ij->i', tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum() / 6.0)


def overhang_mm2(tris: np.ndarray, pose=()) -> float:
    t = tris @ rotation(pose).T
    nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    area2 = np.linalg.norm(nrm, axis=1)
    nz = nrm[:, 2] / (area2 + 1e-12)
    down = (nz < DOWN_NZ) & (t[:, :, 2].mean(1) > t[:, :, 2].min() + BED_TOL)
    return float(area2[down].sum() / 2.0)


def height(tris: np.ndarray, pose=()) -> float:
    return float(np.ptp((tris @ rotation(pose).T)[:, :, 2]))


def best_pose(tris: np.ndarray, max_height: float = 40.0, min_gain: float = 50.0,
              keep_flat: bool = False) -> dict:
    """Return dict(pose, overhang_before, overhang_after, height_before, height_after)."""
    # inside-out meshes have every normal reversed; score their corrected copy
    if signed_volume(tris) < 0:
        tris = tris[:, ::-1]
    base_oh, h0 = overhang_mm2(tris), height(tris)
    out = dict(pose=[], overhang_before=round(base_oh, 1), overhang_after=round(base_oh, 1),
               height_before=round(h0, 2), height_after=round(h0, 2))
    if keep_flat:
        return out
    cands = []
    for p in POSES:
        h = height(tris, p)
        if h > max(h0, max_height) + 0.01:
            continue
        cands.append((overhang_mm2(tris, p), h, p))
    lo = min(c[0] for c in cands)
    oh, h, pose = min((c for c in cands if c[0] <= lo * 1.1 + 1.0), key=lambda c: (c[1], c[0]))
    if base_oh - oh > max(min_gain, 0.25 * base_oh):
        out.update(pose=list(pose), overhang_after=round(oh, 1), height_after=round(h, 2))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('stl', nargs='+', type=Path)
    ap.add_argument('--max-height', type=float, default=40.0,
                    help='never stand a part taller than max(modelled height, this) mm (default 40)')
    ap.add_argument('--min-gain', type=float, default=50.0,
                    help='minimum overhang removed (mm2) before leaving the modelled pose (default 50)')
    ap.add_argument('--keep-flat', nargs='*', default=[],
                    help='filename globs that must stay as modelled (e.g. lapped tiles)')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    results, inside_out = [], False
    for p in a.stl:
        tris = load_stl(p)
        vol = signed_volume(tris)
        keep = any(fnmatch.fnmatch(p.name, g) for g in a.keep_flat)
        r = best_pose(tris, a.max_height, a.min_gain, keep)
        r.update(file=p.name, signed_volume=round(vol, 1), inside_out=vol < 0, kept_flat=keep)
        inside_out |= vol < 0
        results.append(r)
        if not a.json:
            flags = ' '.join(r['pose']) or '(as modelled)'
            warn = '  !! INSIDE OUT (negative volume) - reverse faces in the build' if vol < 0 else ''
            print(f"{p.name}: {flags}  overhang {r['overhang_before']:.0f} -> {r['overhang_after']:.0f} mm2, "
                  f"height {r['height_before']:.1f} -> {r['height_after']:.1f} mm{warn}")
    if a.json:
        print(json.dumps(results, indent=1))
    return 1 if inside_out else 0


if __name__ == '__main__':
    sys.exit(main())
