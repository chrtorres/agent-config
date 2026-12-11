#!/usr/bin/env bash
# Rebuild the mannequin fixture, assemble the review, run the browser + Blender checks, then one fault run.
# usage: ./reproduce.sh <version-dir> [python-with-websocket-pillow-numpy]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
ver=$(realpath -m "$1"); py=${2:-python3}
rm -rf "$ver"; mkdir -p "$ver"
blender -b --factory-startup --python-exit-code 1 --python "$here/blender/make_mannequin.py" -- --out "$ver/fixture" > "$ver/fixture.log" 2>&1
python3 "$here/tools/build_review.py" --app "$here/app" --fixture "$ver/fixture" --dest "$ver/review" --title "Posable mannequin (Rigify basic human)"
"$py" "$here/tests/check_mannequin_app.py" --review "$ver/review" --fixture "$ver/fixture" --sandbox "$ver/browser" > "$ver/browser.log" 2>&1 || true
tail -1 "$ver/browser.log"
# Fault injection: the app gets the forearm's rest rotation 3 degrees wrong; Blender's replay must disagree.
cp -r "$ver/review" "$ver/review-fault-rest"
python3 - "$ver/review-fault-rest/models/rig.json" <<'PY'
import json, math, sys
p = sys.argv[1]; r = json.load(open(p))
for b in r["bones"]:
    if b["name"] == "forearm.L":
        w, x, y, z = b["rest_quaternion_wxyz"]; h = math.radians(3) / 2; c, s = math.cos(h), math.sin(h)
        b["rest_quaternion_wxyz"] = [c * w - s * x, c * x + s * w, c * y - s * z, c * z + s * y]  # q * rotX(3 deg)
json.dump(r, open(p, "w"))
PY
"$py" "$here/tests/check_mannequin_app.py" --review "$ver/review-fault-rest" --fixture "$ver/fixture" --sandbox "$ver/browser-fault-rest" > "$ver/browser-fault-rest.log" 2>&1 && echo "FAULT NOT CAUGHT" || { echo "fault caught:"; grep FAIL "$ver/browser-fault-rest.log" | head -5; }
# keep only the faulted rig as evidence; the rest of that copy is the same as review/
mv "$ver/review-fault-rest/models/rig.json" "$ver/fault-rest-rig.json"
rm -rf "$ver/browser/site" "$ver/browser-fault-rest/site" "$ver/review-fault-rest"
