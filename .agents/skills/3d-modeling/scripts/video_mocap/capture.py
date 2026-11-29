"""Track one performer in one camera shot and save per-frame MediaPipe landmarks.

The landmarks ("dots") stay in a caller-chosen working directory. They are an
intermediate for retarget.py and are never shipped with the game clips.

    python capture.py --src <clip> --t0 <s> --t1 <s> --crop x,y,w,h \
        --model <pose_landmarker.task> --out <landmarks.npz> [--turns]

--crop restricts tracking to one panel of a multi-view reference sheet.
--turns tries four frame rotations on every frame, for flips and rolls.
--stabilize measures camera pans from background features so a following camera can be
undone; the cumulative image shift is saved as "pan".
"""
import argparse
import math
import sys
from pathlib import Path

import av
import cv2
import mediapipe as mp
import numpy as np

SWAP = np.array([0, 4, 5, 6, 1, 2, 3, 8, 7, 10, 9, 12, 11, 14, 13, 16, 15, 18, 17, 20, 19, 22, 21,
                 24, 23, 26, 25, 28, 27, 30, 29, 32, 31])
CORE = [11, 12, 23, 24, 25, 26, 27, 28]
TURNS = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def turn_points(px, degrees, w, h):
    """Map pixel coordinates found in a clockwise-turned frame back to the upright frame."""
    x, y = px[:, 0], px[:, 1]
    if degrees == 90:      # turned frame is h wide, w tall
        return np.column_stack([y, h - 1 - x])
    if degrees == 180:
        return np.column_stack([w - 1 - x, h - 1 - y])
    if degrees == 270:
        return np.column_stack([w - 1 - y, x])
    return px


def turn_world(world, degrees):
    """Undo a clockwise frame turn on camera-aligned metric landmarks (x right, y down)."""
    if not degrees:
        return world
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    out = world.copy()
    out[:, 0] = c * world[:, 0] + s * world[:, 1]
    out[:, 1] = -s * world[:, 0] + c * world[:, 1]
    return out


def answer(found, degrees, cw, ch, crop):
    if not found.pose_landmarks:
        return None
    lm = found.pose_landmarks[0]
    tw, th = (ch, cw) if degrees in (90, 270) else (cw, ch)
    px = np.array([[j.x * tw, j.y * th] for j in lm])
    px = turn_points(px, degrees, cw, ch) + crop[:2]
    vis = np.array([j.visibility for j in lm])
    world = turn_world(np.array([[j.x, j.y, j.z] for j in found.pose_world_landmarks[0]]), degrees)
    return px, vis, world


def cost(candidate, previous):
    px, vis, _ = candidate
    value = 1 - float(np.mean(vis[CORE]))
    torso = np.linalg.norm((px[11] + px[12]) / 2 - (px[23] + px[24]) / 2)
    if previous is not None:
        prev_px = previous[0]
        prev_torso = max(np.linalg.norm((prev_px[11] + prev_px[12]) / 2 - (prev_px[23] + prev_px[24]) / 2), 1)
        value += float(np.mean(np.linalg.norm(px[CORE] - prev_px[CORE], axis=1))) / prev_torso
        value += .5 * max(0., abs(math.log(max(torso, 1) / prev_torso)) - .4)
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--t0", type=float, default=0)
    ap.add_argument("--t1", type=float, default=1e9)
    ap.add_argument("--crop", default=None)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--turns", action="store_true")
    ap.add_argument("--stabilize", action="store_true")
    args = ap.parse_args()

    vision = mp.tasks.vision
    base = mp.tasks.BaseOptions(model_asset_path=args.model)
    video = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=base, running_mode=vision.RunningMode.VIDEO,
        min_pose_detection_confidence=.3, min_pose_presence_confidence=.3, min_tracking_confidence=.4))
    still = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=base, running_mode=vision.RunningMode.IMAGE, min_pose_detection_confidence=.3))

    times, pixels, visible, worlds, turned, pans = [], [], [], [], [], []
    previous = None
    orb = cv2.ORB_create(2000)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    last_features, pan = None, np.zeros(2)
    with av.open(args.src) as movie:
        stream = movie.streams.video[0]
        stream.thread_type = "AUTO"
        width, height = stream.codec_context.width, stream.codec_context.height
        crop = np.array([int(v) for v in args.crop.split(",")]) if args.crop else np.array([0, 0, width, height])
        x, y, w, h = crop
        for frame in movie.decode(stream):
            t = float(frame.pts * frame.time_base)
            if t < args.t0:
                continue
            if t > args.t1:
                break
            rgb = np.ascontiguousarray(frame.to_ndarray(format="rgb24")[y:y + h, x:x + w])
            options = []
            stamp = int(round((t - args.t0) * 1000))
            got = answer(video.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), stamp), 0, w, h, crop)
            if got is not None:
                options.append((0, got))
            if args.turns or got is None:
                for degrees, code in TURNS.items():
                    image = np.ascontiguousarray(cv2.rotate(rgb, code))
                    alt = answer(still.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=image)), degrees, w, h, crop)
                    if alt is not None:
                        options.append((degrees, alt))
            # Left/right leg swaps are repaired later with motion prediction in retarget.py.
            if options:
                degrees, best = min(options, key=lambda o: cost(o[1], previous) + (0 if o[0] == 0 else .02))
                previous = best
                pixels.append(best[0]); visible.append(best[1]); worlds.append(best[2]); turned.append(degrees)
            else:
                pixels.append(np.full((33, 2), np.nan)); visible.append(np.zeros(33)); worlds.append(np.full((33, 3), np.nan))
                turned.append(-1)
            times.append(t - args.t0)
            if args.stabilize:
                gray = cv2.cvtColor(frame.to_ndarray(format="rgb24"), cv2.COLOR_RGB2GRAY)
                mask = np.full(gray.shape, 255, np.uint8)
                if np.isfinite(pixels[-1][0, 0]):
                    lo = np.nanmin(pixels[-1], 0) - 60
                    hi = np.nanmax(pixels[-1], 0) + 60
                    mask[max(int(lo[1]), 0):int(hi[1]), max(int(lo[0]), 0):int(hi[0])] = 0
                kp, des = orb.detectAndCompute(gray, mask)
                if last_features is not None and des is not None and last_features[1] is not None:
                    matches = matcher.match(last_features[1], des)
                    if len(matches) > 12:
                        a = np.float32([last_features[0][m.queryIdx].pt for m in matches])
                        b = np.float32([kp[m.trainIdx].pt for m in matches])
                        M, inliers = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=2.0)
                        if M is not None:
                            pan = pan + M[:, 2]
                last_features = (kp, des)
                pans.append(pan.copy())
    np.savez_compressed(args.out, t=np.array(times), px=np.array(pixels), vis=np.array(visible),
                        world=np.array(worlds), turn=np.array(turned), size=np.array([width, height]),
                        pan=np.array(pans) if pans else np.zeros((len(times), 2)))
    found = int(np.sum(np.array(turned) >= 0))
    print(f"{Path(args.out).name}: {found}/{len(times)} frames tracked, "
          f"{len(times) / max(times[-1], 1e-6):.1f} fps, turned {int(np.sum(np.array(turned) > 0))}")


if __name__ == "__main__":
    sys.exit(main())
