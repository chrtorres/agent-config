# Capture record: surface cleanup, studio graphics review, GPU and memory

This records how the [surface cleanup and muscle-definition workflow](surface-cleanup-and-muscle-definition.md), the [GPU and memory rules](blender-gpu-and-memory.md) and the [studio graphics viewer](../assets/studio-graphics-viewer/) entered this skill. The source was a versioned character revision in two steps: a graphics pass (procedural skin, GPU bakes, studio stills, image-based-light viewer), then a cleanup pass (seams, shell ridge, collapsed neck, hard muscle lines). Historical numbers below are examples from that run, not current passes.

## Routing

The user named this skill as the target ("update /3d-modeling"). The weighted comparison was still recorded:

| Candidate | Evidence | Outcome · inputs · procedure · resources · validation | Score | Decision |
|---|---|---|---:|---|
| `3d-modeling` (before this update) | Versioned runs, review gate, interactive viewer, [soft-surface-fit](soft-surface-fit.md), [two-view-section-fit](two-view-section-fit.md), [runtime-glb](runtime-glb.md) | 0.75 · 0.75 · 0.25 · 0.25 · 0.75 | 50% | Below 75%, but the user explicitly directed an extension. The scope is compatible (same versioned revision and review gate), so it was added as new references and resources and nothing existing was rewritten. |
| `product-refinement` | Measured baseline, design checklists, regression evidence | 0.5 · 0.5 · 0.25 · 0 · 0.5 | 32.5% | Not chosen: the user excluded it for this work, and it has no mesh operators. |
| `smoke-test` | Isolated sandboxes, delivery checks | 0.25 · 0.25 · 0 · 0.25 · 0.75 | 18.75% | Not chosen: only the browser-check pattern overlaps. |

Unchanged: every existing reference, script, asset and test, the print approval gate, and the [interactive review viewer](../assets/interactive-review-viewer/). The studio viewer is an additional template for skin and clay graphics review, not a replacement.

## Resource disposition

| Source item | Disposition |
|---|---|
| Geometry and line operators from the run's build modules | **Generalized** into `scripts/surface_ops.py`. Project-specific names, heights and masks were removed; the neck rebuild became `column_oval_offsets` with parameters. |
| Probe and preview scripts (ray widths, clay views, memory tests) | **Generalized** into `scripts/measure_sections.py`, `scripts/render_clay_views.py` and the memory table in the GPU and memory guide. |
| Memory-capped launch commands | **Generalized** into `scripts/run_capped.py`, with tests. |
| Review viewer (HTML, JS, CSS, vendored three.js r187 with its MIT licence) | **Bundled and generalized** as `assets/studio-graphics-viewer/`. The material name, probe bone, morph label and links now come from `metadata.json`. |
| Browser checks for that viewer | **Generalized** into `scripts/check_studio_viewer.mjs`, driven by an optional expectations file. |
| Full project build script (skin nodes, bakes, stills, export) | **Excluded as a file** because it is tied to one character's groups, bones and paths. Its GPU selection, bake and still settings are documented in the GPU and memory guide. |
| The source character GLB, renders, close-ups and versions | **Excluded**. They are the user's project data and the character derives from third-party media. The synthetic fixtures (`surface_cleanup_demo.py`, `create_studio_review_fixture.py`) replace them for reproduction. |
| Earlier smoke tests for the same character (soft-surface fitting, chest sections) | **Already captured** by [soft-surface-fit](soft-surface-fit.md) and [two-view-section-fit](two-view-section-fit.md); not duplicated. |
| Session scratch and logs | **Excluded** apart from the measured numbers quoted here. |

Values generalized: user and home paths, project and version names, the character's bone, vertex-group and morph names, the machine's GPU model and memory size, unit names and local ports.

## Feedback → change → evidence → limit

- *"clean, smooth lines, hard lines on muscle definition"* → seam weld, shell lowering, normal-only smoothing and 53 V-profile grooves baked from a subdivided copy → clay close-ups and browser checks (39/39 on the project; demo checks all true) → a faint temple line was left rather than over-smoothed.
- *"what about the neck?"* (paraphrase: the neck looked wrong) → ray measurement showed the neck was 3.5 cm wide and lopsided, not just thin. Vertex slices had hidden this. It was rebuilt as a centred oval → widths 8.6–9 cm and centred → a faint crease remained at the shoulders.
- *Asking how to free resources, and clearing swap mid-build* → identified the build itself as the memory hog. Advised clearing swap only between jobs. Added caps, stage logging and `quality = 1` → peak fell from 12.4 to 5.8 GB → an uncapped test before the fix took the editor down; caps are now mandatory.
- *"move this version forward for refinement"* → the next version was seeded from the current sources with a brief listing the leftovers. Accepted as a base, not a final approval.

## Second capture: one-sided repairs and a feature push

The user said "update /3d-modeling with relevant files" after the next refinement version. That version fixed the leftovers listed above and added chin projection on request.

| Source item | Disposition |
|---|---|
| Mirror-from-clean-side, seam-ring unfold, width restore, widest-section measure, chin push (project `cleanup.refine` and geometry helpers) | **Generalized** into `surface_ops.mirror_offsets`, `unfold`, `restore_column_width`, `widest_sections` and `feature_push_offsets`. Project masks, heights and vertex groups were removed, and positions became parameters. |
| Cached two-stage clay preview script | **Documented** as the "Fast preview loop" pattern. Not bundled: it imports one character's build modules. `render_clay_views.py` already covers the rendering. |
| Project renders, GLB, previews and build report | **Excluded** (user project data). The synthetic demo gained a one-sided ridge, a narrowed column and a feature push instead. |

Feedback → change → evidence → limit:
- *Version brief: temple line, jaw seam, neck crease and nape, fold count* → mirroring from the clean side, crease fairing, seam-ring unfold and width restore → in the project, the clay views were clean on the left, the ring went from 112° to 28°, the neck stayed at 8.8–8.9 cm and the finished surface had 29 folds → a faint forehead midline line and a trace of the jaw seam remain.
- *"the chin is almost non existant. let's give a little more chin"* → a 6 mm forward and 2.5 mm down push. A Gaussian falloff came out pointed and was changed to a flat-topped one → front and profile clay views → the size of the push awaits the user's eye.
- An earlier note that mirroring one temple produced a spike is **superseded**. The spike came from raw normals and closest-point snapping; the blurred-normal, light-blur method replaces it.

Validation for the second capture: the extended demo passed all 13 checks, run under a 4 GB cap from a scratch directory. `tests/test_surface_cleanup_tools.py` was re-run after the edits.

## Third capture: profile reshaping (shelf, fold, cleft) and the midline keel

The user said "update /3d-modeling with the new workflows it can extend" after a lower-rear revision and the forehead-keel revision before it. Routing: the work reuses this reference's pipeline (per-key offsets, cached preview loop, clay review, groove lines). On the weighted comparison it scored 0.75 · 0.75 · 1.0 · 0.75 · 0.75 = **80 %** against this workflow, above 75 %, so it **extends** this reference as section 2c. No new skill was created.

| Source item | Disposition |
|---|---|
| Project shelf blend, fold, cleft and keel operators | **Generalized** into `surface_ops.view_heightfield`, `grid_lookup`, `shelf_blend_offsets`, `underside_end_heights`, `crease_line_offsets`, `midline_channel_offsets` and `midline_keel_offsets`. Heights, widths and the fold line became parameters, and the view side became `facing`. |
| The probe that located the fold (slope walk down each column) | **Generalized** into `underside_end_heights`. |
| Lower-rear preview script with close-up shots | **Documented** in section 2c and the fast preview loop. Not bundled: it imports one character's build modules. |
| Character meshes, renders, build reports | **Excluded** (user project data). `scripts/profile_reshape_demo.py` builds synthetic surfaces instead. |

Feedback → change → evidence → limit:
- *"let's work on the lower rear"* (paraphrased). The user then picked "blend the top shelf" and "define the fold and cleft", and kept the spring motion unchanged → Hermite shelf fill at strength 0.6, a crease at the measured underside end with a groove line, and an 8 mm cleft with a groove line → in the project, the steepest top slope went from 53.5° to 47.6°, with 0 new folds in that region and 0 edges past 100° → the revision awaits the user's visual review.
- Observed failure: the first crease sat partway up the underside, about 3 cm above the measured end, and shaded as jagged wedges on a 13 mm mesh. It was moved to the measured line and widened to 12 mm.
- Observed failure: a preview subdivision at default quality was killed by the memory watchdog under a 9 GB cap. Quality 1 fixed it, and this is now in the memory guide.

Validation for the third capture: `profile_reshape_demo.py` passed 11 of 11 checks from an isolated copy under a 4 GB cap. The existing tests were re-run after the edits.

## Validation for this capture

Run from an isolated sandbox outside the skill: the synthetic demo passed all 7 checks; the studio viewer fixture passed 38 of 38 browser checks; `tests/test_surface_cleanup_tools.py` passed 8 of 8; the full skill test suite and bundle index were re-run after the edits. The commands and outputs are kept with the sandbox evidence, not in this skill.
