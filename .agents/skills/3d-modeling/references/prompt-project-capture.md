# Capture decision for prompt replay and soft-surface fitting

The requested destination was the existing modeling skill. The comparison uses the [skill-add rubric](../../skill-add/references/skill-comparison.md) and pre-extension coverage. Factors below follow outcome, inputs, procedure, reproduction resources and validation, weighted 25, 15, 35, 15 and 10.

| Candidate | Factors | Score | Evidence for the decision |
|---|---|---:|---|
| 3d-modeling | 1, 1, .75, .75, .5 | 82.5% | Already owns new and revised reference models, versioned exports, fitted landmarks, rigged review and a replay manifest. The existing verifier checked size and metrics in place. It lacked prompt-linked input staging and same-mesh crossing checks through rebound. Extend this compatible target. |
| product-refinement | .5, .5, .5, .25, .5 | 46.25% | Its [procedure and decision record](../../product-refinement/SKILL.md) cover baseline selection, visible change and isolated regressions. Geometry authorship, the Blender exporter and the build manifest belong to the host modeling workflow. |

## Feedback and evidence

| Historical feedback, paraphrased | Procedure captured | Observation and limit |
|---|---|---|
| Start from the chosen version and retain its hair. | Bind the base by hash and compare named mesh arrays and materials separately from the edited surface. | The original character hair passed the array and material comparison. Other aspects of character identity need their own checks. |
| Make the round underside cover part of the attachment and smooth the side. | Measure signed return, view-dependent coverage and lateral edge bend. Show the same pose and cameras in both versions. | In the originating run, front coverage rose from about 15% to 73%. This describes the sampled arc and pose. |
| Preserve generous secondary motion while smoothing the junction. | Compare springs enabled and locked, inspect truncated weights, and test subframes at rebound. | The originating run measured about 37 mm peak motion in the soft chest region alone and zero crossings in 24 sampled pose combinations. Sampled testing leaves intermediate poses unmeasured. |
| Recreate projects from a prompt in a new session. | Keep the resolved brief, base inputs, editable parameters, build command and expected outputs together. | A clean replay reproduced the historical GLB digest. A synthetic change to the brief produced a new measured width. Exact identity depends on the recorded baseline and tools. |

## Resource disposition

| Source resource | Portable treatment and prerequisites |
|---|---|
| Brief, trace rows, camera fit, prior geometry and lower profile | The originating project retains its prompt, version-specific numeric data, baseline GLBs and dependency manifest. The shared example contains original synthetic prose, parameters and a Blender generator. Exact subject geometry requires the project inputs. |
| Mesh edits, UV seams, rig and skin weights, motion clips and collision tests | The project retains its authored generators, asset reader, weights, clip data and Blender import/check scripts. The [fitting procedure](soft-surface-fit.md), [synthetic model](../assets/fold-study/build.py) and [pose checker](../scripts/check_surface_poses.py) generalize the method and the geometric checks. |
| Editable scene, GLB, fixed-camera renders, contact sheets and reports | Regenerate the scene, model, renders and measured reports with the project entrypoint. Original reference contact sheets and stills stay with the project or caller. Raw footage and source likeness are excluded from the shared example. |
| Local browser review, libraries, smoke driver and dependencies | The character replay stages its review files and retains the library license. The existing [review template](../assets/interactive-review-viewer/README.md) serves other projects. The application, Playwright runtime, browser evidence and tool pins remain with their respective projects. |
| Verification, fixtures and logs | The [verifier](../scripts/verify_reproduction.py), [example manifest](../assets/fold-study/reproduce.json) and [tests](../tests/test_prompt_replay.py) are portable. The real project hashes its inputs and runtime export. Fresh reports, failures, screenshots and installed dependencies remain in external test storage. |

The capture generalizes filesystem paths, project and version identities, mesh and clip names, dimensions, camera settings, ports, timing, tolerances and hashes. Values in the synthetic recipe belong only to its stated test model. The synthetic path needs Python and Blender on PATH. Numerical character reconstruction additionally needs the pinned scientific Python dependencies and archived project inputs. A renewed judgment against the original images also requires those images.
