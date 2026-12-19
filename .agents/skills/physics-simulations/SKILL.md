---
name: physics-simulations
description: Set up, run, check and present steady internal-airflow CFD with OpenFOAM in Docker - ducts, fan adapters, shrouds, funnels, stators, vanes, nozzles - including a fan's swirl at the inlet, a porous zone standing in for a downstream load such as a heat sink, area-weighted total-pressure drop, outlet swirl and uniformity, the fan operating point, a grid check and flow preview images. Use when someone asks to simulate, compare or verify airflow or pressure loss through a part before printing or approving it. Not for structural (FEA), heat-transfer (conjugate thermal), transient, compressible or external-aero studies.
---

# Physics simulations: internal airflow CFD

Compare candidate geometries for how well they carry air: pressure lost, swirl left, how even the flow is, and how much
air the real fan then delivers. Relative ranking between designs is the dependable output; absolute numbers depend on
the fan and load data you can find, and must be labelled that way.

**Scope.** Steady, incompressible, turbulent internal flow (simpleFoam, k-omega SST). Anything else - stress/FEA,
temperatures of solids, transient or acoustic, compressible, open-air external flow - is out of scope: say so and do
not stretch this workflow to answer it.

**Authorization.** Installing the solver image is an install: get the user's approval first (and follow the workspace's
tool-install rules). Running containers needs no further approval once the runtime is approved. Do not change Docker
Desktop's resource settings without asking; size meshes to what it has.

## Procedure

1. **Pin the inputs before meshing**, each with a source or marked as an estimate (see [method](references/method.md)):
   geometry (from the approved sketch dimensions), fan (published max flow, max static pressure, rpm, blade count,
   hub diameter, spin direction seen from a stated side), the downstream load (published impedance curve, or a bracket
   of 2-3 levels when none is published), fluid properties. Ask the user for what only they can see on the hardware
   (hub size against a known dimension, the rotation arrow) rather than guessing it.
2. **Make closed STL surfaces in metres**: the fluid duct with named regions (inlet, outlet, walls, plus any wall
   region such as a fan hub disk) and separate closed solids for internal bodies (cone, vanes, struts). Extend the duct
   past the measuring plane so the outlet and any porous load sit downstream of it. A worked generator:
   [assets/examples/fan-shroud-adapter/make_geometry.py](assets/examples/fan-shroud-adapter/make_geometry.py).
3. **Write a spec and a case**: [references/spec-format.md](references/spec-format.md), then
   `python3 scripts/make_duct_case.py spec.json <case>` (use `--set key=value` for variants). Example spec builder:
   [make_spec.py](assets/examples/fan-shroud-adapter/make_spec.py).
4. **Mesh and solve**: `scripts/run_case.sh <case> [--flow Q] [--fan-dp P]` (blockMesh, snappyHexMesh, topoSet for
   the porous zone, checkMesh must say "Mesh OK", inlet velocity with swirl written from face centres, parallel
   simpleFoam). Runtime and container notes: [references/runtime.md](references/runtime.md).
5. **Operating point by system curve**: solve at a guessed flow, read the static pressure the fan must supply, fit
   `dp = c Q^2`, intersect with the fan's static curve, re-solve at that flow while it moves > 3 %
   (`scripts/analyse_case.py ... --fan-curve curve.json`). Do not couple a fan-pressure inlet directly; see method.
6. **Read results** with `scripts/analyse_case.py <case> --from <inletPlane> --to <exitPlane> --swirl-plane <exitPlane>`:
   area-weighted total-pressure drop, flow, swirl angle (signed, + = fan direction), uniformity index.
7. **Check precision**: rerun the favoured design on a coarser and a finer background cell; report the spread. Check
   each run converged (residual stop or flat monitors) and record iteration counts.
8. **Sensitivity**: rerun the leaders on each load level, on a reduced inlet swirl, and once with the swirl reversed
   relative to the vanes (shows the cost of printing a stator mirrored).
9. **Preview before approval**: `scripts/render_preview.py sample <case>` then `render` per design, on one fixed colour
   scale, and `sheet` to stack them; show the user the images and the results table before asking them to pick.
10. **Report** what each number rests on (published / measured / estimated), which inputs are brackets, and what the
    simulation cannot say (e.g. temperatures). Keep runs, logs and images in the project, not in this skill.

## Reproduction resources

- `scripts/`: [foam.sh](scripts/foam.sh) (container wrapper), [make_duct_case.py](scripts/make_duct_case.py),
  [set_inlet_velocity.py](scripts/set_inlet_velocity.py), [run_case.sh](scripts/run_case.sh),
  [analyse_case.py](scripts/analyse_case.py), [render_preview.py](scripts/render_preview.py).
- `assets/examples/fan-shroud-adapter/`: geometry generator, design table, spec builder, an example linear fan curve.
- `references/`: [method](references/method.md) (decisions and observed failures), [spec format](references/spec-format.md),
  [runtime](references/runtime.md), [provenance](references/provenance.md) (comparison, feedback, resource disposition),
  [unseen cases](references/unseen-cases.json), [example results](references/example-results.md).
- `tests/`: [test_scripts.py](tests/test_scripts.py) - case writing, porous calibration, swirl inlet, parsing and
  operating-point maths without Docker.

## Validation and delivery

- `python3 -m unittest discover -s tests -v` must pass before using changed scripts.
- A run counts only with "Mesh OK", a converged or flat-monitor solve, and results read from `postProcessing/`, not
  from the solver's console summary.
- Unseen-case status: see `python3 <skill-add>/scripts/transfer.py status <this skill>`; treat the workflow as
  provisional until that reports `proven`.
- Deliver: a results table (design, flow, total-pressure drop, swirl, uniformity, grid spread), the preview sheet, and
  the list of estimated inputs. Send images into the chat when the user is away from the desktop.
