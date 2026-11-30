# Recreate a modeling project from a prompt

**Existing project.** Resolve the project and revision named in the prompt. Search the authorized workspace for project-root `reproduce.json` files and read their project, version, brief and approval fields. If two revisions fit, use the one the user selected or the handoff identifies. Read the pinned brief and build entrypoint. Run the verifier below against the selected project and a new destination. Return the regenerated deliverables and the checks on that copy. A requester can say “Use 3d-modeling to recreate <project> <version> in a fresh directory and open its review.”

**New concept or variation.** Start with the user's words. Capture the requested deliverables and the few decisions that would change the result if another artist guessed differently. Choose a construction appropriate to the prompt and implement it in a parameterized Blender generator. For a variation, start a sibling version and change the requested parameters and corresponding acceptance checks. Keep the earlier recipe available. Use the [synthetic cushion prompt](../assets/fold-study/PROMPT.md) and [generator](../assets/fold-study/build.py) as a small example of dimensions in a brief driving actual mesh coordinates.

## Package a self-contained brief

| Record in the project | Detail needed for another session |
|---|---|
| Prompt and decisions | Requested form, source version, features to preserve, chosen construction, units and editable parameters. Keep inferred dimensions, hidden surfaces and artistic decisions identifiable. |
| References and coordinates | Identify the still or video frame and its role. Save the reusable trace, stable scale landmark, crop, camera estimate, and an independent checking view if available. Keep necessary source assets available according to their terms. |
| Input closure | Include the actual base mesh, rig, textures, profiles, generator, imported helpers, review application and required local libraries or dependency locks. Classify any prebuilt baseline as an input, with its origin and hash. |
| Deliverables | Name the editable scene, runtime export, review, comparison views and relevant numeric reports. Pin deterministic outputs by hash and use measured tolerances for outputs with variable metadata or rendering. |
| Verification and status | Record the camera, pose, shape-key state, metric definitions, acceptance bounds, tool versions and actual review status. Trace-based fit and independent verification carry different evidentiary weight. |

For `--fresh`, set `brief` to a relative file listed in `inputs`. Each input has a normalized project-relative `path` and a `sha256` digest. List generated files separately under `artifacts`, with optional `sha256` and a minimum size. Use `version` and `review_state` for a review candidate. The existing `approved_version` field continues to work. Use the [complete example manifest](../assets/fold-study/reproduce.json) and the [entrypoint and metric specification](reproducible-project-build.md).

```sh
python3 "<skill-dir>/scripts/verify_reproduction.py" "<project-dir>" --fresh "<new-directory>"
```

Install the recipe's recorded tools first. The verifier uses Python 3.9+ for fresh replay. It checks input digests, stages the declared files, runs the trusted project entrypoint and checks its exit status, generated artifacts and metrics. This creates an input-only starting directory on the current host. A clean runtime or offline deployment requires a separate dependency test. Serve the rebuilt review from that directory and test its download, controls and baseline switch. Keep generated evidence with the run. Where an exact input is unavailable, identify it by role and expected hash. Fresh interpretation of the prompt is still possible when the user accepts a new reconstruction.

## Try a project that needs no source images

Use the command above with `<skill-dir>/assets/fold-study` as the project directory. Blender 4.5 LTS on PATH supplies the generator, rendering and GLB reimport. Open `output/study.blend` and adjust **Lower return**, or inspect `output/underside.png`. The tool measures width, projection, rim movement, overhang and visibility on the reimported export. To adapt the example, copy the three input/manifest files, edit the prose and JSON dimensions in the prompt, set the new metric expectations, and recompute the changed input digest. The [behavioral test](../tests/test_prompt_replay.py) demonstrates an independently measured width change.

[Capture decision, feedback and resource inventory](prompt-project-capture.md)
