# Reference overlay review: score a model against its photo in the browser

Use this when a Blender model is being matched to a reference photo and the reviewer needs to see where it is wrong, not only a number: the photo with the model laid over it from the matched camera, a mismatch view, landmark pins with pixel errors, and scores that match an independent offline computation. It is the interactive companion to 3d-modeling's [appearance-fidelity scoring](../../3d-modeling/references/appearance-fidelity-scoring.md) and [photo-based refinement](../../3d-modeling/references/photo-based-refinement.md), and follows the fit/check labelling in [evidence-linked review](evidence-linked-review.md#scores-and-class-versus-individual-evidence-in-review-metadata). The runnable app, fixture and checks are in [assets/reference-overlay](../assets/reference-overlay/README.md).

## Inputs (the review contract)

`review.json`, schema `reference-overlay/1`, beside the files it names:

- `reference`: `image` (PNG), `width`, `height`, optional `mask` (PNG of the same size, white = subject). Without a mask the IoU shows "n/a".
- `camera`: the matched camera in glTF axes (Y-up): `position`, `quaternion_xyzw`, `yfov_deg`, optional `near`/`far`. From Blender: left-multiply the camera's world matrix by a −90° rotation about X; both cameras look down local −Z, so nothing else changes. Use the vertical field of view for the image's aspect (sensor fit decides which sensor side the lens maps to).
- `landmarks`: `name`, `x`, `y` in photo pixels from the top-left, `role` `fit` (used to place the model) or `holdout` (kept back as a check). At least one holdout is required.
- `models`: `label`, `glb`, optional `note`; `default_model`. Each GLB carries one empty per landmark named `lm_<name>`. Missing nodes are listed, not guessed.

Build and validate a folder with `tools/build_review.py`; run `tools/validate_review.py` on any hand-edited review.

## What the app guarantees

- **Scores never depend on the screen.** IoU renders the model's hard mask off-screen at the photo's resolution from the locked reference camera (no MSAA) and compares it with the reference mask; landmarks project with the same camera into photo pixels. Orbiting, window size and device pixel ratio cannot change them.
- **Registration.** The stage keeps the photo's aspect; the photo, the WebGL canvas, the mismatch canvas and the SVG pins share one box, and pins use the photo's pixel grid as their viewBox, with strokes scaled so they read the same at any size.
- **Views.** Opacity (slider, `[` `]`), Shaded / Silhouette (`S`) / Mismatch (`D`: red = photo only, blue = model only), Blink (`B`; under reduced motion it becomes a manual swap), Landmarks (`P`), Lock/Free view (`L`; free view dims the photo, hides pins and warns that the overlay is not aligned; relock restores the matched view exactly). Versions by list or `1`–`9`.
- **Labels.** IoU and holdout mean are **check** scores; the fit mean is labelled **fit** and the panel says it is not independent.
- **Export.** JSON with model label, GLB path and SHA-256 of the bytes actually loaded, camera, IoU, fit/holdout means, worst landmark, per-landmark positions and residuals, and the score labels.
- **Failure states.** Bad schema, wrong image size, missing GLB: an error message, not a blank page. A version that fails to load keeps the last good model and says so. The latest version request wins.
- Last version, opacity and view mode persist per review title and are validated against the model list on reload.

## Prove it before trusting it

1. Include the model the photo was made from (or the approved version) as an **alignment control**. It must score IoU near 1 and sub-pixel landmarks; if not, the camera, field of view, aspect or axis conversion is wrong and every other number is meaningless.
2. Compute the expected scores by a second path (the fixture does it in Blender with NumPy) and require the browser to match within a stated tolerance (here 0.01 IoU and 1 px).
3. Inject a fault: a 2 % wrong field of view must make the control fail (observed IoU 0.94, 7 px).
4. Drive the real browser: controls change the drawn pixels, orbiting leaves scores unchanged, relock is pixel-identical, the export hash equals the served file, reload persistence, narrow layout registration, reduced motion, and both error paths. `tests/check_overlay_app.py` does all of this; `reproduce.sh` runs fixture, review, checks and the fault.

## Using it on a real project

Make the mask by rendering or tracing the subject in the photo, place landmarks on the photo (mark which ones you will fit to), and take the camera from the measured camera recipe or registration step in 3d-modeling. Export each Blender version with `lm_<name>` empties at the same features. A high IoU with a poor holdout mean means the outline is right but features are misplaced; the reverse often means a pose or proportion error. These scores measure agreement with one photo from one camera; they do not prove accuracy from other views. Keep private photos in the project, never in the shared skill.

## Capture record

Captured 2026-12-09 from a learning track item: a browser review for realism work that had scores only as images. Built and verified in a lab folder first, then recorded here at the user's direction.

**Comparison** (skill-add rubric; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| full-stack-app-creation | Versioned 3D review, same-camera model-detail comparison, evidence-linked score labels and browser QA exist; no photo overlay, matched-camera scoring, landmark pins or mismatch view. | 0.5, 0.5, 0.5, 0.25, 0.5 | 46.25% | Extend by the user's explicit direction; kept as one reference plus a self-contained asset. |
| 3d-modeling | `appearance-fidelity-scoring.md`, `score_appearance.py`, `register_exemplar_overlay.py`, `compare_landmarks.py` score images offline; no interactive overlay. | 0.5, 0.5, 0.5, 0.5, 0.5 | 50% | Not chosen; linked as the offline counterpart. |

Both are below 75%, which would normally mean a separate skill; the user named full-stack-app-creation as the destination.

**Resource disposition.** Bundled: app source, vendored three.js r187 subset with its licence, standard-library tools, the Blender fixture generator, contract tests, browser checks, `reproduce.sh` and the exact Python versions used by the browser checks. Regenerated: fixture images, GLBs, review folders, screenshots, results. Not bundled: lab evidence, browser profiles, any real photo.

**Feedback.** Paraphrase: "start with full-stack-app-creation; record methods only once verified against the completed work." Response: 39/39 browser checks and 11 contract tests passed in the lab, the fault run failed as intended, then the same files were copied here and re-run from an isolated copy of the skill. Limit: verified on a synthetic subject only; no real photo has been scored yet.
