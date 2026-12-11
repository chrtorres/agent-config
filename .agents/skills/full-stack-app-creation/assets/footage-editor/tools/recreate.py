"""See a shot, write its recipe, and render it again from code. Or create one from scratch.

  recreate.py measure CLIP.mp4 RECIPE.json [--height 1.75] [--camera-height M] [--horizon-y PX]
                                           [--fov 70] [--lens rectilinear|fisheye_equidistant] [--look]
  recreate.py new RECIPE.json --move backflip [--count 2] [--rise 0.7] [--slow-motion 1] [--camera-height 1.3] ...
  recreate.py render RECIPE.json OUT.mp4 [--scale 0.5] [--frames N] [--samples 24] [--blender blender]
  recreate.py shirt OUT_DIR [--steps 6] [--start 1] [--stop 0.08] [--yaw 58]
  recreate.py score REFERENCE.mp4 RENDERED.mp4

measure reads the clip once. Nothing from it is written except the recipe,
which by design holds variables only (see recipe.py). The clip is decoded in
memory; pose comes from the same MediaPipe model the editor uses, with the
turned-frame search for bodies the upright detector misses.

Camera solving. A single view cannot separate camera height, pitch and
distance well at a few metres: they trade off. Give one of these to pin it:
  --camera-height  the camera lens height in metres (tape-measure it), or
  --horizon-y      the image row of the true horizon at the frame centre.
Without either, the solve uses the performer standing straight (if they do)
and reports how uncertain the result is. Recording protocol for best
results: stand straight and still for about a second at the start, on the
spot you will move from, and note the camera height.

World axes: X right, Y forward from the camera, Z up; metres. The camera
stands at (0, 0, camera height).
"""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np

if __package__:
    from . import recipe as R
else:
    import recipe as R

# Landmark heights as fractions of standing height (adult averages; Drillis & Contini anthropometry).
STAND_HEIGHT = {"ankle": .045, "knee": .285, "hip": .53, "shoulder": .818, "nose": .92}
GRAVITY = 9.81
CORE = (11, 12, 23, 24, 25, 26, 27, 28)


# ------------------------------------------------------------------ camera geometry

def camera_basis(camera):
    """Rows: right, down, forward unit vectors in world coordinates."""
    p, r = math.radians(camera["pitch_deg"]), math.radians(camera.get("roll_deg", 0.))
    forward = np.array([0., math.cos(p), math.sin(p)])
    up = np.array([0., -math.sin(p), math.cos(p)])
    right = np.array([1., 0., 0.])
    # Roll turns the image clockwise about the view direction.
    right, up = right*math.cos(r)+up*math.sin(r), up*math.cos(r)-right*math.sin(r)
    return np.stack([right, -up, forward])


def project(points, camera, width, height):
    """World points (N, 3) -> pixels (N, 2). Points behind a rectilinear camera come back as NaN."""
    basis = camera_basis(camera)
    return project_local((np.asarray(points, float)-[0., 0., camera["height_m"]]) @ basis.T, camera, width, height)


def project_local(local, camera, width, height):
    """Camera-axis points (x right, y down, z forward) -> pixels."""
    local = np.asarray(local, float)
    f = R.focal_pixels(camera, width)
    centre = np.array([width/2, height/2])
    if camera["lens"] == "rectilinear":
        with np.errstate(divide="ignore", invalid="ignore"):
            out = centre+f*local[:, :2]/local[:, 2:3]
        out[local[:, 2] <= 1e-6] = np.nan
        return out
    rho = np.hypot(local[:, 0], local[:, 1])
    theta = np.arctan2(rho, local[:, 2])
    scale = np.where(rho > 1e-12, f*theta/np.maximum(rho, 1e-12), f/np.maximum(local[:, 2], 1e-12))
    return centre+local[:, :2]*scale[:, None]


def rays(pixels, camera, width, height):
    """Pixels (N, 2) -> unit view directions in world coordinates (N, 3)."""
    f = R.focal_pixels(camera, width)
    d = np.asarray(pixels, float)-[width/2, height/2]
    if camera["lens"] == "rectilinear":
        local = np.column_stack([d/f, np.ones(len(d))])
    else:
        rho = np.hypot(d[:, 0], d[:, 1])
        theta = rho/f
        with np.errstate(invalid="ignore", divide="ignore"):
            s = np.where(rho > 1e-9, np.sin(theta)/rho, 1/f)
        local = np.column_stack([d*s[:, None], np.cos(theta)])
    world = local @ camera_basis(camera)
    return world/np.linalg.norm(world, axis=1, keepdims=True)


def on_plane_y(pixels, camera, width, height, depth):
    """Where the rays through pixels meet the vertical plane Y = depth."""
    direction = rays(pixels, camera, width, height)
    origin = np.array([0., 0., camera["height_m"]])
    with np.errstate(divide="ignore", invalid="ignore"):
        t = depth/direction[:, 1]
    return origin+direction*t[:, None]


# ------------------------------------------------------------------ pose reading

def read_pose(clip, model):
    """Per-frame 2D landmarks (33, 3: x px, y px, visibility) and world landmarks (33, 3) or None.

    Runs entirely in memory. Frames the video tracker misses go through the turned-frame rescue.
    """
    import av
    import mediapipe as mp
    tools = Path(__file__).resolve().parent
    sys.path.insert(0, str(tools))
    from orientation import candidates, body_cost, torso_length

    vision = mp.tasks.vision
    options = vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)), running_mode=vision.RunningMode.VIDEO,
        min_pose_detection_confidence=.3, min_tracking_confidence=.4)
    still = vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)), running_mode=vision.RunningMode.IMAGE,
        min_pose_detection_confidence=.3)
    points, world, times = [], [], []
    with av.open(str(clip)) as movie, vision.PoseLandmarker.create_from_options(options) as tracker, \
            vision.PoseLandmarker.create_from_options(still) as single:
        stream = movie.streams.video[0]
        stream.thread_type = "AUTO"
        width, height = stream.codec_context.width, stream.codec_context.height
        fps = float(stream.average_rate or 30)
        origin = None
        for frame in movie.decode(stream):
            t = float(frame.pts*frame.time_base)
            origin = t if origin is None else origin
            rgb = frame.to_ndarray(format="rgb24")
            fit = tracker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(round((t-origin)*1000)))
            if fit.pose_landmarks:
                p = np.array([[j.x*width, j.y*height, j.visibility] for j in fit.pose_landmarks[0]])
                w = np.array([[j.x, j.y, j.z] for j in fit.pose_world_landmarks[0]]) if fit.pose_world_landmarks else None
            else:
                def detect(image):
                    found = single.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=image))
                    if not found.pose_landmarks:
                        return None
                    return ([[j.x, j.y, j.visibility] for j in found.pose_landmarks[0]],
                            [[j.x, j.y, j.z, 1.] for j in found.pose_world_landmarks[0]] if found.pose_world_landmarks else None,
                            None)
                previous = next((q for q in reversed(points) if q is not None), None)
                options_found = candidates(rgb, detect)
                if options_found:
                    def cost(c):
                        value = body_cost(c["points"])
                        if previous is not None:
                            value += float(np.mean(np.hypot(*(c["points"][:, :2]-previous[:, :2]).T)))/max(1., torso_length(c["points"]))
                        return value
                    best = min(options_found, key=cost)
                    p = best["points"]
                    w = None if best["world"] is None else np.asarray(best["world"])[:, :3]
                else:
                    p = w = None
            points.append(p)
            world.append(w)
            times.append(t-origin)
    return {"width": width, "height": height, "fps": fps, "points": points, "world": world, "times": times}


def _mid(points, a, b):
    return (points[a, :2]+points[b, :2])/2


def _knee_angle(points, side):
    hip, knee, ankle = (23, 25, 27) if side == 0 else (24, 26, 28)
    u, v = points[hip, :2]-points[knee, :2], points[ankle, :2]-points[knee, :2]
    return math.degrees(math.acos(np.clip(u @ v/max(1e-9, np.linalg.norm(u)*np.linalg.norm(v)), -1, 1)))


def standing_frames(points, limit=15, world=None):
    """Frames from the clip's opening still stretch where the performer stands straight on the ground.

    The recording protocol asks the performer to stand straight and still for about a second at the start.
    Only that opening stretch is searched: from a low front camera a crouch can look like standing, and a
    straight body at the top of a slow-motion jump is nearly still, so frames later in the clip are not
    trusted. Thresholds sit above pose-detector jitter (a few percent of a torso per frame):
    - still: the hip centre, median-filtered over 5 frames, moves under 6 % of a torso across 5 frames;
      the stretch ends at the first frame that is not still;
    - on the ground: the lower ankle is within 0.4 torso of the clip's floor line (90th percentile of the
      lower ankle, so a single bad detection does not move it);
    - straight: both knees at 155 degrees or more in the picture; ankles and shoulders visible.
    """
    valid = [p for p in points if p is not None and min(p[27, 2], p[28, 2]) >= .5]
    floor = float(np.percentile([max(p[27, 1], p[28, 1]) for p in valid], 90)) if valid else None
    hips = [None if p is None else _mid(p, 23, 24) for p in points]

    def steady_hip(i):
        near = [hips[j] for j in range(max(0, i-2), min(len(hips), i+3)) if hips[j] is not None]
        return np.median(near, axis=0) if near else None

    chosen, started = [], False
    for i, p in enumerate(points):
        if p is None:
            if started:
                break
            continue          # a clip can open with a frame or two before the detector locks on
        started = True
        torso = float(np.linalg.norm(_mid(p, 11, 12)-_mid(p, 23, 24)))
        here, later = steady_hip(i), steady_hip(min(len(points)-1, i+5))
        if later is None or np.linalg.norm(later-here) > .06*torso:
            break
        if min(p[27, 2], p[28, 2], p[11, 2], p[12, 2]) < .5:
            continue
        if floor is not None and max(p[27, 1], p[28, 1]) < floor-.4*torso:
            continue
        if min(_knee_angle(p, 0), _knee_angle(p, 1)) < 155:
            continue
        chosen.append(i)
        if len(chosen) >= limit:
            break
    return chosen


def solve_camera(pose, camera, performer_height, fixed_height=None, horizon_y=None, use_standing=True):
    """Fit pitch, height, distance and offset from standing frames (and the optional pins).

    Returns (camera dict, report dict). The report carries the method and a spread that says how well
    the data pinned the camera (from re-solving with the performer height off by +-3 %).
    """
    from scipy.optimize import least_squares
    width, height = pose["width"], pose["height"]
    frames = standing_frames(pose["points"], world=pose["world"]) if use_standing else []
    cam = dict(camera)
    if horizon_y is not None:
        f = R.focal_pixels(cam, width)
        cam["pitch_deg"] = math.degrees((horizon_y-height/2)/f) if cam["lens"] != "rectilinear" else \
            math.degrees(math.atan((horizon_y-height/2)/f))
    if not frames:
        return solve_from_body(pose, cam, performer_height, fixed_height, horizon_y)
    # Body-axis points only: the nose sits about 10 cm in front of the axis, and at a few metres the solve
    # trades degrees of pitch for tenths of a metre of height to absorb an error that small.
    marks = [("ankle", 27, 28), ("knee", 25, 26), ("hip", 23, 24), ("shoulder", 11, 12)]
    observed = np.mean([[_mid(pose["points"][i], a, b) for _, a, b in marks] for i in frames], axis=0)

    def fit(body_height):
        heights = np.array([STAND_HEIGHT[name]*body_height for name, _, _ in marks])
        free = ["pitch_deg", "height_m", "distance_m", "offset_m"]
        if fixed_height is not None:
            free.remove("height_m")
        if horizon_y is not None:
            free.remove("pitch_deg")

        def residual(x):
            trial = dict(cam, **dict(zip(free, x)))
            if fixed_height is not None:
                trial["height_m"] = fixed_height
            pts = np.column_stack([np.full(len(heights), trial["offset_m"]), np.full(len(heights), trial["distance_m"]), heights])
            return (project(pts, trial, width, height)-observed).ravel()

        start = [{"pitch_deg": 5., "height_m": 1., "distance_m": 3., "offset_m": 0.}[k] for k in free]
        lower = [{"pitch_deg": -80, "height_m": .02, "distance_m": .3, "offset_m": -50}[k] for k in free]
        upper = [{"pitch_deg": 80, "height_m": 20, "distance_m": 100, "offset_m": 50}[k] for k in free]
        result = least_squares(residual, start, bounds=(lower, upper))
        solved = dict(cam, **dict(zip(free, (float(v) for v in result.x))))
        if fixed_height is not None:
            solved["height_m"] = fixed_height
        # One-sigma uncertainty for 2 px landmark noise (plus the misfit, if larger) from the Jacobian.
        sigma = max(2., float(np.sqrt(np.mean(result.fun**2))))
        try:
            covariance = np.linalg.inv(result.jac.T @ result.jac)*sigma**2
            uncertainty = {k: float(np.sqrt(max(0., covariance[j, j]))) for j, k in enumerate(free)}
        except np.linalg.LinAlgError:
            uncertainty = {k: float("inf") for k in free}
        return solved, float(np.sqrt(np.mean(result.fun**2))), uncertainty

    solved, rms, uncertainty = fit(performer_height)
    if rms > 8.:
        # The "standing" frames do not fit a straight standing body (a crouch that looked straight, say):
        # fall back to placing the pose model's own 3D body.
        cam_body, report = solve_from_body(pose, cam, performer_height, fixed_height, horizon_y)
        report["standing_fit_rejected_rms_px"] = round(rms, 1)
        return cam_body, report
    pins = (" + camera height" if fixed_height is not None else "")+(" + horizon" if horizon_y is not None else "")
    report = {"standing_frames": len(frames), "rms_px": round(rms, 2),
              "uncertainty_1sigma": {k: round(v, 3) for k, v in uncertainty.items() if k != "offset_m"}}
    # Second, independent estimate: place the pose model's own 3D body where it was seen. Its errors come from
    # the model's body scale, the standing fit's from the anthropometric table; their mean has held within
    # about 5 % on rendered tests where either alone missed by up to 11 %.
    other, other_report = solve_from_body(pose, dict(cam, height_m=fixed_height or cam["height_m"]), performer_height,
                                          fixed_height, horizon_y)
    if "body placement" in other_report["method"] and (fixed_height is not None or horizon_y is not None):
        keys = ("pitch_deg", "height_m", "distance_m", "offset_m")
        report["methods"] = {"standing": {k: round(solved[k], 3) for k in keys}, "body": {k: round(other[k], 3) for k in keys}}
        report["disagreement"] = {k: round(abs(solved[k]-other[k]), 3) for k in keys[:3]}
        solved = dict(solved, **{k: (solved[k]+other[k])/2 for k in keys})
        report["method"] = "standing performer and body placement (mean)"+pins
    else:
        report["method"] = "standing performer"+pins
    if fixed_height is None and horizon_y is None:
        report["method"] += " (ROUGH: no pin; height and pitch trade off. Give --camera-height or --horizon-y)"
    return solved, report


def body_scale(pose, performer_height):
    """Factor that turns MediaPipe's average-adult world landmarks into this performer's metres."""
    sizes = [np.linalg.norm(w[11]-w[23])+np.linalg.norm(w[23]-w[25])+np.linalg.norm(w[25]-w[27])
             for w in pose["world"] if w is not None]
    typical = float(np.median(sizes)) if sizes else .8
    return performer_height*(.818-.045)/typical/1.03   # shoulder-to-ankle chain of a straight body


def place_body(points, local, camera, width, height):
    """Translation (camera axes) that puts a body of known shape where its landmarks were seen."""
    from scipy.optimize import least_squares
    use = [i for i in (0, *CORE) if points[i, 2] > .5]
    if len(use) < 5:
        return None
    seen = points[use, :2]
    shape = local[use]

    def residual(t):
        return (project_local(shape+t, camera, width, height)-seen).ravel()

    result = least_squares(residual, [0., 0., 3.], bounds=([-50, -50, .2], [50, 50, 200]))
    return result.x if result.success else None


def solve_from_body(pose, camera, performer_height, fixed_height=None, horizon_y=None):
    """Camera from a body that never stands straight (a clip that opens in a crouch, mid-move, ...).

    Each frame's body shape (MediaPipe world landmarks scaled to the performer) is placed in front of the
    camera where its landmarks were seen; that gives distance. The frames where the feet are lowest in the
    picture are taken as ground contact, which gives camera height for a known pitch. Pitch comes from
    --horizon-y; without it the pitch stays at its default and is reported as unmeasured.
    """
    width, height = pose["width"], pose["height"]
    scale = body_scale(pose, performer_height)
    lowest = [max(p[27, 1], p[28, 1]) if p is not None and min(p[27, 2], p[28, 2]) > .5 else -1 for p in pose["points"]]
    if max(lowest) < 0:
        return camera, {"method": "defaults (no visible feet)", "standing_frames": 0}
    floor = max(lowest)
    contact = [i for i, y in enumerate(lowest) if y >= floor-.02*height][:30]
    cam = dict(camera)
    placed = []
    for i in contact:
        w = pose["world"][i]
        if w is None:
            continue
        local = (w-(w[23]+w[24])/2)*scale
        t = place_body(pose["points"][i], local, cam, width, height)
        if t is not None:
            p = pose["points"][i]
            use = [j for j in (0, *CORE) if p[j, 2] > .5]
            fit = float(np.sqrt(np.mean((project_local(local[use]+t, cam, width, height)-p[use, :2])**2)))
            placed.append(((local[27]+local[28])/2+t, t, fit))
    if not placed:
        return camera, {"method": "defaults (body could not be placed)", "standing_frames": 0}
    # Keep the better-fitting half: blurred or deeply bent frames fit the model's body shape poorly and
    # scatter the distance (seen on landing frames: 2.4-2.9 m around a true 3.0 m).
    if len(placed) >= 6:
        cut = float(np.median([f for _, _, f in placed]))
        placed = [q for q in placed if q[2] <= cut]
    placed = [(ankle, t) for ankle, t, _ in placed]
    ankle_z = STAND_HEIGHT["ankle"]*performer_height
    pitch_solved = False
    if fixed_height is not None and horizon_y is None:
        # Known camera height: the pitch is the one that puts the planted feet at ankle height.
        from scipy.optimize import minimize_scalar
        def miss(pitch):
            basis = camera_basis(dict(cam, pitch_deg=pitch))
            return float(np.median([(ankle @ basis)[2]+fixed_height-ankle_z for ankle, _ in placed])**2)
        cam["pitch_deg"] = float(minimize_scalar(miss, bounds=(-70, 70), method="bounded").x)
        pitch_solved = True
    basis = camera_basis(cam)
    heights, ahead, across = [], [], []
    for ankle, t in placed:
        root = t @ basis
        if fixed_height is None:
            heights.append(ankle_z-(ankle @ basis)[2])
        ahead.append(root[1])
        across.append(root[0])
    if fixed_height is None:
        cam["height_m"] = float(np.clip(np.median(heights), .02, 20))
    cam["distance_m"] = float(np.median(ahead))
    cam["offset_m"] = float(np.median(across))
    method = "body placement + ground contact"+(" + camera height" if fixed_height is not None else "") + \
        (" + horizon" if horizon_y is not None else "") + \
        ("" if horizon_y is not None or pitch_solved else " (pitch NOT measured: give --horizon-y or --camera-height)")
    return cam, {"method": method, "standing_frames": 0, "contact_frames": len(ahead),
                 "spread": {"height_m": round(float(np.std(heights)), 3) if heights else 0.,
                            "distance_m": round(float(np.std(ahead)), 3)}}


def body_track(pose, camera, performer_height):
    """Root (hip centre) path in world metres and 33 landmarks relative to it, per frame."""
    width, height = pose["width"], pose["height"]
    depth = camera["distance_m"]
    basis = camera_basis(camera)                    # rows right, down, forward in world
    roots, bodies = [], []
    # MediaPipe world landmarks are metric for an average adult; scale them to this performer.
    scale = body_scale(pose, performer_height)
    last = None
    for p, w in zip(pose["points"], pose["world"]):
        if p is None or w is None:
            roots.append(last[0] if last else [0., depth, performer_height*.5])
            bodies.append(last[1] if last else None)
            continue
        hip = _mid(p, 23, 24)[None]
        root = on_plane_y(hip, camera, width, height, depth)[0]
        local = (w-(w[23]+w[24])/2)*scale            # camera axes: x right, y down, z away
        relative = local @ basis                      # -> world axes
        roots.append([round(float(v), 4) for v in root])
        bodies.append([[round(float(v), 4) for v in row] for row in relative])
        last = (roots[-1], bodies[-1])
    first = next((b for b in bodies if b is not None), None)
    if first is None:
        raise ValueError("No body was found in the clip.")
    bodies = [b if b is not None else first for b in bodies]
    return smooth_track({"root": roots, "landmarks": bodies})


def smooth_track(motion, radius=2):
    """Light centred smoothing (binomial kernel) of detector jitter; keeps timing."""
    weights = np.array([1, 4, 6, 4, 1], float)[2-radius:3+radius]
    weights /= weights.sum()
    root = np.asarray(motion["root"], float)
    body = np.asarray(motion["landmarks"], float)
    def blur(a):
        padded = np.concatenate([a[:1].repeat(radius, 0), a, a[-1:].repeat(radius, 0)])
        return sum(weights[k]*padded[k:k+len(a)] for k in range(len(weights)))
    return {"root": np.round(blur(root), 4).tolist(), "landmarks": np.round(blur(body), 4).tolist()}


def ground_contact(motion, performer_height):
    """Lowest ankle height per frame (world metres)."""
    root = np.asarray(motion["root"])
    body = np.asarray(motion["landmarks"])
    return root[:, 2]+np.minimum(body[:, 27, 2], body[:, 28, 2])


def slow_motion_factor(motion, fps, performer_height):
    """Fit a parabola to the root height during the airborne phase; gravity sets the real time scale."""
    feet = ground_contact(motion, performer_height)
    floor = np.percentile(feet, 10)
    airborne = np.flatnonzero(feet > floor+.08*performer_height)
    if len(airborne) < 8:
        return None, {"airborne_frames": int(len(airborne))}
    # Longest run of consecutive airborne frames.
    runs = np.split(airborne, np.flatnonzero(np.diff(airborne) > 1)+1)
    run = max(runs, key=len)
    if len(run) < 8:
        return None, {"airborne_frames": int(len(run))}
    # Trim the ends: the first and last airborne frames still carry takeoff drive and landing reach.
    trim = max(1, len(run)//8)
    run = run[trim:-trim]
    t = run/fps
    z = np.asarray(motion["root"])[run, 2]
    a, b, c = np.polyfit(t, z, 2)
    if a >= 0:
        return None, {"airborne_frames": int(len(run)), "note": "root does not fall like a thrown body"}
    factor = math.sqrt(GRAVITY/(-2*a))
    rms = float(np.sqrt(np.mean((np.polyval([a, b, c], t)-z)**2)))
    return factor, {"airborne_frames": int(len(run)), "fit_rms_m": round(rms, 4)}


def _srgb(linear):
    c = np.clip(np.asarray(linear, float), 0, 1)
    return np.where(c <= .0031308, c*12.92, 1.055*c**(1/2.4)-.055)


def _linear(srgb):
    c = np.asarray(srgb, float)/255
    return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)


def sample_colors(clip, pose, count=8):
    """Clothing, skin, hair and ground colours (linear RGB, for Blender) from a few well-tracked frames.

    Each is the median of a small patch at a body landmark: torso centre (top), mid-thighs (bottom),
    ankle-to-toe (shoes), mid-forearms (skin, or sleeves if covered), above the ears (hair), and a strip
    along the bottom of the frame away from the performer (ground).
    """
    import av
    good = [i for i, p in enumerate(pose["points"]) if p is not None and float(np.mean(p[list(CORE), 2])) > .7]
    if not good:
        return None
    picks = set(np.array(good)[np.linspace(0, len(good)-1, min(count, len(good))).round().astype(int)].tolist())
    samples = {k: [] for k in ("top", "bottom", "shoes", "skin", "hair", "ground")}
    with av.open(str(clip)) as movie:
        for index, frame in enumerate(movie.decode(video=0)):
            if index > max(picks):
                break
            if index not in picks:
                continue
            rgb = frame.to_ndarray(format="rgb24")
            p = pose["points"][index]
            h, w = rgb.shape[:2]
            torso = max(4., float(np.linalg.norm(_mid(p, 11, 12)-_mid(p, 23, 24))))
            r = max(2, int(torso*.08))

            def patch(xy):
                x, y = int(round(xy[0])), int(round(xy[1]))
                if not (r <= x < w-r and r <= y < h-r):
                    return None
                return np.median(rgb[y-r:y+r+1, x-r:x+r+1].reshape(-1, 3), axis=0)

            shoulders, hips = _mid(p, 11, 12), _mid(p, 23, 24)
            ears = _mid(p, 7, 8)
            spots = {"top": [shoulders*.45+hips*.55],
                     "bottom": [(p[23, :2]+p[25, :2])/2, (p[24, :2]+p[26, :2])/2],
                     "shoes": [(p[27, :2]+p[31, :2])/2, (p[28, :2]+p[32, :2])/2],
                     "skin": [(p[13, :2]+p[15, :2])/2, (p[14, :2]+p[16, :2])/2],
                     "hair": [ears+(ears-shoulders)*.35]}
            for name, points in spots.items():
                for xy in points:
                    value = patch(xy)
                    if value is not None:
                        samples[name].append(value)
            # Sky: the bright, bluish pixels of the top strip outside the performer.
            top = rgb[:max(4, int(h*.12))].reshape(-1, 3).astype(float)
            sky = top[(top[:, 2] > top[:, 0]+8) & (top.mean(axis=1) > 70)]
            if len(sky) > .1*len(top):
                samples.setdefault("sky", []).append(np.median(sky, axis=0))
            left, right = min(p[:, 0].min(), w*.5), max(p[:, 0].max(), w*.5)
            strip = rgb[int(h*.93):, :]
            columns = [c for c in (slice(int(w*.05), max(int(w*.05)+1, int(left-torso))),
                                   slice(min(w-1, int(right+torso)), int(w*.95))) if c.stop-c.start > 8]
            for c in columns:
                samples["ground"].append(np.median(strip[:, c].reshape(-1, 3), axis=0))
    colors = {k: [round(float(v), 4) for v in _linear(np.median(vals, axis=0))] for k, vals in samples.items() if vals}
    return colors


def measure(clip, model, performer_height=1.75, camera_height=None, horizon_y=None, fov=70.,
            lens="rectilinear", look=False, style_model=None, use_standing=True):
    pose = read_pose(clip, model)
    width, height, fps = pose["width"], pose["height"], pose["fps"]
    camera = dict(R.DEFAULT["camera"], lens=lens, fov_deg=fov)
    if camera_height is not None:
        camera["height_m"] = camera_height
    camera, report = solve_camera(pose, camera, performer_height, camera_height, horizon_y, use_standing)
    motion = body_track(pose, camera, performer_height)
    factor, timing = slow_motion_factor(motion, fps, performer_height)
    report["timing"] = timing
    report["tracked_frames"] = sum(p is not None for p in pose["points"])
    report["frames"] = len(pose["points"])
    colors = sample_colors(clip, pose) or {}
    ground = colors.pop("ground", None)
    sky = colors.pop("sky", None)
    recipe = R.new(frame={"width": width, "height": height, "fps": round(fps, 5), "frames": len(pose["points"])},
                   camera={k: (round(v, 4) if isinstance(v, float) else v) for k, v in camera.items()},
                   performer={"height_m": performer_height, "motion": motion,
                              "colors": dict(R.DEFAULT["performer"]["colors"], **colors)},
                   timing={"slow_motion": round(factor, 3) if factor else 1.})
    if ground:
        recipe["light"]["ground_color"] = ground
    if sky:
        recipe["light"]["sky_color"] = sky
    if colors or ground or sky:
        # Colours were measured from camera output: show them as such, without a filmic tone curve.
        recipe["render"]["view_transform"] = "Standard"
    if look:
        tools = Path(__file__).resolve().parent
        sys.path.insert(0, str(tools))
        from recording_style import analyse
        recipe["look"] = analyse(clip, style_model=style_model)
    return R.validate(recipe), report


# ------------------------------------------------------------------ from scratch

def _rot_x(points, angle):
    """Rotate (N, 3) points about the X axis (left-right) by angle radians; positive tips the head backward (+Y)."""
    c, s = math.cos(angle), math.sin(angle)
    out = points.copy()
    out[:, 1], out[:, 2] = points[:, 1]*c+points[:, 2]*s, -points[:, 1]*s+points[:, 2]*c
    return out


def body_pose(h, hip_flex=0., knee_flex=0., shoulder_flex=0., elbow_flex=0., lean=0.):
    """33 MediaPipe-ordered landmarks for a body facing the camera (-Y), relative to the hip centre, Z up.

    Angles in radians. hip_flex raises the thighs forward (toward -Y), knee_flex bends the shins back,
    shoulder_flex raises the arms forward and up, lean tips the whole body backward (+Y).
    """
    seg = {"thigh": .245*h, "shin": .24*h, "foot": .152*h, "torso": .288*h, "neck": .07*h, "head": .13*h,
           "upper": .186*h, "fore": .146*h, "hand": .108*h, "hipw": .095*h, "shw": .129*h}
    P = np.zeros((33, 3))
    shoulder_z = seg["torso"]
    P[11], P[12] = (-seg["shw"], 0, shoulder_z), (seg["shw"], 0, shoulder_z)   # image-left of camera = performer's left
    P[23], P[24] = (-seg["hipw"], 0, 0), (seg["hipw"], 0, 0)
    for side, (hip, knee, ankle, heel, toe) in enumerate(((23, 25, 27, 29, 31), (24, 26, 28, 30, 32))):
        thigh_dir = np.array([0, -math.sin(hip_flex), -math.cos(hip_flex)])
        P[knee] = P[hip]+thigh_dir*seg["thigh"]
        shin_angle = hip_flex-knee_flex
        P[ankle] = P[knee]+np.array([0, -math.sin(shin_angle), -math.cos(shin_angle)])*seg["shin"]
        foot_angle = shin_angle+math.pi/2
        P[heel] = P[ankle]+np.array([0, .03*h*math.sin(shin_angle), -.03*h*math.cos(shin_angle)])
        P[toe] = P[ankle]+np.array([0, -math.sin(foot_angle), -math.cos(foot_angle)])*seg["foot"]*.75
    for side, (sh, el, wr, pinky, index, thumb) in enumerate(((11, 13, 15, 17, 19, 21), (12, 14, 16, 18, 20, 22))):
        upper_dir = np.array([0, -math.sin(shoulder_flex), -math.cos(shoulder_flex)])
        P[el] = P[sh]+upper_dir*seg["upper"]
        fore_angle = shoulder_flex+elbow_flex
        fore_dir = np.array([0, -math.sin(fore_angle), -math.cos(fore_angle)])
        P[wr] = P[el]+fore_dir*seg["fore"]
        for k, spread in ((pinky, .02), (index, -.02), (thumb, -.035)):
            P[k] = P[wr]+fore_dir*seg["hand"]*.6+np.array([(spread if side else -spread)*h, 0, 0])
    # Nose at the table's .92 of height when standing (hip at .53, shoulders at .818).
    head = np.array([0, -.02*h, shoulder_z+.102*h])
    P[0] = head+[0, -.09*h*.6, 0]
    for k, dx in ((1, -.018), (2, -.03), (3, -.042), (4, .018), (5, .03), (6, .042)):
        P[k] = head+[dx*h, -.08*h*.6, .02*h]
    P[7], P[8] = head+[-.06*h, 0, 0], head+[.06*h, 0, 0]
    P[9], P[10] = P[0]+[-.02*h, .005*h, -.03*h], P[0]+[.02*h, .005*h, -.03*h]
    # Built with the performer's left at -X; facing the camera (-Y), their left is at +X (image right).
    P[:, 0] *= -1
    return _rot_x(P, lean)


def leg_extent(h, hip_flex=0., knee_flex=0.):
    """Vertical drop from hip joint to ankle for body_pose's leg angles."""
    return .245*h*math.cos(hip_flex)+.24*h*math.cos(hip_flex-knee_flex)


def _ease(x):
    x = min(1., max(0., x))
    return x*x*(3-2*x)


def backflip(h=1.75, rise=.7, rotation=360., fps=30., slow_motion=1., stand_seconds=.25, crouch_seconds=.35,
             land_seconds=.4, count=1, rebound_seconds=.3):
    """Physically timed standing backflips, count of them in sequence (land, rebound into the next crouch).

    Times are real seconds; the clip plays them slow_motion times slower. Each flip rises `rise` metres at the
    hips and turns `rotation` degrees backward; airtime follows from gravity. Arms move continuously: up through
    the crouch, overhead at takeoff, back down through each landing.
    """
    ankle = STAND_HEIGHT["ankle"]*h
    hip_stand = ankle+leg_extent(h)
    v0 = math.sqrt(2*GRAVITY*rise)
    air = 2*v0/GRAVITY
    phases = [("stand", stand_seconds, 0)]
    for flip in range(max(1, int(count))):
        last = flip == max(1, int(count))-1
        phases += [("crouch", crouch_seconds, flip), ("air", air, flip), ("land", land_seconds if last else rebound_seconds, flip)]
    total = sum(length for _, length, _ in phases)
    frames = int(math.ceil(total*slow_motion*fps))+1
    overhead = math.pi*.95
    roots, bodies = [], []
    for k in range(frames):
        t = k/(fps*slow_motion)
        elapsed = 0.
        for name, length, flip in phases:
            if t < elapsed+length or (name, flip) == (phases[-1][0], phases[-1][2]):
                break
            elapsed += length
        u = min(1., (t-elapsed)/length) if length > 0 else 1.
        turned = math.radians(rotation)*flip
        if name == "stand":
            pose, z, spin = body_pose(h), hip_stand, 0.
        elif name == "crouch":
            dip = math.sin(math.pi*min(1., u*1.15))       # sink, then drive up
            pose = body_pose(h, hip_flex=1.0*dip, knee_flex=1.5*dip, shoulder_flex=overhead*_ease(u), lean=-.25*dip)
            z = ankle+leg_extent(h, 1.0*dip, 1.5*dip)
            spin = turned
        elif name == "air":
            ta = u*air
            z = hip_stand+v0*ta-GRAVITY*ta*ta/2
            tuck = math.sin(math.pi*min(1., u*1.1))**1.2
            pose = body_pose(h, hip_flex=2.0*tuck, knee_flex=2.2*tuck, shoulder_flex=overhead-math.pi*.45*tuck,
                             elbow_flex=.6*tuck)
            spin = turned+math.radians(rotation)*_ease(u*1.05)
        else:
            absorb = math.sin(math.pi*min(1., u))*.8
            pose = body_pose(h, hip_flex=.9*absorb, knee_flex=1.3*absorb, shoulder_flex=overhead*(1-_ease(u)),
                             lean=-.2*absorb)
            z = ankle+leg_extent(h, .9*absorb, 1.3*absorb)
            spin = turned+math.radians(rotation)
        bodies.append(np.round(_rot_x(pose, spin), 4).tolist())
        roots.append([0., 0., round(z, 4)])
    return {"root": roots, "landmarks": bodies}, frames


MOVES = {"backflip": backflip}


def new_recipe(move="backflip", performer_height=1.75, rise=.7, slow_motion=1., fps=30., camera=None, light=None,
               width=1920, height=1080, count=1):
    motion, frames = MOVES[move](h=performer_height, rise=rise, fps=fps, slow_motion=slow_motion, count=count)
    cam = dict(R.DEFAULT["camera"], **(camera or {}))
    # The track is centred on the performer's spot: move it out to the camera distance.
    for root in motion["root"]:
        root[0] += cam["offset_m"]
        root[1] += cam["distance_m"]
    return R.validate(R.new(frame={"width": width, "height": height, "fps": fps, "frames": frames}, camera=cam,
                            performer={"height_m": performer_height, "motion": motion},
                            timing={"slow_motion": slow_motion}, light=dict(R.DEFAULT["light"], **(light or {}))))


def _linear_srgb(channel):
    channel = float(channel)
    return channel/12.92 if channel <= .04045 else ((channel+.055)/1.055)**2.4


def _linear_rgb(rgb):
    return [round(_linear_srgb(channel), 4) for channel in rgb]


def shirt_recipe(steps=6, start=1., stop=.08, height=1.7, yaw_deg=-48., distance=1.25, fov=26., pitch=0.,
                 width=720, height_px=1080, samples=24):
    """A still three-quarter mannequin whose shirt opacity decreases one step per frame.

    The body does not move. Trim stays opaque in the renderer, so the garment's
    edges remain while the cloth opens onto the torso behind it. Colours are a
    peach display mannequin, a white crop top and a grey studio, stored in linear
    light. Nothing here is a measured body.
    """
    from shirt import opacity_ramp
    pose = body_pose(height)
    yaw = math.radians(yaw_deg)
    cosine, sine = math.cos(yaw), math.sin(yaw)
    turned = pose.copy()
    turned[:, 0] = pose[:, 0]*cosine-pose[:, 1]*sine
    turned[:, 1] = pose[:, 0]*sine+pose[:, 1]*cosine
    opacities = opacity_ramp(start, stop, steps)
    hip_z = round(STAND_HEIGHT["hip"]*height, 4)
    motion = {"root": [[0., distance, hip_z] for _ in opacities],
              "landmarks": [np.round(turned, 4).tolist() for _ in opacities]}
    skin, cloth, trim = _linear_rgb((.89, .66, .54)), _linear_rgb((.95, .93, .91)), _linear_rgb((.98, .98, .98))
    studio = _linear_rgb((.46, .46, .47))
    camera = {"lens": "rectilinear", "fov_deg": fov, "height_m": round(hip_z+.12*height, 4), "pitch_deg": pitch,
              "roll_deg": 0., "distance_m": distance, "offset_m": 0.}
    return R.validate(R.new(
        frame={"width": width, "height": height_px, "fps": 2., "frames": steps},
        camera=camera,
        performer={"height_m": height, "motion": motion,
                   "colors": {"top": cloth, "bottom": skin, "shoes": _linear_rgb((.72, .72, .72)),
                              "skin": skin, "hair": skin},
                   "shirt": {"opacity": opacities, "color": cloth, "trim": trim, "clearance_m": .008}},
        light={"sun_elevation_deg": 32., "sun_azimuth_deg": 40., "sun_strength": 1.3, "sky_turbidity": 2.,
               "ground_color": studio},
        scene={"slab_m": .6, "blocks": [], "studio": studio},
        render={"samples": samples, "seed": 7, "motion_blur": 0., "view_transform": "Standard",
                "white_balance": False}))


# ------------------------------------------------------------------ rendering

def render(recipe_path, output, scale=.5, frames=None, samples=None, blender="blender", look=True, keep_frames=None,
           cpu=False, extra_settings=None):
    """Render a recipe with Blender, encode H.264, then apply the recipe's recorded look when it has one."""
    import av
    from fractions import Fraction
    recipe = R.load(recipe_path)
    script = Path(__file__).resolve().parent/"blender_scene.py"
    with tempfile.TemporaryDirectory(dir="/dev/shm" if Path("/dev/shm").is_dir() else None) as scratch:
        work = Path(scratch)
        settings = {"scale": scale, "frames": frames, "samples": samples, "device": "cpu" if cpu else "auto"}
        if extra_settings:
            settings.update(extra_settings)

        def blender_frames(options, folder):
            (work/"settings.json").write_text(json.dumps(options))
            command = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script), "--",
                       str(Path(recipe_path).resolve()), str(work/folder), str(work/"settings.json")]
            done = subprocess.run(command, capture_output=True, text=True)
            if done.returncode:
                raise RuntimeError("Blender failed:\n"+done.stdout[-3000:]+done.stderr[-3000:])
            found = sorted((work/folder).glob("*.png"))
            if not found:
                raise RuntimeError("Blender wrote no frames.")
            return found

        import cv2
        render_opts = recipe.get("render") or {}
        balance = (recipe["light"].get("ground_color") and render_opts.get("view_transform") == "Standard"
                   and render_opts.get("white_balance", True))
        gain = None
        if balance:
            # Exposure and white balance, as a camera sets them: per-channel gains (in linear light) that bring
            # the rendered ground strip to the ground colour measured from the reference. Found on a one-frame
            # preview; the measured sky, which the camera sees directly, is pre-divided by the same gains.
            preview = blender_frames(dict(settings, frames=1, export_glb=None), "preview")[0]
            first = cv2.cvtColor(cv2.imread(str(preview)), cv2.COLOR_BGR2RGB)
            h, w = first.shape[:2]
            strip = first[int(h*.93):, int(w*.05):int(w*.95)].reshape(-1, 3)
            gain = np.clip(np.asarray(recipe["light"]["ground_color"])/np.maximum(_linear(np.median(strip, axis=0)), 1e-4), .25, 4.)
            settings["sky_compensation"] = (1/gain).tolist()
            table = np.clip(np.rint(255*_srgb(_linear(np.arange(256))[:, None]*gain[None])), 0, 255).astype(np.uint8)
        images = blender_frames(settings, "frames")
        if keep_frames:
            Path(keep_frames).mkdir(parents=True, exist_ok=True)
            for image in images:
                shutil.copy(image, Path(keep_frames)/image.name)
        fps = Fraction(recipe["frame"]["fps"]).limit_denominator(1001)
        plain = work/"plain.mp4"
        with av.open(str(plain), "w") as out:
            stream = out.add_stream("libx264", rate=fps, options={"crf": "14", "preset": "medium"})
            first = cv2.imread(str(images[0]))
            stream.width, stream.height, stream.pix_fmt = first.shape[1]//2*2, first.shape[0]//2*2, "yuv420p"
            for image in images:
                rgb = cv2.cvtColor(cv2.imread(str(image)), cv2.COLOR_BGR2RGB)[:stream.height, :stream.width]
                if gain is not None:
                    rgb = np.stack([table[rgb[..., c], c] for c in range(3)], axis=-1)
                for packet in stream.encode(av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb), format="rgb24")):
                    out.mux(packet)
            for packet in stream.encode():
                out.mux(packet)
        report = {"frames": len(images), "look": None,
                  "white_balance_gain": None if gain is None else [round(float(g), 3) for g in gain]}
        if look and recipe.get("look"):
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from recording_style import apply
            # A recipe with measured colours keeps them; the look adds the camera's vignette, texture,
            # motion and encoding. A from-scratch recipe also takes the look's colour grade.
            measured_colors = (recipe.get("render") or {}).get("view_transform") == "Standard"
            report["look"] = apply(plain, recipe["look"], output, color=not measured_colors)
        else:
            shutil.copy(plain, output)
    return report


# ------------------------------------------------------------------ scoring

def score(reference, rendered, model, style_model=None):
    """Compare a render with a reference: recorded look, and pose path in frame-height units."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from recording_style import analyse, similarity
    a, b = read_pose(reference, model), read_pose(rendered, model)
    count = min(len(a["points"]), len(b["points"]))
    errors, found = [], 0
    for i in range(count):
        p = a["points"][int(i*len(a["points"])/count)]
        q = b["points"][i]
        if p is None or q is None:
            continue
        found += 1
        pa = p[list(CORE), :2]/[a["width"], a["height"]]
        qb = q[list(CORE), :2]/[b["width"], b["height"]]
        errors.append(float(np.mean(np.hypot((pa-qb)[:, 0]*a["width"]/a["height"], (pa-qb)[:, 1]))))
    look, groups = similarity(analyse(reference, style_model=style_model), analyse(rendered, style_model=style_model))
    return {"pose_frames_compared": found, "pose_detected_in_render": sum(q is not None for q in b["points"]),
            "render_frames": len(b["points"]),
            "pose_error_frame_heights": round(float(np.median(errors)), 4) if errors else None,
            "look_match": round(look, 1), "look_groups": groups}


def _contact_sheet(folder, opacities, dest):
    """One labelled still per opacity, left to right, opaque first."""
    import cv2
    frames = sorted(Path(folder).glob("*.png"))
    if len(frames) != len(opacities):
        raise RuntimeError(f"Expected {len(opacities)} shirt frames, found {len(frames)}.")
    images = [cv2.imread(str(path)) for path in frames]
    labelled = []
    for image, opacity in zip(images, opacities):
        tile = image.copy()
        cv2.rectangle(tile, (0, 0), (tile.shape[1], 36), (40, 40, 40), -1)
        cv2.putText(tile, f"opacity {opacity:.2f}", (12, 26), cv2.FONT_HERSHEY_SIMPLEX, .7, (245, 245, 245), 2, cv2.LINE_AA)
        labelled.append(tile)
    cv2.imwrite(str(dest), cv2.hconcat(labelled))


def write_shirt_study(out_dir, steps=6, start=1., stop=.08, height=1.7, yaw_deg=58., samples=24, scale=1.,
                      blender="blender", cpu=False):
    """Write the recipe, the opacity steps, a contact sheet and a review GLB."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out/"review").mkdir(parents=True, exist_ok=True)
    recipe = shirt_recipe(steps=steps, start=start, stop=stop, height=height, yaw_deg=yaw_deg, samples=samples)
    R.save(recipe, out/"recipe.json")
    report = render(out/"recipe.json", out/"opacity.mp4", scale=scale, samples=samples, blender=blender,
                    look=False, keep_frames=out/"frames", cpu=cpu,
                    extra_settings={"export_glb": str((out/"review"/"model.glb").resolve())})
    _contact_sheet(out/"frames", recipe["performer"]["shirt"]["opacity"], out/"contact.png")
    report["opacities"] = recipe["performer"]["shirt"]["opacity"]
    report["recipe"] = str(out/"recipe.json")
    return report


# ------------------------------------------------------------------ command line

def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = cli.add_subparsers(dest="command", required=True)
    m = commands.add_parser("measure")
    m.add_argument("clip", type=Path)
    m.add_argument("recipe", type=Path)
    m.add_argument("--model", type=Path, required=True, help="MediaPipe pose_landmarker_full .task")
    m.add_argument("--height", type=float, default=1.75, help="performer height in metres")
    m.add_argument("--camera-height", type=float)
    m.add_argument("--horizon-y", type=float)
    m.add_argument("--fov", type=float, default=70.)
    m.add_argument("--lens", default="rectilinear", choices=("fisheye_equidistant", "rectilinear"))
    m.add_argument("--look", action="store_true", help="also learn the clip's recorded look into the recipe")
    m.add_argument("--no-standing", action="store_true", help="the clip does not open with the performer standing")
    m.add_argument("--style-model", type=Path)
    n = commands.add_parser("new")
    n.add_argument("recipe", type=Path)
    n.add_argument("--move", default="backflip", choices=sorted(MOVES))
    n.add_argument("--height", type=float, default=1.75)
    n.add_argument("--rise", type=float, default=.7)
    n.add_argument("--count", type=int, default=1, help="how many times in sequence")
    n.add_argument("--slow-motion", type=float, default=1.)
    n.add_argument("--fps", type=float, default=30.)
    n.add_argument("--camera-height", type=float, default=1.3)
    n.add_argument("--pitch", type=float, default=0.)
    n.add_argument("--distance", type=float, default=4.)
    n.add_argument("--fov", type=float, default=70.)
    n.add_argument("--lens", default="rectilinear", choices=("fisheye_equidistant", "rectilinear"))
    n.add_argument("--look", type=Path, help="a recording-style profile JSON to give the render")
    r = commands.add_parser("render")
    r.add_argument("recipe", type=Path)
    r.add_argument("output", type=Path)
    r.add_argument("--scale", type=float, default=.5)
    r.add_argument("--frames", type=int)
    r.add_argument("--samples", type=int)
    r.add_argument("--blender", default="blender")
    r.add_argument("--no-look", action="store_true")
    r.add_argument("--keep-frames", type=Path)
    r.add_argument("--cpu", action="store_true", help="render on the CPU (no supported GPU)")
    sh = commands.add_parser("shirt", help="render a still mannequin while the shirt opacity steps down")
    sh.add_argument("out_dir", type=Path)
    sh.add_argument("--steps", type=int, default=6)
    sh.add_argument("--start", type=float, default=1.)
    sh.add_argument("--stop", type=float, default=.08)
    sh.add_argument("--height", type=float, default=1.7)
    sh.add_argument("--yaw", type=float, default=58., help="degrees; turns the mannequin toward a three-quarter view")
    sh.add_argument("--samples", type=int, default=24)
    sh.add_argument("--scale", type=float, default=1.)
    sh.add_argument("--blender", default="blender")
    sh.add_argument("--cpu", action="store_true")
    s = commands.add_parser("score")
    s.add_argument("reference", type=Path)
    s.add_argument("rendered", type=Path)
    s.add_argument("--model", type=Path, required=True)
    s.add_argument("--style-model", type=Path)
    args = cli.parse_args()
    try:
        if args.command == "measure":
            recipe, report = measure(args.clip, args.model, args.height, args.camera_height, args.horizon_y, args.fov,
                                     args.lens, args.look, args.style_model, not args.no_standing)
            R.save(recipe, args.recipe)
            print(json.dumps({"camera": recipe["camera"], "slow_motion": recipe["timing"]["slow_motion"], "report": report}))
        elif args.command == "new":
            camera = {"height_m": args.camera_height, "pitch_deg": args.pitch, "distance_m": args.distance,
                      "fov_deg": args.fov, "lens": args.lens}
            recipe = new_recipe(args.move, args.height, args.rise, args.slow_motion, args.fps, camera, count=args.count)
            if args.look:
                recipe["look"] = json.loads(args.look.read_text())
            R.save(recipe, args.recipe)
            print(json.dumps({"frames": recipe["frame"]["frames"], "camera": recipe["camera"]}))
        elif args.command == "render":
            print(json.dumps(render(args.recipe, args.output, args.scale, args.frames, args.samples, args.blender,
                                    not args.no_look, args.keep_frames, args.cpu), default=str))
        elif args.command == "shirt":
            print(json.dumps(write_shirt_study(args.out_dir, args.steps, args.start, args.stop, args.height, args.yaw,
                                              args.samples, args.scale, args.blender, args.cpu), default=str))
        else:
            print(json.dumps(score(args.reference, args.rendered, args.model, args.style_model)))
    except (ValueError, OSError, RuntimeError) as error:
        cli.exit(1, f"{error}\n")


if __name__ == "__main__":
    sys.exit(main())
