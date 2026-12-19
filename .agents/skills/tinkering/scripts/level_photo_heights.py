#!/usr/bin/env python3
"""Heights from ONE photo taken with the phone level on the same surface the objects stand on.

With a level camera the image centre row is the camera's height, and a point at height z on an object whose image
scale is s (px per mm, set by its distance) appears at row  y = c + (h_cam - z) * s.  So:
  * a REFERENCE of known height standing on the surface gives its own scale s = (bottom - top) / height and the camera
    height h_cam = (bottom - c) / s; two references at different distances cross-check h_cam;
  * a TARGET's rows give heights z = h_cam - (y - c) / s, once its scale is known: from a known dimension of the target
    itself (fixed or a min..max range, e.g. a card thickness band), or given directly. Rows near c barely depend on s.
Rows are pixel rows in the upright (EXIF-transposed) image; read them with brightness profiles for +/- 1 px.

Input JSON (see --example):
  {"image_rows": 1512, "centre_row": null,
   "references": [{"name": "...", "top": 539.5, "bottom": 1189.5, "height_mm": 88.75}],
   "targets": [{"name": "...", "rows": {"top": 679.5, "bottom": 1057.5},
                "scale": {"span": ["top", "bottom"], "mm": [35, 39]}}]}       (or "scale": {"px_per_mm": [9.7, 10.8]})
Output: camera height per reference, the mean and spread, and each target row's height range above the surface (mm).
Usage: level_photo_heights.py input.json [--json]   |   level_photo_heights.py --example
"""
import sys, json, argparse

EXAMPLE = {"image_rows": 1512, "centre_row": None,
           "references": [{"name": "standing part, 88.75 tall", "top": 539.5, "bottom": 1189.5, "height_mm": 88.75},
                          {"name": "flash drive standing on its plug, ~68.8 tall", "top": 697.0, "bottom": 1157.0, "height_mm": 68.8}],
           "targets": [{"name": "card", "rows": {"top": 679.5, "board_top": 702.5, "board_bottom": 721.3, "bottom": 1057.5},
                        "scale": {"span": ["top", "bottom"], "mm": [35, 39]}}]}


def solve(d):
    c = d.get('centre_row') or d['image_rows'] / 2.0
    refs = []
    for r in d['references']:
        s = (r['bottom'] - r['top']) / r['height_mm']
        refs.append(dict(name=r['name'], px_per_mm=s, camera_height_mm=(r['bottom'] - c) / s))
    hs = [r['camera_height_mm'] for r in refs]; h = sum(hs) / len(hs)
    out = dict(centre_row=c, references=refs, camera_height_mm=h, camera_height_spread_mm=max(hs) - min(hs), targets=[])
    for t in d.get('targets', []):
        sc = t['scale']
        if 'px_per_mm' in sc:
            lo, hi = sc['px_per_mm']
        else:
            a, b = sc['span']; px = abs(t['rows'][b] - t['rows'][a]); mm = sc['mm']
            mm = mm if isinstance(mm, list) else [mm, mm]
            lo, hi = px / max(mm), px / min(mm)
        rows = {}
        for k, y in t['rows'].items():
            z1, z2 = h - (y - c) / lo, h - (y - c) / hi
            rows[k] = [min(z1, z2), max(z1, z2)]
        out['targets'].append(dict(name=t['name'], px_per_mm=[lo, hi], heights_mm=rows))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('input', nargs='?')
    ap.add_argument('--json', action='store_true'); ap.add_argument('--example', action='store_true')
    a = ap.parse_args(argv)
    if a.example:
        print(json.dumps(EXAMPLE, indent=1)); return 0
    r = solve(json.load(open(a.input)))
    if a.json:
        print(json.dumps(r, indent=1)); return 0
    for ref in r['references']:
        print(f"reference {ref['name']}: {ref['px_per_mm']:.2f} px/mm -> camera height {ref['camera_height_mm']:.1f} mm")
    print(f"camera height {r['camera_height_mm']:.1f} mm (references agree within {r['camera_height_spread_mm']:.1f} mm)")
    for t in r['targets']:
        print(f"{t['name']}: scale {t['px_per_mm'][0]:.2f}..{t['px_per_mm'][1]:.2f} px/mm")
        for k, (lo, hi) in t['heights_mm'].items():
            print(f"  {k:<14} {lo:6.1f} .. {hi:6.1f} mm above the surface")
    return 0


if __name__ == '__main__':
    sys.exit(main())
