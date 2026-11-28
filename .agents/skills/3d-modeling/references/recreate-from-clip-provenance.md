# Capture record: recreate a shot from a clip or from scratch

## Routing decision

The user explicitly asked to update three existing skills (3d-modeling, full-stack-app-creation, tinkering). The weighted comparison below was scored against the incoming workflow *before* this update. All three fall under the 75 % threshold, which would normally route to a new skill; the explicit user direction takes precedence and is recorded here instead of adjusting scores. To keep scope compatible, each skill received only the part that fits its existing purpose.

Factors in order: outcome (25), invocation and inputs (15), procedure (35), resources (15), validation (10).

| Skill | Factors | Score | Evidence | Destination of new material |
|---|---|---:|---|---|
| 3d-modeling | .5, .5, .25, .5, .5 | 41.25 % | Had code-generated Blender video and footage motion retargeting; no clip-to-recipe measurement, camera solve, fisheye geometry, measured colours or round trip. | Procedure: [recreate-from-clip.md](recreate-from-clip.md); entry in SKILL.md "Code-generated video". |
| full-stack-app-creation | .5, .5, .25, .75, .5 | 45 % | Owns the bundled footage editor (pose, recording style, prepare); no shot splitting, pose rescue, recipe or renderer. | Engine source and tests in `assets/footage-editor/`; editor reference and capture inventory updated. |
| tinkering | 0, .25, .25, 0, 0 | 12.5 % | Hardware evaluation and device inspection, nothing on cameras or render hardware. | Small reference on the filming rig and render-hardware checks only. |

Unchanged for callers: every existing editor feature, CLI and test; recording-style behaviour is unchanged unless `color=False` / `--keep-colors` is passed; pose preparation is unchanged for clips the upright tracker already follows.

## Resource disposition

| Resource | Disposition |
|---|---|
| `tools/shots.py`, `orientation.py`, `recipe.py`, `recreate.py`, `blender_scene.py`; edits to `prepare.py` (rescue) and `recording_style.py` (`color` option) | Bundled as source in the editor asset. |
| `tests/test_shots.py`, `test_orientation.py`, `test_recreate.py` | Bundled; synthetic data only. |
| `tests/recreate_roundtrip.py` | Bundled; synthetic recipe with its own camera values; needs Blender and the pose model. |
| Blender 4.5 LTS, GPU drivers, MediaPipe pose model, SqueezeNet style model | External prerequisites; models are fetched and checksum-verified by the editor's declared table. |
| The third-party test clip, its cut list, frames, pose data, learned style, recipe, renders, side-by-sides | Excluded. Worked in tmpfs and deleted; only outcome numbers below are kept. |
| The dimensioned scene sketch generator | Not bundled (built from the third-party shot's measurements). The sketch layout convention is described in the procedure. |

Generalized: file paths, model locations, Blender executable, tmpfs location (falls back to the system temp directory), camera and performer values (parameters), GPU type.

## Feedback → response → observed outcome → limit

- "Render once, then recreate any video identically in Python without rendering again" → explained that new frames still need rendering; made rendering cheap (persistent data + GPU denoise) and repeatable from a recipe → ~0.3 s per half-scale frame; re-renders within one level on <1 % of pixels → not bit-identical; each new shot is still a render.
- "Don't retain anything from commercial footage; abstract it into variables" → variables-only recipe that refuses source fields; transient tmpfs processing; neutral defaults → validator tests; a mistake where defaults had been seeded from the test shot was caught and replaced → a close recreation of a specific shot is still a copy of it.
- "Neutral skill; I will upload videos of myself" → recording protocol (measured camera height, standing start, known lens) and `new` for from-scratch shots → pinned round trip within ~8 % → mannequin body and empty scenery limit realism.
- "Sketch also" → dimensioned sketch with measured, assumed (≈) and unknown (?) values and open questions before modelling.
- "Is that clip entirely from Python?" → clarified: Python measures, writes the recipe and drives Blender's Cycles renderer; no source pixels are copied; only numbers guide a recreation.

## Historical results (examples, not current passes)

Synthetic round trip (110° fisheye, 0.5 m, 8°, 3 m, 6× slow motion): 7/7 checks passed — repeatability 0.7 % of pixels within one level, tracking 95–98 %, camera-height pin pitch 7.6° / distance 3.06 m, horizon pin height 0.47 m / distance 3.05 m, opens-mid-move height 0.53 m / distance 2.88 m, slow motion 6.3×.

Third-party test shot (low static fisheye, performer flipping, horizon pinned; outcomes only):

| Pass | Pose error (frame heights) | Look match | Colour group | Note |
|---|---|---|---|---|
| Full colour transfer | 0.061 | 82.8 | 96.1 | performer and sky repainted navy |
| Measured colours kept | 0.025 | 68.1 | 37.4 | ground tinted blue |
| + white balance from ground | 0.027 | 72.5 | 53.4 | sky turned grey |
| + sky pre-compensated | 0.027 | 73.6 | 62.5 | remaining gap: scenery and body |

The colour-group score compares whole-frame statistics, so it stays low while the recreation lacks the reference's scenery.
