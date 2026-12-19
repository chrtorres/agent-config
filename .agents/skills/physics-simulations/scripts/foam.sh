#!/usr/bin/env bash
# Run an OpenFOAM command inside a container. Usage: foam.sh <case-dir> "<command line>"
# Env: FOAM_IMAGE (default opencfd/openfoam-default:2512), FOAM_BASHRC (default /usr/lib/openfoam/openfoam2512/etc/bashrc),
#      FOAM_DOCKER_CONTEXT (optional, e.g. desktop-linux). The case dir must be inside a path Docker can mount
#      (Docker Desktop on Linux shares the home directory by default, not /tmp).
set -euo pipefail
CASE=$(realpath "$1"); shift
IMG=${FOAM_IMAGE:-opencfd/openfoam-default:2512}
RC=${FOAM_BASHRC:-/usr/lib/openfoam/openfoam2512/etc/bashrc}
CTX=()
[ -n "${FOAM_DOCKER_CONTEXT:-}" ] && CTX=(--context "$FOAM_DOCKER_CONTEXT")
exec docker "${CTX[@]}" run --rm -u "$(id -u):$(id -g)" -v "$CASE":/case -w /case --entrypoint bash "$IMG" \
  -lc "source $RC >/dev/null 2>&1; $*"
