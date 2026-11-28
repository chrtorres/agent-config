# Filming rig and render hardware for code-made video

Use this when the user films themself (or a subject they are authorized to film) so a shot can be measured and recreated from code, or when deciding whether a machine can render such shots. The recreate procedure itself is in the 3d-modeling skill ([recreate a shot](../../3d-modeling/references/recreate-from-clip.md)). This page covers the physical side: what to measure while filming and how to check the render hardware without changing it.

## Filming checklist (the values the camera solve needs)

A single camera view cannot separate camera height from pitch well at a few metres. One physical measurement removes the ambiguity.

| Measure | How | Recipe/CLI value |
|---|---|---|
| Lens height | Tape from the ground to the centre of the lens | `--camera-height` (metres) |
| Performer height | Barefoot standing height | `--height` (metres) |
| Lens type and field of view | Phone main camera ≈ rectilinear 65–70° across the width; ultra-wide ≈ 100–120°; action camera ≈ equidistant fisheye 110–120° (check the camera's "lens"/"FOV" setting) | `--lens`, `--fov` |
| Optional horizon | On open ground, the image row of the true horizon at the frame centre | `--horizon-y` (pixels) |
| Frame rate for slow motion | Record at the camera's high-speed mode (for example 120 or 240 fps); the slow-motion factor is also recovered from gravity during jumps | (measured) |

Protocol: fix the camera (tripod or ground, no handheld for a first test); stand straight and still for about one second at the start, on the spot you will move from; keep the whole body in frame including feet; avoid backlight so clothing colours read; note the values above in the project HANDOFF.

## Render-hardware checks (read-only)

1. **GPU visible to Blender's Cycles** (no settings saved):

   ```sh
   cat > /tmp/cycles_probe.py <<'PY'
   import bpy
   prefs = bpy.context.preferences.addons["cycles"].preferences
   for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
       try:
           prefs.compute_device_type = kind
           prefs.get_devices()
           print(kind, [d.name for d in prefs.devices if d.type == kind])
       except TypeError:
           print(kind, "not supported in this build")
   PY
   blender -b --factory-startup --python /tmp/cycles_probe.py
   ```

   An empty list means that backend has no usable device; rendering falls back to the CPU (`recreate.py render --cpu`).
2. **GPU memory and driver:** `nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv` (NVIDIA). Small recreate scenes use well under 1 GB.
3. **RAM-backed scratch space:** `df -h /dev/shm` and `free -h`. Transient measuring and rendering of third-party footage works in tmpfs; keep a few GB free and check swap pressure first, since a machine under memory pressure slows every step.
4. **Timing baseline:** render a 20-frame quarter-scale test and time it before committing to a full clip. Persistent scene data and GPU denoising made such a test about 13× faster on a mid-range RTX card (23 s → 1.8 s); about 0.3 s per half-scale frame for a full clip.

## Long pipelines (hybrid footage edits)

A hybrid edit of a few seconds of 1080p footage keeps every frame, mask, clean frame and CG layer in a work directory: budget several GB of tmpfs (`df -h /dev/shm`) and check `free -h` before starting, since swapping slows every stage. Run `hybrid_edit.py run` in the background; it prints seconds per stage, which is the baseline for any speed-up. A reboot clears tmpfs, so keep the scripts and the stage commands in the project notes.

## Expectations to state

- Renders are repeatable to within one level (of 255) on under 1 % of pixels; GPU and CPU paths are not bit-identical.
- Each new shot is still a render; "recreate from code" means the scene, motion and look come from variables, not that rendering is skipped.

Evidence (probe output, timings, measured rig values) stays in the project's local notes, not in this shared skill.
