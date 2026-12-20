#!/usr/bin/env python3
"""Variable (adaptive) layer height for headless PrusaSlicer slicing.

The PrusaSlicer command line has no adaptive-layer switch: variable layer height lives
only in a project .3mf, as Metadata/Slic3r_PE_layer_heights_profile.txt. This script
computes that profile from the mesh's surface slopes and writes the .3mf, so the
normal CLI slice (same --load profile) prints fine layers on curves and gentle slopes
and thick layers on vertical walls.

Rule (cusp height): a layer of height h on a surface whose normal has vertical
component |nz| leaves a step of about h*|nz|. Each Z band gets
h = clamp(cusp / |nz|, min, max) using the most sloped facet in that band.
Horizontal faces (|nz| > --flat) do not step and are ignored. Heights change by at
most --ramp per layer so bands blend instead of jumping.
The first layer (and any raft) stays as the profile sets it: the profile starts at
--first.

Usage:
  adaptive_layers.py profile <in.stl> [--min 0.1 --max 0.2 --cusp 0.05 --first 0.2]
      -> prints the (z, h) table and a summary (no slicer needed)
  adaptive_layers.py make-3mf <in.stl> <out.3mf> --slicer <prusa-slicer> --load <profile.ini>
      [same options] [--center X,Y] [--slicer-arg=...]
      -> slicer exports the .3mf (embeds the same profile), then the layer profile is added
  then slice as usual:  <prusa-slicer> --export-gcode --load <profile.ini> <out.3mf> -o x.gcode
  adaptive_layers.py check <file.gcode>  -> histogram of layer heights actually sliced
"""
import argparse, json, re, struct, subprocess, sys, zipfile
from pathlib import Path

import numpy as np

PROFILE_ENTRY = 'Metadata/Slic3r_PE_layer_heights_profile.txt'


def load_stl(path):
    data = Path(path).read_bytes()
    if len(data) >= 84:
        n = struct.unpack('<I', data[80:84])[0]
        if 84 + 50 * n == len(data):
            rec = np.frombuffer(data, dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]),
                                count=n, offset=84)
            return rec['v'].astype(np.float64)
    nums = re.findall(rb'vertex\s+(\S+)\s+(\S+)\s+(\S+)', data)
    if not nums:
        raise SystemExit(f'{path}: not a readable STL')
    return np.array(nums, dtype=np.float64).reshape(-1, 3, 3)


def required_heights(tris, hmin, hmax, cusp, flat, step):
    """Per Z-bin finest height any facet in that bin needs. Returns (z0, req[])."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    nrm = np.cross(b - a, c - a)
    area2 = np.linalg.norm(nrm, axis=1)
    ok = area2 > 1e-12
    nz = np.zeros(len(tris))
    nz[ok] = np.abs(nrm[ok, 2]) / area2[ok]
    z = tris[:, :, 2]
    z0, z1 = z.min(), z.max()
    nb = int(np.ceil((z1 - z0) / step)) + 1
    req = np.full(nb, hmax)
    sel = ok & (nz <= flat) & (nz > 1e-6)
    h = np.clip(cusp / np.maximum(nz[sel], 1e-6), hmin, hmax)
    i0 = np.floor((z[sel].min(axis=1) - z0) / step).astype(int)
    i1 = np.floor((z[sel].max(axis=1) - z0) / step).astype(int)
    span = i1 - i0 + 1
    idx = np.repeat(i0, span) + (np.arange(span.sum()) - np.repeat(np.cumsum(span) - span, span))
    np.minimum.at(req, idx, np.repeat(h, span))
    return z0, z1, req


def build_profile(tris, hmin=0.1, hmax=0.2, cusp=0.05, first=0.2, flat=0.995, ramp=0.04, step=0.01):
    z0, z1, req = required_heights(tris, hmin, hmax, cusp, flat, step)
    top = z1 - z0
    nb = len(req)

    def need(zlo, zhi):  # finest requirement in [zlo, zhi]
        i, j = int(zlo / step), min(nb - 1, int(np.ceil(zhi / step)))
        return req[i:j + 1].min() if j >= i else hmax

    layers = [(0.0, first)]
    z, prev = first, first
    while z < top - 1e-6:
        h = min(hmax, prev + ramp)
        for _ in range(20):  # shrink until the whole layer is covered by its own requirement
            h2 = min(h, need(z, z + h))
            if abs(h2 - h) < 1e-9:
                break
            h = h2
        h = max(hmin, min(h, hmax))
        layers.append((z, h))
        z += h
        prev = h
    # backward pass: limit how fast heights may drop, so thick layers taper into fine ones
    hs = [h for _, h in layers]
    for k in range(len(hs) - 2, 0, -1):
        hs[k] = min(hs[k], hs[k + 1] + ramp)
    # PrusaSlicer drops the whole profile unless its last z is exactly the object top:
    # stretch or fold the final layer so the stack ends at `top`
    zs = np.concatenate([[0.0], np.cumsum(hs)])
    over = zs[-1] - top
    if over > 1e-9:
        hs[-1] -= over
        if hs[-1] < hmin - 1e-9 and len(hs) > 2:  # too thin to print well: merge, or split the pair evenly
            merged = hs[-2] + hs.pop()
            hs[-1] = merged
            if merged > hmax + 1e-9:
                hs[-1] = merged / 2
                hs.append(merged / 2)
    out, z = [], 0.0
    for h in hs:
        out.append((z, h))
        z += h
    return out, top


def profile_text(layers, object_id=1):
    # PrusaSlicer format: z;h pairs, both ends of each constant band
    vals = []
    for z, h in layers:
        vals += [z, h, z + h, h]
    # the slicer checks the last z against the object top to 1e-3 mm: print it exactly
    vals[-2] = sum(h for _, h in layers)
    return f'object_id={object_id}|' + ';'.join(f'{v:.4f}' for v in vals) + '\n'


def summary(layers, top):
    hs = np.array([h for _, h in layers])
    return {'height_mm': round(top, 3), 'layers': len(hs), 'min_h': float(hs.min()), 'max_h': float(hs.max()),
            'fixed_layers_at_max': int(np.ceil(top / hs.max())), 'share_fine': round(float((hs < hs.max() - 1e-6).mean()), 3)}


def add_args(p):
    p.add_argument('stl')
    p.add_argument('--min', type=float, default=0.1, help='finest layer (dog smooth recipe: 0.1)')
    p.add_argument('--max', type=float, default=0.2, help='coarsest layer (proven 0.2)')
    p.add_argument('--cusp', type=float, default=0.05, help='allowed step height on slopes, mm')
    p.add_argument('--first', type=float, default=0.2, help="profile's first_layer_height (object, above raft)")
    p.add_argument('--flat', type=float, default=0.995, help='|nz| above this = horizontal face, ignored')
    p.add_argument('--ramp', type=float, default=0.04, help='max height change between layers')


def cmd_check(path):
    zs = [float(m) for m in re.findall(r'^;Z:([0-9.]+)', Path(path).read_text(errors='ignore'), re.M)]
    d = np.round(np.diff(zs), 2)
    vals, cnt = np.unique(d, return_counts=True)
    print(json.dumps({'layers': len(zs), 'heights': {f'{v:.2f}': int(c) for v, c in zip(vals, cnt)}}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p1 = sp.add_parser('profile'); add_args(p1); p1.add_argument('--table', action='store_true')
    p2 = sp.add_parser('make-3mf'); add_args(p2); p2.add_argument('out')
    p2.add_argument('--slicer', required=True); p2.add_argument('--load', required=True)
    p2.add_argument('--center'); p2.add_argument('--slicer-arg', action='append', default=[])
    p3 = sp.add_parser('check'); p3.add_argument('gcode')
    a = ap.parse_args()
    if a.cmd == 'check':
        return cmd_check(a.gcode)
    tris = load_stl(a.stl)
    layers, top = build_profile(tris, a.min, a.max, a.cusp, a.first, a.flat, a.ramp)
    s = summary(layers, top)
    if a.cmd == 'profile':
        if a.table:
            for z, h in layers:
                print(f'{z:8.3f} {h:.3f}')
        print(json.dumps(s, indent=1))
        return
    cmd = [a.slicer, '--export-3mf', '--load', a.load] + (['--center', a.center] if a.center else []) \
        + a.slicer_arg + [a.stl, '-o', a.out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not Path(a.out).exists():
        sys.exit(f'slicer export failed ({r.returncode}):\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}')
    with zipfile.ZipFile(a.out) as z:
        items = {n: z.read(n) for n in z.namelist() if n != PROFILE_ENTRY}
    with zipfile.ZipFile(a.out, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in items.items():
            z.writestr(n, b)
        z.writestr(PROFILE_ENTRY, profile_text(layers))
    s['out'] = a.out
    print(json.dumps(s, indent=1))


if __name__ == '__main__':
    main()
