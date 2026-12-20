---
name: 3d-modeling
description: Create, revise and recreate Blender projects from prompts and saved recipes with versioned browser review. Use for reference-fitted soft surfaces and secondary motion, photo-based reconstruction, breed- or standard-correct anatomy with an individual's coat markings, surface cleanup with hard muscle-definition lines and memory-safe GPU bakes, multipart inspection, material variants, runtime GLB assets with named pivots, code-generated video (including recreating a filmed shot from a measured recipe), crystal looks and radiant light for real-time effects with phone review clips, and approved print exports.
---

# Iterative 3D modeling and print preparation

Use this skill when the user asks for a new 3D model, a revision to an existing model, or preparation for 3D printing. Keep authored source, previews, and exports in a titled run directory. A model is not approved merely because Blender generated it: the user must review a rendered preview before STL/Blend delivery is treated as approved for printing.

## Check requirements before running anything

The skill lists what its code needs in [requirements.txt](requirements.txt) (host-Python packages, as tested minimum versions), [constraints.txt](constraints.txt) (the exact versions last verified together) and [requirements-tools.txt](requirements-tools.txt) (command-line tools). This is pip's requirements-plus-constraints convention: install with `<python> -m pip install -r requirements.txt -c constraints.txt` to reproduce the verified set. Before the first script, run the checker with the interpreter you will use: `<python> scripts/check_requirements.py --for <file-or-topic>`. Blender's own Python already has `bpy` and NumPy; the lists cover the host Python that runs tests, measurement and video tools. Video mocap capture needs mediapipe, which requires NumPy below 2, so it has its own pair: `--requirements requirements-mocap.txt --constraints constraints-mocap.txt`. Assets with their own `requirements.txt` are checked with `--requirements <file>`. The checker reports present, missing and version-differs items and never installs. If anything required is missing, show the user the list and the suggested command and ask before installing; put approved installs in an isolated environment (in the tool directory the workspace instructions name, if any), never into a system Python without approval. A version that meets the minimum but differs from `constraints.txt` is a note, not a blocker. When code gains a third-party import, add a minimum to `requirements.txt` and the verified version to `constraints.txt`; `tests/test_requirements.py` fails until both are there. Add an upper bound only for a known break.

## Recreate a project from a prompt

When the prompt names a previous project, locate its brief and versioned build manifest and replay the declared inputs into a fresh directory. For a new concept or a variation, translate the prompt into editable parameters and save the resolved brief alongside the generator. Use the [prompt-to-project procedure and runnable example](references/prompt-project-replay.md). Preserve the requested version’s approval state.

## Procedure

1. Read workspace instructions and inspect the available modeling, mesh-repair, and slicing tools. Discover executable paths and versions at runtime.
2. Title the run and create its project parent under the workspace-root `creations/` directory. Use the layout `<workspace-root>/creations/<project-name>/version-001/`, with later revisions in sibling directories such as `version-002/`. Keep each version's source, previews, and exports together inside its version directory; do not place creation artifacts in the workspace root or in an unrelated directory.
3. Translate the request into observable geometry requirements: units, overall dimensions, thicknesses, clearances, tolerances, intended use, and any print-orientation constraints. Resolve routine assumptions explicitly in the run notes.
4. Create a parameterized Blender source script. Prefer reproducible construction from primitives or other inspectable operations over an unrecorded interactive edit. Save the `.blend` and source only in the current version directory.
5. Render a review preview from the generated Blender model. Show enough angles or detail to inspect silhouette, openings, interfaces, thickness, and likely print issues. Build the interactive review from the same version before requesting approval. For multipart models, use [multipart-preview.md](references/multipart-preview.md) and [exploded-part-labels.md](references/exploded-part-labels.md) to provide Explode, labeled callouts, individual inspection, and Reassemble.
6. Stop for user review. Ask for approval or concrete feedback; do not call the STL/Blend final or continue to slicing/printing on the basis of a generated file alone.
7. If rejected or revised, record the feedback as observable changes and identify which requirements carry forward. Create the next sibling version, preserve the prior evidence, and rerun the checks affected by the revision. For interlocking or multipart revisions, use [assembly-refinement.md](references/assembly-refinement.md) to choose a joint, check assembly motion and retention, and present an exploded or detail view alongside the assembled view. Repeat the review gate.
8. Record explicit approval against the exact version and previews reviewed. Material changes to the design restart review. Prepare the requested print exports from the approved geometry at the intended physical scale. Run the relevant mesh and slicer checks, record settings, and distinguish CAD verification from printed fit and strength. Before slicing, choose each part's print pose by measured overhang (not the assembled pose) with [choose_print_pose.py](scripts/choose_print_pose.py), which also fails on inside-out (mirrored) meshes; add `--flat-report` before claiming "no supports": it lists flat undersides above the bed (vane/rib bottoms that print as bridges or cantilevers) that a wall-angle check misses; follow [print pose and part styles](references/print-pose-and-part-styles.md) for flat tiles, channels, handles, clips and coupons, and for when supports belong. Parts with curved or sloped visible surfaces get adaptive layer height and the smooth-surface settings from the tinkering skill's smooth-surface recipe (`tinkering/references/smooth-surface-recipe.md`, `tinkering/scripts/adaptive_layers.py`); a fixed-height slice of such a part is a choice to state, not a default. Physical printing requires separate authorization. Before cleanup, leave the finished project able to rebuild itself on one command: follow [reproducible project build](references/reproducible-project-build.md) to add a headless entrypoint, pinned dependencies and a root `reproduce.json` manifest of the approved artifacts and scores, then prove it with [verify_reproduction.py](scripts/verify_reproduction.py). This keeps every completed project recreatable on demand without copying its bespoke source into the shared skill.
9. For multipart print prep, provide separate exploded and individual print-part sheets under `print-prep/preview/`, rendered from the individual meshes being handed off. Label pieces with STL filenames and measured dimensions. Use the [multipart preview builder](references/multipart-preview.md). Viewer-only changes can stay with the approved version when the geometry and print-file identities are verified. With every print hand-off or queue, include each G-code's slicer time estimate and grams, the batch total, and a 10–15% buffer. When a finished part must be cut into printable pieces that locate or lock together, split it at a plane with plug, dowel or dovetail connectors using [plane split with connectors](references/plane-split-connectors.md) and [split_with_connectors.py](scripts/split_with_connectors.py). One clearance setting offsets every mating face; the report proves the gap, zero overlap, a clear insertion path and retention. Treat the clearance as unproven until a sketched coupon has been printed and scored.
10. When printed parts must be bolted or fitted together, make a PDF install guide from the same STLs. It should show labeled top and bottom views, hole orientation, which parts flip, the steps in order, and a checklist. Follow [assembly install guide](references/assembly-install-guide.md), using [render_install_views.py](scripts/render_install_views.py) (Blender) and [build_install_pdf.py](scripts/build_install_pdf.py) (reportlab). Before you name a physical piece, check it against the user's photos and the G-code footprints.

## Refining an existing artifact

Use [product-refinement](../product-refinement/SKILL.md) for a revision that needs a measured baseline and coordinated visual, modeling and browser checks. Keep the modeling version and review gates in this skill.

For a reference-led concept that preserves an approved subassembly while several revisions are exposed through one review app, use [versioned concept refinement and handoff](references/versioned-concept-handoff.md). It covers exact mesh and local-transform comparison, runtime-safe procedural appearance, concept-versus-fabrication labels, compact evidence and cleanup-aware handoff.

For a rounded anatomical or padded form that blends into a supporting surface, follow [reference fitting, fold visibility and motion checks](references/soft-surface-fit.md). It covers underside return, shape-key and UV continuity, spring-weight falloff and comparisons at rebound. When one view regresses after another has been approved, use the [two-view section fit and synthetic replay](references/two-view-section-fit.md).

For a model that must read clean under directional light (cracked seams, a leftover hair shell, a collapsed or lopsided neck, lumps), or that needs hard muscle-definition lines, follow [surface cleanup, column rebuild and hard muscle lines](references/surface-cleanup-and-muscle-definition.md). Measure with rays, preview in clay, apply each offset to every shape key, and cut V-profile grooves that are baked crisply from a subdivided copy. When one side is clean and the other keeps lines, seams or notches, copy the clean side, unfold seam rings and restore widths. For a requested feature change such as more chin, use a broad push. Both are covered in that reference's sections 2a and 2b, with a cached preview loop. When a soft form reads as a ball stuck on, or needs a defined fold, a deeper cleft or a midline keel removed, follow section 2c: measure the profile, blend the shelf, put the crease where the underside ends, then deepen the cleft. Before any heavy bake, subdivided detail copy or path-traced still, read [Blender GPU use, memory limits and long builds](references/blender-gpu-and-memory.md). Run those jobs under a memory cap with [run_capped.py](scripts/run_capped.py): an uncapped job can get the user's editor killed. For a skin-and-clay graphics review with image-based light, use the [studio graphics viewer](assets/studio-graphics-viewer/) and [check_studio_viewer.mjs](scripts/check_studio_viewer.mjs).

## Batch modeling and surface relief

Use [batch modeling and baked relief](references/batch-modeling-and-relief.md) when a blockout needs a detail pass, many rim faces need independent insets or extrusions, or a texture should become physical surface geometry. The two synthetic examples ship with reimport checks and can be opened in the interactive viewer.

For props built from a recipe and measured (stairs from one stepped bevel, a barrel from split staves, a planked boat, a line drawing traced into curves and swept into wire, or a lattice bend to an exact angle), use [recipe-driven modelling tricks](references/modelling-tricks.md). Each script writes a report with checks and exits 2 when a recipe is refused or a check fails.

For an outdoor scene kit (Geometry Nodes scatter with Poisson spacing and slope/noise masks, a rigid-body drop that is settled and applied, a height and mask material blend, snow by up-facing and wet hollows, fences, walls and catenary cables), use the [environment toolkit](references/environment-kit.md). Its checks measure the built scene; set explicit small collision margins before trusting a rigid-body settle.

## Runtime assets

For a Blender asset intended for a game or browser scene, use the [runtime GLB workflow](references/runtime-glb.md). It defines an engine-facing asset contract, separate studio and runtime exports, and validation of the exact GLB used in the browser. Print approval applies only to physical outputs. For authored foliage used in a playable world, see [runtime vegetation](references/runtime-vegetation.md). For fitted gear and expressive faces, use [runtime character fit](references/runtime-character-fit.md) to check rear clearance, facial poses, and moving attachment anchors. For cloth tails, sashes or ribbons that move with the character, use its [soft attachments in motion](references/runtime-character-fit.md#soft-attachments-in-motion) section and the [cloth collider example](assets/cloth-collider-example/README.md): collide against a measured, bone-attached silhouette, not a fixed capsule. To extend that motion across a whole outfit (skirt panels, wide sleeves, tied hair under a hat) or after a fit change, use [one cloth style across a whole outfit](references/runtime-outfit-cloth.md) and re-measure the collider with [measure_body_profile.py](scripts/measure_body_profile.py).

For a character reviewed as cartoonish or unrealistic, with period clothing, richer cloth motion and the owner's own face from a photo, use [owner likeness and a realism pass](references/owner-likeness-and-realism-pass.md): grade each complaint honestly, research garment construction with a source ledger, keep the photo local and only derived textures in the version, cover a weak face with a separate toggleable node, keep the game's node contract, and protect play with runtime budgets rather than a file-size cap.

## Research-driven animation

Use [animated figure review](references/animated-figure-review.md) for a figure that deforms, articulates, or travels through a scene, including a clay still for an in-place combat pose and this same review for a strike that also travels. For baked motion, author poses and root motion in Blender, bake named clips, and inspect the exported GLB in the browser. For procedural motion, publish the consumer pose code with the exact GLB and verify motion through rendered observations. The bundled generator covers both rigid pivots and a weighted skeleton. Connect observed motion to measurable checks and state which parameters were inferred.

## Code-generated video

Use [code-generated video](references/code-video.md) for Python or Blender animation delivered as MP4. Generate frames and audio on a declared timeline, encode and verify the actual artifact, and use the included synthetic smoke runner. For authorized recorded-media preservation, verify encoded samples, decoded content and timing, then compare container bytes when required. See the [capture decision](references/code-video-provenance.md). For video from the actual playable renderer, use [deterministic browser gameplay reels](references/browser-gameplay-reel.md).

When real-time pieces of a character (transformation rubble, shards, held shapes) must look like crystal in that character's own skin colours, a glowing form needs a brightness that can be pushed very high for a test, or the user wants to watch a live WebGL result on a phone, use [crystal look and radiance](references/crystal-look-and-radiance.md): skin palette rather than new gem colours, a transmission and dispersion material, HDR bloom with NaN guards, light in lumens with partial eye adaptation, and quick review clips from [record_page_clip.cjs](scripts/record_page_clip.cjs).

To rebuild the behaviour of a visual effect or transformation seen in a clip, use [learn an effect from a clip](references/effect-from-clip.md): contact sheets with [clip_sheets.py](scripts/clip_sheets.py), the rules written down, a scripted replay, and side-by-side checks at the same seconds.

To recreate a filmed shot from code, or to create one from variables, use [recreate a shot from a clip or from scratch](references/recreate-from-clip.md). A clip is measured once into a variables-only recipe (camera, lens, performer track and colours, slow-motion factor, light), then Blender renders it with the clip's recorded look and the result is scored against the reference. Pin the camera with a measured lens height or the horizon; without a pin the camera is reported as rough. Keep recipes and renders only for the user's own footage; process third-party clips transiently and keep outcome numbers only. Run `tests/recreate_roundtrip.py` in the [bundled editor](../full-stack-app-creation/assets/footage-editor/) after changing the measure or render path. See the [capture record](references/recreate-from-clip-provenance.md).

To extend a real shot whose move is cut off (finish it, or repeat it) at the source's resolution and quality, use the [hybrid edit](references/hybrid-footage-extension.md): remove the performer from every frame by flow-guided fill, match-move the real camera from floor features, measure the performer's 3D flight and the sun from the real footage, render a CG continuation as a shadow-catching layer through the tracked camera, and composite it into the real frames (`tools/hybrid_edit.py` in the bundled editor). State the missing-pixel limit and the alternatives first; editing a real person into a stunt is manipulated footage.

## Interactive footage motion

To auto-rig a figure with Rigify, or move its clips onto a skeleton with other proportions, names or bone rolls, use [clip retargeting](references/clip-retarget.md). It bakes world rotation changes from rest, then checks the exported GLB without Blender.

To turn reference videos of a performer into in-place animation clips on a rigged humanoid GLB, follow [motion clips from reference video](references/video-mocap-retarget.md). Settle the footage licence with the owner first, keep footage and tracked dots outside the deliverable, and treat the owner's view of coordination as the acceptance gate. Look at the footage, the dots on it and the posed rig over the dots with the bundled inspection tools before trusting any number, and prove a restore by rebuilding and comparing hashes. Scripts are in `scripts/video_mocap/`. Test with `python -m unittest discover -s tests -p test_video_mocap.py`.

Use [reference-driven motion and localized footage edits](references/footage-motion.md) for stable bind landmarks, occlusion-aware retargeting, source-preserving edits, or photo-textured movement over recorded footage. For private source comparisons, use temporary processing and retain only synthetic fixtures and de-identified results.

For a local editor that regenerates its pose, masks, and editable surface from the caller's video alone, use the source-only preparation and validation procedure in that reference. The [standalone editor](../full-stack-app-creation/assets/footage-editor/) provides the runnable engine and tests.

For localized facial edits in video, use [motion-aware face compositing](references/face-motion-compositing.md) to protect current-frame eyes, preserve the performer's mouth interior (teeth, tongue, cavity), handle occlusion by hands or objects with the XSeg model, inspect relative-depth bands, and control seam lag during quick movements. When a face swap blurs, wobbles or lands on the wrong face during fast action, use its [two-pass action tracking](references/face-motion-compositing.md#tracking-faces-through-action) and score it on a synthetic clip with known motion. Score expression preservation and occlusion handling with the [expression and feeding benchmarks](../full-stack-app-creation/references/inline-video-face-swap.md#benchmark-expression-preservation-and-occlusion).

For reviewer feedback on a completed swap, compare the original and composite in the main viewer at the same playhead. Keep a sidebar inspection view synchronized to the displayed frame. Verify a switch back after playback or seeking, then check protected pixels in the lossless export. See [the comparison and recovery workflow](../full-stack-app-creation/references/footage-comparison-and-export.md).

When a resized body part looks like a magnifying glass, follow [reshaping without a lens effect](references/footage-motion.md#reshaping-without-a-lens-effect). Add [soft-tissue follow-through](references/footage-motion.md#soft-tissue-follow-through) for enlarged regions that should move with the body, and use [hair and feature colour](references/footage-motion.md#hair-and-feature-colour) for luminance-preserving dyes with temporal hair stabilization and edge-aware joint bilateral upsampling.

When a tracked edit must survive format conversion, variable frame timing, or a 4K retry, use the [footage clock and rendition checks](references/footage-motion.md#footage-clock-and-rendition-checks).

## Context and inspection for the same asset

For a model shown in a composed environment and at close range, use [context and inspection renders](references/context-and-inspection.md) to stage the surroundings, compare isolated silhouettes and details, and verify the exact runtime exports.

## Combined review workspaces

Use [combined review workspaces](references/combined-review-workspaces.md) when a contextual scene, animated study and a multipart inspection need a shared entry point. Package the tested review assets together and verify each view's visible state, lifecycle, download and source metadata.

## Registered layers and secondary motion

Use [registered assembly study](references/registered-assembly-study.md) to fit layered reference meshes, preserve attachment pivots and verify an exported physics review. See the [capture decision](references/registered-assembly-provenance.md) for provenance and resources.

## Material variants

When several colorways or finishes share a model, use the [material-variant workflow](references/material-variants.md). Keep shared geometry and UVs consistent, generate editable scenes and textured GLBs for each variant, and use identical studio views and a browser selector that preserves the inspection camera. Run the bundled [worked example](assets/material-variant-example/README.md) to reproduce the texture, export, and review pipeline.

## Photo-based reconstruction and refinement

Use [photo-based refinement](references/photo-based-refinement.md) when matching a physical object from photos, dimensions, manufacturer diagrams, or teardown exhibits. Fit the visible landmarks, document uncertainty and hidden geometry, and verify any requested fidelity threshold against independent evidence. Retain the source, matched views, measurements, and browser smoke results with the version.

For a multipart photo reconstruction, research the exact manufacturer/model first, prioritizing manufacturer pages and manuals, regulatory external/internal photos, and orthogonal teardown or underside views. Record source URLs and what each source establishes. Calibrate visible landmarks before adding detail, then represent every inspection-worthy physical piece as a stable top-level node. Populate the review metadata `parts` contract and require numbered callouts, leader lines, a part key, click-to-isolate behavior, and exact reassembly restoration. A 3D review demonstrates correspondence and inspectability; it cannot prove a 99% visual match without a documented comparison protocol and independent views.

When the request is a numeric visual-match bar against one reference image and the match is about surface appearance — material/marking layout, colour, grain, edge structure — use [measured appearance-fidelity scoring](references/appearance-fidelity-scoring.md). It renders a flat class layer in a matched frame and scores it with per-class IoU, per-class CIEDE2000, edge-F and grain, each labelled fit/check/information, and it keeps the bar honest (fit scores tuned on the placing trace are not independent; overall fidelity stays unverified). The bundled [score_appearance.py](scripts/score_appearance.py) computes the appearance metrics from images alone; silhouette IoU and registration reuse the existing tools. It also covers running long score builds as a durable detached job.

## Robot description from a reconstruction

Use [robot description](references/robot-description.md) when a multipart model must become a URDF for robotics or simulation. That covers a REP-103 frame, parts that pivot on their joint axes, inertials and centre of mass, collision primitives, sensor frames, and a spec that tags each value as sourced or estimated. Verify the result with:
- [check_interference.py](scripts/check_interference.py), a Blender BVH audit with an allowlist and a joint-pose sweep
- [check_urdf.py](scripts/check_urdf.py)
- [merge_glb_animations.py](scripts/merge_glb_animations.py), which builds a single joint-exercise clip
- [compare_glb_exports.py](scripts/compare_glb_exports.py), for regeneration

Inject faults to confirm the checks catch them. Tests are in [test_robot_description_tools.py](tests/test_robot_description_tools.py). Provenance is in [robot-description-provenance.md](references/robot-description-provenance.md).

## Localized still-photo edits

For an authorized still-image edit, use the [localized photo face-swap workflow](../full-stack-app-creation/references/photo-face-swap.md) to fit facial landmarks to a target portrait. Keep the fit, face mask, full-resolution result, and comparison together in the version directory. Open the comparison in a visible browser when handing it to a desktop reviewer.

## Research-driven realism

Use [research-driven refinement](references/research-driven-refinement.md) when a model will be referenced for accurate form, internal structure, or material appearance. Tie each correction to a source and an observable check. Use the bundled Blender and browser fixture to reproduce scripted fit checks, layered presets, nested isolation and evidence-linked review.

## Long stylised hair

When long hair leaves daylight beside the neck, looks glued to the crown, or the scalp does not match the strands, use [layered hair and crust](references/layered-hair-and-crust.md): nape strands that follow the neck, fill, drape, a crust at the hairline and a root-to-tip fade.

## Breed-standard anatomy with an individual's coat

Use [standard anatomy and coat](references/standard-anatomy-and-coat.md) when a specific animal or unit should take its form from the governing public standard while only named features (coat colour and markings) stay individual. Turn clauses into checks measured on the mesh, register side renders on the standard's exemplar figures, carry markings through the same warp that reshapes the form, research anatomy before fixing reported faults, identify photo sides before reading markings, and build printable fleck colours with a grid-boundary guard. Synthetic helpers: [sdf_coat_demo.py](scripts/sdf_coat_demo.py), [register_exemplar_overlay.py](scripts/register_exemplar_overlay.py), [sweep_params.py](scripts/sweep_params.py) and [photo_measure_grid.py](scripts/photo_measure_grid.py), tested by [test_standard_and_coat_tools.py](tests/test_standard_and_coat_tools.py).

## Patterned spherical frame workflow

For a request to turn a sphere into a patterned frame, use the sphere as the preserved design intent and create the frame as a new sibling version. Keep the solid sphere version intact for comparison.

1. Define the frame parameters before modeling: target outer diameter, nominal strut or rod diameter, number of pattern families, number of bands per family, wave amplitude/frequency, and intended print process. If the user names a pattern such as gyroid, distinguish a true implicit-surface gyroid from a gyroid-inspired visual approximation in the run notes and handoff.
2. Prefer a parameterized construction. A portable baseline is three families of closed, sinusoidally wavy spherical bands, rotated about orthogonal axes and phase-shifted so the bands interweave into an open repeating pattern. Generate the bands as beveled 3D curves, convert them to mesh, join them into one named frame object, and smooth the resulting faces.
3. Preserve the target envelope by generating band centerlines inside the requested radius and accounting for bevel/strut radius when selecting the path radius. Validate the resulting bounding-box dimensions rather than assuming the mathematical path radius equals the finished outer diameter.
4. Render the frame from a three-quarter angle with lighting that reveals both struts and openings. Inspect for a readable silhouette, adequate openings, unintended tangencies or self-intersections, uniform-looking strut thickness, and regions that may be difficult to print or clean.
5. On feedback, create the next sibling version and change only the affected parameters where possible. Typical refinements include reducing band density, increasing openings, changing wave amplitude or phase, thickening struts, or adjusting the camera and lighting for review. Do not overwrite the prior preview or source.
6. Before approval, verify that the source regenerates the frame, the result is the expected single mesh component (unless the user requests multipart geometry), and the dimensions remain within the stated tolerance. Do not export STL/3MF until the user approves the exact patterned-frame version and preview.

## Reproduction resources

- [scripts/check_requirements.py](scripts/check_requirements.py) checks [requirements.txt](requirements.txt) against [constraints.txt](constraints.txt) (and the mocap pair) plus [requirements-tools.txt](requirements-tools.txt) without installing; [tests/test_requirements.py](tests/test_requirements.py) keeps the lists in step with the code.
- [scripts/create_box_frame.py](scripts/create_box_frame.py) is a portable parameterized Blender example for an open cubic frame.
- [scripts/render_preview.py](scripts/render_preview.py) renders a three-quarter inspection image from a generated `.blend`.
- [scripts/launch_interactive_viewer.py](scripts/launch_interactive_viewer.py) serves a required versioned GLB review directory over HTTP.
- [scripts/smoke_model_generator.py](scripts/smoke_model_generator.py) generates synthetic geometry and shadow variants for viewer smoke testing.
- [scripts/run_interactive_review_smoke.py](scripts/run_interactive_review_smoke.py) runs the retained multi-shape browser smoke workflow and enforces the minimum check count.
- [assets/interactive-review-viewer](assets/interactive-review-viewer) is the portable interactive browser viewer template.
- [tests/test_interactive_viewer_template.py](tests/test_interactive_viewer_template.py) checks the viewer template contract and portable paths.
- [tests/test_interactive_smoke_runner.py](tests/test_interactive_smoke_runner.py) checks smoke-runner entrypoint and portability.
- [references/interactive-smoke-testing.md](references/interactive-smoke-testing.md) explains the generalized smoke-test workflow, learning goals, and cleanup boundary.
- [references/resource-disposition.md](references/resource-disposition.md) records what was captured from the originating run, what was generalized, and what remains an external prerequisite.
- [references/comparison-and-feedback.md](references/comparison-and-feedback.md) records the existing-skill comparison and the user feedback that established the preview/approval gate.
- [tests/test_box_frame_workflow.py](tests/test_box_frame_workflow.py) runs a small end-to-end geometry check when Blender is available.
- [references/assembly-refinement.md](references/assembly-refinement.md) includes an isolated Blender reproduction of a flush rail-to-rail dovetail revision, with model generation, collision and retention checks, and two preview renders.
- [references/multipart-preview.md](references/multipart-preview.md) documents the reusable explode/inspect controls, print-mesh sheets, and multipart smoke test.
- [references/exploded-part-labels.md](references/exploded-part-labels.md) documents the generalized labeled-callout contract for multipart exploded review.
- [scripts/check_preserved_subassembly.py](scripts/check_preserved_subassembly.py) verifies that selected mesh topology, vertex coordinates and local transforms remain exact across Blend files while allowing presentation materials to change.
- [references/versioned-concept-handoff.md](references/versioned-concept-handoff.md) coordinates multi-revision reference matching, approved-subassembly identity, review-app integration and transfer cleanup.
- [scripts/surface_ops.py](scripts/surface_ops.py) holds Blender mesh operators: seam weld, gap report, shell-step lowering, collapsed-column rebuild, normal-only smoothing, crease and fold tools, ray section widths, and V-profile muscle grooves. It also has the one-sided repairs: mirror from the clean side, seam-ring unfold, column width restore, widest sections and a broad feature push (for example more chin). It also has the profile reshapers: view heightfield, shelf blend, underside-end fold finder, crease line, midline channel and midline keel. [scripts/surface_cleanup_demo.py](scripts/surface_cleanup_demo.py) and [scripts/profile_reshape_demo.py](scripts/profile_reshape_demo.py) are the synthetic end-to-end checks.
- [scripts/measure_sections.py](scripts/measure_sections.py) ray-measures left and right extents by height. [scripts/render_clay_views.py](scripts/render_clay_views.py) renders fast Workbench clay views of one region.
- [scripts/run_capped.py](scripts/run_capped.py) runs a heavy job in a memory-capped `systemd-run --user` unit, with logging and absolute paths.
- [assets/studio-graphics-viewer](assets/studio-graphics-viewer/) is a review viewer with skin and clay surfaces, image-based light and vendored three.js. [scripts/create_studio_review_fixture.py](scripts/create_studio_review_fixture.py) builds a synthetic GLB for it, and [scripts/check_studio_viewer.mjs](scripts/check_studio_viewer.mjs) runs its browser checks.
- [tests/test_surface_cleanup_tools.py](tests/test_surface_cleanup_tools.py) covers the runner, the viewer contract and the Blender demo. [references/surface-cleanup-provenance.md](references/surface-cleanup-provenance.md) is the capture record.

The examples were tested with Blender 4.5 LTS on PATH. Choose mesh repair or slicing tools to suit the requested print workflow and report the checks that actually ran. The example generators and renderers accept caller-supplied output locations.

## Validation and delivery

For a new model, validate at minimum:

- the source script runs from an isolated copy;
- the generated object has the requested dimensions and expected component count;
- the preview exists and is visually inspectable;
- any STL/3MF is generated only after approval and is checked with the selected mesh/slicer tool.

Keep fresh run evidence under `<workspace-root>/creations/<project-name>/version-###/`, outside this shared skill. In the handoff, link the run README, preview, source, and any approved exports separately, identify the exact approval state, and state whether slicing or physical printing occurred. If the user rejects the preview, treat the current version as unapproved and continue the loop with their feedback.

## Required interactive 3D review

Every new or revised modeling workflow must include an interactive browser review before the user approval gate. Add it under the current version directory, for example `<workspace-root>/creations/<project-name>/version-###/review/`. Use the reusable template in [assets/interactive-review-viewer](assets/interactive-review-viewer), copy in a caller-supplied binary glTF/GLB named `model.glb`, and provide a `metadata.json` file describing the review version, envelope, units, pattern, and approval state. A static render alone is insufficient for review completion.

1. Export the exact reviewed geometry to GLB without replacing the authored `.blend`, source script, or rendered preview. Keep the export tied to the same version directory.
2. Serve the review directory over HTTP with [scripts/launch_interactive_viewer.py](scripts/launch_interactive_viewer.py). Do not rely on `file://` loading; browser module and GLB requests can be blocked by local-file security rules.
3. Provide orbit, zoom, pan, reset/fit view, optional auto-rotate, and a wireframe or inspection mode. Use readable lighting and show the model's review metadata and approval state beside the viewport.
4. Validate the viewer asset with an HTTP `200` check, JavaScript syntax check, and a browser smoke test that confirms the GLB renders. Inspect at least one screenshot and exercise the relevant controls when browser automation is available.
5. Before handing off a changed viewer workflow, run at least 20 smoke checks in an isolated sandbox. Cover the source/build path, GLB and metadata delivery, loading, rendering, and controls across multiple shapes and lighting setups. For multipart changes, also exercise real part movement, per-part visibility and framing, and exact restoration through repeated reassembly. Record check counts, artifacts, failures, and runtime versions in sandbox evidence.
6. Keep the smoke-test sandbox and its evidence outside the shared skill. Do not delete it automatically: leave it available for user inspection and ask for approval before cleanup. Cleanup approval applies only to the named smoke-test sandbox, not to authored creation runs.
7. Treat the interactive viewer as review evidence, not a substitute for Blender geometry checks, mesh repair, slicing, physical fit, or load testing. Stop at the same user approval gate; do not label the model printable or load-certified because the viewer loads successfully.

The template is intentionally portable: it uses Three.js from a documented external CDN at runtime, accepts any caller-supplied `model.glb`, and reads caller-supplied `metadata.json`. See [references/interactive-viewer.md](references/interactive-viewer.md) for the dependency, provenance, and compatibility limits.

For reusable smoke testing and learning, use [references/interactive-smoke-testing.md](references/interactive-smoke-testing.md) and [scripts/run_interactive_review_smoke.py](scripts/run_interactive_review_smoke.py). The generalized runner is separate from any task-specific smoke evidence and keeps its sandbox until explicit cleanup approval.

- [print-pose-and-part-styles.md](references/print-pose-and-part-styles.md) — choose print pose by down-facing overhang (lowest pose among ties, height cap, keep lapped tiles flat), part styles (tiles, channels on their back wall, flipped handles, clips, coupons without fused dummies), mirrored = inside-out, supports policy, and telling overhang spaghetti from travel strings; capture record in [print-pose-and-part-styles-provenance.md](references/print-pose-and-part-styles-provenance.md)
- `scripts/choose_print_pose.py` — score six poses per STL, print slicer rotate flags, exit 1 on negative-volume meshes; tested by `tests/test_choose_print_pose.py`
- [constrained-bed-window-tiling.md](references/constrained-bed-window-tiling.md) — re-split an assembly that is larger than the printer's *proven* print window: raft footprint budget, uneven grids sized for the lap, checkerboard tongues and flipped poses, why a continuous T-slot cannot cross a half-lap, and 45° placement for long bars
- [constrained-bed-window-tiling-provenance.md](references/constrained-bed-window-tiling-provenance.md) — capture record for the above: extend-or-create comparison, resource disposition, cross-skill dependency, validation run
- `scripts/plan_window_tiles.py` — compute the half-lap tile grid that fits a given window: even vs uneven layouts, fewest cells, uniform tile extent, and `--bar` mode for whether a long narrow part needs splitting or just 45° placement
- `tests/test_plan_window_tiles.py` — behavioural tests for the planner (`python3 -m unittest discover -s tests -p test_plan_window_tiles.py`)
- [clip-retarget.md](references/clip-retarget.md) — Rigify auto-rig, rig-to-rig clip retarget and GLB library, with a Blender-free check; capture record inside
- [environment-kit.md](references/environment-kit.md) — scatter, rigid-body drop, height/mask blend, weather and spline kits from one recipe, each with measured checks; margin, spacing-anchor and tolerance lessons; capture record inside
- [modelling-tricks.md](references/modelling-tricks.md) — stairs, staves, planks, traced curves and lattice bends from JSON recipes with measured reports; lessons on bevel profiles, float32 edges, stave/plank thickening, junction tracing and lattice resolution; capture record inside
- [plane-split-connectors.md](references/plane-split-connectors.md) — split a closed mesh at any plane with plug, dowel or (diagonal) dovetail connectors and one clearance; exact gap construction, CAD checks, dovetail play = c / sin(flare), coupon-first clearance proof; capture record inside
- `scripts/split_with_connectors.py` (Blender) and `scripts/render_split_preview.py` — the split tool and its assembled/exploded/profile previews; tested by `tests/test_split_with_connectors.py` (six behaviours plus two fault cases)
- [assembly-install-guide.md](references/assembly-install-guide.md) — PDF install guide for printed parts that bolt together: views, hole orientation, flips, steps, checklist; and identifying physical pieces from photos + G-code footprints
- `scripts/render_install_views.py` — Blender helpers for labeled orthographic install views (import STL, flip, ortho camera, lighting, render)
- `scripts/build_install_pdf.py` — reportlab layout helpers for the install-guide PDF (headers, steps, images, warning boxes)
- [recreate-from-clip.md](references/recreate-from-clip.md) — clip → variables-only recipe → Blender render with the recorded look → score; from-scratch shots; camera pins, fisheye lens polynomial, measured colours and white balance, render speed settings, observed pitfalls; engine and tests live in the bundled footage editor
- [hybrid-footage-extension.md](references/hybrid-footage-extension.md) — extend real footage with a CG continuation: flow-guided performer removal, ground-plane match-move, depth-aware flight track, sun from shadow, shadow-catcher layer with a per-frame camera, compositing and seam checks
- [hybrid-footage-extension-provenance.md](references/hybrid-footage-extension-provenance.md) — capture record: routing, feedback, historical stage timings
- [recreate-from-clip-provenance.md](references/recreate-from-clip-provenance.md) — capture record: routing under explicit user direction, resource disposition, feedback, historical round-trip and test-shot outcomes
- [video-mocap-retarget.md](references/video-mocap-retarget.md) — reference video → MediaPipe dots → 2D-anchored lift → hinge retarget → floor, contacts and foot-lock IK → in-place glTF clips with contacts and timing; licence-first sourcing, acceptance numbers, observed pitfalls
- [video-mocap-retarget-provenance.md](references/video-mocap-retarget-provenance.md) — capture record: routing, owner feedback (accepted versus rejected source sets), resource disposition
- `scripts/video_mocap/` — `build.py` (manifest-driven pipeline), `capture.py`, `retarget.py`, `rig.py`, `inject.py`, `check_mocap_clips.mjs`; inspection: `inspect_footage.py` (contact sheet, pixel ruler), `overlay_dots.py` (labelled dots on source frames), `plot_retarget.py` (boot heights and stick figures over the dots); example manifests in `assets/video-mocap-example/`

- [runtime-character-integration.md](references/runtime-character-integration.md) — budgets over file caps, skinned-clone pitfall, anchors, toggles, matched attachment-fit views, full-body motion evidence, and concept references versus delivered assets when shipping a character GLB
