# Provenance and capture decision

Captured 2026-12-13 with `skill-add`, from a design study comparing printed adapters that connect a 92 mm axial fan to
a bought heat-sink shroud (a plain funnel and three hub-cone + stator-vane variants), requested by the user as
"`/skill-add` this workflow for physics simulation procedures, 'physics-simulations'".

## Existing-skill comparison (incoming workflow = internal-airflow CFD as above)

| Candidate | Evidence inspected | Outcome 25 | Inputs 15 | Procedure 35 | Resources 15 | Validation 10 | Score | Decision |
|---|---|---|---|---|---|---|---|---|
| 3d-modeling | SKILL.md: Blender modelling, print exports, URDF/robot description, "physics review" of exported assemblies; no fluid solver, meshing for CFD or flow metrics | 0 | 0.25 (sketch-dimensioned geometry) | 0 | 0 | 0 | 3.75 % | separate skill |
| smoke-test / verify-repository | descriptions only: generic test harnesses, no simulation method | 0 | 0 | 0 | 0 | 0.25 | 2.5 % | separate skill |

Search scope: every SKILL.md in the shared skill tree (grep for cfd, openfoam, simulat, airflow, fluid, physics).
Below 75 % for every candidate: created a new focused skill. Nothing in the inspected skills was changed.

## User feedback captured

| Request (sanitized) | Change made | Observed outcome | Limit |
|---|---|---|---|
| Use steady RANS simpleFoam with k-omega SST for ducting with curved vanes | Turbulence model fixed in make_duct_case.py | Runs converge in 400-600 iterations | Wall functions, no resolved boundary layers |
| Model the heat sink as a DarcyForchheimer porous zone, not a free outlet | Optional `porous` block, calibrated to a target drop | Unit test: calibrated zone reproduces the target drop exactly | No published impedance curve: bracket loads |
| Compare area-weighted total-pressure drop | `pt_<plane>` areaAverage monitors + analyse_case.py | Reported per design | Area- (not mass-) weighted by request |
| Confirm spin direction and hub diameter before the inlet BC | Procedure step 1; reversed-swirl run | Hub measured from a photo scaled by the fan's hole spacing | Physical arrow still checked on the part |
| Keep a gap so the fan's struts' wakes mix before the vanes | Vanes start 8 mm above the fan face in the example | Geometry check | Strut wakes not modelled |
| Show the OpenFOAM preview before approving a design | render_preview.py (sections + end-view swirl on fixed scales) | Images rendered from a finished case | Raw face-centre data, no streamlines |

## Resource disposition

| Item | Disposition |
|---|---|
| Case generator, inlet writer, run script, analysis, preview renderer | Bundled, generalized (spec-driven; no project paths) |
| Adapter geometry generator + design table | Bundled as a worked example; dimensions are the example's, not defaults |
| Fan curve | Bundled as an example (linear between published end points); real curves vary |
| OpenFOAM image | External prerequisite (Docker image), install after approval; see runtime.md |
| Project runs, meshes, logs, images | Excluded (large, project-specific); example numbers summarized in example-results.md |
| Project-specific driver (run matrix, fixed loads) | Generalized into procedure steps 5-8 rather than bundled |

Generalized values: user, host and filesystem locations; project and part names; Docker context name (env variable).
