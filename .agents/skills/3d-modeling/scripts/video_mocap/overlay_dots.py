"""Draw the tracked dots, as retarget.py will use them, back onto the source frames.

    python overlay_dots.py <clip> <dots.npz> <out.jpg> --t0 <capture t0> [--segment a,b] [--count 12]

Left-side landmarks are blue, right-side red, after retarget.py's duplicate-frame removal
and left/right swap repair, with any measured camera pan added back. Check two things: the
dots sit on the body (if not, the tracker lost the performer; trim that range), and the
back leg alternates colour once per step (if it does not, the labels swap; narrow the
segment or improve the source). The picture contains source frames: review it, never ship it.
"""
import argparse
import sys
from pathlib import Path

import av
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retarget import load  # noqa: E402

LEFT = [11, 13, 15, 23, 25, 27, 29, 31]
RIGHT = [12, 14, 16, 24, 26, 28, 30, 32]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip"); ap.add_argument("dots"); ap.add_argument("out")
    ap.add_argument("--t0", type=float, default=0., help="the --t0 given to capture.py")
    ap.add_argument("--segment", help="the --segment given to retarget.py")
    ap.add_argument("--count", type=int, default=12)
    ap.add_argument("--half", type=int, default=170, help="half-size in pixels of the crop around the hips")
    args = ap.parse_args()
    segment = [float(v) for v in args.segment.split(",")] if args.segment else None
    t, px, _, _, swaps = load(args.dots, segment, 1.0)
    raw = np.load(args.dots)
    raw_t = raw["t"]
    pan = raw["pan"] if "pan" in raw.files else np.zeros((len(raw_t), 2))
    tracked = np.isfinite(raw["px"][:, 0, 0])
    if segment:
        tracked &= (raw_t >= segment[0]) & (raw_t <= segment[1])
    start = raw_t[tracked][0]
    want = np.linspace(0, t[-1], args.count)
    tiles, k = [], 0
    with av.open(args.clip) as movie:
        for frame in movie.decode(movie.streams.video[0]):
            tt = float(frame.pts * frame.time_base) - args.t0 - start
            if k < len(want) and tt >= want[k] - 1e-3:
                i = int(np.argmin(np.abs(t - tt)))
                o = int(np.argmin(np.abs(raw_t - (t[i] + start))))
                img = frame.to_ndarray(format="bgr24")
                p = px[i] + pan[o]
                for idx, colour in ((LEFT, (255, 80, 0)), (RIGHT, (0, 0, 255))):
                    for j in idx:
                        cv2.circle(img, (int(p[j, 0]), int(p[j, 1])), 4, colour, -1)
                c = ((p[23] + p[24]) / 2).astype(int)
                h = args.half
                tile = img[max(c[1] - h, 0):c[1] + h, max(c[0] - h, 0):c[0] + h]
                tile = cv2.resize(tile, (2 * h, 2 * h))
                cv2.putText(tile, f"{tt:.2f}", (5, 20), 0, .6, (0, 0, 0), 2)
                tiles.append(tile)
                k += 1
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 6)
    cv2.imwrite(args.out, np.vstack([np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]))
    print(args.out, "label swaps repaired:", swaps)


if __name__ == "__main__":
    main()
