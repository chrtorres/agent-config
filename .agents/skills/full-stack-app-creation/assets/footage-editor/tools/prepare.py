"""Fit a frame-aligned camera-plane rig and write foreground masks."""
import argparse
import json
from pathlib import Path
import tempfile

import av
import cv2
import mediapipe as mp
import numpy as np
from PIL import Image

from measure_motion import world_frame, world_track, write_json
from orientation import candidates, body_cost, torso_length
from progress import Progress, frame_total

SCALE = 5
GRID = 4
LANDMARKS = (0, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32)


class InsufficientPose(ValueError):
    pass


class Rescue:
    """Find a pose the upright detector missed by searching the frame turned 90, 180 and 270 degrees."""

    def __init__(self, model):
        self.model = model
        self.detector = None
        self.rescued = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.detector is not None:
            self.detector.close()

    def _detect(self, rgb):
        fitted = self.detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if not (fitted.pose_landmarks and fitted.segmentation_masks):
            return None
        world = world_frame(fitted)
        return ([[j.x, j.y, j.visibility] for j in fitted.pose_landmarks[0]], world,
                np.array(fitted.segmentation_masks[0].numpy_view(), np.float32))

    def __call__(self, rgb, previous):
        if self.detector is None:
            vision = mp.tasks.vision
            self.detector = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(self.model)),
                running_mode=vision.RunningMode.IMAGE, min_pose_detection_confidence=0.3,
                output_segmentation_masks=True))
        # Unturned too: a fresh single-image search can succeed where the video tracker lost the body.
        options = candidates(rgb, self._detect)
        if not options:
            return None
        def cost(c):
            value = body_cost(c["points"])
            if previous is not None:
                last = np.asarray(previous)[:, :2]
                scale = max(1., torso_length(c["points"]))
                value += float(np.mean(np.hypot(*(c["points"][list(LANDMARKS), :2]-last).T)))/scale
            return value
        best = min(options, key=cost)
        if best["world"] is not None:
            best["world"] = [[round(float(v), 5) for v in row[:3]]+[round(float(row[3]), 3)] for row in best["world"]]
        self.rescued += 1
        return best


def track(source, model, include_world=False):
    vision = mp.tasks.vision
    options = vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
        min_pose_detection_confidence=0.3,
        min_tracking_confidence=0.4,
        output_segmentation_masks=True,
    )
    masks, poses, timestamps, world = [], [], [], []
    rescue = Rescue(model)
    with av.open(str(source)) as container, vision.PoseLandmarker.create_from_options(options) as detector, rescue:
        playback_origin = (container.start_time or 0) / av.time_base
        stream = container.streams.video[0]
        fps = float(stream.average_rate) if include_world else None
        width, height = stream.width, stream.height
        tile = ((width + SCALE - 1) // SCALE, (height + SCALE - 1) // SCALE)
        stream.codec_context.thread_count = 3
        progress = Progress(frame_total(stream))
        for index, frame in enumerate(container.decode(stream)):
            timestamp = frame.pts * frame.time_base
            rgb = frame.to_ndarray(format="rgb24")
            fitted = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb),
                                               int((timestamp - (timestamps[0] if timestamps else timestamp)) * 1000))
            found = None
            if not (fitted.pose_landmarks and fitted.segmentation_masks):
                # The upright detector found nobody: try the frame turned sideways and upside down
                # (handstands, flips, cartwheels) and keep the answer that moves like the last body.
                found = rescue(rgb, next((p for p in reversed(poses) if p is not None), None))
            if include_world:
                # Keep raw frame-aligned depth. Gap filling and smoothing below apply to the 2D rig only.
                world.append(world_frame(fitted) if found is None else found["world"])
            if found is not None:
                points = found["points"]
                poses.append([[float(points[i, 0]), float(points[i, 1]), float(points[i, 2])] for i in LANDMARKS])
                matte = cv2.resize(found["mask"], tile, interpolation=cv2.INTER_AREA)
                masks.append(np.rint(np.clip((matte-.16)/.72, 0, 1)*255).astype(np.uint8))
            elif fitted.pose_landmarks and fitted.segmentation_masks:
                joints = fitted.pose_landmarks[0]
                poses.append([[joints[i].x*width, joints[i].y*height, joints[i].visibility] for i in LANDMARKS])
                matte = cv2.resize(fitted.segmentation_masks[0].numpy_view(), tile, interpolation=cv2.INTER_AREA)
                # Drop low-confidence speckling while leaving a feathered
                # silhouette for hair and clothing that meet the background.
                masks.append(np.rint(np.clip((matte-.16)/.72, 0, 1)*255).astype(np.uint8))
            else:
                poses.append(None)
                masks.append(None)
            timestamps.append(timestamp)
            progress.update(index + 1)
            if index % 150 == 0:
                print(f"Tracking frame {index}", flush=True)
    if rescue.rescued:
        print(f"Recovered {rescue.rescued} frames by searching turned frames", flush=True)
    coverage = sum(p is not None for p in poses)
    if not coverage or coverage < len(masks)*.85:
        raise InsufficientPose("Insufficient pose detections for this recording")
    valid = np.flatnonzero([p is not None for p in poses])
    for i in np.flatnonzero([p is None for p in poses]):
        nearest = min(valid, key=lambda j: abs(i-j))
        poses[i], masks[i] = poses[nearest], masks[nearest]
    points = np.asarray(poses)
    # Smooth frame-to-frame detector jitter without retiming the decoded video.
    smoothed = points.copy()
    smoothed[1:-1, :, :2] = .19*points[:-2, :, :2] + .62*points[1:-1, :, :2] + .19*points[2:, :, :2]
    return (width, height), tile, masks, smoothed, timestamps, coverage, world_track(fps, world), playback_origin


def write_atlases(staging, masks, tile):
    width, height = tile
    pages = []
    pixel_count = GRID*GRID
    for i, mask in enumerate(masks):
        slot = i % pixel_count
        if not slot:
            atlas = np.zeros((height*GRID, width*GRID, 3), np.uint8)
        x, y = slot % GRID * width, slot // GRID * height
        atlas[y:y+height,x:x+width,0] = mask
        if slot == pixel_count-1 or i == len(masks)-1:
            name = f"matte-{len(pages):03d}.png"
            Image.fromarray(atlas).save(staging/name,compress_level=3)
            pages.append([name])
    return pages


def build(source, model, output, world=None):
    cv2.setNumThreads(2)
    (width, height), tile, masks, points, timestamps, coverage, depth, playback_origin = track(source, model, world is not None)
    if len(timestamps) < 2:
        raise ValueError("Motion tools require at least two video frames.")
    if any(current <= previous for previous, current in zip(timestamps, timestamps[1:])):
        raise ValueError("Motion tools require increasing frame timestamps.")
    period = (timestamps[-1] - timestamps[0]) / (len(timestamps)-1)
    variable = any(t != timestamps[0]+i*period for i, t in enumerate(timestamps))
    output.mkdir(parents=True, exist_ok=True)
    target = output / "timeline"
    if target.exists():
        raise FileExistsError(f"Choose a new output directory: {target} exists")
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        staging = Path(scratch) / "timeline"
        staging.mkdir()
        pages = write_atlases(staging, masks, tile)
        quantized = np.rint(points * [4, 4, 100]).astype(int)
        manifest = {
            "fps": float(1/period), "height": height, "tile": tile, "grid": GRID,
            # Workers use the container clock; the browser uses media time relative to its origin.
            "presentationStart": float(timestamps[0]),
            "playbackStart": max(0., float(timestamps[0]) - playback_origin),
            "landmarks": LANDMARKS, "pixelScale": SCALE, "pages": pages,
            "frames": [[width, [p.tolist()]] for p in quantized],
            "shots": [[0, len(masks)]], "protected": [[0, 0, 0, 0]],
            "reflection": [[0, 0, width, height]],
            "travelY": [[height*.50, height*.83]],
            "rootLimit": [width*.19, height*.073],
            "identityPreview": True,
        }
        if variable:
            manifest["frameTimes"] = [float(t - timestamps[0]) for t in timestamps]
        (staging/"timeline.json").write_text(json.dumps(manifest, separators=(",", ":")))
        staging.rename(target)
    if world is not None:
        depth["fps"] = manifest["fps"]
        write_json(depth, world)
    print(json.dumps({"tracked_frames": coverage, "frame_count": len(masks),
                      "landmarks_per_frame": len(LANDMARKS), "atlas_pages": len(pages)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--world", type=Path, help="Write monocular depth from the same inference pass")
    args = parser.parse_args()
    try:
        build(args.source, args.model, args.output, args.world)
    except InsufficientPose:
        parser.exit(3, "Insufficient pose detections for this recording.\n")
