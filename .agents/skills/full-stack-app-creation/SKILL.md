---
name: full-stack-app-creation
description: Take a full-stack application from requirements through architecture, implementation, meaningful code comments, backend integration, browser testing, and runnable delivery. Includes monitoring, native authorization, interactive live-state examples, particle and rigid-rubble shape-shifting figures, and code-generated video delivery.
---

# Full-stack app creation

Turn a user's idea into a working, inspectable application. Own the path from intent and product definition to implementation, verification, and delivery. Choose the architecture that fits the task. The bundled applications illustrate different choices.

## Check requirements before running anything

The skill lists what its code needs in [requirements.txt](requirements.txt) (host-Python packages; the skill's own scripts need none) and [requirements-tools.txt](requirements-tools.txt) (command-line tools). Bundled assets are applications and keep their own exact, locked lists. Before the first script, run the checker with the interpreter you will use: `<python> scripts/check_requirements.py --for <file-or-topic>`. The skill's own scripts need only the standard library; bundled assets keep their own pinned lists (check them with `--requirements assets/<asset>/requirements.txt`, and Node assets with their `package.json`). The checker reports present, missing and version-differs items and never installs. If anything required is missing, show the user the list and the suggested command and ask before installing; put approved installs in an isolated environment (in the tool directory the workspace instructions name, if any), never into a system Python without approval. A version that differs from a locked asset list is a note unless that asset's checks fail. When the skill's own code gains a third-party import, add a minimum to `requirements.txt` and the verified version to a `constraints.txt`; `tests/test_requirements.py` fails until both are there.

## Shape the idea

Read workspace instructions, existing source, and prior decisions. Identify the user, problem, primary workflow, expected outcome, constraints, and delivery environment. Distinguish essential behavior from optional polish. Resolve routine choices autonomously; ask focused questions only where missing information changes the product materially, while continuing independent work.

Write a compact task-local product brief: target users, main journey, acceptance criteria, data sources, persistence, integrations, permissions, and explicit first-pass exclusions. Translate vague aspirations into observable actions and outcomes. Do not impose the worked example's domain or read-only restrictions on unrelated applications.

## Refining an existing artifact

Use [product-refinement](../product-refinement/SKILL.md) when an existing app needs coordinated research, visual, engineering and QA decisions. Reuse the compact decision record for the acceptance criteria and testing plan.

## Design the product and architecture

Choose the smallest architecture that supports the requested behavior. Decide frontend, backend, data model, API contracts, state ownership, authentication where needed, persistence, integrations, and runtime/deployment requirements. Reuse the user's stack and existing application when appropriate. A buildless interface and standard-library backend are options, not defaults that override the task.

Define screens, navigation, loading/empty/error/success states, responsive behavior, accessibility, and the primary interaction path. Distinguish real services from fixtures. Identify trust boundaries and protect secrets. Discover runtime paths, ports, project identities, and available tools rather than copying a previous environment.

When Sites or another specialized development/hosting workflow applies, read and follow its current skill. Hosting, account changes, and external actions remain within the user's authorization; creating this skill grants no additional permissions.

For apps needing local privileged reads, use [storage-and-jit.md](references/storage-and-jit.md): keep the server unprivileged, put explicit authorization behind a native system prompt, and distinguish retained measurements from retained authority. A password textarea is not the default authentication design. This reference captures the user's feedback and the tested implementation response.

## Implement a complete vertical slice

Build the core user journey through the actual frontend, backend, and storage or integration layers it needs. Keep business behavior separate from rendering and expose explicit contracts. Connect visible controls and completion states to real returned data and stored outcomes.

Extend the slice to the agreed scope: input validation, meaningful errors, cancellation/concurrency where relevant, persistence/reload behavior, exports, and permissions appropriate to the product. Use deterministic fixtures for reproducible tests and label simulated behavior. Render untrusted text safely. Avoid decorative controls that imply unimplemented functionality.

Develop a coherent visual direction suited to the product. Inspect usable screens early and refine observed issues. Respect reduced motion, keyboard access, responsive navigation, and legible supporting copy.

Apply [comment-code](../comment-code/SKILL.md) during implementation and before handoff. Explain the intent of non-obvious algorithms, state transitions, trust boundaries, concurrency, units, and compatibility decisions beside the code that implements them. Read the surrounding code and tests before describing a contract. Check comments for accuracy and portability, and run the affected syntax or type checks and behavioral tests after comment edits.

## Verify the actual application

Derive checks from the acceptance criteria and risks rather than copying the example's test matrix wholesale. Test meaningful business outcomes, failure states, boundaries, and persistence. Exercise real HTTP or service traffic when claiming integration; fixture results do not establish a live integration.

If the user supplies an acceptance threshold, declare its scoring rubric and critical gates before running it. Label engineering acceptance separately from human usability measurements; a passing permission-denied test does not establish a successful privileged integration. Recheck access after dependency installation, then arrange an authorized human test when native authentication is necessary.

Start the application through the same entry point users launch. If a dependency or runtime mismatch can leave the UI reachable before its core action fails, exercise that launch path and the core action as one smoke test. Check setup failure before the service opens when recovery is unavailable.

Drive the actual browser through the primary journey and important error paths. Wait for observable completion. Compare rendered state, backend results, stored bytes, and downloaded artifacts where relevant. Test relevant viewport sizes and keyboard interactions. Inspect settled screenshots alongside assertions.

For animated interfaces wired to live state, verify that controls cause real motion or geometry changes. Wait for a rendered state before measuring it. When modifying a regression check, reproduce the defect or inject a narrowly scoped fault in an isolated copy to show the check still rejects it. See [the live-state example](references/live-state-and-browser-qa.md) for fixture isolation, low-resource browser rendering, and local review practice.

When a playable character's costume is simulated as cloth, use its [outfit cloth and close inspection](references/playable-3d.md#outfit-cloth-and-close-inspection) section and [close-camera.mjs](assets/playable-3d/close-camera.mjs) to integrate the update and inspect hems, hair and clipping at character scale. When extending a playable browser 3D app, use [playable 3D regression and delivery](references/playable-3d.md) for a fixed-step simulation, frame-aware input checks, same-origin saves, controller acceptance, frame-by-frame pose continuity, and an isolated production-build smoke test. For UHD rendering, effects readability, gameplay capture, and single-instance UAT, use [cinematic presentation](references/cinematic-presentation.md). For dramatic lightning around the player and in the sky, and for making one mode the main game with another as an opt-in tutorial that preserves each mode's saves, use [electric weather effects and mode start](references/lightning-and-mode-vfx.md) and its runnable [lightning VFX example](assets/lightning-vfx/README.md). For importing specimen variants, staging mixed groves and checking traversal clearance, use [playable vegetation](references/playable-vegetation.md). When movement must start from real-world physics (speed, braking, turning, jumps, climbing and collision), use the [real-world physics baseline](references/real-world-physics.md) and its runnable [locomotion example](assets/locomotion-example/README.md). It covers a measured parameter table, smooth transitions, formula-derived test bounds, sensitivity checks, headless level feasibility and the pitfalls observed.

Use isolated task storage and explicitly declared dependencies. Preserve actual commands, working directories, runtime versions, exit codes, assertions, screenshots, relevant requests/artifacts, and a manifest tying evidence to authored source hashes. Exclude dependency trees, credentials, runtime identities, and private data from reusable resources. Record failures and rerun checks affected by fixes; do not borrow another application's passing results.

## Evidence-linked review

When an interface explains real structures or factual relationships, use [evidence-linked review](references/evidence-linked-review.md). When its metadata reports check, fit and information-only scores, or mixes population and individual evidence, follow its [score-labelling section](references/evidence-linked-review.md#scores-and-class-versus-individual-evidence-in-review-metadata). Carry research and uncertainty into the data contract and inspection UI. Test that selections change the rendered artifact and restore its state, then validate factual claims against independent evidence.

For a local planner that discovers complete model revisions, remembers a valid selection and opens the exact GLB in integrated and standalone review, use [versioned 3D review applications](references/versioned-3d-review-app.md). Preserve pending engineering states in the UI and give retained preview processes an explicit cleanup lifecycle.

## Reference overlay review

When a model is matched to a reference photo, use [reference overlay review](references/reference-overlay-review.md) and its runnable [asset](assets/reference-overlay/README.md): the photo with the model laid over it from the matched camera, opacity, blink, silhouette and mismatch views, landmark pins with pixel errors, and silhouette IoU and fit/holdout landmark scores computed at the reference camera rather than the screen. Include an alignment control, match an independent offline computation and inject a camera fault before trusting the numbers.

## Posable figure and pose export

When someone needs to pose a figure in the browser and use the pose in Blender, use [posable figure and pose export](references/posable-mannequin.md) and its runnable [asset](assets/posable-mannequin/README.md): a Rigify basic-human mannequin with FK dragging and Blender-axis rotation fields, two-bone IK with planted feet, undo, a pose library, a reference PNG, a keyframed clip with motion paths, and `apply_pose.py` for Blender. Convert through world rotation relative to rest, then let Blender replay every export and judge joints, IK, the PNG silhouette and the clip before trusting them.

## Creature locomotion

When a creature must walk procedurally in the browser, including up walls and across ceilings, with planted feet, use [creature locomotion](references/creature-locomotion.md) and its runnable [asset](assets/creature-locomotion/README.md): ray-cast foot targets, analytic two-bone IK, a diagonal gait, a body that turns onto the surface ahead, and a gate that slows the body while a planted foot nears the end of its reach. Keep the simulation in a fixed-step module that Node can run, and judge the rendered node matrices with independent geometry.

## Bodies that dissolve and change shape

When a playable figure must come apart into particles, travel as a swarm and settle into shapes it keeps, use [swarm shape-shift](references/swarm-shapeshift.md) and its runnable [asset](assets/swarm-shapeshift/README.md): one delayed-chase rule, rebuild by height, held shapes, and Node checks for ground contact and planted faults. For a panel or button transition use CSS.

When the pieces are rigid and must obey gravity (stone, crystal, ice), so the figure breaks into rubble, piles up, travels as a rockslide, leaps as a cloud and stacks back up as itself or a held shape, use [rubble shape-shift](references/rigid-rubble-shapeshift.md) and its runnable [asset](assets/rubble-shapeshift/README.md): four chunk states, a mesh cut that shares the physics' jagged edge, throw-to-landing rockslides, bottom-first rebuilds, Node checks with planted faults and a browser check. Its look and brightness are in [crystal look and radiance](../3d-modeling/references/crystal-look-and-radiance.md).

## Print cost and profile A/B

When someone needs to price sliced print jobs or see which slicer settings differ between them, use [print cost and profile A/B](references/print-cost-ab.md) and its runnable [asset](assets/print-cost-ab/README.md). Files are read in the page and never uploaded. Cost covers material plus energy on buffered time, the settings are shown side by side with only the differences, and an infill-study table can be priced with the same numbers. Judge every number shown with an independent reading of the same files, and inject a pricing fault that the checks must catch.

## Model detail and surface review

Use [model-detail review](references/model-detail-review.md) for same-camera browser comparisons of blockout and polished geometry, repeated edits, or visual materials and baked surface detail. Validate the exact generated GLB and the editable parameters together.

## Animated 3D review

Use [animated playback review](references/animated-playback-review.md) when a browser app needs clip selection, scrubbing, transport controls, camera tracking, or animated poses alongside static inspection. Validate rendered geometry and state transitions against the same GLB delivered to the user.

## Robot-description review

For a review that shows a robot description, with frame and collision presets and a joint-exercise clip, use [robot-description-review.md](references/robot-description-review.md). It extends the shared multipart harness with checks that each preset shows exactly its listed nodes, that scrubbing the clip reaches the keyed joint states, and that reassembly returns to the paused pose.

## Code-generated video delivery

Use the shared [Python and Blender video workflow](../3d-modeling/references/code-video.md) when an application generates or serves video. Exercise the actual encoder output through the download and playback path. Verify MIME type, byte ranges, rendered motion, seeking and playback in the target browser. Keep generation and encoding outside the request path when they need a background job, and publish the file after a successful encode. The shared synthetic example supplies an MP4 generator, a reference-preserving remux, a comparison command and a browser smoke harness.

## Interactive footage motion

Use [interactive motion on recorded footage](references/footage-motion-review.md) for independent live pose control, native media timing, protected source pixels, standard controller input, and isolated browser UAT. When verifying a private recording, retain only synthetic examples and de-identified results.

Use the [source-only local editor](references/source-only-footage-editor.md) when a runnable application must regenerate its geometry and media from a caller-supplied recording. It includes precision picking, main-stage zoom, custom-area reshaping, pinned dependencies, and a volatile local session.

Use [inline video Face Swap](references/inline-video-face-swap.md) for explicit destination selection, source video stills, background rendering, and lossless verification through the actual editor. Its [action benchmark](references/inline-video-face-swap.md#benchmark-tracking-through-action) measures placement error, jitter and coverage through fast motion. Its [expression and occlusion benchmarks](references/inline-video-face-swap.md#benchmark-expression-preservation-and-occlusion) score mouth-interior preservation (teeth, tongue, cavity), stuck-out tongue detection, and XSeg-based occlusion handling for hands and objects covering the face.

When a swap fails during inference, a reviewer needs both the original and swapped views, or learned profiles need a portable export, follow [worker recovery, main-view comparison and style export](references/footage-comparison-and-export.md).

For real resizing (not a magnifier effect), soft-tissue physics in playback, hair and feature colour, and a proportional lock in the editor, follow the [source-only editor](references/source-only-footage-editor.md) and keep each browser module matched to its Python export twin with parity tests.

Use the [media intake and export workflow](references/media-intake-and-export.md) for browser-compatible conversion, staged preparation, on-demand 4K recovery, and edited downloads during a session.

For edited footage with cuts, split it first with the editor's `tools/shots.py` (detect, contact sheet, extract); it ignores strobes and LED walls and keeps short montage shots. When the pose tracker loses a body that turns sideways or upside down, preparation retries the frame turned 90, 180 and 270 degrees (`tools/orientation.py`). To recreate a shot from code or build one from variables, the editor's `tools/recreate.py` measures a clip into a variables-only recipe and renders it with Blender; follow the shared [recreate procedure](../3d-modeling/references/recreate-from-clip.md). Details are in the [source-only editor](references/source-only-footage-editor.md#shots-pose-rescue-and-shot-recreation). To extend real footage with a CG continuation at the source's quality, use the editor's `tools/hybrid_edit.py` and the shared [hybrid edit procedure](../3d-modeling/references/hybrid-footage-extension.md).

## Localized still-photo edits

Use the [localized photo face-swap workflow](references/photo-face-swap.md) for a local Python CLI that takes two portraits, produces a lossless composite and mask, and verifies that decoded pixels outside the mask match the target. Validate the exact comparison image in the browser and open a visible window for desktop review.

## Composing live and inspection views

Use [multiview review architecture](references/multiview-review.md) to combine existing interactive scenes under a compact tab shell. Test lazy startup, playback suspension, camera preservation, keyboard navigation and independent load failures.

When related views share assets and can use one renderer, use the [shared-renderer workflow](references/multiview-review.md#shared-renderer-views) to preserve camera and selection state, handle asset retries and test rendered overlays.

## Secondary motion studies

Use the [suspension example](assets/suspension-example/README.md) for a fixed-step companion view that drives named model pivots with documented support input, joints, readouts and reset behavior. Verify the shared GLB download by bytes and the live study by both node transforms and settled frames. See the [capture decision](../3d-modeling/references/registered-assembly-provenance.md).

## Multi-package integration

When several feature packages are built in parallel on an existing application and merged, use [multi-package integration](references/multi-package-integration.md): build a system registry and versioned save envelope first, prove no behaviour change with a fake-clock trace, review for what tests miss (mutations of new tests, differential runs of a rewritten core, cost under load, lifecycle symmetry), and run one combined gate after merging.

For [test changes after review](references/multi-package-integration-gates.md#test-changes-after-review), retain old/new test outcomes, use independent expected values, and require independent review of later test edits before production. Carry the project's [concept-reference and delivered-asset requirements](references/multi-package-integration-gates.md#concept-references-and-delivered-assets) into briefs and verify the packaged asset inventory; exploratory reference use and final sourcing requirements are separate decisions.

## Deliver and iterate

Provide the verified running view or build artifact, a specific starting action, retained runnable source, setup instructions, evidence, and material limitations. For hosted delivery, publish the exact prepared source through the active provider workflow and verify the deployment result. For a requested local running application, retain its preview when supported and document its lifecycle in task evidence.

Assess the delivered result against the original acceptance criteria. Report incomplete integrations or verification honestly. Incorporate feedback into the same objective rather than treating an initial prototype as automatic completion.

## Reproduction resources

[scripts/check_requirements.py](scripts/check_requirements.py) reports missing packages and tools from [requirements.txt](requirements.txt), [requirements-tools.txt](requirements-tools.txt) or an asset's own list, and never installs. Read [worked-example.md](references/worked-example.md) when using the captured application. The complete example includes frontend/backend source, API/format contracts, fixtures, test harnesses, a dependency lockfile, creation and validation helpers, and curated visual evidence. These resources demonstrate one reproducible vertical slice; adapt or replace them for other domains/stacks.

```sh
python3 -B <skill-directory>/scripts/create_app.py --destination <new-app-directory>
```

This helper copies the monitoring worked example into a new task directory without overwriting work. It is not a general-purpose framework generator. From the copied example, its validation runner supports fixture-only browser QA and an explicit authorized live-host mode. Read [dependencies.md](references/dependencies.md) before running those checks.

For other applications, retain an equally complete implementation and validation set suited to their actual architecture. Generalize environment values and keep fresh evidence outside the shared skill.

The optional [storage and JIT example](references/storage-and-jit.md) includes a second complete source tree, portable creation helper, original generic shell input, fixtures, locked QA dependencies, and scan security tests. Use `scripts/create_storage_app.py --destination <new-app-directory>` for that domain; read its copied README before choosing fixture-only or explicitly authorized live validation. Its historical acceptance score is not a guaranteed outcome for another app.

Use `scripts/create_app.py --example activity-town --destination <new-app-directory>` for the [Activity Town example](references/live-state-and-browser-qa.md). It includes a Vite and Three.js frontend, a local Node activity relay, synthetic sessions, and Playwright checks for rendered geometry, navigation, and privacy.

- [multi-package-integration-gates.md](references/multi-package-integration-gates.md) — worktree package loop, combined-gate failure diagnosis, differential testing, review by mutation including a visible-output no-op, whether a gate covers the commit, quota swap from the live model list
- [reference-overlay-review.md](references/reference-overlay-review.md) — photo + matched-camera model overlay with mismatch view, landmark pins and IoU/fit/holdout scores; runnable app, Blender fixture with an alignment control, 39 browser checks and a field-of-view fault in [assets/reference-overlay](assets/reference-overlay/README.md)
- [posable-mannequin.md](references/posable-mannequin.md) — browser posing (FK, two-bone IK, planted feet, library, PNG, clip with motion paths) on Rigify's basic-human metarig, poses in Blender's own numbers; runnable app, `apply_pose.py`, 72 browser + Blender checks and a rest-rotation fault in [assets/posable-mannequin](assets/posable-mannequin/README.md)
