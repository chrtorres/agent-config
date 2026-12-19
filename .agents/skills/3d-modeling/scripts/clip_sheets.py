#!/usr/bin/env python3
"""Contact sheets for learning an effect from a clip and for checking a rebuild against it.

  clip_sheets.py overview CLIP OUT.png [--count 24]             evenly spaced frames of the whole clip
  clip_sheets.py window CLIP OUT.png FROM TO [--count 12] [--crop x,y,w,h]   a short stretch, close together (crop in 0..1)
  clip_sheets.py compare CLIP FRAMES_DIR OUT.png T [T ...]      clip above, rebuild below, at the same seconds
                                                                (rebuild frames are named t<seconds with 2 decimals>.png)
  clip_sheets.py colours CLIP T x,y,w,h [--groups 4]            main colours of a patch, lightest first, with their share

Every frame is stamped with its time. Sheets hold frames of the source: keep them in scratch space, not in a project or skill."""
import argparse, math, pathlib, sys
import cv2, numpy as np


def open_clip(path):
    c = cv2.VideoCapture(str(path)); n, fps = int(c.get(cv2.CAP_PROP_FRAME_COUNT)), c.get(cv2.CAP_PROP_FPS)
    if not c.isOpened() or n < 1 or fps <= 0: sys.exit(f"cannot read {path}")
    return c, n, fps


def frame(clip, t):
    c, n, fps = clip; k = round(t * fps)
    if not 0 <= k < n: sys.exit(f"{t} s is outside the clip (0 to {(n - 1) / fps:.2f} s)")
    c.set(cv2.CAP_PROP_POS_FRAMES, k); ok, im = c.read()
    if not ok: sys.exit(f"no frame at {t} s")
    return im


def cut(im, box):
    if not box: return im
    x, y, w, h = box; H, W = im.shape[:2]; out = im[round(y * H):round((y + h) * H), round(x * W):round((x + w) * W)]
    if not out.size: sys.exit("the crop is empty; give x,y,w,h between 0 and 1")
    return out


def tile(im, t, width, height=None):
    h = height or round(im.shape[0] * width / im.shape[1]); im = cv2.resize(im, (width, h), interpolation=cv2.INTER_AREA); cv2.putText(im, f"{t:.2f}", (5, 21), 0, .6, (0, 0, 0), 4); cv2.putText(im, f"{t:.2f}", (5, 21), 0, .6, (255, 255, 255), 1); return im


def sheet(rows, out):
    w = max(len(r) for r in rows); blank = np.zeros_like(rows[0][0]); cv2.imwrite(str(out), np.vstack([np.hstack(r + [blank] * (w - len(r))) for r in rows])); print(out)


def main(argv=None):
    box = lambda s: tuple(float(v) for v in s.split(",")); p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); q = p.add_subparsers(dest="do", required=True)
    a = q.add_parser("overview"); a.add_argument("clip"); a.add_argument("out"); a.add_argument("--count", type=int, default=24)
    a = q.add_parser("window"); a.add_argument("clip"); a.add_argument("out"); a.add_argument("start", type=float); a.add_argument("end", type=float); a.add_argument("--count", type=int, default=12); a.add_argument("--crop", type=box)
    a = q.add_parser("compare"); a.add_argument("clip"); a.add_argument("frames", type=pathlib.Path); a.add_argument("out"); a.add_argument("times", type=float, nargs="+")
    a = q.add_parser("colours"); a.add_argument("clip"); a.add_argument("time", type=float); a.add_argument("patch", type=box); a.add_argument("--groups", type=int, default=4)
    for s in q.choices.values(): s.add_argument("--width", type=int, default=240); s.add_argument("--columns", type=int, default=8)
    o = p.parse_args(argv); clip = open_clip(o.clip); end = (clip[1] - 1) / clip[2]
    if o.do == "colours":
        px = cut(frame(clip, o.time), o.patch)[..., ::-1].reshape(-1, 3).astype(np.float32); k = min(o.groups, len(np.unique(px, axis=0))); _, lab, mid = cv2.kmeans(px, k, None, (3, 30, 1), 3, cv2.KMEANS_PP_CENTERS); lab = lab.ravel()
        for i in np.argsort(-mid.sum(1)): print("#%02x%02x%02x %.2f" % (*(int(round(v)) for v in mid[i]), float((lab == i).mean())))
        return
    if o.do == "compare":
        rows = []
        for s in range(0, len(o.times), o.columns):
            top, low = [], []
            for t in o.times[s:s + o.columns]:
                f = o.frames / f"t{t:.2f}.png"; im = cv2.imread(str(f))
                if im is None: sys.exit(f"missing rebuild frame {f}")
                a_ = tile(frame(clip, t), t, o.width); top.append(a_); low.append(tile(im, t, o.width, a_.shape[0]))
            rows += [top, low]
        return sheet(rows, o.out)
    ts = np.linspace(0, end, o.count) if o.do == "overview" else np.linspace(o.start, o.end, o.count); print(f"{end:.2f} s, {clip[2]:.2f} frames a second, {int(clip[0].get(3))} x {int(clip[0].get(4))}"); im = [tile(cut(frame(clip, t), getattr(o, "crop", None)), t, o.width) for t in ts]; sheet([im[i:i + o.columns] for i in range(0, len(im), o.columns)], o.out)


if __name__ == "__main__":
    main()
