"""Synthetic check of the profile-reshaping operators in surface_ops.

    blender -b --python-exit-code 1 --python profile_reshape_demo.py -- <out-dir>

Two synthetic surfaces (metres), no project data:
* a rear panel seen from +y: two rounded bulges with a steep top shelf,
  a long underside that meets a flat surface below, and a shallow cleft
  between them. It receives shelf_blend_offsets, underside_end_heights,
  crease_line_offsets and midline_channel_offsets;
* a half-cylinder along x with a 3 mm narrow ridge at x = 0, which
  receives midline_keel_offsets.
Writes report.json; exit status is non-zero when any check fails.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import surface_ops as S  # noqa: E402

OUT = Path(sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "profile-reshape-demo")
OUT.mkdir(parents=True, exist_ok=True)
PEAK_Z, TOP_Z = 0.93, 1.12


def grid_mesh(nu, nv):
    idx = np.arange(nu * nv).reshape(nu, nv)
    quads = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], axis=-1).reshape(-1, 4)
    return [quads]


def panel_y(x, z):
    """Two bulges (|x| about 0.08) with a quartic, steep top and a long Gaussian underside."""
    up = np.exp(-((z - PEAK_Z) / 0.06) ** 4)
    down = np.exp(-((z - PEAK_Z) / 0.075) ** 2)
    g = np.where(z >= PEAK_Z, up, down)
    h = np.exp(-((np.abs(x) - 0.08) / 0.055) ** 2)
    return 0.02 + 0.12 * g * h


xs = np.arange(-0.15, 0.1501, 0.004); zs = np.arange(0.70, 1.2001, 0.004)
X, Z = np.meshgrid(xs, zs, indexing="ij")
co = np.stack([X.ravel(), panel_y(X, Z).ravel(), Z.ravel()], axis=1)
faces = grid_mesh(len(xs), len(zs)); tris = S.triangles(faces)
normals = S.vertex_normals(co, faces)
if normals[:, 1].mean() < 0:                      # make the panel face +y
    faces = [f[:, ::-1] for f in faces]; tris = S.triangles(faces); normals = S.vertex_normals(co, faces)
report = {}


def steepest_top_deg(points, x=0.08):
    zz = np.arange(PEAK_Z + 0.02, TOP_Z - 0.01, 0.0025)
    col = S.view_heightfield(points, tris, [x], zz)[0]
    return float(np.degrees(np.arctan(np.nanmax(-np.gradient(col, 0.0025)))))


# 1. shelf blend
before = steepest_top_deg(co)
fill = S.shelf_blend_offsets(co, tris, normals, (0.88, 1.0), TOP_Z, 0.15, (0.11, 0.15), strength=0.6)
blended = co + fill
after = steepest_top_deg(blended)
report.update(shelf_steepest_deg_before=round(before, 1), shelf_steepest_deg_after=round(after, 1),
              shelf_fill_max_mm=round(float(fill[:, 1].max()) * 1000, 2),
              shelf_moved_below_peak_mm=round(float(np.abs(fill[co[:, 2] < PEAK_Z - 0.005]).max()) * 1000, 4),
              shelf_moved_above_top_mm=round(float(np.abs(fill[co[:, 2] >= TOP_Z]).max()) * 1000, 4))

# 2. where the underside ends, against the analytic profile
found = dict(S.underside_end_heights(co, tris, [0.06, 0.08, 0.10], (0.72, 0.99)))
zz = np.arange(0.72, 0.99, 0.0005)
truth = {}
for x in (0.06, 0.08, 0.10):
    d = np.gradient(panel_y(x, zz), 0.0005)
    i = int(np.argmax(panel_y(x, zz))); seen = False
    while i > 0:
        i -= 1
        if d[i] > 0.8: seen = True
        elif seen and d[i] < 0.5: truth[x] = float(zz[i]); break
report.update(fold_found={str(k): round(v, 4) for k, v in found.items()}, fold_truth={str(k): round(v, 4) for k, v in truth.items()})

# 3. crease along the found line
line = [(x, found[x]) for x in (0.06, 0.08, 0.10)]
crease = S.crease_line_offsets(co, normals, line, depth=0.003, width=0.012, rise=0.002, x_fade=(0.03, 0.05, 0.11, 0.14))
signed = (crease * normals).sum(1)
on = np.argmin(np.linalg.norm(co[:, [0, 2]] - [0.08, found[0.08]], axis=1))
lip = np.argmin(np.linalg.norm(co[:, [0, 2]] - [0.08, found[0.08] + 0.0216], axis=1))
far_below = co[:, 2] < found[0.08] - 0.06
report.update(crease_centre_mm=round(float(signed[on]) * 1000, 3), crease_lip_mm=round(float(signed[lip]) * 1000, 3),
              crease_far_below_mm=round(float(np.abs(crease[far_below & (np.abs(co[:, 0]) < 0.12)]).max()) * 1000, 4))

# 4. midline channel
chan = S.midline_channel_offsets(co, depth=0.008, half_width=0.018, z_full=(0.90, 0.965), z_end=(0.88, 1.012))
mid = np.argmin(np.linalg.norm(co[:, [0, 2]] - [0.0, 0.93], axis=1))
report.update(channel_centre_mm=round(float(-chan[mid, 1]) * 1000, 3),
              channel_outside_mm=round(float(np.abs(chan[np.abs(co[:, 0]) > 0.018]).max()) * 1000, 4))

# 5. midline keel on a half-cylinder along x
CEN = np.array([0.0, 0.0, 1.5]); R = 0.08
kx = np.arange(-0.05, 0.0501, 0.001); kt = np.radians(np.arange(0, 180.01, 1.0))
KX, KT = np.meshgrid(kx, kt, indexing="ij")
rad = R + 0.003 * np.exp(-(KX / 0.004) ** 2)
kco = np.stack([KX.ravel(), (rad * np.cos(KT)).ravel(), (CEN[2] + rad * np.sin(KT)).ravel()], axis=1)
excess = lambda p: np.hypot(p[:, 1], p[:, 2] - CEN[2]) - R
keel = S.midline_keel_offsets(kco, np.ones(len(kco)), CEN, max_move=0.004, lower_only=True)
kafter = kco + keel
ridge = np.abs(kco[:, 0]) < 0.0005
report.update(keel_ridge_mm_before=round(float(excess(kco)[ridge].mean()) * 1000, 3),
              keel_ridge_mm_after=round(float(excess(kafter)[ridge].mean()) * 1000, 3),
              keel_moved_off_midline_mm=round(float(np.abs(keel[np.abs(kco[:, 0]) > 0.03]).max()) * 1000, 4),
              keel_raised_any=bool((excess(kafter) > excess(kco) + 1e-9).any()))

checks = {
    "shelf blend makes the top slope at least 3 degrees gentler": before - after >= 3.0,
    "shelf blend only fills (never cuts)": fill[:, 1].min() >= 0,
    "shelf blend leaves the form below its peak and above z_top": report["shelf_moved_below_peak_mm"] < 1e-6 and report["shelf_moved_above_top_mm"] < 1e-6,
    "underside end found within 5 mm of the analytic fold": all(abs(found[x] - truth[x]) < 0.005 for x in truth) and len(truth) == 3,
    "crease cuts about 3 mm on its line": -3.3 < report["crease_centre_mm"] < -2.4,
    "crease has a raised lip above": report["crease_lip_mm"] > 0.8,
    "crease leaves the surface far below untouched": report["crease_far_below_mm"] < 1e-3,
    "channel reaches its depth at the midline": abs(report["channel_centre_mm"] - 8.0) < 0.2,
    "channel stays inside its half-width": report["channel_outside_mm"] < 1e-6,
    "keel ridge cut by at least 70 %": report["keel_ridge_mm_after"] < 0.3 * report["keel_ridge_mm_before"],
    "keel leaves the form off the midline and raises nothing": report["keel_moved_off_midline_mm"] < 1e-6 and not report["keel_raised_any"],
}
checks = {k: bool(v) for k, v in checks.items()}
report["checks"] = checks
(OUT / "report.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
sys.exit(0 if all(checks.values()) else 1)
