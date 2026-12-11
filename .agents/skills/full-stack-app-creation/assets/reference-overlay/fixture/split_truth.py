#!/usr/bin/env python3
"""Turn fixture-truth.json into the camera.json and landmarks.json that build_review.py takes."""
import json, os, sys
d = sys.argv[1]
t = json.load(open(os.path.join(d, "fixture-truth.json")))
json.dump(t["camera"], open(os.path.join(d, "camera.json"), "w"), indent=1)
json.dump([{"name": k, "x": v[0], "y": v[1], "role": t["roles"][k]} for k, v in t["reference_landmarks"].items()],
          open(os.path.join(d, "landmarks.json"), "w"), indent=1)
