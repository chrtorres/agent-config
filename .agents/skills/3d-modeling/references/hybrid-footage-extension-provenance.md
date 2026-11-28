# Capture record: hybrid edit (extend real footage with a CG continuation)

## Routing

The user asked to update 3d-modeling, full-stack-app-creation and tinkering with the workflow. Scored against the incoming workflow before this update (outcome 25, invocation 15, procedure 35, resources 15, validation 10):

| Skill | Factors | Score | Evidence | Destination |
|---|---|---:|---|---|
| 3d-modeling | .5, .5, .25, .5, .25 | 38.75 % | Had recreate-from-clip (recipe, Blender render, look) and source-preserving footage edits; no performer removal, match-move, shadow-catcher layer or real/CG compositing. | Procedure [hybrid-footage-extension.md](hybrid-footage-extension.md); entry under "Code-generated video". |
| full-stack-app-creation | .25, .5, .25, .75, .25 | 35 % | Owns the bundled editor (pose, masks, recreate, Blender scene). | `tools/hybrid_edit.py`, Blender `camera.track` and layer mode, `tests/test_hybrid_edit.py` in the editor asset; editor reference item 5. |
| tinkering | 0, .25, .25, 0, 0 | 12.5 % | Render-hardware checks only. | tmpfs/memory budget and timing-baseline note in the filming-rig reference. |

All below 75 %; the explicit user direction to extend these three takes precedence and is recorded here. Unchanged for callers: every existing editor tool and CLI; `blender_scene.py` behaves as before without `camera.track` or `layer`.

## Resource disposition

| Resource | Disposition |
|---|---|
| `tools/hybrid_edit.py` (stages measure → composite), `blender_scene.py` track/layer modes | Bundled source in the editor asset. Shot-specific values from the originating run (floor rows, shadow window, performer yaw, takeoff frame) are config keys or detected; defaults are fractions of the frame. |
| `tests/test_hybrid_edit.py` | Bundled; synthetic floor texture and camera path. |
| Blender 4.5, MediaPipe pose model, GPU | External prerequisites. |
| The originating third-party shot and everything derived from it (masks, clean frames, camera track, CG layers, composite) | Excluded; worked in tmpfs. Outcome numbers only below. |

Generalized: file paths, work directory, model paths, Blender executable, camera/lens values, performer height and yaw, floor rows.

## Feedback → response → outcome → limit

- "Modify the real footage so it has two backflips at the same quality, not a CG remake" → stated that the unseen half of each flip has to be generated; offered hybrid / AI-video / film-it; built the hybrid → real frames untouched, real takeoff replayed, CG only for the missing halves; 1920×1080 at 29.97 fps, encoded at ~3× the source bitrate → the CG performer and the seams remain visible.
- "Try A while checking what fits for B" → hybrid built; B assessed (Wan2GP + Wan 2.1 VACE 1.3B, 6 GB minimum, ~480p; MimicMotion as fallback) → not installed without approval.
- "45 min is a bit long; cut it down to ~5 min" → per-stage timings are printed by `hybrid_edit.py run`; speed work tracked in the project HANDOFF.

## Historical results (examples, not current passes)

Originating 177-frame 1080p shot: match-move RMS 0.73 px median (0.83 max); camera moved 0.85 m right, 0.73 m forward; slow motion 8.8×; sun 75° elevation from camera-right; shadow ratio 0.54; output 881 frames. First-pass wall time about 45 minutes, dominated by the flow-guided fill (~25 min) and Blender layers (~15 min).
