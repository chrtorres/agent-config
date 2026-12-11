#!/usr/bin/env bash
# Synthetic fixture -> browser checks -> one fault-injection run that must fail.
# usage: ./reproduce.sh <run-dir> [python-with-websocket-client]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
run=$(realpath -m "$1"); py=${2:-python3}
rm -rf "$run"; mkdir -p "$run"
python3 "$here/fixture/make_fixture.py" "$run/fixture" > /dev/null
f="$run/fixture"
G="$f/part-a__smooth.gcode $f/part-a__bridge-slow.gcode $f/bracket__gyroid.gcode $f/orca-style.gcode"
"$py" "$here/tests/check_cost_app.py" --app "$here/app" --gcode $G --infill "$f/infill_table.json" --sandbox "$run/browser" > "$run/browser.log" 2>&1 || true
tail -1 "$run/browser.log"
# Fault injection: energy priced on the unbuffered time must be caught.
cp -r "$here/app" "$run/app-fault"
sed -i 's|((n.watts \* bufferedS) / 3600|((n.watts * info.timeS) / 3600|' "$run/app-fault/gcode.js"
grep -q "info.timeS) / 3600" "$run/app-fault/gcode.js" || { echo "fault not applied"; exit 1; }
"$py" "$here/tests/check_cost_app.py" --app "$run/app-fault" --gcode $G --infill "$f/infill_table.json" --sandbox "$run/browser-fault" > "$run/browser-fault.log" 2>&1 \
  && echo "FAULT NOT CAUGHT" || { echo "fault caught:"; grep FAIL "$run/browser-fault.log" | head -3; }
