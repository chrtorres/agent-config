"""Track a body that turns upside down or sideways (flips, handstands, cartwheels).

Pose models are trained mostly on upright people. On an inverted body they
still return a skeleton, but often a wrong one: legs drawn across the torso,
or left and right exchanged from one frame to the next. This module runs the
detector on the frame turned 0, 90, 180 and 270 degrees, maps every answer
back to the original frame, and then picks one answer per frame by dynamic
programming (Viterbi) over the whole clip:

- each answer costs (1 - confidence of the core joints) plus a penalty for an
  implausible body (left and right limb lengths that disagree, or a torso of
  impossible length for the clip);
- moving from one frame's answer to the next costs how far the joints jump,
  relative to the torso length, so the chosen track is the one that moves
  like a body;
- each answer can also be taken with left and right exchanged, so labels stay
  on the same limbs through a rotation.

The result is a per-frame list of 33 landmarks in original-frame pixels (and
rotated-back world landmarks and masks when asked), plus which rotation and
label order were used.
"""
import math

import cv2
import numpy as np

ROTATIONS = (0, 90, 180, 270)            # clockwise turn applied to the frame before detection
_CODES = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
_UNDO = {90: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_CLOCKWISE}
CORE = (11, 12, 23, 24, 25, 26, 27, 28)  # shoulders, hips, knees, ankles
# MediaPipe's 33 landmarks with left and right exchanged.
SWAP = np.array([0, 4, 5, 6, 1, 2, 3, 8, 7, 10, 9, 12, 11, 14, 13, 16, 15, 18, 17, 20, 19, 22, 21,
                 24, 23, 26, 25, 28, 27, 30, 29, 32, 31])
LIMBS = (((11, 13), (12, 14)), ((13, 15), (14, 16)), ((23, 25), (24, 26)), ((25, 27), (26, 28)))
MISSING_COST = 1.6       # a frame with no usable answer
MOTION_WEIGHT = 1.2      # cost per torso length of mean joint movement between frames


def rotate(rgb, degrees):
    return rgb if degrees == 0 else np.ascontiguousarray(cv2.rotate(rgb, _CODES[degrees]))


def unrotate_mask(mask, degrees):
    return mask if degrees == 0 or mask is None else np.ascontiguousarray(cv2.rotate(mask, _UNDO[degrees]))


def unrotate_points(points, degrees, width, height):
    """Pixel (x, y) found on the turned frame -> pixel (x, y) on the original width x height frame."""
    x, y = points[:, 0], points[:, 1]
    if degrees == 0:
        return points.copy()
    if degrees == 90:      # original (x, y) went to (height - y, x)
        return np.stack([y, height-x], 1)
    if degrees == 180:
        return np.stack([width-x, height-y], 1)
    return np.stack([width-y, x], 1)   # 270: original (x, y) went to (y, width - x)


def unrotate_world(world, degrees):
    """Undo the frame turn on camera-aligned metric landmarks (x right, y down)."""
    if degrees == 0 or world is None:
        return world
    angle = math.radians(degrees)
    c, s = math.cos(angle), math.sin(angle)
    out = np.array(world, np.float64)
    x, y = out[:, 0].copy(), out[:, 1].copy()
    out[:, 0], out[:, 1] = x*c+y*s, -x*s+y*c
    return out


def candidates(rgb, detect):
    """Run detect on four turns of the frame. detect(rgb) -> (landmarks Nx3 normalised x, y, visibility,
    world Nx4 or None, mask or None) or None. Returns answers mapped back to the original frame."""
    height, width = rgb.shape[:2]
    found = []
    for degrees in ROTATIONS:
        turned = rotate(rgb, degrees)
        answer = detect(turned)
        if answer is None:
            continue
        landmarks, world, mask = answer
        landmarks = np.asarray(landmarks, np.float64)
        pixels = landmarks[:, :2]*[turned.shape[1], turned.shape[0]]
        points = np.column_stack([unrotate_points(pixels, degrees, width, height), landmarks[:, 2]])
        if world is not None:
            world = np.asarray(world, np.float64)
            world = np.column_stack([unrotate_world(world[:, :3], degrees), world[:, 3:]])
        found.append({"rotation": degrees, "points": points, "world": world, "mask": unrotate_mask(mask, degrees)})
    return found


def torso_length(points):
    shoulders = (points[11, :2]+points[12, :2])/2
    hips = (points[23, :2]+points[24, :2])/2
    return float(np.hypot(*(shoulders-hips)))


def body_cost(points, typical_torso=None):
    """Lower is better: unconfident core joints and implausible proportions cost more."""
    confidence = float(np.mean(points[list(CORE), 2]))
    cost = 1-confidence
    torso = torso_length(points)
    for left, right in LIMBS:
        a = np.hypot(*(points[left[0], :2]-points[left[1], :2]))
        b = np.hypot(*(points[right[0], :2]-points[right[1], :2]))
        if max(a, b) > 1e-6:
            # Matching limbs seen from any side rarely differ by more than ~2x in projection.
            cost += .25*max(0., abs(math.log(max(a, 1e-6)/max(b, 1e-6)))-.7)
    if typical_torso:
        cost += .5*max(0., abs(math.log(max(torso, 1e-6)/typical_torso))-.5)
    return cost


def choose(per_frame):
    """Pick one answer per frame. per_frame: list of candidate lists from candidates().

    Returns a list of chosen answers (dict with points, world, mask, rotation, swapped) or None per frame.
    """
    torsos = [torso_length(c["points"]) for frame in per_frame for c in frame
              if np.mean(c["points"][list(CORE), 2]) > .6]
    typical = float(np.median(torsos)) if torsos else None
    states = []
    for frame in per_frame:
        options = []
        for c in frame:
            for swapped in (False, True):
                points = c["points"][SWAP] if swapped else c["points"]
                options.append((c, swapped, points, body_cost(points, typical)))
        options.append((None, False, None, MISSING_COST))
        states.append(options)
    scale = typical or 1.
    total = [np.array([o[3] for o in states[0]])]
    back = [None]
    for t in range(1, len(states)):
        previous, current = states[t-1], states[t]
        step = np.zeros((len(previous), len(current)))
        for i, (_, _, p, _) in enumerate(previous):
            for j, (_, _, q, _) in enumerate(current):
                if p is None or q is None:
                    step[i, j] = .3
                else:
                    step[i, j] = MOTION_WEIGHT*float(np.mean(np.hypot(*(p[:, :2]-q[:, :2]).T)))/scale
        combined = total[-1][:, None]+step
        back.append(np.argmin(combined, axis=0))
        total.append(combined.min(axis=0)+np.array([o[3] for o in current]))
    path = [int(np.argmin(total[-1]))]
    for t in range(len(states)-1, 0, -1):
        path.append(int(back[t][path[-1]]))
    path.reverse()
    chosen = []
    for t, index in enumerate(path):
        c, swapped, points, _ = states[t][index]
        if c is None:
            chosen.append(None)
            continue
        world = c["world"]
        if world is not None and swapped:
            world = world[SWAP]
        chosen.append({"points": points, "world": world, "mask": c["mask"], "rotation": c["rotation"],
                       "swapped": swapped})
    return chosen
