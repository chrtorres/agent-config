#!/usr/bin/env bash
# Rebuild the synthetic fixture, assemble the review, run the browser checks and one fault-injection run.
# usage: ./reproduce.sh <version-dir> [python-with-websocket-and-pillow]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
ver=$(realpath -m "$1"); py=${2:-python3}
rm -rf "$ver"; mkdir -p "$ver"
blender -b --factory-startup --python-exit-code 1 --python "$here/fixture/make_fixture.py" -- --out "$ver/fixture" > "$ver/fixture.log" 2>&1
python3 "$here/fixture/split_truth.py" "$ver/fixture"
f="$ver/fixture"
python3 "$here/tools/build_review.py" --app "$here/app" --dest "$ver/review" --reference "$f/reference.png" --mask "$f/reference-mask.png" \
  --camera "$f/camera.json" --landmarks "$f/landmarks.json" \
  --model "v1=$f/v1.glb=First blockout: head, body and arms off" --model "v2=$f/v2.glb=Second pass: close" \
  --model "truth=$f/truth.glb=Alignment control: the model the photo was made from" --default v2 --title "Toy figure (synthetic)"
"$py" "$here/tests/check_overlay_app.py" --review "$ver/review" --truth "$f/fixture-truth.json" --sandbox "$ver/browser" > "$ver/browser.log" 2>&1 || true
tail -1 "$ver/browser.log"
# Fault injection: a 2 % wrong field of view must break the alignment control.
cp -r "$ver/review" "$ver/review-fault-fov"
python3 - "$ver/review-fault-fov/review.json" <<'PY'
import json, sys; p = sys.argv[1]; r = json.load(open(p)); r["camera"]["yfov_deg"] *= 1.02; json.dump(r, open(p, "w"))
PY
"$py" "$here/tests/check_overlay_app.py" --review "$ver/review-fault-fov" --truth "$f/fixture-truth.json" --sandbox "$ver/browser-fault-fov" > "$ver/browser-fault-fov.log" 2>&1 && echo "FAULT NOT CAUGHT" || { echo "fault caught:"; grep FAIL "$ver/browser-fault-fov.log" | head -4; }
