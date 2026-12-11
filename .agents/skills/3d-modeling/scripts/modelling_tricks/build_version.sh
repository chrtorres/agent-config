#!/usr/bin/env bash
# Rebuild Track K tricks from their saved recipes. FAULT-* recipes must be refused or fail their checks (exit 2).
# usage: build_version.sh <version-dir> [trick ...]   (tricks: stairs barrel boat trace bend; default all)
# RECIPES = folder with one sub-folder of *.json recipes per trick (default: the skill's synthetic fixtures).
set -u
here=$(cd "$(dirname "$0")" && pwd)
ver=${1:?version dir}; shift; tricks=${*:-stairs barrel boat trace bend}; bad=0
for t in $tricks; do
  out="$ver/$t"; mkdir -p "$out"; summary="$out/summary.tsv"
  printf "case\texpected\texit\theadline\tverdict\n" > "$summary"
  for r in "${RECIPES:-$here/../../tests/fixtures/modelling-tricks}/$t"/*.json; do
    k=$(basename "$r" .json); want=0; [[ $k == FAULT-* ]] && want=2
    rm -rf "$out/$k"
    python3 "$here/run_case.py" "$t" "$r" "$out/$k" > "$out/$k.log" 2>&1
    e=$?; [ $e = $want ] && v=ok || { v=WRONG; bad=1; }
    h=$(python3 "$here/headline.py" "$t" "$out/$k" 2>/dev/null || echo "refused: $(grep -m1 -E 'FAIL|TRACE' "$out/$k.log" | cut -c1-140)")
    printf "%s\t%s\t%s\t%s\t%s\n" "$k" "$([ $want = 0 ] && echo PASS || echo REFUSE)" $e "$h" $v >> "$summary"
  done
  python3 "$here/headline.py" --overview "$out"
  echo "== $t"; column -t -s $'\t' "$summary"
done
exit $bad
