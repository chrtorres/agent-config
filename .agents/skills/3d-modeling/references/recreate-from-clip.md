# Recreate a shot from a clip, or create one from scratch

Use this when the user wants a shot rebuilt from code: either "watch this clip and recreate it" or "make a shot like this from variables". The runnable engine is the bundled footage editor's `tools/recreate.py` with `tools/recipe.py`, `tools/blender_scene.py`, `tools/shots.py` and `tools/orientation.py` ([editor](../../full-stack-app-creation/assets/footage-editor/), README section "Recreate a shot"). Blender (tested with 4.5 LTS) and the editor's pinned Python environment are external prerequisites; the MediaPipe pose model is a checksummed public download declared in the editor's `run.py`.

## What the skill keeps and what it does not

The reusable result is the **method and the code**, not the footage. A recipe holds variables only (frame format, camera, performer height and colours, a per-frame body track, slow-motion factor, sun, sky, ground, blocks, optional recorded look). `recipe.validate` refuses source, file, path, URL, title, time-code, frame, image and hash fields at any depth, so a recipe cannot point back at its clip.

- The user's **own** recordings: keep recipes, renders and scores as project evidence under `creations/<project>/version-###/`.
- **Third-party** footage used only to test the skill: work in a tmpfs directory, keep outcome numbers only (scores, check results), delete the clip copy, recipe, renders and comparison images afterwards. Never seed defaults, presets or examples with values measured from it.
- A close recreation of a specific third-party shot is still a copy of that shot even when no data is kept; say so when the request is to recreate commercial footage, and steer kept work to the user's own clips or from-scratch recipes.

## Procedure

1. **Split edited footage first.** `shots.py detect` → `sheet` → `extract` a single continuous shot. Every later step assumes one camera.
2. **Sketch before building a new scene** when the project follows sketch-first: frame landmarks, camera side view, plan view, timing strip, and open questions; unknown values drawn as `?`, assumed ones as `≈` with the assumption stated.
3. **Pin the camera.** One view cannot separate camera height from pitch at a few metres. Ask for the tape-measured lens height (`--camera-height`) or the horizon row at the frame centre (`--horizon-y`). Without either, `measure` labels the camera ROUGH; treat it as unknown. Give the performer's height (`--height`) and the lens (`--lens`, `--fov`): phone main camera ≈ rectilinear 65–70°, action camera ≈ equidistant fisheye 110–120° across the width.
4. **Measure.** `recreate.py measure clip.mp4 recipe.json --model <pose.task> --height H --camera-height C [--look --style-model <style.onnx>]`. It reads pose per frame (with the turned-frame rescue), clothing/skin/hair/sky/ground colours from landmark patches, the camera (mean of a standing-proportion fit and a placement of the pose model's 3D body, with their disagreement and a 1-sigma uncertainty in the report), and the slow-motion factor from the airborne root's parabola against gravity. Read the report, not just the camera numbers.
5. **Or create from scratch.** `recreate.py new recipe.json --move backflip [--count N] --rise R --slow-motion S --camera-height C --pitch P --distance D [--fov --lens --look profile.json]`. Defaults are neutral (chest-height camera, 70° lens, real time). `--count` chains moves (land, rebound, next crouch). To restage a measured shot with new motion, keep the measured recipe's camera, colours, light, look and slow-motion factor and replace `performer.motion` with a generated track offset to the measured performer spot (`camera.distance_m`, `camera.offset_m`); take the rise from the measured root's peak above standing hip height.
6. **Render.** `recreate.py render recipe.json out.mp4 --scale 0.5 --samples 24` (GPU via OptiX/CUDA when present, `--cpu` otherwise). Start at half or quarter scale and a short `--frames` run; inspect a contact sheet before the full render.
7. **Score.** `recreate.py score reference.mp4 out.mp4 --model <pose.task> [--style-model <style.onnx>]` gives the pose path error in frame heights and the recorded-look match by group. Show a side-by-side of matching frames to the user; for third-party references build it in tmpfs and delete it.
8. **Iterate on the largest visible gap,** one change per pass, re-scoring each time. Record each pass's numbers so regressions are visible.

## Render details that matter

- **Fisheye geometry:** Cycles' plain equidistant mode blacks out everything past fov/2 and, with a default sensor, squashes the circle into an ellipse. Use `FISHEYE_LENS_POLYNOMIAL` with `k1 = -(fov/2)/(sensor_width/2)` (radians per mm), all other coefficients 0, `fisheye_fov` ≈ 359°, and `sensor_height = sensor_width × height/width`. Check by rendering emissive markers at known points against the projection math (half-pixel agreement was observed).
- **Speed:** `render.use_persistent_data = True` and the OptiX denoiser on an OptiX GPU took a 20-frame quarter-scale test from 23 s to 1.8 s; a full 435-frame half-scale clip took about 2 minutes on a mid-range RTX card.
- **Measured colours:** render with the `Standard` view transform, derive exposure and white balance as per-channel linear gains that bring the rendered ground strip to the measured ground colour (from a one-frame preview), and pre-divide the measured sky by those gains (the camera sees the sky directly).
- **Recorded look:** when colours were measured, apply the look with `recording_style.apply(..., color=False)` (CLI `--keep-colors`): vignette, sharpness, grain, motion and encoding only. The full distribution transfer is built for re-grading real footage of similar content; on a CG frame with a different content mix it repainted the performer and sky navy.
- **Repeatability:** fixed seeds and sample counts reproduce frames to within one level (of 255) on under 1 % of pixels. Neither the GPU nor the CPU path, even single-threaded with the denoiser, was bit-identical. Do not promise byte equality.

## Pitfalls observed

- A pose skeleton drawn on thumbnails looked wrong on an inverted body; at full size it was correct. Judge landmarks at native resolution before "fixing" a detector.
- "Standing" detection must use only the clip's opening still stretch with ground contact: a straight body at the top of a slow-motion jump is nearly still, and a front-view crouch keeps the knees straight in 2D. 3D joint angles from the pose model were too noisy (146–160° for a straight standing body) and limb-ratio cues failed from a low front camera.
- Stillness and floor thresholds must sit above detector jitter (3–6 % of a torso per frame on a still body); take the floor at the 90th percentile of the lower ankle, not the maximum.
- Leave the nose out of a body-axis camera fit: it sits ~10 cm forward of the axis, and the ill-conditioned fit trades degrees of pitch for tenths of a metre of height to absorb it. Reject a standing fit whose RMS exceeds ~8 px and fall back to body placement.
- Pose-model 3D tilt does not give camera pitch (read 2.4° on an 11° camera).
- Slow-motion error follows camera-distance error (heights scale with distance); trim the first and last eighth of the airborne run before fitting the parabola.
- Keep the generator's body proportions identical to the anthropometric table the solver assumes, or the synthetic test measures the mismatch instead of the solver.
- Slow motion magnifies pose discontinuities between phases (arms snapping from overhead to the landing pose moved a hand 1.1 m in one frame). Keep each joint continuous across phase boundaries and test the largest per-frame landmark step at a high slow-motion factor, where real movement is only centimetres per frame.

## Validation

- Unit tests (no Blender, no models): `tests/test_recreate.py`, `tests/test_orientation.py`, `tests/test_shots.py` in the editor, run with `python -B -m unittest discover -s tests`.
- Round trip (Blender + pose model): `tests/recreate_roundtrip.py --model <pose.task> [--blender <exe>]` creates a synthetic shot, renders it, measures it back and checks repeatability, tracking share, the ROUGH flag without pins, camera-height and horizon pins, a clip that opens mid-move, and the slow-motion factor. It works in tmpfs and keeps nothing unless `--keep DIR`.
- Before handing off, run the editor's full unit suite and `run.py --check` on a short clip to show preparation still passes.

Historical results and the capture decision are in [recreate-from-clip-provenance.md](recreate-from-clip-provenance.md).
