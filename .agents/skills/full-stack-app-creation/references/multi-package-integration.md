# Multi-package integration of an existing app

Use when several independent feature packages (rendering, characters, missions, combat, world) are built in parallel on one application and merged. Extends [implement a complete vertical slice](../SKILL.md) and the verification guidance. Values below are placeholders.

## 1. Build seams before parallel work

- **A system registry.** Each feature registers `init`, `load`, `fixedStep`, `frame`, `save`, `dispose` from its own file. Frame order is an explicit table of unique slots; a duplicate name or slot throws at startup. Registration order reproduces the old construction order (it fixes scene-graph and listener order). A save hook that throws counts as a failed save and the remaining hooks still run.
- **A versioned save envelope.** `defineSave({ key, version, legacyKeys, migrations, validate })`. Never rename, reshape or delete an existing key. A schema bump writes a **new key** and lists the old one in `legacyKeys`, read only while the new key is empty and never rewritten, so an older build still reads its own last save. Keep an inventory of every storage key in one list with a test that fails when a key appears in source but not in the list. A newer-version save must not be overwritten by an older writer, and an unreadable existing value must make such a save fail, not succeed.
- **A performance probe** readable by browser suites (frame interval, draw calls, triangles summed over every render pass, estimated texture memory) and a budget table by area and graphics tier in the project docs. Triangles and draw calls are hard numbers; frame time measured headless is indicative only.
- Prove "no behaviour change" for the refactor with a **fake-clock trace**: pause the browser clock, seed randomness, step fixed frames with scripted keyboard and simulated pad input, record state, camera and storage bytes each frame, and compare byte for byte across the old build twice (to prove determinism) and the new build.

## 2. One worktree and branch per package

Create each package's worktree from the integration branch with dependencies symlinked. Packages report to an evidence folder outside the repository. Existing tests stay untouched unless a brief authorizes a named edit; list every edited existing test in review.

## 3. Review for what tests miss

- **Mutation checks of new tests.** Break the logic a test claims to guard; every surviving mutant is a finding. Revision briefs require applying the mutation, seeing a failure, and reverting, with logs.
- **Differential runs for refactors of a deterministic core.** Drive the old and new core with the same thousands of seeded inputs with new mechanics off and compare full state each step; also run a deliberate mutant to prove the driver can fail.
- **Cost under load, not at rest.** Measure a worst case in motion (sprint through the busiest encounter with the heaviest content in view), not only a still pose.
- **Lifecycle symmetry.** Anything that captures input, pauses a clock or takes a slot (a modal menu, an attack token) needs a test that releasing, disposing and restarting restore it.
- **Data the engine rejects.** Validate mission or content data at load, including every action type, and test that the runtime implements every accepted action.

## 4. Combined gate after merging

Run one full gate on the merged integration branch after merging several packages. Each package's own gate passing does not cover interactions:

- A transparent fixed-position container wider than its visible content covered buttons that a new neighbouring button had pushed under it, so clicks timed out. Give containers `pointer-events: none` and re-enable it only on their visible children; the failing browser case is the regression test.
- A pixel-luminance probe added by one package failed once other content changed the scene. Investigate by building the package alone and the merged branch the same way and comparing what sits under the probe; fix the root cause or make the probe robust while still failing for the defect it guards; never loosen the threshold.
- Software-rendered browsers time out on heavy suites even on untouched code; use the GPU form of the gate on the target machine and keep both results.
- A gate that stops at its first failing stage leaves later stages unrun; do not call them cleared.

## 5. Honest labels

Reports and the project's acceptance matrix separate: simulated controller input, physical hardware checks, visual review, untested behaviour, and agent-reported versus reviewer-rerun figures. Passing tests do not establish a visual target; say what could only be judged by eye. Keep the user's preview address stable so saves persist, and test on other ports.

## Capture record

- **Comparison:** the user directed that this skill be updated; extension was chosen, with no duplication score recorded. Existing sections cover architecture, slices and verification for a new app; this reference adds the multi-package, existing-app integration pattern.
- **User feedback preserved (paraphrased):** keep controller, third-person camera, saves and combat intact through every change; keep existing saves loading; do not declare the visual target met from passing tests.
- **Observed results as examples, not current passes:** a registry-and-envelope refactor matched a recorded gameplay trace byte for byte; an independent review found real defects in each of four packages, mostly tests that survived mutations plus lifecycle and ordering bugs; two combined gates caught interactions no package gate showed.
- **Generalized categories:** repository, branch, key, file and package names, ports and counts.
- **Limits:** physical controller input and real-browser frame rates were never measured in these runs.
