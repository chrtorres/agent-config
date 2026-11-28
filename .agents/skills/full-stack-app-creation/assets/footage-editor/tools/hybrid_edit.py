"""Extend a real shot of a move with CG continuation: the hybrid edit.

The source shot shows a move that is cut off (for example a backflip that ends upside down). This tool keeps
the real frames, removes the performer from every frame, match-moves the handheld camera, measures the
performer's 3D flight and the sun, renders a CG performer that finishes the move (and optionally repeats it
with the real takeoff replayed at the landing spot), and composites everything back into the real footage.

Output order: A real frames, B CG finish of move 1, C real takeoff replayed at the landing spot (when
--repeat), D CG finish and landing. Backgrounds behind CG segments are the performer-free real frames, played
as an eased stop-and-glide-back (no real frames exist past the cut).

  hybrid_edit.py run SHOT.mp4 WORK_DIR OUTPUT.mp4 --model <pose.task> --height <m> [--fov 120 --lens ...]
                 [--horizon-y PX | --camera-height M] [--config cfg.json] [--repeat] [--blender blender]
  hybrid_edit.py STAGE SHOT.mp4 WORK_DIR ...     (stages: measure masks plate clean matchmove track segments
                                                 render composite) — each stage caches its outputs in WORK_DIR

Stages and what they write (WORK_DIR, ideally on tmpfs; it holds performer-derived data):
  measure    measured.json      camera, lens, colours, look (recreate.measure, static-camera first pass)
  masks      masks.npy soft_masks.npy   dilated and soft performer segmentation per frame
  plate      plate_fixed.npy    temporal-median plate, always-covered hole and baked shadow inpainted
  clean      cover.npy clean.npy   shadow detection against each pixel's usual brightness, then
                                 flow-guided removal of performer + shadow from every frame
  matchmove  camera_track.json  per-frame camera from floor features (ground-plane PnP)
  track      performer_world.json sun.json   depth-aware performer path (pose-model body placed per frame,
                                 flight physics fit -> slow-motion factor), sun direction and shadow
                                 darkness from the real shadow
  segments   segB.json segD.json plan.json   CG continuation motion, camera path, background timing
  render     cgB/ cgD/ previewB/  Blender performer layers (transparent film + shadow catcher)
  composite  OUTPUT.mp4 seams.jpg

Config (JSON, all optional): floor_top (first image row of plaza floor, default 0.70 of height),
floor_window [y0, y1, x0, x1] for shadow search (default: floor_top+25 px to 93 % height, 13–70 % width),
yaw_deg (performer facing; default measured from the hip axis in the opening frames), takeoff_frame (default
detected), samples (32), land_seconds (0.35), settle_seconds (0.3), stand_seconds (0.5).
"""
import argparse
import copy
import json
import math
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import time

import av
import cv2
import numpy as np

if __package__:
    from . import recreate as RC, recipe as R
else:
    import recreate as RC
    import recipe as R

TOOLS = Path(__file__).resolve().parent
G = 9.81


# ------------------------------------------------------------------ helpers

def frames(src):
    return np.stack([f.to_ndarray(format="rgb24") for f in av.open(str(src)).decode(video=0)])


def cfg_value(cfg, key, default):
    return cfg.get(key, default) if cfg else default


def floor_rows(cfg, H):
    top = int(cfg_value(cfg, "floor_top", .70*H))
    return top


def ray_px(px, lens, W, H, Rm):
    d = np.asarray(px, float)-[W/2, H/2]; rho = float(np.hypot(*d)); th = rho/R.focal_pixels(lens, W)
    if rho < 1e-9:
        loc = np.array([0., 0., 1.])
    else:
        loc = np.array([d[0]*math.sin(th)/rho, d[1]*math.sin(th)/rho, math.cos(th)])
    return loc @ Rm


def project(P, pose, lens, W, H):
    Rm, C = np.array(pose["R"]), np.array(pose["C"])
    return RC.project_local((np.atleast_2d(P)-C) @ Rm.T, lens, W, H)


# ------------------------------------------------------------------ stages

def stage_measure(src, work, a):
    recipe, report = RC.measure(src, a.model, a.height, a.camera_height, a.horizon_y, a.fov, a.lens, a.look,
                                a.style_model, use_standing=not a.no_standing)
    R.save(recipe, work/"measured.json")
    return report["method"]


def stage_masks(src, work, a):
    import mediapipe as mp
    vision = mp.tasks.vision
    det = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(a.model)), running_mode=vision.RunningMode.VIDEO,
        min_pose_detection_confidence=.3, output_segmentation_masks=True))
    dil, soft = [], []
    with av.open(str(src)) as movie:
        for i, f in enumerate(movie.decode(video=0)):
            rgb = f.to_ndarray(format="rgb24")
            r = det.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(round(i*1000/29.97)))
            m = r.segmentation_masks[0].numpy_view().copy() if r.segmentation_masks else np.zeros(rgb.shape[:2], np.float32)
            soft.append(np.clip(np.rint(m*255), 0, 255).astype(np.uint8))
            dil.append(cv2.dilate((m > .15).astype(np.uint8), np.ones((61, 61), np.uint8)) > 0)
    np.save(work/"masks.npy", np.stack(dil)); np.save(work/"soft_masks.npy", np.stack(soft))
    return f"{len(soft)} frames"


def stage_plate(src, work, a):
    F = frames(src); Mk = np.load(work/"masks.npy"); N, H, W, _ = F.shape
    plate = np.zeros(F.shape[1:], np.uint8)
    for y0 in range(0, H, 40):
        blk = F[:, y0:y0+40].astype(np.float32); blk[Mk[:, y0:y0+40]] = np.nan
        with np.errstate(all="ignore"):
            med = np.nanmedian(blk, axis=0)
        bad = np.isnan(med).any(-1); med[bad] = np.median(F[:, y0:y0+40], axis=0)[bad]
        plate[y0:y0+40] = np.clip(np.rint(med), 0, 255).astype(np.uint8)
    hole = Mk.all(0).astype(np.uint8)*255
    plate = cv2.inpaint(plate, cv2.dilate(hole, np.ones((9, 9), np.uint8)), 9, cv2.INPAINT_TELEA)
    lum = cv2.cvtColor(plate, cv2.COLOR_RGB2GRAY).astype(np.float32)
    smooth = cv2.medianBlur(lum.astype(np.uint8), 151).astype(np.float32)
    baked = ((smooth-lum) > 22).astype(np.uint8); baked[:floor_rows(a.cfg, H)] = 0
    baked = cv2.dilate(cv2.morphologyEx(baked, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)), np.ones((15, 15), np.uint8))
    plate = cv2.inpaint(plate, baked*255, 7, cv2.INPAINT_TELEA)
    np.save(work/"plate_fixed.npy", plate)
    return f"hole px {int((hole > 0).sum())}"


def stage_clean(src, work, a):
    F = frames(src); N, H, W, _ = F.shape
    Mk = np.load(work/"masks.npy"); plate = np.load(work/"plate_fixed.npy")
    top = floor_rows(a.cfg, H)
    Y0, Y1, X0, X1 = cfg_value(a.cfg, "floor_window", [top+25, int(.93*H), int(.13*W), int(.70*W)])
    # Shadow: a floor pixel darker than its own usual (80th percentile) brightness over the shot.
    lum = np.stack([cv2.GaussianBlur(cv2.cvtColor(F[k][Y0:Y1, X0:X1], cv2.COLOR_RGB2GRAY), (0, 0), 1.5)
                    for k in range(N)]).astype(np.int16)
    usual = np.percentile(lum, 80, axis=0)
    cover = np.zeros((N, H, W), bool)
    for k in range(N):
        sh = cv2.morphologyEx(((usual-lum[k]) > 12).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(sh)
        keep = np.isin(lab, [c for c in range(1, n) if st[c, cv2.CC_STAT_AREA] >= 40])
        full = np.zeros((H, W), np.uint8); full[Y0:Y1, X0:X1] = keep
        cover[k] = Mk[k] | (cv2.dilate(full, np.ones((25, 25), np.uint8)) > 0)
    np.save(work/"cover.npy", cover)
    # Flow-guided fill: warp donor frames onto this one with dense flow (flow inside holes inpainted from the
    # surrounding background motion) and take pixels the donor shows uncovered.
    Gs = [cv2.cvtColor(cv2.resize(f, (W//2, H//2), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY) for f in F]
    small = [cv2.resize(c.astype(np.uint8), (W//2, H//2), interpolation=cv2.INTER_NEAREST) for c in cover]
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    offsets = [1, 2, 4, 7, 11, 16, 24, 34, 48, 65, 85, 110, 140, 176]
    clean = np.lib.format.open_memmap(work/"clean.npy", mode="w+", dtype=np.uint8, shape=F.shape)
    left = 0
    for k in range(N):
        todo = cover[k].copy(); img = F[k].copy()
        hole = cv2.dilate(small[k], np.ones((9, 9), np.uint8))
        for d in offsets:
            if not todo.any():
                break
            for j in (k-d, k+d):
                if not (0 <= j < N) or not todo.any():
                    continue
                flow = dis.calc(Gs[k], Gs[j], None)
                both = cv2.dilate(np.maximum(hole, small[j]), np.ones((5, 5), np.uint8))
                for c in range(2):
                    flow[..., c] = cv2.inpaint(flow[..., c].astype(np.float32), both, 5, cv2.INPAINT_TELEA)
                fl = cv2.resize(flow, (W, H))*2
                mx, my = gx+fl[..., 0], gy+fl[..., 1]
                warped = cv2.remap(F[j], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                wcov = cv2.remap(cover[j].astype(np.uint8), mx, my, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT,
                                 borderValue=1) > 0
                take = todo & ~wcov; img[take] = warped[take]; todo &= ~take
        left += int(todo.sum()); img[todo] = plate[todo]
        a_ = cv2.GaussianBlur(cover[k].astype(np.float32), (0, 0), 3)[..., None]
        clean[k] = np.clip(np.rint(img*a_+F[k]*(1-a_)), 0, 255).astype(np.uint8)
    clean.flush()
    return f"plate-filled px total {left}"


def stage_matchmove(src, work, a):
    rec = json.loads(Path(work/"measured.json").read_text()); cam0 = rec["camera"]
    F = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) for f in frames(src)]
    cover = np.load(work/"cover.npy", mmap_mode="r"); N = len(F); H, W = F[0].shape
    f_px = R.focal_pixels(cam0, W)

    def normalised(px):
        d = px-[W/2, H/2]; rho = np.hypot(d[:, 0], d[:, 1]); th = rho/f_px
        s = np.where(rho > 1e-9, np.sin(th)/np.maximum(rho, 1e-9), 1/f_px)
        loc = np.column_stack([d*s[:, None], np.cos(th)])
        return loc[:, :2]/loc[:, 2:3], loc

    def to_ground(px, Rm, C):
        _, loc = normalised(px); ray = loc @ Rm; t = -C[2]/ray[:, 2]
        return C+ray*t[:, None], ray[:, 2] < -.02

    floor = np.zeros((H, W), np.uint8); floor[floor_rows(a.cfg, H):H-4, 4:W-4] = 1

    def detect(k, existing):
        m = (floor & ~cover[k]).astype(np.uint8)*255
        for p in existing:
            cv2.circle(m, (int(p[0]), int(p[1])), 10, 0, -1)
        p = cv2.goodFeaturesToTrack(F[k], 800, .003, 10, mask=m)
        return np.zeros((0, 2), np.float32) if p is None else p[:, 0]

    Rk = RC.camera_basis(cam0); Ck = np.array([0, 0, cam0["height_m"]])
    pts = detect(0, []); Wp, ok = to_ground(pts, Rk, Ck); pts, Wp = pts[ok], Wp[ok]
    poses = [(Rk, Ck)]; errs = []
    rvec, _ = cv2.Rodrigues(Rk); tvec = -Rk @ Ck
    for k in range(1, N):
        q, st, _ = cv2.calcOpticalFlowPyrLK(F[k-1], F[k], pts.reshape(-1, 1, 2).astype(np.float32), None,
                                           winSize=(25, 25), maxLevel=3)
        b, st2, _ = cv2.calcOpticalFlowPyrLK(F[k], F[k-1], q, None, winSize=(25, 25), maxLevel=3)
        q = q[:, 0]
        good = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm(b[:, 0]-pts, axis=1) < .6)
        good &= (q[:, 0] > 2) & (q[:, 0] < W-2) & (q[:, 1] > 2) & (q[:, 1] < H-2)
        good[good] &= ~cover[k][q[good, 1].astype(int), q[good, 0].astype(int)]
        q, Wq = q[good], Wp[good]; nq, _ = normalised(q)
        okp, rvec, tvec, inl = cv2.solvePnPRansac(Wq.astype(np.float64), nq.astype(np.float64), np.eye(3), None, rvec,
                                                  tvec, True, 300, 1.5/f_px, .999, flags=cv2.SOLVEPNP_ITERATIVE)
        if not okp or inl is None or len(inl) < 12:
            raise RuntimeError(f"camera track lost at frame {k}")
        inl = inl[:, 0]
        rvec, tvec = cv2.solvePnPRefineLM(Wq[inl].astype(np.float64), nq[inl].astype(np.float64), np.eye(3), None,
                                          rvec, tvec)
        Rm, _ = cv2.Rodrigues(rvec); C = (-Rm.T @ tvec).ravel()
        proj, _ = cv2.projectPoints(Wq[inl].astype(np.float64), rvec, tvec, np.eye(3), None)
        errs.append(float(np.sqrt(np.mean((np.linalg.norm(proj[:, 0]-nq[inl], axis=1)*f_px)**2))))
        poses.append((Rm, C)); pts, Wp = q[inl], Wq[inl]
        if len(pts) < 350:
            new = detect(k, pts); Wn, okn = to_ground(new, Rm, C)
            pts = np.vstack([pts, new[okn]]); Wp = np.vstack([Wp, Wn[okn]])
    Path(work/"camera_track.json").write_text(json.dumps([{"R": Rm.tolist(), "C": C.tolist()} for Rm, C in poses]))
    return f"rms px median {np.median(errs):.2f} max {max(errs):.2f}"


def stage_track(src, work, a):
    rec = json.loads(Path(work/"measured.json").read_text()); lens = rec["camera"]; H_m = rec["performer"]["height_m"]
    track = json.loads(Path(work/"camera_track.json").read_text())
    pose = RC.read_pose(src, a.model); W, H = pose["width"], pose["height"]; N = len(pose["points"])
    scale = RC.body_scale(pose, H_m)
    roots, bodies = [], []
    for k in range(N):
        p, w = pose["points"][k], pose["world"][k]; Rm = np.array(track[k]["R"]); C = np.array(track[k]["C"])
        local = (w-(w[23]+w[24])/2)*scale
        t = RC.place_body(p, local, lens, W, H)
        roots.append(C+t @ Rm); bodies.append(local @ Rm)
    roots = np.array(roots); fps = rec["frame"]["fps"]
    z = roots[:, 2]; base = float(np.median(z[:max(3, N//20)]))
    takeoff = int(cfg_value(a.cfg, "takeoff_frame", int(np.argmax(z > base+.05))))
    start = min(N-10, takeoff+5)
    air = np.arange(start, N); tt = air/fps
    fx, fy, fz = np.polyfit(tt, roots[air, 0], 1), np.polyfit(tt, roots[air, 1], 1), np.polyfit(tt, roots[air, 2], 2)
    S = math.sqrt(G/(-2*fz[0])) if fz[0] < 0 else 1.
    fitted = roots.copy()
    fitted[air] = np.column_stack([np.polyval(fx, tt), np.polyval(fy, tt), np.polyval(fz, tt)])
    for k in range(max(0, start-7), start):
        w_ = (k-(start-7))/7
        fitted[k] = (1-w_)*roots[k]+w_*np.array([np.polyval(fx, k/fps), np.polyval(fy, k/fps), np.polyval(fz, k/fps)])
    motion = RC.smooth_track({"root": fitted.tolist(), "landmarks": np.array(bodies).tolist()})
    Path(work/"performer_world.json").write_text(json.dumps({"motion": motion, "slow_motion": S, "takeoff_frame": takeoff}))
    # Sun: from the body centroid through the real shadow's centroid on the ground.
    F = frames(src); clean = np.load(work/"clean.npy", mmap_mode="r")
    soft = np.load(work/"soft_masks.npy", mmap_mode="r"); cover = np.load(work/"cover.npy", mmap_mode="r")
    dirs, ratios = [], []; top = floor_rows(a.cfg, H)
    for k in range(start, N, 4):
        f = F[k].astype(np.float32); c = np.asarray(clean[k]).astype(np.float32)
        zone = np.asarray(cover[k]) & ~(cv2.dilate((np.asarray(soft[k]) > 50).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0)
        zone[:top+10] = False
        ratio = ((f+1)/(c+1)).mean(-1); sh = zone & (ratio < .85)
        ys, xs = np.nonzero(sh)
        if len(xs) < 200:
            continue
        ratios.append(float(np.median(ratio[sh])))
        Rm = np.array(track[k]["R"]); C = np.array(track[k]["C"])
        ray = ray_px([xs.mean(), ys.mean()], lens, W, H, Rm); Gp = C+ray*(-C[2]/ray[2])
        s = fitted[k]+np.array(bodies[k]).mean(0)-Gp; dirs.append(s/np.linalg.norm(s))
    if dirs:
        s = np.mean(dirs, 0); s /= np.linalg.norm(s)
        sun = {"sun_elevation_deg": math.degrees(math.asin(s[2])), "sun_azimuth_deg": math.degrees(math.atan2(s[0], s[1])),
               "shadow_ratio": float(np.median(ratios))}
    else:
        sun = {"sun_elevation_deg": rec["light"]["sun_elevation_deg"], "sun_azimuth_deg": rec["light"]["sun_azimuth_deg"],
               "shadow_ratio": .55}
    Path(work/"sun.json").write_text(json.dumps(sun))
    return f"slow motion {S:.2f}, takeoff frame {takeoff}, sun el {sun['sun_elevation_deg']:.0f} az {sun['sun_azimuth_deg']:.0f}"


def stage_segments(src, work, a):
    from scipy.spatial.transform import Rotation, Slerp
    rec = json.loads(Path(work/"measured.json").read_text()); pw = json.loads(Path(work/"performer_world.json").read_text())
    track = json.loads(Path(work/"camera_track.json").read_text()); sun = json.loads(Path(work/"sun.json").read_text())
    root = np.array(pw["motion"]["root"]); body = np.array(pw["motion"]["landmarks"]); N = len(root)
    fps = rec["frame"]["fps"]; S = pw["slow_motion"]; dt = 1/(fps*S); h = rec["performer"]["height_m"]
    takeoff = pw["takeoff_frame"]
    if a.cfg and "yaw_deg" in a.cfg:
        psi = math.radians(a.cfg["yaw_deg"])
    else:                     # facing from the hip axis in the opening frames (MediaPipe 23 = left hip)
        axes = [body[k, 23]-body[k, 24] for k in range(max(1, takeoff))]
        ax = np.median(axes, axis=0); psi = math.atan2(ax[1], ax[0])

    def rot_z(P, ang):
        c, s = math.cos(ang), math.sin(ang); Q = P.copy()
        Q[..., 0], Q[..., 1] = P[..., 0]*c-P[..., 1]*s, P[..., 0]*s+P[..., 1]*c
        return Q

    def body_frame(rel, th):
        return RC._rot_x(rot_z(rel, -psi), -th)

    def to_world(P, th):
        return rot_z(RC._rot_x(P, th), psi)

    def theta_of(rel):
        v = rot_z(rel, -psi); v = (v[11]+v[12])/2-(v[23]+v[24])/2
        return math.atan2(v[1], v[2])

    theta = np.unwrap([theta_of(body[k]) for k in range(N)])
    start = min(N-10, takeoff+5)
    air = np.arange(start, N); a2, b2, _ = np.polyfit(air*dt, root[air, 2], 2)
    ks = np.arange(max(start, N-25), N)
    omega = np.polyfit(ks*dt, theta[ks], 1)[0]
    vx = np.polyfit(ks*dt, root[ks, 0], 1)[0]; vy = np.polyfit(ks*dt, root[ks, 1], 1)[0]
    z_land = float(root[takeoff, 2]); ankle = RC.STAND_HEIGHT["ankle"]*h; hip_stand = ankle+RC.leg_extent(h)
    land_s = cfg_value(a.cfg, "land_seconds", .35)

    def hermite(p0, m0, p1, m1, T, t):
        u = min(1., t/T); return (2*u**3-3*u**2+1)*p0+(u**3-2*u**2+u)*T*m0+(-2*u**3+3*u**2)*p1+(u**3-u**2)*T*m1

    def continuation(start_root, start_rel, start_theta, end_pose, end_root, end_theta, settle):
        vz = 2*a2*((N-1)*dt)+b2; z0 = start_root[2]
        t_fall = (vz+math.sqrt(max(0., vz*vz+2*G*(z0-z_land))))/G
        settle_s = cfg_value(a.cfg, "settle_seconds", .3) if settle else cfg_value(a.cfg, "stand_seconds", .5)
        count = int(round((t_fall+land_s+settle_s)/dt))
        seam = body_frame(start_rel, start_theta)
        target = math.ceil((start_theta-math.radians(10))/(2*math.pi))*2*math.pi
        land = (start_root[0]+vx*t_fall, start_root[1]+vy*t_fall)
        roots_, bodies_ = [], []
        for k in range(1, count+1):
            t = k*dt
            if t <= t_fall:
                z = z0+vz*t-G*t*t/2; x, y = start_root[0]+vx*t, start_root[1]+vy*t
                th = hermite(start_theta, omega, target, 0., t_fall*.9, t)
                tuck = .55*(1-t/t_fall)
                gen = RC.body_pose(h, hip_flex=2.0*tuck, knee_flex=2.2*tuck, shoulder_flex=math.pi*(.95-.45*tuck),
                                   elbow_flex=.6*tuck)
                w = min(1., t/(t_fall*.35)); w = w*w*(3-2*w); P = (1-w)*seam+w*gen
            elif t <= t_fall+land_s:
                u = (t-t_fall)/land_s; absorb = math.sin(math.pi*min(1., u))*.8
                P = RC.body_pose(h, hip_flex=.9*absorb, knee_flex=1.3*absorb, shoulder_flex=math.pi*.95*(1-RC._ease(u)),
                                 lean=-.2*absorb)
                z = z_land+(ankle+RC.leg_extent(h, .9*absorb, 1.3*absorb))-hip_stand; (x, y), th = land, target
            else:
                u = RC._ease((t-t_fall-land_s)/settle_s); (x, y) = land
                if settle:
                    P = (1-u)*RC.body_pose(h)+u*end_pose
                    z = (1-u)*z_land+u*end_root[2]; th = (1-u)*target+u*(target+end_theta)
                else:
                    P, z, th = RC.body_pose(h), z_land, target
            roots_.append([x, y, z]); bodies_.append(to_world(P, th))
        return np.array(roots_), np.array(bodies_), land

    segs = {}
    if a.repeat:
        rB, bB, land = continuation(root[-1], body[-1], theta[-1], body_frame(body[0], theta[0]), root[0], theta[0], True)
        delta = np.array([land[0]-root[0, 0], land[1]-root[0, 1], 0.])
        segs["B"] = (rB, bB)
        rD, bD, _ = continuation(root[-1]+delta, body[-1], theta[-1], None, None, None, False)
        segs["D"] = (rD, bD)
    else:
        rB, bB, _ = continuation(root[-1], body[-1], theta[-1], None, None, None, False)
        delta = np.zeros(3); segs["B"] = (rB, bB)
    Rs = Rotation.from_matrix([np.array(p["R"]) for p in track]); Cs = np.array([p["C"] for p in track])
    slerp = Slerp(np.arange(N), Rs)
    plan = {"delta": delta.tolist(), "N": N, "S": S, "shadow_ratio": sun["shadow_ratio"], "repeat": bool(a.repeat)}
    for name, (r_, b_) in segs.items():
        u = np.arange(1, len(r_)+1)/len(r_); idx = (N-1)*(1+np.cos(np.pi*u))/2     # stop, glide back, stop
        Rm = slerp(np.clip(idx, 0, N-1)).as_matrix()
        C = np.array([np.interp(idx, np.arange(N), Cs[:, i]) for i in range(3)]).T
        plan[name] = {"frames": len(r_), "bg_index": idx.tolist()}
        r = copy.deepcopy(rec)
        r["performer"]["motion"] = {"root": np.round(r_, 4).tolist(), "landmarks": np.round(b_, 4).tolist()}
        r["frame"]["frames"] = len(r_)
        r["camera"]["track"] = [{"R": m.tolist(), "C": c.tolist()} for m, c in zip(Rm, C)]
        r["render"]["samples"] = int(cfg_value(a.cfg, "samples", 32))
        r["light"]["sun_elevation_deg"], r["light"]["sun_azimuth_deg"] = sun["sun_elevation_deg"], sun["sun_azimuth_deg"]
        R.save(r, work/f"seg{name}.json")
    Path(work/"plan.json").write_text(json.dumps(plan))
    return f"yaw {math.degrees(psi):.0f} deg, " + ", ".join(f"{k} {len(v[0])} frames" for k, v in segs.items()) + \
        f", delta {np.round(delta, 2).tolist()}"


def stage_render(src, work, a):
    plan = json.loads(Path(work/"plan.json").read_text())
    layer = work/"layer.json"; layer.write_text(json.dumps({"scale": 1.0, "layer": "performer"}))
    prev = work/"preview.json"; prev.write_text(json.dumps({"scale": 1.0, "frames": 1}))
    script = TOOLS/"blender_scene.py"

    def blender(recipe, outdir, settings):
        subprocess.run([a.blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script), "--",
                        str(recipe), str(outdir), str(settings)], check=True, capture_output=True)
    for name in [k for k in ("B", "D") if k in plan]:
        blender(work/f"seg{name}.json", work/f"cg{name}", layer)
    blender(work/"segB.json", work/"previewB", prev)
    return "rendered " + ", ".join(k for k in ("B", "D") if k in plan)


def stage_composite(src, work, a):
    F = frames(src); N, H, W, _ = F.shape
    clean = np.load(work/"clean.npy", mmap_mode="r"); cover = np.load(work/"cover.npy", mmap_mode="r")
    soft = np.load(work/"soft_masks.npy", mmap_mode="r")
    plan = json.loads(Path(work/"plan.json").read_text()); track = json.loads(Path(work/"camera_track.json").read_text())
    rec = json.loads(Path(work/"measured.json").read_text()); pw = json.loads(Path(work/"performer_world.json").read_text())
    roots = np.array(pw["motion"]["root"]); delta = np.array(plan["delta"]); lens = rec["camera"]
    top = floor_rows(a.cfg, H)

    def lin(x): x = x/255.; return np.where(x <= .04045, x/12.92, ((x+.055)/1.055)**2.4)
    def srgb(x): x = np.clip(x, 0, 1); return np.where(x <= .0031308, x*12.92, 1.055*x**(1/2.4)-.055)*255
    prev = cv2.cvtColor(cv2.imread(str(sorted((work/"previewB").glob("*.png"))[0])), cv2.COLOR_BGR2RGB).astype(np.float32)
    strip = prev[int(H*.93):, int(W*.05):int(W*.95)].reshape(-1, 3)
    gain = np.clip(np.array(rec["light"]["ground_color"])/np.maximum(lin(np.median(strip, axis=0)), 1e-4), .25, 4.)
    LUT = np.clip(np.rint(srgb(lin(np.arange(256, dtype=np.float32))[:, None]*gain[None])), 0, 255).astype(np.uint8)

    def cg_layer(path):
        rgba = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        rgb = cv2.cvtColor(rgba[..., :3], cv2.COLOR_BGR2RGB); al = rgba[..., 3].astype(np.float32)/255
        rgb = np.stack([LUT[rgb[..., c], c] for c in range(3)], -1).astype(np.float32)
        sh = (al < .97) & (rgb.max(-1) < 12) & (al > .05)
        if sh.sum() > 200:
            al[sh] *= np.clip((1-plan["shadow_ratio"])/max(1e-3, float(np.median(al[sh]))), .3, 2.); al = np.clip(al, 0, 1)
        return cv2.GaussianBlur(rgb, (0, 0), .8), cv2.GaussianBlur(al, (0, 0), .8)[..., None]

    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))

    def background(idx):
        i0 = int(math.floor(idx)); i1 = min(N-1, i0+1); t = idx-i0
        if t < 1e-3 or i0 == i1:
            return np.asarray(clean[i0]).astype(np.float32)
        x, y = np.asarray(clean[i0]), np.asarray(clean[i1])
        sx = cv2.cvtColor(cv2.resize(x, (W//2, H//2)), cv2.COLOR_RGB2GRAY); sy = cv2.cvtColor(cv2.resize(y, (W//2, H//2)), cv2.COLOR_RGB2GRAY)
        fxy = cv2.resize(dis.calc(sx, sy, None), (W, H))*2; fyx = cv2.resize(dis.calc(sy, sx, None), (W, H))*2
        wx = cv2.remap(x, gx+t*fxy[..., 0], gy+t*fxy[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        wy = cv2.remap(y, gx+(1-t)*fyx[..., 0], gy+(1-t)*fyx[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return wx.astype(np.float32)*(1-t)+wy.astype(np.float32)*t

    def shifted_cutout(k):
        f, c = F[k].astype(np.float32), np.asarray(clean[k]).astype(np.float32)
        diff = np.abs(f-c).max(-1); seg = np.asarray(soft[k]).astype(np.float32)/255
        al = np.clip((seg-.3)/.4, 0, 1)*np.clip((cv2.GaussianBlur(diff, (0, 0), 1.5)-5)/8, 0, 1)
        al = cv2.GaussianBlur(al, (0, 0), .8)

        def move(P):
            Rm, C = np.array(track[k]["R"]), np.array(track[k]["C"])
            z0 = ((P-C) @ Rm.T)[2]; z1 = ((P+delta-C) @ Rm.T)[2]; sc = z0/z1
            p0 = project(P, track[k], lens, W, H)[0]; p1 = project(P+delta, track[k], lens, W, H)[0]
            return np.float32([[sc, 0, p1[0]-sc*p0[0]], [0, sc, p1[1]-sc*p0[1]]])
        out = c.copy()
        zone = np.asarray(cover[k]) & ~(cv2.dilate((seg > .2).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0)
        zone[:top+10] = False
        ratio = np.clip((f+1)/(c+1), 0, 1.); dark = np.clip((.97-ratio.mean(-1))/.1, 0, 1)*zone
        ys, xs = np.nonzero(dark > .5)
        if len(xs) > 50:
            Rm, C = np.array(track[k]["R"]), np.array(track[k]["C"])
            ray = ray_px([xs.mean(), ys.mean()], lens, W, H, Rm); Gp = C+ray*(-C[2]/ray[2])
            M = move(Gp); sm = cv2.GaussianBlur(dark.astype(np.float32), (0, 0), 1.5)
            r_s = cv2.warpAffine(ratio, M, (W, H), borderValue=(1, 1, 1)); m_s = cv2.warpAffine(sm, M, (W, H))[..., None]
            out = out*(1-m_s+m_s*r_s)
        M = move(roots[k])
        fb = cv2.warpAffine(f*al[..., None], M, (W, H)); ab = cv2.warpAffine(al, M, (W, H))[..., None]
        return fb+out*(1-ab)

    order = [("A", k) for k in range(N)]+[("B", k) for k in range(plan["B"]["frames"])]
    if plan.get("repeat"):
        order += [("C", k) for k in range(N)]+[("D", k) for k in range(plan["D"]["frames"])]
    seams = {}
    rng = np.random.default_rng(3)
    with av.open(str(a.output), "w") as movie:
        stream = movie.add_stream("libx264", rate=Fraction(30000, 1001), options={"crf": "14", "preset": "slow"})
        stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
        for seg, k in order:
            if seg == "A":
                img = F[k].astype(np.float32)
            elif seg == "C":
                img = shifted_cutout(k)
            else:
                bg = background(plan[seg]["bg_index"][k])
                rgb, al = cg_layer(work/f"cg{seg}"/f"f_{k+1:04d}.png")
                img = rgb*al+bg*(1-al)+rng.normal(0, 1.2, (H, W, 1)).astype(np.float32)*al
            frame = np.clip(np.rint(img), 0, 255).astype(np.uint8)
            if k in (0, N-1) or (seg in ("B", "D") and k == plan[seg]["frames"]-1):
                seams[f"{seg}{k}"] = frame
            for packet in stream.encode(av.VideoFrame.from_ndarray(frame, format="rgb24")):
                movie.mux(packet)
        for packet in stream.encode():
            movie.mux(packet)
    pairs = [(f"A{N-1}", "B0")]+([(f"B{plan['B']['frames']-1}", "C0"), (f"C{N-1}", "D0")] if plan.get("repeat") else [])
    rows = [np.hstack([cv2.resize(seams[x], (960, 540)), cv2.resize(seams[y], (960, 540))]) for x, y in pairs]
    cv2.imwrite(str(work/"seams.jpg"), cv2.cvtColor(np.vstack(rows), cv2.COLOR_RGB2BGR))
    return f"{len(order)} frames"


STAGES = [("measure", stage_measure), ("masks", stage_masks), ("plate", stage_plate), ("clean", stage_clean),
          ("matchmove", stage_matchmove), ("track", stage_track), ("segments", stage_segments),
          ("render", stage_render), ("composite", stage_composite)]


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("stage", choices=["run"]+[s for s, _ in STAGES])
    cli.add_argument("shot", type=Path)
    cli.add_argument("work", type=Path)
    cli.add_argument("output", type=Path, nargs="?")
    cli.add_argument("--model", type=Path, required=True)
    cli.add_argument("--height", type=float, default=1.75)
    cli.add_argument("--camera-height", type=float)
    cli.add_argument("--horizon-y", type=float)
    cli.add_argument("--fov", type=float, default=70.)
    cli.add_argument("--lens", default="rectilinear", choices=("rectilinear", "fisheye_equidistant"))
    cli.add_argument("--look", action="store_true")
    cli.add_argument("--style-model", type=Path)
    cli.add_argument("--no-standing", action="store_true")
    cli.add_argument("--repeat", action="store_true", help="replay the real takeoff at the landing spot, then finish it")
    cli.add_argument("--config", type=Path)
    cli.add_argument("--blender", default="blender")
    cli.add_argument("--from", dest="start", help="with run: resume from this stage")
    a = cli.parse_args()
    a.cfg = json.loads(a.config.read_text()) if a.config else {}
    a.work.mkdir(parents=True, exist_ok=True)
    todo = STAGES if a.stage == "run" else [s for s in STAGES if s[0] == a.stage]
    if a.stage == "run" and a.start:
        names = [s for s, _ in STAGES]; todo = STAGES[names.index(a.start):]
    if any(n == "composite" for n, _ in todo) and a.output is None:
        cli.error("OUTPUT.mp4 is required for the composite stage")
    timings = {}
    for name, fn in todo:
        t0 = time.time(); note = fn(a.shot, a.work, a); timings[name] = round(time.time()-t0, 1)
        print(json.dumps({"stage": name, "seconds": timings[name], "note": note}), flush=True)
    print(json.dumps({"total_seconds": round(sum(timings.values()), 1), "stages": timings}))


if __name__ == "__main__":
    sys.exit(main())
