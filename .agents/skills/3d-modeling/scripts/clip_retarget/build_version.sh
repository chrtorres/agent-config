#!/usr/bin/env bash
# Rebuild every recipe, FAULT-* must be refused, then mutate the key steps: each mutant must fail (exit 2).
# usage: tools/build_version.sh <version-dir> <mannequin.blend> <apply_pose.py> <rig.py> <python-with-numpy> [browser clip.json]
set -u
here=$(cd "$(dirname "$0")" && pwd); ver=$(realpath -m "${1:?version dir}"); blend=$(realpath "$2"); ap=$(realpath "$3"); rigpy=$(realpath "$4"); py=$5; clip=${6:-}
bad=0; rm -rf "$ver"; mkdir -p "$ver"; work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp "$blend" "$work/mannequin.blend"; sum=$(sha256sum < "$blend")
printf "case\texpected\texit\tverdict\tnote\n" > "$ver/summary.tsv"
cap=(); command -v systemd-run >/dev/null && cap=(systemd-run --user --scope -q -p MemoryMax=9G)
blender_run(){ "${cap[@]}" blender -b --factory-startup --python-exit-code 1 --python "$1" -- --mannequin "$work/mannequin.blend" --apply-pose "$ap" "${@:2}"; }
row(){ v=ok; [ "$3" = "$2" ] || { v=WRONG; bad=1; }; printf "%s\t%s\t%s\t%s\t%s\n" "$1" "$2" "$3" $v "${4:-}" >> "$ver/summary.tsv"; }
extra=(); [ -n "$clip" ] && extra=(--clip "browser=$(realpath "$clip")")
recipes=${RECIPES:-$here/../recipes}
for r in "$recipes"/*.json; do
  k=$(basename "$r" .json)
  if [[ $k == FAULT-* ]]; then
    blender_run "$here/retarget_clips.py" --recipe "$r" --out "$ver/$k" --no-render > "$ver/$k.log" 2>&1; e=$?; row "$k" 2 $e "$(grep -m1 REFUSED "$ver/$k.log")"; rm -rf "$ver/$k"; continue
  fi
  nr=(); [ "$k" = default ] || nr=(--no-render)
  blender_run "$here/retarget_clips.py" --recipe "$r" --out "$ver/$k" "${extra[@]}" "${nr[@]}" > "$ver/$k.log" 2>&1; row "$k" 0 $?
  "$py" "$here/check_retarget.py" "$ver/$k" --rig-py "$rigpy" > "$ver/$k.independent.log" 2>&1; row "$k independent" 0 $? "$(tail -1 "$ver/$k.independent.log")"
done
mutant(){ # name  old  new
  python3 - "$here/retarget_clips.py" "$work/$1.py" "$2" "$3" <<'P' || { row "mutant $1" 2 "not-applied"; return; }
import sys
s = open(sys.argv[1]).read(); assert s.count(sys.argv[3]) == 1, (s.count(sys.argv[3]), sys.argv[3])
open(sys.argv[2], "w").write(s.replace(sys.argv[3], sys.argv[4]))
P
  blender_run "$work/$1.py" --out "$work/$1" --no-render > "$ver/mutant-$1.log" 2>&1; row "mutant $1" 2 $? "$(grep -m1 -o 'CHECKS.\{0,90\}' "$ver/mutant-$1.log")"; }
mutant ignore-rest   'src_change(tmap[b]) @ rest_t[b], rest_hips' 'world_rot(src, tmap[b]), rest_hips'
mutant unscaled-hips 'rest_hips + src_travel() * ratio if b' 'rest_hips + src_travel() if b'
mutant children-first 'seq = [b for b in parents_first(tob) if b in tmap]' 'seq = [b for b in reversed(parents_first(tob)) if b in tmap]'
# the Blender-free checker must notice a wrong clip or a GLB that does not match it
cp -r "$ver/default" "$work/tamper"; python3 - "$work/tamper/clips/walk.clip.json" <<'P'
import json, math, sys
c = json.load(open(sys.argv[1]))
for k in c["keys"]:
    w, x, y, z = k["bones"]["forearm.L"]; h = math.radians(1) / 2; k["bones"]["forearm.L"] = [w * math.cos(h) - x * math.sin(h), x * math.cos(h) + w * math.sin(h), y * math.cos(h) + z * math.sin(h), z * math.cos(h) - y * math.sin(h)]
json.dump(c, open(sys.argv[1], "w"))
P
"$py" "$here/check_retarget.py" "$work/tamper" --rig-py "$rigpy" > "$ver/mutant-tampered-clip.log" 2>&1; row "tampered clip (1 deg), independent" 2 $? "$(tail -1 "$ver/mutant-tampered-clip.log")"
[ "$sum" = "$(sha256sum < "$blend")" ]; row "mannequin fixture unchanged" 0 $?
column -t -s $'\t' "$ver/summary.tsv"; exit $bad
