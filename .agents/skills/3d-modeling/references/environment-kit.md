# Environment toolkit: scatter, physics drop, material blend, weather, spline kits

[env_kit.py](../scripts/env_kit.py) builds a 40 × 40 m test environment from a JSON recipe. Defaults are in the
script, and a recipe overrides any part of them. Every part writes measured checks to `report.json`. The script
exits 2 if a recipe is refused or a check fails. It also writes `environment.blend`, `environment.glb` and a
preview.

```sh
blender -b --factory-startup --python-exit-code 1 --python <skill>/scripts/env_kit.py -- --recipe r.json --out DIR
scripts/environment_kit/build_version.sh <version-dir>          # every fixture recipe; FAULT-* must exit 2
python3 scripts/environment_kit/make_review.py DIR assets/interactive-review-viewer <review-dir>
```

Run heavy recipes under a memory cap. `build_version.sh` uses `systemd-run MemoryMax` when it is available.

## The parts, and what each check proves

**Scatter (Geometry Nodes).**
- Distribute Points on Faces in **Poisson** mode, with Distance Min and Density Max.
- The selection is `normal.z ≥ cos(max slope)` AND a noise mask.
- Instance on Points with a random Z rotation and a random uniform scale, then Realize.
- Store the instance position as a named `anchor` attribute (instance domain) *before* Realize, and measure spacing on those anchors.
  - Island centroids drift with the rock's off-centre shape, rotation and scale. On the test, centroids measured 1.196 m where the true minimum was 1.2.
- Checks: minimum spacing ≥ Distance Min; slope under every instance ≤ the limit (+3° for faceting); the hill's 41–50° flanks left bare; every island is one rock.

**Physics drop (rigid body).**
- Props fall onto a PASSIVE terrain (MESH shape). The props use CONVEX_HULL with friction and damping.
- After simulating, `visual_transform_apply` keeps the settled pose, and the rigid bodies and world are removed.
- **Set explicit small collision margins on both terrain and props (`use_margin`, 0.005 m).** With Blender's defaults the props rested 4 cm above the ground, and two convex-hull rocks rolled 0.4–0.7 m into each other.
- Spawn props in a jittered grid from a low height. A tall stack falling ~30 m also tunnelled.
- Raise the substeps (20) and solver iterations (30). At the defaults the props were still creeping after 160 frames.
- Checks: end speed < 0.05 m/s; resting within 3 cm of the ground and never below it; no triangle overlap between props; the applied pose equals the simulated pose.

**Material blend.**
- One Principled material. The base colour mixes rock → grass → snow with Map Range bands on world Z, and each band edge is shifted by a noise mask.
- The check renders the base colour from above as emission (Cycles CPU, 1 sample, Standard view transform). It then samples points whose height is outside every soft band and compares the colour class with the height rule. Every class must occur.

**Weather.**
- Snow: a copy of the terrain keeps the faces with `n.z ≥ t`. Each vertex is raised by `D · (n.z − t) / (1 − t)`.
- Wetness: a per-vertex `wetness` attribute where the ground sits below the average of a 3 m ring around it.
- Checks: no snow on ground steeper than the threshold; depth follows the rule within a tolerance derived from the measured faceting (`D · (0.05 + facet_err / (1 − t))`); the hollow is wet; the hilltop is dry.

**Spline kits.**
- Fence: posts every N m along the 3D curve, by arc length, with two rails swept along them.
- Wall: a rectangle profile curve used as the bevel object.
- Cable: an exact catenary between two poles. Solve `a·(cosh(L/2a) − 1) = sag` for `a`.
- Checks: even post spacing; sag within 1 mm; cable length equal to `2a·sinh(L/2a)`; wall thickness equal to the profile.

## Limits

- The terrain and props are synthetic. Large production scenes need instancing kept unrealized and LOD, which are not covered here.
- The material check reads base colour only. Roughness and wetness shading are stored as attributes and are not rendered and judged.
- In the multipart viewer, the rails and cable are too slender for the checker's isolation framing, so they stay as guides.

## Capture record

Captured 2026-12-09 from a learning track built on a short environment-toolkit video for a commercial game engine. Its techniques (scatter, physics drop, blending, weather, spline kits) were rebuilt with Blender's built-in tools. No engine assets, names or media were used.

**Comparison before extending** (skill-add rubric; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| 3d-modeling | `runtime-vegetation.md` (planting fixtures), `batch-modeling-and-relief.md` and `modelling-tricks.md` cover props and repeated features. There is no measured terrain scatter, physics settle, height blend, weather or spline kit. | 0.75, 0.5, 0.5, 0.5, 0.75 | 60 % | Extend 3d-modeling, the plan's destination, as one self-contained reference plus scripts. |
| full-stack-app-creation | Has playable-vegetation staging for browser games. Not Blender authoring. | 0.25, 0.25, 0.25, 0.25, 0.5 | 30 % | Not chosen. |

**Resource disposition.**
- Bundled: `scripts/env_kit.py`, `scripts/environment_kit/` (version builder and review builder), the fixture recipes (3 passing, 4 FAULT), and `tests/test_environment_kit.py` (5 tests, including 2 mutations).
- Kept outside the skill: the lab version folders and browser screenshots.

**Feedback.** Paraphrase: "verify against the completed work, not just by the agent's word."
- Every part is measured from the built scene.
- A rebuild reproduced the reports (timings removed) and the GLBs byte for byte.
- The multipart browser review passed 90 checks.
- Mutations of the Poisson distance, the margins and the snow rule each failed.
