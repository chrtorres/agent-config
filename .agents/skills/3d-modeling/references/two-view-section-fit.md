# Recover a frontal contour while preserving a side profile

Start with two version roles. The approved profile supplies the depth, upper and lower limits of each section. A donor supplies frontal curvature. Choose a stable span for normalization and define the edit boundary, protected attachment, viewing axes, units, camera transforms, pose and morph value in the project recipe. Reopen both views at those settings before editing. Address one reviewed region per pass.

1. Sample cross-sections at shared depths. Express each loop in lateral and vertical coordinates. Establish consistent winding, first landmark and vertex correspondence. Trace across several interior depths as well as the outer outline. Store relative widths, landmark spacing, normalized upper arcs and the two profile heights at each depth. Give each section a blend weight that tapers to zero at the attachment.
2. Optionally register pose landmarks to establish orientation and scale. Register local surface-direction samples around stable landmarks. Convert normals to the model frame, discard occluded or grazing samples, smooth the residual slopes and integrate with zero displacement on the boundary. Fit this small depth correction before the final profile constraint. Record the coordinate convention, masks, weights and gauge. Treat disagreement with estimated normals as a diagnostic sensitive to lighting and pose. Verify any external repository before adoption, install its approved components in the workspace tool directory and pin the selected stage and weight digests in the project recipe.
3. Run the section fit. Scale the donor's width about its lateral center, align its upper and lower extrema to the approved section and blend with the current loop. Recheck extrema after blending. Map the resulting displacements back through stored triangle indices and barycentric weights on the welded skin. Preserve original UV seams and attached markings. Apply endpoint-specific changes to each affected morph. Record any fairing radius, attachment mask and tolerances. Remeasure the final triangles after interpolation and smoothing.
4. Compare matched frontal renders, normalized arc error and span against the donor. Compare the side outline against the approved baseline at the same depths, including mean, high percentile and worst absolute displacement in model units. Recompute fitted shading normals at both morph endpoints on welded geometry and transfer them back to the runtime vertices. Inspect broad highlights on the *exported* asset with the client material and fixed camera.
5. For a moving form, register to a stable support landmark over time and sample the leading and lowest points separately. Set aside frames before fitting. Retain clip times and joint identities, retarget only affected tracks, and tune excursion if a fold collides during rebound. Report frequency, landmark travel and held-out errors with units. Sweep the reimported clip across morph settings and interpolated frames using the [pose sweep](soft-surface-fit.md#pose-sweep). Check protected vertices, skin weights and unrelated clips against the accepted version.
6. Pin geometry inputs, section arrays, optional correction field, landmark bindings, clip parameters, tool versions and checksums in the private project manifest. Bundle only a variables-only recipe and synthetic examples in shared guidance. Compare a fresh export with the reviewed file, verify its served bytes and inspect matched browser views at rest and rebound. Keep visual approval with the reviewer.

## Replay the section calculation

From the skill directory, run the following with Python 3 and a writable output path.

```sh
python3 scripts/fit_surface_sections.py tests/fixtures/synthetic-sections.json sections-out.json
python3 -m unittest discover -s tests -p test_fit_surface_sections.py
```

The [synthetic fixture](../tests/fixtures/synthetic-sections.json) describes an abstract cushion in arbitrary units. Supply a positive lateral `width_scale` and strictly increasing `sections`. Each section has a `depth`, a `blend` from zero to one and equally sampled `current` and `donor` loops of ordered lateral/vertical pairs. The [helper](../scripts/fit_surface_sections.py) returns corrected loops in the current frame. It assumes corresponding landmarks and a single connected contour per loop. Split disconnected patches before fitting. At zero blend the loop is exact. At full blend the normalized vertical arc follows the donor. Every sampled depth retains its upper and lower heights. The test checks all three properties and injects broken correspondence.

For a synthetic Blender export, morph, reimport and underside measurement, run the existing [fold study](../assets/fold-study/) with the [replay verifier](../scripts/verify_reproduction.py) in a fresh directory. The two fixtures exercise separate stages. Applying the method to another mesh requires its section bindings, masks, cameras and animation inputs.

## Capture decision

The requested destination was the existing modeling skill. The factors below follow the skill-add rubric in outcome, input, procedure, resources and validation order.

| Candidate | Factors | Overlap | Evidence and decision |
|---|---|---:|---|
| 3d-modeling | 1, 1, .75, .5, .75 | 81.25% | Existing soft-surface fit, fold fixture, exported pose sweep and browser workflow cover the modeling journey. Add donor-to-profile registration and its independent replay. |
| product-refinement | .5, .75, .5, .25, .5 | 50% | Its decision record, baseline and regression checks support review. Its resources provide no section solver or deformed mesh checker. |

Feedback, paraphrased: a successful side view must survive a frontal correction, including playback. The synthetic test checks sampled profile bounds and frontal curvature independently. The exported pose sweep covers sampled collisions. Visual acceptance and motion fidelity require the caller's views and timing.

The section solver, tests and generated numeric fixture are portable. The Blender generator, export checker and viewer already ship with this skill. Runtime screenshots, models, footage, identifying landmarks and fitted values stay outside the capture. A caller selecting learned guidance supplies their own approved estimator, runtime and weights. Replaying the numeric section fixture requires only the Python standard library.
