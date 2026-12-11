#!/usr/bin/env bash
# Rebuild every environment-kit recipe; FAULT-* must be refused (exit 2). Heavy runs go under a 9 GB memory cap.
# usage: scripts/environment_kit/build_version.sh <version-dir>   (RECIPES=<dir> to use other recipes)
set -u
here=$(cd "$(dirname "$0")" && pwd); ver=${1:?version dir}; mkdir -p "$ver"; bad=0
# memory cap where systemd is available (MEMORY_MAX, default 9G); plain run elsewhere
CAP=""; command -v systemd-run >/dev/null && CAP="systemd-run --user --scope -q -p MemoryMax=${MEMORY_MAX:-9G}"
summary="$ver/summary.tsv"; printf "case\texpected\texit\tverdict\theadline\n" > "$summary"
for r in "${RECIPES:-$here/../../tests/fixtures/environment-kit}"/*.json; do
  k=$(basename "$r" .json); want=0; [[ $k == FAULT-* ]] && want=2; rm -rf "$ver/$k"
  $CAP blender -b --factory-startup --python-exit-code 1 --python "$here/../env_kit.py" -- --recipe "$r" --out "$ver/$k" > "$ver/$k.log" 2>&1
  e=$?; [ $e = $want ] && v=ok || { v=WRONG; bad=1; }
  h=$(python3 - "$ver/$k/report.json" 2>/dev/null <<'PY' || grep -m1 FAIL "$ver/$k.log"
import json, sys; r = json.load(open(sys.argv[1])); s, d, sp, w = r["scatter"], r["drop"], r["splines"], r["weather"]
print(f"{s['instances']} rocks, min gap {s['min_spacing_m']} m, max slope {s['max_slope_under_instance_deg']} deg | {d['props']} dropped, end speed {d['max_speed_end_m_s']} m/s, overlaps {d['prop_prop_overlaps']} | blend {r['blend']['correct']}/{r['blend']['samples_checked']} | snow {w['flat_snow_depth_m']} m | posts {sp['post_spacing_m']} m, sag {sp['cable_sag_m']} m")
PY
)
  printf "%s\t%s\t%s\t%s\t%s\n" "$k" "$([ $want = 0 ] && echo PASS || echo REFUSE)" $e $v "$h" >> "$summary"
done
column -t -s $'\t' "$summary"; exit $bad
