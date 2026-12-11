"""Multipart review folder for one Track C case (3d-modeling viewer template).
usage: make_review.py <case-dir> <viewer-template> <review-dir>
Slender parts (rails, cable) stay as guides: isolated, they fill too little of the view for the checker."""
import json, os, shutil, sys
case, tpl, rev = sys.argv[1:4]
rep = json.load(open(os.path.join(case, "report.json")))
shutil.rmtree(rev, ignore_errors=True); shutil.copytree(tpl, rev, ignore=shutil.ignore_patterns("workspace"))
shutil.copy(os.path.join(case, "environment.glb"), os.path.join(rev, "model.glb"))
gl = lambda x, y, z: [x, z, -y]  # Blender Z-up -> glTF Y-up (metres)
parts = [{"node": "terrain", "label": "Terrain (height/mask blend)", "offset": gl(0, 0, -6)},
         {"node": "snow", "label": "Snow (by up-facing)", "offset": gl(0, 0, 6)},
         {"node": "scatter", "label": "Scattered rocks (Poisson, slope mask)", "offset": gl(0, 0, 3)},
         {"node": "wall", "label": "Wall (profile sweep)", "offset": gl(0, -6, 0)},
         {"node": "fence_posts", "label": "Fence posts (by arc length)", "offset": gl(-6, -6, 0)},
         {"node": "cable_poles", "label": "Cable poles", "offset": gl(0, 6, 0)}]
parts += [{"node": f"drop_{k:02d}", "label": f"Dropped rock {k + 1}", "offset": gl(-4, -4, 4 + 0.3 * k)} for k in range(rep["drop"]["props"])]
meta = {"title": f"Track C environment · {os.path.basename(os.path.abspath(case))}", "status": "Lab study · measured checks " + ("passed" if rep["checks"]["PASS"] else "FAILED"),
        "facts": {"Scatter": f"{rep['scatter']['instances']} rocks, min gap {rep['scatter']['min_spacing_m']} m",
                  "Drop": f"{rep['drop']['props']} props settled, 0 overlaps" if rep["drop"]["prop_prop_overlaps"] == 0 else "overlaps!",
                  "Cable": f"sag {rep['splines']['cable_sag_m']} m", "Units": "metres"},
        "note": "Checks are in report.json. Rails and cable are guides (hidden when exploded).",
        "prompt": "Explode, then inspect the snow layer, the scatter and the dropped rocks.", "parts": parts}
json.dump(meta, open(os.path.join(rev, "metadata.json"), "w"), indent=1)
print(rev, len(parts), "parts")
