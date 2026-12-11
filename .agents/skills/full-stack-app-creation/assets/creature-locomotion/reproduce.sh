#!/usr/bin/env bash
# Gecko GLB -> Node tests -> browser checks -> a no-gating fault that must fail.
# usage: ./reproduce.sh <run-dir> [python-with-websocket-client-and-pillow]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
run=$(realpath -m "$1"); py=${2:-python3}
rm -rf "$run"; mkdir -p "$run"
cp -r "$here/app" "$run/app"
blender -b --factory-startup --python-exit-code 1 --python "$here/tools/make_gecko.py" -- --out "$run/app/model" > "$run/gecko.log" 2>&1
cmp -s "$run/app/model/gecko.json" "$here/app/model/gecko.json" && echo "rig file reproduced" || echo "RIG FILE DIFFERS"
node "$here/tests/test_locomotion.mjs" | tail -1
"$py" "$here/tests/check_gecko_app.py" --app "$run/app" --sandbox "$run/browser" > "$run/browser.log" 2>&1 || true
tail -1 "$run/browser.log"
cp -r "$run/app" "$run/app-fault"
sed -i 's|  const go = Math.min(1, Math.max(0, (0.97 - gate) / 0.07));|  const go = 1; // FAULT: no gating|' "$run/app-fault/locomotion.js"
grep -q "FAULT: no gating" "$run/app-fault/locomotion.js" || { echo "fault not applied"; exit 1; }
"$py" "$here/tests/check_gecko_app.py" --app "$run/app-fault" --sandbox "$run/browser-fault" > "$run/browser-fault.log" 2>&1 \
  && echo "FAULT NOT CAUGHT" || { echo "fault caught:"; grep FAIL "$run/browser-fault.log" | head -3; }
