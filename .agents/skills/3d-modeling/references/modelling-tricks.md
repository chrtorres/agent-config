# Recipe-driven modelling tricks: stairs, staves, planks, traced curves, lattice bends

Five quick modelling moves, each rebuilt as a script. A JSON recipe goes in. A measured model comes out, with
`report.json` (checks plus a `PASS` flag), a GLB in metres, an STL in mm and a Workbench `preview.png`. Exit
code 0 means every check passed. Exit code 2 means the recipe was refused or a check failed. Use these scripts
when a scene needs one of these props at true size, or when a modelling trick must be turned into something that
can be repeated and measured.

| Trick | Script | Recipe keys (mm) |
|---|---|---|
| Stairs from one bevel | [make_stairs.py](../scripts/make_stairs.py) | width, run, rise, steps |
| Barrel from split staves | [make_barrel.py](../scripts/make_barrel.py) | height, belly/end diameter, staves, gap, stave thickness, hoops, heads (defaults in the script) |
| Planked boat | [make_boat.py](../scripts/make_boat.py) | length, beam, depth, sheer rise, rocker, planks, plank thickness, gap, thwarts |
| Trace a line drawing | [trace_drawing.py](../scripts/trace_drawing.py) | `make` writes a synthetic test sheet with a known truth; `trace` turns a drawing into curves |
| Wire ornament / lattice bend | [make_ornament.py](../scripts/make_ornament.py) | `ornament --curves --wire`; `bend --angle [--lattice-u]` |

To run every synthetic recipe, rebuild a version folder and print a summary table:
`RECIPES=<recipes-dir> scripts/modelling_tricks/build_version.sh <version-dir>`.
The default recipe folder is [the fixtures](../tests/fixtures/modelling-tricks/). Recipes named `FAULT-*` must
exit 2. To run a single case, use `python3 scripts/modelling_tricks/run_case.py <trick> <recipe.json> <out>`.
`make_review.py <version-dir> <viewer-template>` builds multipart review folders for the
[interactive viewer](interactive-viewer.md). Drive them with
[check_multipart_viewer.py](../tests/check_multipart_viewer.py).

## Method and the lessons the tricks hide

**Stairs.** Bevel the top-front edge of a box across its whole depth, with a custom profile and segments = 2 × steps.
- Do not rely on the Steps preset from Python. Setting `CurveProfile.preset` does not rebuild the profile's points. Write the N stair corners yourself, with vector handles and "sample straight edges" on.
- Bevel a *square* cross-section, then scale Y to the run. A full-width bevel on an unequal corner is skipped silently, or leaves a zero-area face.
- Mesh coordinates are float32. Find the edge with a tolerance, and refuse to run unless exactly one edge matches.
- Then merge doubles and dissolve degenerate faces. The result is 2N + 4 faces.
- Checks: equal rise and run, no sloped or zero-area faces, watertight, and volume equal to `W·r·t·N(N+1)/2`. The report also gives the walking rule, 2R + T, where 600–650 mm is comfortable.

**Barrel.** Build a bulged tube, split the edges on every k-th column into strips, then pull each cut column toward its own stave by gap/2 / r.
- Thicken along the surface-of-revolution normal (cos a, sin a, −dr/dz) so that stave edges point at the axis.
- A plain Solidify, which offsets along vertex normals, tilts at a strip's border. On the test barrel every pair of neighbouring staves collided.
- The inside gap is then gap·(r − t)/r.
- Hoops are the barrel surface over the band, pushed out by a clearance and then by the hoop thickness ("shrink/fatten on a ring").
- Size the heads from the measured inner wall.
- A gap of 0 is refused. Touching solids count as overlapping.

**Boat.** The hull is a surface S(x, t). Plank i is the band t_i..t_(i+1), so every plank follows both curvatures.
- Pull band edges in by gap/2 measured along the girth, using exact arc length. Stepping in t gave 3.15 mm gaps instead of 3.
- Thicken along the surface normal and mirror for the other side.
- Trim the plank ends where w² < 2·t·H. Past that point the garboard's inner skin crosses the centre line and meets its mirror.
- Size the thwarts by ray-casting the real plank mesh. The facets sit inside the analytic surface.
- Check thwart clearance independently, using the nearest distance from each seat corner to the planks.
- Limit: the ends are closed with transoms. A pointed stem needs planks that taper into a rabbet, which this script does not do.

**Trace.** The pipeline is Otsu threshold → open → skeletonize → split into paths at ends and junctions → smoothing spline (`s = n·0.6²`, periodic for loops) → mm, with y up.
- At T-junctions the skeleton bends toward the branch, which gave 0.26 mm of error. Trim path ends at a junction by 1.5 stroke widths, re-join the pieces whose outward tangents are within 35° of opposite, and run the remaining branch ends to the junction centre.
- With `--truth`, the script measures both ways (trace → truth for invented strokes, truth → trace for missed strokes), the stroke count, and smoothness (the largest turn per 0.5 mm, compared with the truth's).
- The synthetic sheet is our own geometry. To trace a real drawing, have no truth file and check the overlay by eye. The error numbers then do not apply.

**Wire ornament.** Round-bevel each traced curve with caps, then merge doubles. A capped round bevel leaves duplicate vertices where the caps meet the tube. Check that every vertex sits at the wire radius from its curve. A bounding-box comparison is wrong for flat caps.

**Lattice bend.**
- Setting `points_u` from Python does not resize the lattice box. The points stay 1 apart in local space, so scale the object by the span / (u − 1) and work in world space.
- Linear interpolation is exact across the two-point axes.
- Use B-spline along the bend. Pad the lattice by one cell past each end, because the boundary is pulled in.
- Use about one cell per 10°. The default is u = ceil(angle / 10) + 3. With 18° cells the length error at 270° was 2.2 %.
- Measure the end tangents with a second-order one-sided difference. A two-segment chord under-reads by a constant 3 %.
- A layer at height z must end up L·(1 − z / R) long. The inside of the curl really is shorter.

## Limits

- Each script builds its own family of shapes from parameters. None of them edits an arbitrary existing mesh.
- The checks are geometric (CAD) checks. Printed fit, strength and slicing are separate steps. Thin features on the desk-prop recipes have not been printed.
- Overlap tests compare triangles between parts. They are not a continuous collision proof.
- In the multipart viewer's isolation check, a part with an aspect ratio of about 70:1, such as the boat's keel, fills less than the checker's 3 % minimum area. Leave such a part out of the picker; it is then shown as a guide.

## Capture record

Captured 2026-12-09 from a learning track that studied three short Blender clips: stairs with a stepped custom bevel profile; a boat built from bent strips and a barrel built from edge-loop staves; and a montage that showed curves traced over a drawing and a lattice bending a leaf. Only the methods were kept. No media, names, artwork or settings beyond Blender's generic options were copied, and the test drawings are synthetic.

**Comparison before extending** (skill-add rubric; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| 3d-modeling | `batch-modeling-and-relief.md` covers repeated rim insets/extrusions and baked relief with a BMesh fixture. `plane-split-connectors.md` covers splitting with measured gaps. None of them builds parametric stairs, staves, planks, traced curves or lattice bends. | 0.75, 0.5, 0.5, 0.5, 0.75 | 60 % | Extend 3d-modeling, as the learning plan directs (destination: batch modeling). Below 75 %, so the material is one self-contained reference plus scripts and is not merged into existing steps. |
| tinkering | Printer-side work; no geometry generation. | 0.25, 0.25, 0.25, 0.25, 0.25 | 25 % | Not chosen. |

**Resource disposition.**
- Bundled: the five scripts, `scripts/modelling_tricks/` (case runner, version builder, headline/overview, review builder), the synthetic recipes in `tests/fixtures/modelling-tricks/`, and `tests/test_modelling_tricks.py` (13 tests, including two mutation tests).
- Regenerated on demand: the GLB, STL, report, preview, overlay and review folders.
- Kept outside the skill: the lab version folder and its browser screenshots.

**Feedback.** Paraphrase of the user: "continue with all the videos and record the skills; verify against the completed work, not just by the agent's word."
- Response: each trick was built in a lab version first: 5 stairs, 5 barrels, 4 boats, 3 traced sheets and 4 bends passing, and 17 FAULT recipes refused or failing.
- The lab version rebuilt byte-identically twice, comparing 48 files.
- The multipart browser reviews passed 74 (barrel), 60 (boat, with the keel out of the picker), 38 (ornament) and 40 (veins) checks.
- Mutations of the key steps failed as intended.
- After capture, the outputs were regenerated from the skill copy and compared with the lab outputs.
