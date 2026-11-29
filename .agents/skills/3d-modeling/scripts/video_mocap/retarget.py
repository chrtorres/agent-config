"""Turn tracked MediaPipe dots into an in-place clip on a humanoid skeleton (joint names in rig.py).

    python retarget.py --rig <rigged.glb> --dots <landmarks.npz> --name <clip> --out <clip.json>
        [--segment t0,t1] [--loop] [--cutoff hz] [--gravity-time] [--treadmill] [--facing auto|left|right]

The clip JSON holds joint rotations, hip height, foot contacts and measured
timing. It holds no frames, landmarks or source names. A separate
<clip>.check.json records the retarget accuracy against the dots.
"""
import argparse
import json
import math
from pathlib import Path

import sys

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.signal import butter, filtfilt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rig import CORE, Rig, mat_q, q_mat

RATE = 60.0
G = 9.81
L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 11, 12, 13, 14, 15, 16
L_PI, R_PI, L_IN, R_IN = 17, 18, 19, 20
L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN, L_HE, R_HE, L_TO, R_TO = 23, 24, 25, 26, 27, 28, 29, 30, 31, 32
NOSE, L_EAR, R_EAR = 0, 7, 8
LEG_SWAP = [(L_KN, R_KN), (L_AN, R_AN), (L_HE, R_HE), (L_TO, R_TO)]
ARM_SWAP = [(L_EL, R_EL), (L_WR, R_WR), (L_PI, R_PI), (L_IN, R_IN), (21, 22)]
# Limb chains (rig joint, landmark at its head, landmark at its tail) for the proportion-free check.
CHAINS = [[("thigh.L", L_HIP, L_KN), ("shin.L", L_KN, L_AN), ("foot.L", None, None)],
          [("thigh.R", R_HIP, R_KN), ("shin.R", R_KN, R_AN), ("foot.R", None, None)],
          [("upper_arm.L", L_SH, L_EL), ("forearm.L", L_EL, L_WR), ("hand.L", None, None)],
          [("upper_arm.R", R_SH, R_EL), ("forearm.R", R_EL, R_WR), ("hand.R", None, None)]]
# Joints compared with the dots: rig joint -> MediaPipe landmark.
COMPARE = {"upper_arm.L": L_SH, "upper_arm.R": R_SH, "forearm.L": L_EL, "forearm.R": R_EL,
           "hand.L": L_WR, "hand.R": R_WR, "thigh.L": L_HIP, "thigh.R": R_HIP,
           "shin.L": L_KN, "shin.R": R_KN, "foot.L": L_AN, "foot.R": R_AN}


def unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)


def smoothstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def frame(a, b):
    """Orthonormal basis with columns (a, b orthogonalised, a x b)."""
    a = unit(a)
    b = unit(b - a * np.dot(a, b))
    return np.column_stack([a, b, np.cross(a, b)])


def align(a0, b0, a, b):
    return frame(a, b) @ frame(a0, b0).T


def swing(d0, d):
    """Smallest rotation taking unit d0 to unit d."""
    d0, d = unit(d0), unit(d)
    axis = np.cross(d0, d)
    s, c = np.linalg.norm(axis), float(np.dot(d0, d))
    if s < 1e-9:
        return np.eye(3)
    k = axis / s
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])


def qinv(q):
    return q * [-1, -1, -1, 1]


def qslerp(a, b, u):
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > .9995:
        q = a + u * (b - a)
        return q / np.linalg.norm(q)
    th = math.acos(d)
    return (math.sin((1 - u) * th) * a + math.sin(u * th) * b) / math.sin(th)


def lowpass(x, cutoff, rate=None):
    rate = rate or RATE
    if cutoff <= 0 or len(x) < 16:
        return x
    b, a = butter(2, min(cutoff / (rate / 2), .95))
    return filtfilt(b, a, x, axis=0, padlen=min(len(x) - 1, 3 * max(len(a), len(b))))


def repair_swaps(px, world):
    """Undo leg or arm label swaps by comparing each frame with a constant-velocity prediction."""
    swaps = 0
    for pairs in (LEG_SWAP, ARM_SWAP):
        idx = [i for p in pairs for i in p]
        for f in range(2, len(px)):
            predict = 2 * px[f - 1] - px[f - 2]
            same = np.nansum(np.linalg.norm(px[f, idx] - predict[idx], axis=1))
            swapped = px[f].copy()
            for a, b in pairs:
                swapped[[a, b]] = swapped[[b, a]]
            other = np.nansum(np.linalg.norm(swapped[idx] - predict[idx], axis=1))
            if other < .6 * same:
                px[f] = swapped
                w = world[f].copy()
                for a, b in pairs:
                    w[[a, b]] = w[[b, a]]
                world[f] = w
                swaps += 1
    return swaps


def load(path, segment, time_scale):
    d = np.load(path)
    t, px, world, vis = d["t"].astype(float), d["px"].astype(float), d["world"].astype(float), d["vis"].astype(float)
    if "pan" in d.files:
        px = px - d["pan"][:, None, :]          # undo a following camera's pan
    keep = np.isfinite(px[:, 0, 0])
    if segment:
        keep &= (t >= segment[0]) & (t <= segment[1])
    # Film transfers repeat frames; a repeated pose carries no new timing.
    for i in range(1, len(t)):
        if keep[i] and keep[i - 1] and np.nanmax(np.abs(px[i] - px[i - 1])) < 1.5:
            keep[i] = False
    t, px, world, vis = t[keep], px[keep], world[keep], vis[keep]
    t = (t - t[0]) * time_scale
    swaps = repair_swaps(px, world)
    return t, px, world, vis, swaps


def pixels_per_metre(px, world, vis):
    segs = [(L_SH, L_HIP), (R_SH, R_HIP), (L_HIP, L_KN), (R_HIP, R_KN), (L_KN, L_AN), (R_KN, R_AN),
            (L_SH, L_EL), (R_SH, R_EL), (L_EL, L_WR), (R_EL, R_WR)]
    ratios = []
    for a, b in segs:
        p = np.linalg.norm(px[:, a] - px[:, b], axis=1)
        w = np.linalg.norm(world[:, a, :2] - world[:, b, :2], axis=1)
        ok = (vis[:, a] > .5) & (vis[:, b] > .5) & (w > .08)
        ratios.extend((p[ok] / w[ok]).tolist())
    return float(np.median(ratios))


# Lifting tree: (parent landmark, child landmark). Children inherit image-plane position from
# the 2D dots and recover depth from a fixed bone length; the tracker's 3D only gives the sign.
TREE = [(L_HIP, L_KN), (L_KN, L_AN), (L_AN, L_HE), (L_AN, L_TO), (R_HIP, R_KN), (R_KN, R_AN), (R_AN, R_HE), (R_AN, R_TO),
        (L_SH, L_EL), (L_EL, L_WR), (L_WR, L_PI), (L_WR, L_IN), (L_WR, 21),
        (R_SH, R_EL), (R_EL, R_WR), (R_WR, R_PI), (R_WR, R_IN), (R_WR, 22)]


def lift(px, W, s, fps):
    """3D dots in metres whose projection matches the 2D dots exactly (orthographic about the hips)."""
    hip_px = (px[:, L_HIP] + px[:, R_HIP]) / 2
    hip_w = (W[:, L_HIP] + W[:, R_HIP]) / 2
    out = np.empty_like(W)
    out[:, :, 0] = (px[:, :, 0] - hip_px[:, None, 0]) / s
    out[:, :, 1] = -(px[:, :, 1] - hip_px[:, None, 1]) / s
    out[:, :, 2] = W[:, :, 2] - hip_w[:, None, 2]          # torso and head depth from the tracker
    # Bone length: the longest the bone appears in the image (95th percentile), which is its
    # true length whenever it lies across the view. The tracker's own 3D lengths disagree with
    # the 2D dots and would invent depth where there is none.
    lengths = {}
    for a, b in TREE:
        seen = np.linalg.norm(out[:, b, :2] - out[:, a, :2], axis=1)
        lengths[(a, b)] = float(np.percentile(seen, 95))
    for a, b in TREE:
        d_xy = np.linalg.norm(out[:, b, :2] - out[:, a, :2], axis=1)
        room = np.sqrt(np.maximum(lengths[(a, b)] ** 2 - d_xy ** 2, 0))
        # Take the tracker's depth offset, steadied, but never more than the bone length allows.
        tracked = lowpass(W[:, b, 2] - W[:, a, 2], 4., fps)
        out[:, b, 2] = out[:, a, 2] + np.clip(tracked, -room, room)
    return out


def resample(t, values):
    n = int(math.floor(t[-1] * RATE)) + 1
    grid = np.arange(n) / RATE
    return grid, CubicSpline(t, values, axis=0)(grid)


def solve(rig, args):
    seg = [float(v) for v in args.segment.split(",")] if args.segment else None
    t, px, world, vis, swaps = load(args.dots, seg, args.time_scale)
    s = pixels_per_metre(px, world, vis)
    # Camera-aligned metric dots: x right, y up, z toward the camera.
    W = world * [1, -1, -1]
    hip2d = (px[:, L_HIP] + px[:, R_HIP]) / 2
    travel = np.column_stack([(hip2d[:, 0] - hip2d[0, 0]) / s, -(hip2d[:, 1] - hip2d[0, 1]) / s, np.zeros(len(t))])

    # The tracker's depth axis can lean relative to the true vertical. In a side view the
    # body's long axis averages to vertical in the depth plane, so remove that lean.
    axis = unit((W[:, L_SH] + W[:, R_SH]) / 2 - (W[:, L_AN] + W[:, R_AN]) / 2)
    upright = axis[:, 1] > .8
    lean = float(np.median(np.arctan2(axis[upright, 2], axis[upright, 1]))) if upright.sum() > 5 else 0.
    cl, sl = math.cos(lean), math.sin(lean)
    pitch = np.array([[1, 0, 0], [0, cl, sl], [0, -sl, cl]])
    W = np.einsum("ij,ftj->fti", pitch, W)
    if not args.tracker_3d:
        W = lift(px, W, s, 1 / float(np.median(np.diff(t))))

    # Facing: the feet point forward; the shoulders and hips settle the sign if feet are hidden.
    sole_dirs = np.concatenate([W[:, L_TO] - W[:, L_HE], W[:, R_TO] - W[:, R_HE]])
    sole_dirs[:, 1] = 0
    flat = np.linalg.norm(sole_dirs, axis=1) > .08
    left = W[:, L_HIP] - W[:, R_HIP] + W[:, L_SH] - W[:, R_SH]
    trunk_fwd = np.cross(left, [0, 1, 0])
    trunk_fwd[:, 1] = 0
    heading = unit(np.median(unit(sole_dirs[flat]), axis=0)) if flat.sum() > 10 else unit(np.median(unit(trunk_fwd), axis=0))
    if args.facing != "auto":
        heading = np.array([1., 0, 0]) if args.facing == "right" else np.array([-1., 0, 0])
    yaw = math.atan2(heading[0], heading[2])
    c, sn = math.cos(-yaw), math.sin(-yaw)
    R = np.array([[c, 0, sn], [0, 1, 0], [-sn, 0, c]])      # camera-aligned -> rig (forward +Z)

    leg = np.median(np.linalg.norm(W[:, L_HIP] - W[:, L_KN], axis=1) + np.linalg.norm(W[:, L_KN] - W[:, L_AN], axis=1))
    leg = (leg + np.median(np.linalg.norm(W[:, R_HIP] - W[:, R_KN], axis=1) + np.linalg.norm(W[:, R_KN] - W[:, R_AN], axis=1))) / 2
    rig_leg = (np.linalg.norm(rig.rest_world["thigh.L"][:3, 3] - rig.rest_world["shin.L"][:3, 3]) +
               np.linalg.norm(rig.rest_world["shin.L"][:3, 3] - rig.rest_world["foot.L"][:3, 3]))
    k = rig_leg / leg

    P = np.einsum("ij,ftj->fti", R, W) * k
    T = travel @ R.T * k
    grid, P = resample(t, P)
    _, T = resample(t, T)
    P = lowpass(P, args.cutoff)
    T = lowpass(T, args.cutoff)

    rest = rig.rest_world
    rest_rot = {n: rest[n][:3, :3] / np.linalg.norm(rest[n][:3, :3], axis=0) for n in CORE}
    pos0 = {n: rest[n][:3, 3] for n in CORE}
    child = {"hips": "spine", "spine": "chest", "chest": "neck", "neck": "head", "upper_arm.L": "forearm.L",
             "forearm.L": "hand.L", "upper_arm.R": "forearm.R", "forearm.R": "hand.R", "thigh.L": "shin.L",
             "shin.L": "foot.L", "thigh.R": "shin.R", "shin.R": "foot.R", "foot.L": "toe.L", "foot.R": "toe.R"}
    d0 = {n: unit(pos0[c] - pos0[n]) for n, c in child.items()}
    d0["hand.L"], d0["hand.R"] = rest_rot["hand.L"][:, 1], rest_rot["hand.R"][:, 1]
    X, Y, Z = np.eye(3)

    # Neutral head pitch: the nose-to-ears line dips below the facing direction.
    ear = (P[:, L_EAR] + P[:, R_EAR]) / 2
    face = unit(P[:, NOSE] - ear)
    trunk = unit((P[:, L_SH] + P[:, R_SH]) / 2 - (P[:, L_HIP] + P[:, R_HIP]) / 2)
    chest_fwd = unit(np.cross(unit(P[:, L_SH] - P[:, R_SH]), trunk))
    dip = np.arcsin(np.clip(np.einsum("fi,fi->f", face, trunk), -1, 1))
    head_dip = float(np.clip(-np.median(dip), .05, .6))

    frames = []
    hinge_prev = {}
    for f in range(len(grid)):
        p = P[f]
        hipc = (p[L_HIP] + p[R_HIP]) / 2
        sh = (p[L_SH] + p[R_SH]) / 2
        trunk_dir = unit(sh - hipc)
        lh, ls = unit(p[L_HIP] - p[R_HIP]), unit(p[L_SH] - p[R_SH])
        Wr = {}
        Wr["root"] = rest_rot["root"]
        Wr["hips"] = align(d0["hips"], X, trunk_dir, lh) @ rest_rot["hips"]
        Wr["spine"] = align(d0["spine"], X, trunk_dir, unit(lh + ls)) @ rest_rot["spine"]
        Wr["chest"] = align(d0["chest"], X, trunk_dir, ls) @ rest_rot["chest"]
        ear_mid = (p[L_EAR] + p[R_EAR]) / 2
        el = unit(p[L_EAR] - p[R_EAR])
        Wr["neck"] = align(d0["neck"], X, unit(ear_mid - sh), el) @ rest_rot["neck"]
        face_f = unit(p[NOSE] - ear_mid)
        up = unit(np.cross(face_f, el))
        # Raise the facing line by the neutral dip about the ear axis.
        a = head_dip
        up = up * math.cos(a) - face_f * math.sin(a)
        Wr["head"] = align(Y, X, up, el) @ rest_rot["head"]
        chest_forward = unit(np.cross(ls, trunk_dir))
        for side, (SH, EL, WR, PI, IN) in (("L", (L_SH, L_EL, L_WR, L_PI, L_IN)), ("R", (R_SH, R_EL, R_WR, R_PI, R_IN))):
            Wr[f"shoulder.{side}"] = Wr["chest"] @ rest_rot["chest"].T @ rest_rot[f"shoulder.{side}"]
            u, fo = unit(p[EL] - p[SH]), unit(p[WR] - p[EL])
            raw = np.cross(u, fo)
            # A straight arm has no visible hinge; the chest's lateral axis stands in for it.
            hint = -ls - u * np.dot(-ls, u)
            if np.linalg.norm(hint) < .25:
                hint = hinge_prev.get("arm" + side, -X)
            hint = unit(hint)
            bend = np.linalg.norm(raw)
            w = smoothstep(bend, .08, .3) if np.dot(raw, hint) > 0 else 0.
            h = unit(w * unit(raw) + (1 - w) * hint)
            hinge_prev["arm" + side] = h
            Wr[f"upper_arm.{side}"] = align(d0[f"upper_arm.{side}"], -X, u, h) @ rest_rot[f"upper_arm.{side}"]
            Wr[f"forearm.{side}"] = align(d0[f"forearm.{side}"], -X, fo, h) @ rest_rot[f"forearm.{side}"]
            carried = Wr[f"forearm.{side}"] @ rest_rot[f"forearm.{side}"].T @ rest_rot[f"hand.{side}"]
            target = unit((p[PI] + p[IN]) / 2 - p[WR])
            current = carried[:, 1]
            angle = math.acos(np.clip(np.dot(current, target), -1, 1))
            limit = math.radians(45)
            if angle > limit:
                axis = unit(np.cross(current, target))
                target = current * math.cos(limit) + np.cross(axis, current) * math.sin(limit)
            Wr[f"hand.{side}"] = swing(current, target) @ carried
        for side, (HIP, KN, AN, HE, TO) in (("L", (L_HIP, L_KN, L_AN, L_HE, L_TO)), ("R", (R_HIP, R_KN, R_AN, R_HE, R_TO))):
            th, sh_ = unit(p[KN] - p[HIP]), unit(p[AN] - p[KN])
            sole_f = unit(p[TO] - p[HE])
            raw = np.cross(th, sh_)
            # A straight leg has no visible hinge; the pelvis's lateral axis stands in for it.
            hint = lh - th * np.dot(lh, th)
            if np.linalg.norm(hint) < .25:
                hint = hinge_prev.get("leg" + side, X)
            hint = unit(hint)
            bend = np.linalg.norm(raw)
            w = smoothstep(bend, .08, .3) if np.dot(raw, hint) > 0 else 0.
            h = unit(w * unit(raw) + (1 - w) * hint)
            hinge_prev["leg" + side] = h
            Wr[f"thigh.{side}"] = align(d0[f"thigh.{side}"], X, th, h) @ rest_rot[f"thigh.{side}"]
            Wr[f"shin.{side}"] = align(d0[f"shin.{side}"], X, sh_, h) @ rest_rot[f"shin.{side}"]
            Wr[f"foot.{side}"] = align(Z, X, sole_f, h) @ rest_rot[f"foot.{side}"]
            Wr[f"toe.{side}"] = Wr[f"foot.{side}"] @ rest_rot[f"foot.{side}"].T @ rest_rot[f"toe.{side}"]
        local = {}
        for n in CORE:
            if n == "root":
                continue
            parent = rig.parent_name[n]
            pw = Wr[parent] if parent in Wr else rest_rot[parent]
            local[n] = mat_q(pw.T @ Wr[n])
        frames.append(local)

    # Quaternion hemisphere continuity and a light smoothing of residual hinge flicker.
    names = [n for n in CORE if n != "root"]
    Q = np.array([[fr[n] for n in names] for fr in frames])
    for f in range(1, len(Q)):
        flip = np.einsum("ji,ji->j", Q[f], Q[f - 1]) < 0
        Q[f, flip] *= -1
    Q = lowpass(Q, args.cutoff * 1.5)
    Q /= np.linalg.norm(Q, axis=2, keepdims=True)

    # Ground: lowest boot vertex of each foot with the hips at the origin.
    sole_sets = rig.sole_sets()
    sole_bones = {side: sorted({b for b, _ in pts}) for side, pts in sole_sets.items()}
    sole_arr = {side: {b: np.array([np.append(v, 1) for bb, v in pts if bb == b]) for b in sole_bones[side]}
                for side, pts in sole_sets.items()}

    def foot_low(wd, side):
        return min(float((wd[b] @ sole_arr[side][b].T)[1].min()) for b in sole_bones[side])

    def lows(Qf):
        wd = rig.fk(dict(zip(names, Qf)), np.zeros(3))
        return [foot_low(wd, "L"), foot_low(wd, "R")]
    low = np.array([lows(Q[f]) for f in range(len(grid))])
    sole_z = np.zeros((len(grid), 2))
    # Floor: a line through the lower envelope of the heel and toe dots in the source frame.
    pxg = CubicSpline(t, px, axis=0)(grid)
    pts = pxg[:, [L_HE, L_TO, R_HE, R_TO]].reshape(-1, 2)
    keep = np.ones(len(pts), bool)
    for _ in range(5):
        b1, b0 = np.polyfit(pts[keep, 0], pts[keep, 1], 1)
        resid = pts[:, 1] - (b0 + b1 * pts[:, 0])
        keep = resid >= np.percentile(resid, 70)
    floor = lambda x: b0 + b1 * x + float(np.percentile(resid, 97))
    clear = np.column_stack([floor(pxg[:, i, 0]) - pxg[:, i, 1] for i in (L_HE, L_TO, R_HE, R_TO)]) / s * k
    clear = lowpass(clear, args.cutoff)
    foot_clear = np.column_stack([clear[:, :2].min(1), clear[:, 2:].min(1)])
    down = foot_clear.min(1) < max(args.contact_height, 6 / s * k)
    # Grounded frames keep the lowest boot on the floor; flights keep the measured hip arc,
    # shifted to meet the grounded height at take-off and touchdown.
    hips_kin = -low.min(1)
    hips_y = hips_kin.copy()
    if not (args.kinematic_height or args.panning):
        f = 0
        while f < len(grid):
            if down[f]:
                f += 1
                continue
            a = f
            while f < len(grid) and not down[f]:
                f += 1
            b = f                                   # first grounded frame after the flight (or end)
            off_a = hips_kin[a - 1] - T[a - 1, 1] if a > 0 else hips_kin[a] - T[a, 1]
            off_b = hips_kin[b] - T[b, 1] if b < len(grid) else off_a
            u = (np.arange(a, b) - (a - 1)) / max(b - (a - 1), 1)
            hips_y[a:b] = T[a:b, 1] + off_a + (off_b - off_a) * u
    hips_y = lowpass(hips_y, args.cutoff)
    # Never let a boot pass through the floor: lift the hips by any penetration, eased.
    sink = np.maximum(0, -(low + hips_y[:, None]).min(1))
    if sink.any():
        hips_y = hips_y + np.maximum(lowpass(sink, args.cutoff), sink)
    feet = low + hips_y[:, None]

    def runs_of(flags, shortest):
        out, start = [], None
        for f, flag in enumerate(np.append(flags, False)):
            if flag and start is None:
                start = f
            elif not flag and start is not None:
                if (f - start) / RATE >= shortest:
                    out.append([start, f - 1])
                start = None
        return out

    # A small figure jitters by a few pixels; never ask for a tighter contact band than that.
    band = max(args.contact_height, 6 / s * k)

    # A planted foot is near the floor and does not slide along it (a still camera, or one
    # whose pan has been removed).
    vx = np.abs(np.gradient(pxg[:, [L_HE, L_TO, R_HE, R_TO], 0], axis=0)) * RATE / s
    slide = lowpass(np.column_stack([vx[:, :2].min(1), vx[:, 2:].min(1)]), args.cutoff)

    def contacts_of(foot_clear, slide):
        vz = np.abs(np.gradient(foot_clear, axis=0)) * RATE
        return {side: runs_of((foot_clear[:, i] < 2 * band) & (vz[:, i] < .8) &
                              ((slide[:, i] < args.plant_speed) if not args.treadmill else True), .05)
                for i, side in ((0, "L"), (1, "R"))}

    contact = contacts_of(foot_clear, slide)

    # Foot locking: while a foot is planted, bend its leg (two-bone IK in the knee's own
    # plane) so the boot's lowest vertex rests on the floor; ease in and out over 80 ms.
    ramp = max(1, int(.08 * RATE))

    def planted_weight(side):
        weight = np.zeros(len(grid))
        for a_, b_ in contact[side]:
            weight[a_:b_ + 1] = 1
        for _ in range(ramp):
            weight = np.maximum(weight, np.r_[weight[1:], 0] - 1 / ramp)
            weight = np.maximum(weight, np.r_[0, weight[:-1]] - 1 / ramp)
        return weight
    # With both feet planted, lower the hips until the higher boot touches; the IK below then
    # bends the other knee instead of leaving a straight leg hanging above the floor.
    both = np.minimum(planted_weight("L"), planted_weight("R"))
    hips_y = hips_y - both * np.maximum(0, (low.max(1) + hips_y) - np.maximum(0, (low.min(1) + hips_y)))
    for i, side in ((0, "L"), (1, "R")) if not args.no_foot_lock else ():
        weight = planted_weight(side)
        ji = {n: names.index(n) for n in (f"thigh.{side}", f"shin.{side}", f"foot.{side}")}
        for f in np.flatnonzero(weight > 0):
            wd = rig.fk(dict(zip(names, Q[f])), np.array([0, hips_y[f], 0]))
            delta = -foot_low(wd, side) * weight[f]
            H, K, A = (wd[n][:3, 3] for n in (f"thigh.{side}", f"shin.{side}", f"foot.{side}"))
            target = A + np.array([0, delta, 0])
            l1, l2 = np.linalg.norm(K - H), np.linalg.norm(A - K)
            d_vec = target - H
            # Soft reach: lengthening a nearly straight leg makes the knee swing wildly, so ease
            # any extension beyond the current pose toward full reach instead of snapping to it.
            reach = l1 + l2 - 1e-4
            d_now = float(np.linalg.norm(A - H))
            d = float(np.linalg.norm(d_vec))
            if d > d_now:
                room_ = max(reach - d_now, 1e-6)
                d = d_now + room_ * (1 - math.exp(-(d - d_now) / room_))
            d = max(d, abs(l1 - l2) + 1e-4)
            u = unit(d_vec)
            # Knees bend forward: a small forward bias keeps a nearly straight leg's pole stable.
            ahead = wd["hips"][:3, 2] / np.linalg.norm(wd["hips"][:3, 2])
            pole = (K - H) - u * np.dot(K - H, u) + .03 * (ahead - u * np.dot(ahead, u))
            v = unit(pole)
            ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
            K2 = H + l1 * (ca * u + math.sqrt(max(0., 1 - ca * ca)) * v)
            A2 = H + d * u
            rot = lambda m: m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)
            R_thigh, R_shin, R_foot = rot(wd[f"thigh.{side}"]), rot(wd[f"shin.{side}"]), rot(wd[f"foot.{side}"])
            S1 = swing(K - H, K2 - H)
            S2 = swing(S1 @ (A - K), A2 - K2)
            new_thigh, new_shin = S1 @ R_thigh, S2 @ S1 @ R_shin
            R_hips = rot(wd["hips"])
            Q[f, ji[f"thigh.{side}"]] = mat_q(R_hips.T @ new_thigh)
            Q[f, ji[f"shin.{side}"]] = mat_q(new_thigh.T @ new_shin)
            Q[f, ji[f"foot.{side}"]] = mat_q(new_shin.T @ R_foot)
    for f in range(1, len(Q)):
        flip = np.einsum("ji,ji->j", Q[f], Q[f - 1]) < 0
        Q[f, flip] *= -1
    low = np.array([lows(Q[f]) for f in range(len(grid))])
    sink = np.maximum(0, -(low + hips_y[:, None]).min(1))
    if sink.any():
        hips_y = hips_y + np.maximum(lowpass(sink, args.cutoff), sink)
    feet = low + hips_y[:, None]
    first, last = 0, len(grid)
    loop_fix = None
    if args.loop:
        # One or more whole strides between matching left-foot strikes, or the calmest window for idle.
        def distance(a, b):
            return float(np.mean(1 - np.abs(np.einsum("ji,ji->j", Q[a], Q[b])))) + abs(hips_y[a] - hips_y[b])
        if args.loop_window:
            n = int(args.loop_window * RATE)
            best = min(range(int(.3 * RATE), len(grid) - n), key=lambda a: distance(a, a + n))
            first, last = best, best + n
        else:
            strikes = [r[0] for r in contact["L"]]
            pairs = [(a, b) for i, a in enumerate(strikes) for b in strikes[i + 1:i + 1 + args.loop_cycles]
                     if len([x for x in strikes if a <= x < b]) == args.loop_cycles and a >= int(.3 * RATE)
                     and (b - a) / RATE >= .4 * args.loop_cycles]
            if not pairs:
                raise SystemExit(f"{args.name}: no repeated left-foot strike to loop on")
            first, last = min(pairs, key=lambda ab: distance(*ab))
        # Cross-fade the last frames into the frames that led up to the loop start, so the
        # end flows into the start the way the performer actually moved.
        N = last - first
        B = min(int(.3 * RATE), first, N // 3)
        for i in range(B):
            f = last - B + i
            w = smoothstep(np.array((i + 1) / B), 0, 1)
            src = first - B + i
            for j in range(Q.shape[1]):
                Q[f, j] = qslerp(Q[f, j], Q[src, j], float(w))
            hips_y[f] = (1 - w) * hips_y[f] + w * hips_y[src]
            P[f] = (1 - w) * P[f] + w * P[src]
        if B == 0:
            for j in range(Q.shape[1]):
                corr = qmul(Q[first, j], qinv(Q[last, j]))
                for f in range(first, last):
                    Q[f, j] = qmul(qslerp(np.array([0, 0, 0, 1.]), corr, (f - first) / N), Q[f, j])
        loop_fix = round(float(distance(first, last)), 5)
        Q, hips_y, T, P, grid_used = Q[first:last], hips_y[first:last], T[first:last], P[first:last], grid[first:last]
        feet, sole_z, foot_clear, slide = feet[first:last], sole_z[first:last], foot_clear[first:last], slide[first:last]
        contact = contacts_of(foot_clear, slide)
    else:
        grid_used = grid
    t_offset = grid_used[0]

    clip = {"name": args.name, "rate": RATE, "frames": len(Q), "joints": names,
            "rotations": np.round(Q, 6).tolist(),
            "hips": [rig.hips_local(np.array([0, y, 0])).round(5).tolist() for y in hips_y],
            "contacts": {s_: [[round(a / RATE, 4), round((b + 1) / RATE, 4)] for a, b in r] for s_, r in contact.items()},
            "loop": bool(args.loop)}

    # Measured timing for the game, in the performer's own metres.
    span = (T[-1, 2] - T[0, 2]) / k
    duration = len(Q) / RATE
    clip["measured"] = {"speed_mps": None if args.treadmill else round(float(span / duration), 3),
                        "duration_s": round(duration, 3), "scale_to_rig": round(float(k), 4),
                        "time_scale": args.time_scale}
    # Ground speed from the planted foot: it is still on the ground, so the hip's velocity
    # relative to it is the body's travel speed. This holds for panning cameras and treadmills.
    hip_px = (pxg[first:last, L_HIP] + pxg[first:last, R_HIP]) / 2
    rel = []
    for i, side in ((0, "L"), (1, "R")):
        foot_px = (pxg[first:last, [L_HE, L_TO][0] if side == "L" else R_HE] + pxg[first:last, L_TO if side == "L" else R_TO]) / 2
        v = np.gradient(hip_px[:, 0] - foot_px[:, 0]) * RATE / s
        for a_, b_ in contact[side]:
            if b_ - a_ >= 3:
                rel.append(float(np.median(np.abs(v[a_:b_ + 1]))))
    clip["measured"]["speed_from_stance_mps"] = round(float(np.median(rel)), 3) if rel else None
    if args.treadmill or args.panning:
        clip["measured"]["speed_mps"] = clip["measured"]["speed_from_stance_mps"]
    if args.loop and contact["L"]:
        strikes = [r[0] for r in contact["L"]] + [len(Q)]
        clip["measured"]["stride_s"] = round(duration / args.loop_cycles if not args.loop_window else 0, 3) or None
        clip["measured"]["cadence_spm"] = round(120 * args.loop_cycles / duration, 1) if not args.loop_window else None
        stance = [(b - a + 1) / RATE for side in "LR" for a, b in contact[side] if 0 < a and b < len(Q) - 1]
        clip["measured"]["contact_s"] = round(float(np.median(stance)), 3) if stance else None
    airborne = foot_clear.min(1) > band
    flight = None
    runs = runs_of(airborne, .1)
    if runs:
        a, b = max(runs, key=lambda r: r[1] - r[0])
        tt = np.arange(a, b + 1) / RATE
        y = T[a:b + 1, 1] / k
        if len(tt) >= 6:
            c2, c1, c0 = np.polyfit(tt, y, 2)
            flight = {"takeoff_s": round(a / RATE, 3), "touchdown_s": round((b + 1) / RATE, 3),
                      "air_time_s": round((b + 1 - a) / RATE, 3),
                      "hip_rise_m": round(float(y.max() - y[0]), 3),
                      "apparent_gravity": round(float(-2 * c2), 2)}
    if args.loop:
        # Cyclic gaits: report the share of the cycle with neither foot planted instead of one arc.
        planted = np.zeros(len(Q), bool)
        for r in contact.values():
            for a_, b_ in r:
                planted[a_:b_ + 1] = True
        flight = {"unplanted_share": round(float(1 - planted.mean()), 3)}
    clip["measured"]["flight"] = flight
    clip["measured"]["loop_mismatch"] = loop_fix
    grid = grid_used - t_offset
    t = t - t_offset

    if args.debug:
        np.savez(args.debug, P=P, T=T, feet=feet, hips_y=hips_y, grid=grid, Q=Q)
    check = verify(rig, clip, P, T, grid, t, px, s, k, R, hips_y)
    check.update({"depth_lean_deg": round(math.degrees(lean), 1), "facing_yaw_deg": round(math.degrees(yaw), 1),
                  "idle_feet_cm": None, "pixels_per_metre": round(s, 2), "label_swaps_repaired": int(swaps), "head_dip_rad": round(head_dip, 3),
                  "source_frames": int(len(t)), "ground_percentile": args.ground_pct})
    return clip, check


def spike_ratio(steps):
    """A pop is one frame's joint step far above its neighbours' steps; smooth fast motion is not."""
    a = np.array(steps)
    worst = 0.
    for f in range(3, len(a) - 3):
        around = np.median(np.r_[a[f - 3:f], a[f + 1:f + 4]], axis=0)
        worst = max(worst, float(np.max(a[f] / np.maximum(around, .01))))
    return round(worst, 2)


def verify(rig, clip, P, T, grid, t, px, s, k, R, hips_y):
    names = clip["joints"]
    Q = np.array(clip["rotations"])
    errs3, errs2, errsp, jumps, where, steps_all, finite = [], [], [], [], [], [], True
    spline = CubicSpline(t, px, axis=0)
    body_px = s * 1.8 / k
    prev = None
    for f in range(len(grid)):
        rot = dict(zip(names, Q[f]))
        hips = np.array([0, hips_y[f], 0])
        wd = rig.fk(rot, hips)
        pos = {n: wd[n][:3, 3] for n in COMPARE}
        finite &= all(np.all(np.isfinite(v)) for v in wd.values())
        # 3D: compare with the scaled dots about the hip centre.
        hipc = (P[f, L_HIP] + P[f, R_HIP]) / 2
        rigc = (pos["thigh.L"] + pos["thigh.R"]) / 2
        e3 = [np.linalg.norm((pos[n] - rigc) - (P[f, lm] - hipc)) / 1.8 for n, lm in COMPARE.items()]
        errs3.append(e3)
        # Same dots rebuilt with the rig's bone lengths: isolates pose error from body proportions.
        ep = []
        for chain in CHAINS:
            start = pos[chain[0][0]]
            for (bone, a, b), (nxt, _, _) in zip(chain, chain[1:] + [(None, None, None)]):
                if nxt is None:
                    break
                length = np.linalg.norm(pos[nxt] - pos[bone])
                start = start + length * unit(P[f, b] - P[f, a])
                ep.append(np.linalg.norm(start - pos[nxt]) / 1.8)
        errsp.append(ep)
        # 2D: project the posed rig about the measured hip centre into the source frame.
        dots = spline(grid[f])
        hip0 = (dots[L_HIP] + dots[R_HIP]) / 2
        e2 = []
        for n, lm in COMPARE.items():
            cam = R.T @ (pos[n] - rigc) / k
            pred = hip0 + np.array([cam[0], -cam[1]]) * s
            e2.append(np.linalg.norm(pred - dots[lm]) / body_px)
        errs2.append(e2)
        allpos = np.array([wd[n][:3, 3] for n in CORE])
        if prev is not None:
            step = np.linalg.norm(allpos - prev, axis=1)
            steps_all.append(step)
            jumps.append(float(step.max()) / 1.8)
            where.append((round(f / RATE, 3), CORE[int(step.argmax())]))
        prev = allpos
    errs3, errs2, errsp = np.array(errs3), np.array(errs2), np.array(errsp)
    return {"finite": bool(finite),
            "pose_error_rig_lengths": {"median": round(float(np.median(errsp)), 4), "p95": round(float(np.percentile(errsp, 95)), 4),
                                       "max": round(float(errsp.max()), 4), "within_5pct": round(float(np.mean(errsp <= .05)), 4)},
            "error3d_body_height": {"median": round(float(np.median(errs3)), 4), "p95": round(float(np.percentile(errs3, 95)), 4),
                                    "max": round(float(errs3.max()), 4), "within_5pct": round(float(np.mean(errs3 <= .05)), 4)},
            "reprojection_body_height": {"median": round(float(np.median(errs2)), 4), "p95": round(float(np.percentile(errs2, 95)), 4),
                                         "max": round(float(errs2.max()), 4), "within_5pct": round(float(np.mean(errs2 <= .05)), 4)},
            "max_joint_step_body_height": round(float(max(jumps)), 4),
            "max_step_at": where[int(np.argmax(jumps))],
            "peak_joint_speed_mps": round(float(max(jumps)) * 1.8 * RATE, 2),
            "max_spike_ratio": spike_ratio(steps_all),
            "reprojection_by_joint_median": {n: round(float(np.median(errs2[:, i])), 4) for i, n in enumerate(COMPARE)},
            "worst_joint_3d": max(COMPARE, key=lambda n: errs3[:, list(COMPARE).index(n)].mean())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rig", required=True)
    ap.add_argument("--dots", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--segment")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--loop-cycles", type=int, default=1)
    ap.add_argument("--loop-window", type=float, default=0)
    ap.add_argument("--cutoff", type=float, default=7)
    ap.add_argument("--time-scale", type=float, default=1.0)
    ap.add_argument("--treadmill", action="store_true")
    ap.add_argument("--panning", action="store_true", help="camera follows the performer: measure height and speed from the feet")
    ap.add_argument("--debug")
    ap.add_argument("--no-foot-lock", action="store_true")
    ap.add_argument("--rate", type=float, default=60.0, help="keyframes per second in the clip")
    ap.add_argument("--tracker-3d", action="store_true", help="use the tracker's 3D dots instead of lifting the 2D dots")
    ap.add_argument("--kinematic-height", action="store_true")
    ap.add_argument("--facing", default="auto")
    ap.add_argument("--contact-height", type=float, default=.035)
    ap.add_argument("--plant-speed", type=float, default=1.0, help="m/s of foot slide still counted as planted")
    ap.add_argument("--ground-pct", type=float, default=5)
    args = ap.parse_args()
    global RATE
    RATE = args.rate
    rig = Rig(args.rig)
    clip, check = solve(rig, args)
    Path(args.out).write_text(json.dumps(clip))
    Path(args.out).with_suffix(".check.json").write_text(json.dumps(check, indent=1))
    print(args.name, json.dumps(check))
    print(" measured", json.dumps(clip["measured"]), "contacts", {s: len(r) for s, r in clip["contacts"].items()})


if __name__ == "__main__":
    main()
