#!/usr/bin/env python3
"""Assemble a runnable mannequin review folder from the app and a built fixture.

python3 build_review.py --app <app-dir> --fixture <dir with mannequin.glb + rig.json> --dest <review-dir> [--title T] [--frames 48] [--fps 24]
The destination is replaced. Serve it with serve.py and open index.html."""
import argparse, json, os, shutil

p = argparse.ArgumentParser()
p.add_argument("--app", required=True)
p.add_argument("--fixture", required=True)
p.add_argument("--dest", required=True)
p.add_argument("--title", default="Posable mannequin")
p.add_argument("--frames", type=int, default=48)
p.add_argument("--fps", type=float, default=24)
a = p.parse_args()
shutil.rmtree(a.dest, ignore_errors=True)
shutil.copytree(a.app, a.dest)
os.makedirs(os.path.join(a.dest, "models"))
for f in ("mannequin.glb", "rig.json"):
    shutil.copy2(os.path.join(a.fixture, f), os.path.join(a.dest, "models", f))
json.dump({"schema": "mannequin-review/1", "title": a.title, "glb": "models/mannequin.glb", "rig": "models/rig.json",
           "frames": a.frames, "fps": a.fps}, open(os.path.join(a.dest, "mannequin.json"), "w"), indent=1)
print(a.dest)
