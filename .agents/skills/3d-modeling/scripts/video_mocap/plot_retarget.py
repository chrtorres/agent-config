"""Plot a retarget debug dump: boot heights over time and side-view stick figures.

    python retarget.py ... --debug <clip.npz>
    python plot_retarget.py <rigged.glb> <clip.npz> <out.png> [--frames 8]

Top: lowest boot vertex of each foot and the hip height (minus 1 m) against time. A planted
foot should sit on 0; a foot that floats or sinks during stance points at the ground solve.
Bottom: the posed rig (blue left, red right) over the lifted dots (green), seen from the
side (+Z forward to the right). Diverging limbs show a retarget or lift problem; a leg that
swaps colour between frames shows a left/right label swap in the tracking.
"""
import argparse
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rig import CORE, Rig  # noqa: E402

BONES = [("hips", "spine"), ("spine", "chest"), ("chest", "neck"), ("neck", "head"),
         ("chest", "upper_arm.L"), ("upper_arm.L", "forearm.L"), ("forearm.L", "hand.L"),
         ("chest", "upper_arm.R"), ("upper_arm.R", "forearm.R"), ("forearm.R", "hand.R"),
         ("hips", "thigh.L"), ("thigh.L", "shin.L"), ("shin.L", "foot.L"), ("foot.L", "toe.L"),
         ("hips", "thigh.R"), ("thigh.R", "shin.R"), ("shin.R", "foot.R"), ("foot.R", "toe.R")]
DOTS = [(11, 13), (13, 15), (12, 14), (14, 16), (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
        (24, 26), (26, 28), (28, 30), (30, 32), (28, 32), (11, 12), (23, 24), (11, 23), (12, 24), (0, 7), (0, 8)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rig"); ap.add_argument("debug"); ap.add_argument("out")
    ap.add_argument("--frames", type=int, default=8)
    args = ap.parse_args()
    rig = Rig(args.rig)
    d = np.load(args.debug)
    P, feet, hips_y, Q, grid = d["P"], d["feet"], d["hips_y"], d["Q"], d["grid"]
    names = [n for n in CORE if n != "root"]
    fig = plt.figure(figsize=(16, 9))
    ax = fig.add_subplot(2, 1, 1)
    labels = ["foot L", "foot R"] if feet.shape[1] == 2 else [f"sole {i}" for i in range(feet.shape[1])]
    for i, label in enumerate(labels):
        ax.plot(grid, feet[:, i], label=label)
    ax.plot(grid, hips_y - 1, label="hips height − 1 m")
    ax.axhline(0, color="k", lw=.5)
    ax.set_ylim(-.2, 1)
    ax.set_xlabel("s")
    ax.legend()
    n = args.frames
    for j, f in enumerate(np.linspace(0, len(grid) - 1, n).astype(int)):
        a = fig.add_subplot(2, n, n + j + 1)
        world = rig.fk(dict(zip(names, Q[f])), np.array([0, hips_y[f], 0]))
        for b0, b1 in BONES:
            p0, p1 = world[b0][:3, 3], world[b1][:3, 3]
            colour = "r" if b0.endswith(".R") or b1.endswith(".R") else "b"
            a.plot([p0[2], p1[2]], [p0[1], p1[1]], colour, lw=2)
        offset = np.array([0, hips_y[f], 0]) - (P[f, 23] + P[f, 24]) / 2
        for i0, i1 in DOTS:
            q0, q1 = P[f, i0] + offset, P[f, i1] + offset
            a.plot([q0[2], q1[2]], [q0[1], q1[1]], "g", lw=1, alpha=.6)
        a.set_xlim(-1, 1)
        a.set_ylim(-.1, 2.2)
        a.set_aspect("equal")
        a.axhline(0, color="k", lw=.5)
        a.set_title(f"{grid[f]:.2f}s")
    plt.tight_layout()
    plt.savefig(args.out, dpi=70)
    print(args.out)


if __name__ == "__main__":
    main()
