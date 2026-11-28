# Extend a real shot with a CG continuation (hybrid edit)

Use this when real footage of a move is cut off and the user wants the same shot, at the same resolution and quality, to show more of it: finish the move, or repeat it (for example two backflips instead of one). Real frames stay real; only the missing part is CG, composited into the real plate with the real camera motion. The runnable tool is the bundled footage editor's `tools/hybrid_edit.py` ([editor](../../full-stack-app-creation/assets/footage-editor/)); it builds on `tools/recreate.py` and `tools/blender_scene.py` from [recreate a shot](recreate-from-clip.md).

## Decide first

- **Missing pixels cannot be recovered.** If the cut happens mid-move, the rest of the move (and any view of the performer the camera never saw) has to be generated. State the options before building: (A) hybrid edit with a CG performer (this page), (B) a pose-guided AI video model for the performer (heavy install, lower resolution, uncertain identity), (C) film the move. For the user's own work, (C) is the only route to full quality.
- **Editing a real person into a stunt they did not do is manipulated footage.** Fine for local learning; do not distribute it as genuine. For third-party footage, keep the derived data in tmpfs.

## Procedure

`hybrid_edit.py run SHOT.mp4 WORK OUT.mp4 --model <pose.task> --height H --fov F --lens L (--horizon-y PX | --camera-height M) [--repeat] [--config cfg.json]` runs every stage and prints per-stage seconds; `hybrid_edit.py <stage> ...` reruns one stage from cached outputs. Put WORK on tmpfs (several GB for a 6 s 1080p shot).

1. **Single shot.** Split edited footage with `shots.py` first.
2. **Measure** the static first-pass camera, lens and colours (`recreate.measure`). Pin it (horizon row or camera height).
3. **Masks:** pose-model segmentation per frame, soft (for cut-outs) and dilated (for removal).
4. **Plate:** masked temporal median, the always-covered hole and any baked-in shadow inpainted. Used only as a last-resort fill.
5. **Clean frames:** detect the performer's shadow as floor pixels darker than *their own usual brightness* (80th percentile over the shot), not darker than the plate — joints and stains are dark in every frame. Then remove performer + shadow from every frame by **flow-guided fill**: dense flow (DIS, half resolution) from the frame to donor frames at growing time offsets, with the flow inside the holes inpainted from the surrounding background motion, donors warped onto the frame, pixels taken where the warped donor is uncovered.
6. **Match-move:** do not assume a static camera — check by tracking. Track floor features (forward–backward LK), place them on the ground plane with the current camera, solve each frame with RANSAC PnP in the lens-undistorted plane, refine, and re-seed features as they leave. Sub-pixel RMS is achievable.
7. **Performer track:** place the pose model's 3D body (scaled to the performer's height) in each frame's camera so its landmarks reproject (depth from apparent size), then fit flight physics from takeoff: constant horizontal velocity, height parabola with g = 9.81 m/s² (gives the slow-motion factor). **Sun:** from the body centroid through the real shadow's centroid on the ground; **shadow darkness:** median ratio of shadowed to clean floor.
8. **Segments:** continue from the real state at the last frame (position, velocity, spin rate, pose): blend the real pose into the generated move over the first third of the fall, finish the rotation with a Hermite curve that starts at the measured spin rate, land by gravity, absorb. With `--repeat`, settle into the real takeoff pose at the landing spot, replay the real takeoff there (C), and finish it again (D). Performer facing (yaw) comes from the hip axis in the opening frames. Background index for CG segments: eased stop-and-glide-back over the real frames; camera pose interpolated (position lerp, rotation slerp).
9. **Render:** Blender `layer: performer` mode (transparent film, ground as shadow catcher) with the per-frame `camera.track`, measured colours and sun.
10. **Composite:** CG over the flow-interpolated clean background, white balance from a full preview's ground strip vs the measured ground colour, shadow alpha scaled to the measured darkness, slight softening and grain on the performer. Replayed real cut-outs (C): soft segmentation gated by the difference from the clean frame (so no background fragments travel), moved with an affine that includes the depth scale change; the shadow moves separately as a darkening ratio anchored at its ground point. Encode H.264 at a quality at or above the source (CRF 14 was ~3× the source bitrate).

## Checks that caught real failures

- Contact sheet across every seam after each pass. It caught: a CG body placed at the camera (landmarks stored with the root subtracted twice), a CG body 1.4× too large (fixed-depth assumption while a backflip travels backward), background fragments in cut-outs (a 61 px-dilated removal mask reused as a cut-out matte), a hand-set floor window that included the crowd's feet.
- Shadow removal: inspect full-resolution floor crops, original vs clean. Thumbnails hide shadow tips; an opening filter of 5 px removes thin limb shadows.
- Static-camera check: track a few features from frame 0 to the last frame before trusting any plate or median.
- Reproject the 3D performer track onto the real frames at the seam; hips within ~15 px; extremities differed 35–40 px because the pose model's 3D shape does not match its own 2D points exactly.

## Limits

- The CG performer is a mannequin; the real→CG switch is visible at each seam. Option B or a skinned human mesh are the next steps.
- No real frames exist beyond the cut, so the camera appears to stop and ease back during CG segments.
- Finishing a rotation the real shot never shows needs an assumed tuck (spin speeds up); plausible, not observed.

## Validation

`tests/test_hybrid_edit.py` renders a synthetic textured floor through a known moving fisheye camera and checks the match-move recovers position within 3 cm and rotation within 0.5°. A full run on a real shot is the end-to-end check; review `seams.jpg` and a contact sheet, and keep run evidence outside the skill. See the [capture record](hybrid-footage-extension-provenance.md) for routing, feedback and historical timings.
