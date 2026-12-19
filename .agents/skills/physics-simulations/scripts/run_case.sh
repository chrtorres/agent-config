#!/usr/bin/env bash
# Mesh and solve one case made by make_duct_case.py. Usage: run_case.sh <case-dir> [--flow Q_m3s] [--fan-dp Pa]
# Needs Docker + the OpenFOAM image (see references/runtime.md). Processor count comes from system/decomposeParDict.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); CASE=$(realpath "$1"); shift
F="$HERE/foam.sh"
TOPO=""; [ -f "$CASE/system/topoSetDict" ] && TOPO="&& topoSet > log.topoSet 2>&1"
$F "$CASE" "blockMesh > log.blockMesh 2>&1 && snappyHexMesh -overwrite > log.snappy 2>&1 $TOPO && checkMesh > log.checkMesh 2>&1; postProcess -func writeCellCentres -time 0 > log.C 2>&1"
grep -q "Mesh OK" "$CASE/log.checkMesh" || { echo "checkMesh did not report 'Mesh OK' - see $CASE/log.checkMesh"; exit 2; }
python3 "$HERE/set_inlet_velocity.py" "$CASE" "$@"
NP=$(grep -oE 'numberOfSubdomains [0-9]+' "$CASE/system/decomposeParDict" | grep -oE '[0-9]+')
if [ "$NP" -gt 1 ]; then
  $F "$CASE" "decomposePar -force > log.decompose 2>&1 && mpirun --oversubscribe -np $NP simpleFoam -parallel > log.simpleFoam 2>&1; reconstructPar -latestTime > log.reconstruct 2>&1; rm -rf processor*"
else
  $F "$CASE" "simpleFoam > log.simpleFoam 2>&1"
fi
grep -E 'cells:' "$CASE/log.checkMesh"; grep -E '^Time =|SIMPLE solution converged|FOAM FATAL' "$CASE/log.simpleFoam" | tail -2
