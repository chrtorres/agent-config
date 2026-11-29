"""Look at reference footage before tracking it: contact sheets and pixel-ruled frames.

    python inspect_footage.py sheet <clip> <out.jpg> [--t0 s] [--t1 s] [--count 16]
    python inspect_footage.py ruler <clip> <time-s> <out.jpg>

A sheet shows evenly spaced, time-stamped frames, for choosing the time range (`dots_t`,
`--segment`) and spotting cuts, freeze frames, overlays and multi-panel layouts. A ruled
frame marks every 100 px of the full-resolution image, for reading a panel's `crop`
(x,y,w,h). Output is a picture for review only; keep it out of any deliverable.
"""
import argparse

import av
import cv2
import numpy as np


def frames_at(clip, times):
    out, k = [], 0
    with av.open(clip) as movie:
        for frame in movie.decode(movie.streams.video[0]):
            t = float(frame.pts * frame.time_base)
            while k < len(times) and t >= times[k] - 1e-6:
                out.append((t, frame.to_ndarray(format="bgr24")))
                k += 1
            if k == len(times):
                break
    return out


def last_frame_time(clip):
    """Time of the final decodable frame (container durations overshoot it by a frame or more)."""
    last = 0.
    with av.open(clip) as movie:
        for frame in movie.decode(movie.streams.video[0]):
            last = float(frame.pts * frame.time_base)
    return last


def sheet(args):
    t1 = args.t1 if args.t1 is not None else last_frame_time(args.clip)
    shots = frames_at(args.clip, list(np.linspace(args.t0, t1, args.count)))
    tiles = []
    for t, img in shots:
        h, w = img.shape[:2]
        tile = cv2.resize(img, (480, int(480 * h / w)))
        cv2.putText(tile, f"{t:.2f}s", (8, 28), cv2.FONT_HERSHEY_SIMPLEX, .9, (0, 255, 255), 2)
        tiles.append(tile)
    if not tiles:
        raise SystemExit("no frames in that range")
    height = max(t.shape[0] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, height - t.shape[0], 0, 0, cv2.BORDER_CONSTANT) for t in tiles]
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 4)
    cv2.imwrite(args.out, np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]),
                [cv2.IMWRITE_JPEG_QUALITY, 75])
    print(args.out, len(shots), "frames")


def ruler(args):
    shots = frames_at(args.clip, [args.time])
    if not shots:
        raise SystemExit("time is past the end of the clip")
    _, img = shots[0]
    h, w = img.shape[:2]
    for x in range(0, w, 100):
        cv2.line(img, (x, 0), (x, 30 if x % 500 == 0 else 12), (0, 0, 255), 2)
        if x % 500 == 0:
            cv2.putText(img, str(x), (x + 2, 45), 0, .5, (0, 0, 255), 1)
    for y in range(0, h, 100):
        cv2.line(img, (0, y), (30 if y % 500 == 0 else 12, y), (0, 0, 255), 2)
        if y % 500 == 0:
            cv2.putText(img, str(y), (32, y + 5), 0, .5, (0, 0, 255), 1)
    scale = min(1., 1600 / w)
    cv2.imwrite(args.out, cv2.resize(img, (int(w * scale), int(h * scale))))
    print(args.out, f"{w}x{h} source pixels; labels are in source pixels")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("clip"); s.add_argument("out")
    s.add_argument("--t0", type=float, default=0.); s.add_argument("--t1", type=float)
    s.add_argument("--count", type=int, default=16)
    r = sub.add_parser("ruler")
    r.add_argument("clip"); r.add_argument("time", type=float); r.add_argument("out")
    args = ap.parse_args()
    (sheet if args.cmd == "sheet" else ruler)(args)


if __name__ == "__main__":
    main()
