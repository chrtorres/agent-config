# Motion clips from reference video (markerless mocap → rigged GLB)

Use this to turn videos of a real performer into in-place `AnimationClip`s on an existing humanoid GLB rig. Examples include idle, walk, run, jumps, landing and flips. The game or app then owns root travel. The scripts are in [scripts/video_mocap/](../scripts/video_mocap/). The tests are in [tests/test_video_mocap.py](../tests/test_video_mocap.py). [example manifests](../assets/video-mocap-example/) shows the worked example's `sources.json` and `clips.json`.

## Requirements

- **Rig.** A glTF skin with Blender-metarig-style names: `root, hips, spine, chest, neck, head, shoulder/upper_arm/forearm/hand.{L,R}, thigh/shin/foot/toe.{L,R}`. Bones point along local +Y, the model faces +Z, and the rig's left is +X. The ancestor scale is applied automatically. The boot sole is sampled from the skinned mesh's foot and toe vertices.
- **Runtime.** Python with MediaPipe Tasks, PyAV, OpenCV, NumPy and SciPy (the footage editor's environment works). The MediaPipe pose model is `pose_landmarker_heavy` from the MediaPipe model store. Fetching sources needs `curl` and `yt-dlp`. The browser check needs Playwright and a review page that exposes `inspectLayout()` and the clip controls from the [interactive viewer](interactive-viewer.md).

## Choose footage first

Footage quality decides the result more than any algorithm. Good sources are side-on, full-body, real-time or of known speed, from a static camera, ≥60 fps, and show one performer filling a good part of the frame. Animation-reference videos with a separate side panel are ideal (crop to that panel); the accepted worked example used the Endless Reference library for idle, walk, standing jump and landing. Record each source's author and licence in `sources.json` and the version README, and settle with the owner how credit is handled before anything ships. Once the owner accepts a clip set, keep its references; do not swap sources without asking.

Use the Wikimedia Commons API with a descriptive User-Agent. Batch titles with `titles=A|B|C`, keep requests slow, and switch to `iiurlwidth` thumbnails after HTTP 429.

## Procedure

1. **Manifests.** In a project or version directory, write `sources.json` (key → kind `commons|youtube`, url or id, author, licence, file) and `clips.json`. Each clip names its source, an optional `crop` `x,y,w,h` for one panel, `dots_t` `[t0,t1]`, optional `turns` (flips), optional `stabilize` (panning camera) and the `retarget` flags. Start from [the example](../assets/video-mocap-example/clips.json).
2. **Build.** Run `python build.py --project <dir> --rig <rigged.glb> --work <empty-dir> --model <pose_landmarker_heavy.task>`. This fetches the footage into `<work>`, tracks the dots ([capture.py](../scripts/video_mocap/capture.py)), retargets each clip ([retarget.py](../scripts/video_mocap/retarget.py)), and appends the clips as `Mocap <name>` animations ([inject.py](../scripts/video_mocap/inject.py)). Footage and dots never leave `<work>`. The clips hold only rotations, hip height, contacts and timing. Use `--skip-fetch --skip-capture` to iterate on retarget settings.
3. **Iterate with the per-clip check** (`evidence/<clip>.check.json`). Read `pose_error_rig_lengths` (target p95 ≤ 5% of height), `max_joint_step_body_height` with `max_spike_ratio` (target step ≤ 5% at the clip's key rate, spike ≤ ~3), `reprojection_by_joint_median`, `facing_yaw_deg` (≈ ±90 for a side view), and the measured flight's `apparent_gravity` (≈ 9.81 when the timing is right). For a debug stick-figure plot, pass `--debug <npz>`.
4. **Browser acceptance.** Serve the review and run `PLAYWRIGHT_MODULE=<playwright/index.mjs> MOCAP_EVIDENCE=<out> node check_mocap_clips.mjs <url> <n>` ([script](../scripts/video_mocap/check_mocap_clips.mjs)). It checks finite bones, vertex reach, that skinned boot vertices never go 2 cm below the floor, that planted boots stay within 3 cm, that idle feet stay within ±2 cm, the absence of source references in `userData`, looping and cloth response when present. It also writes screenshots.
5. **Owner review.** The owner judges coordination and feel. Numbers that pass do not make a clip approved. Keep the previous accepted set until the owner approves a replacement.

## Look before and while you retarget

These pictures caught every real problem in the worked example; the numbers alone did not.

- **Pick the range and crop.** `inspect_footage.py sheet <clip> <out> [--t0 --t1 --count]` makes a time-stamped contact sheet. It shows cuts, freeze frames, slow motion, graphic overlays and multi-panel layouts. `inspect_footage.py ruler <clip> <t> <out>` marks source pixels so a side panel's `crop` can be read off. A treadmill video looked usable until its sheet showed a stride taking 2.5 s (unmarked slow motion) and a freeze frame with drawn lines.
- **Check the dots on the footage.** `overlay_dots.py <clip> <dots.npz> <out> --t0 <capture t0> --segment a,b` draws left landmarks blue and right red, after the same duplicate removal and swap repair the retarget uses. The dots must sit on the body; trim any range where they trail the performer (a runner emerging from behind foreground grass). The back leg must change colour once per step.
- **Check the result against the dots.** Pass `--debug <npz>` to `retarget.py`, then `plot_retarget.py <rigged.glb> <npz> <out>`. The top panel shows each boot's lowest vertex and the hip height over time. A planted foot that floats or sinks points at the ground solve, and a heel 30 cm above its toe in a squat pointed at bad tracker depth. The bottom panel overlays the posed rig on the lifted dots from the side, so a knee that drifts sideways or a limb that leaves its dots is visible at once.

All three images contain or derive from source footage: keep them in a work directory, not in the deliverable.

## Prove a restore or a reproduction

When a clip set must be restored or shown to be unchanged, prove it from artifacts, not from memory:

1. Rebuild with `build.py --skip-fetch --skip-capture` (same dots, same manifests) and compare the GLB's SHA-256 with the hash recorded when the set was accepted. Record the accepted hash in the version's evidence at acceptance time.
2. Fetch the file the review server actually serves and hash it too. A browser can show a cached older page while the disk is correct.
3. Rerun the browser acceptance and regenerate the plots now, so the evidence timestamps follow the restore.
4. Write a short restore record into the version's evidence. List each hash, the fresh check count, and confirm that the regenerated clip JSON equals the shipped clip JSON.
5. Remove the rejected attempt's footage, dots, notes and references from the project, the handoff and any shared skill. Leftover mentions read as if they were still in use.

## Retarget method and the lessons behind it

- **Positions across the view come from the 2D dots.** Depth is the tracker's (low-passed) depth, clamped so a bone never exceeds the longest length it shows on screen (95th percentile). MediaPipe's world landmarks disagree with its 2D dots at the feet. Filling depth from fixed bone lengths made knees swing up to 50 cm sideways, because small changes near full length produce large depth.
- **Facing comes from the heel-to-toe direction.** Use `--facing left|right` to override it.
- **Limb hinges.** Knees and elbows use `cross(upper, lower)` when bent. When a limb is straight, use the pelvis or chest lateral axis. Hands may swing at most 45°, and toes stay rigid.
- **Ground.** A floor line runs through the lower envelope of the heel and toe dots. A foot is planted when it is near that line *and* not sliding, which also handles a stabilized pan. While a foot is planted, the lowest boot vertex rests on the floor; during flight, the hips follow the measured 2D arc. With both feet planted, lower the hips to the higher foot. Planted feet use two-bone IK with a pole biased forward. Soften only the extension beyond the current pose; a soft-reach rule applied to every frame, together with a "skip when delta is tiny" check, caused a 9 cm knee pop.
- **Loops cross-fade** into the frames before the loop start, not into a correction spread over the whole clip, which drifted the pose by up to 20°.
- **Key rates.** Use 60 keys/s for idle, 120 for gaits and 120–240 for jumps and flips. Hands and feet in a flip really do travel 10–15 m/s, so the 5% step limit only holds at higher key rates. Use the spike ratio to tell pops from fast motion.
- **Timing of unknown-speed footage.** Rescale with `--time-scale` until the flight fits 9.81 m/s². Raise `--cutoff` by the same factor or the clip over-smooths.

## Limits

- Arms reproject 6–18% off the source dots because the rig's proportions differ from the performer's. Only the pose error, measured with the rig's own lengths, isolates retarget accuracy.
- Run-stop and other transitions need their own source footage.
- The game must subtract its own vertical root motion while a jump clip plays, because clips keep the measured hip height.
- Integration into a playable game is in [full-stack-app-creation](../../full-stack-app-creation/SKILL.md). Filming one's own reference footage is in [tinkering](../../tinkering/references/filming-rig-and-render-hardware.md).

Capture record: [video-mocap-retarget-provenance.md](video-mocap-retarget-provenance.md).
