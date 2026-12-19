# Runtime: OpenFOAM in Docker

- **Image**: `opencfd/openfoam-default:<tag>` (ESI OpenFOAM; the captured task used tag `2512`, ~1.5 GB). Needs
  snappyHexMesh, simpleFoam, `explicitPorositySource` + DarcyForchheimer, `surfaceFieldValue` with `sampledSurface`,
  `pressure` function object, `postProcess -func writeCellCentres`. Override with `FOAM_IMAGE` / `FOAM_BASHRC`.
- **Install** (after user approval): `docker pull opencfd/openfoam-default:<tag>`; record where and why in the
  workspace's tool-install notes. Remove: `docker image rm opencfd/openfoam-default:<tag>`.
- **Docker access**: if the user is not in the `docker` group, the system engine socket refuses connections; Docker
  Desktop (user service) may be the usable engine: `systemctl --user start docker-desktop`, then check
  `docker info`. Select a context with `FOAM_DOCKER_CONTEXT` if needed.
- **Mounts**: Docker Desktop on Linux shares the home directory by default, not `/tmp`; keep case directories under a
  shared path or the mount is denied.
- **Resources**: Docker Desktop's VM limits (CPUs, memory) cap mesh size; read them with
  `docker info --format '{{.NCPU}} {{.MemTotal}}'` and set `processors` to the CPU count. ~1 GB per 500 k cells is a
  safe planning figure for simpleFoam; snappyHexMesh needs more. Do not change the VM limits without asking.
- **Stopping**: stop only containers you started (`docker ps`, then `docker kill <id>`). When killing a driver script,
  find its PID with a bracketed pattern in a separate command; a `pgrep -f`/`pkill -f` whose own command line contains
  the pattern can match and kill the calling shell.
- **Host Python**: the case helpers use the standard library; `render_preview.py render` needs numpy, scipy and Pillow
  (any environment that has them).
