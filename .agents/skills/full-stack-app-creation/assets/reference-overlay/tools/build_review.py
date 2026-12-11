#!/usr/bin/env python3
"""Assemble a self-contained review folder: the app, the reference image and mask, the model GLBs and a
review.json, then validate it. Standard library only.

python3 build_review.py --app <app-dir> --dest <review-dir> --reference ref.png [--mask mask.png] \
    --camera camera.json --landmarks landmarks.json --model label=path.glb[=note] ... [--default label] [--title T]
camera.json: {"position":[x,y,z], "quaternion_xyzw":[x,y,z,w], "yfov_deg":f, "near":f, "far":f} in glTF (Y-up) axes.
landmarks.json: [{"name":..., "x":px, "y":px, "role":"fit"|"holdout"}] in reference-image pixels, top-left origin.
"""
import argparse, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_review import validate, png_size

p = argparse.ArgumentParser()
p.add_argument("--app", required=True)
p.add_argument("--dest", required=True)
p.add_argument("--reference", required=True)
p.add_argument("--mask")
p.add_argument("--camera", required=True)
p.add_argument("--landmarks", required=True)
p.add_argument("--model", action="append", required=True, help="label=path.glb or label=path.glb=note")
p.add_argument("--default")
p.add_argument("--title", default="Reference overlay review")
a = p.parse_args()
if os.path.exists(a.dest) and os.listdir(a.dest):
    sys.exit(f"{a.dest} is not empty; choose a new folder")
shutil.copytree(a.app, a.dest, dirs_exist_ok=True)
os.makedirs(os.path.join(a.dest, "models"), exist_ok=True)
shutil.copy(a.reference, os.path.join(a.dest, "reference.png"))
w, h = png_size(a.reference)
ref = {"image": "reference.png", "width": w, "height": h}
if a.mask:
    shutil.copy(a.mask, os.path.join(a.dest, "reference-mask.png"))
    ref["mask"] = "reference-mask.png"
models = []
for spec in a.model:
    label, path, *note = spec.split("=", 2)
    dst = f"models/{label}.glb"
    shutil.copy(path, os.path.join(a.dest, dst))
    models.append({"label": label, "glb": dst, "note": note[0] if note else ""})
review = {"schema": "reference-overlay/1", "title": a.title, "reference": ref,
          "camera": json.load(open(a.camera)), "landmarks": json.load(open(a.landmarks)),
          "models": models, "default_model": a.default or models[0]["label"]}
json.dump(review, open(os.path.join(a.dest, "review.json"), "w"), indent=1)
problems = validate(os.path.join(a.dest, "review.json"))
if problems:
    print("\n".join(problems))
    sys.exit(1)
print(f"review ready: {a.dest}")
