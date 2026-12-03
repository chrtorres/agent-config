# Validation and recovery

## What to verify

1. Run behavioral tests and a fresh isolated synthetic workflow. Read the actual commands, exit codes and reports; do not borrow the source tutorial's passing results.
2. Evaluate every frame's camera and declared geometry constraints. Check start/end placements, fastener axes and continuity through chapter transitions. An assembled pose does not establish a feasible insertion path; audit that separately.
3. Inspect chapter images at delivery size, including a moving step rather than only final holds. Check titles, full instructions, color keys, leaders and section labels for clipping. The encoder rejects overly long captions instead of truncating them. Screen callouts can still overlap objects/other leaders; visual inspection is required.
4. Decode every delivered frame and compare its timestamp to the rational frame clock. Check image dimensions/frame count, AAC duration and narrated audio peak. Sample decoded images to confirm real visual changes.
5. When available, exercise the actual MP4 in a browser: metadata/controls, HTTP media ranges, multiple seeks, changed painted frames, playback and pause. Wait for `requestVideoFrameCallback`; `seeked` alone can precede the painted frame. Compare frame rates as rational numbers, not strings (for example `12` and `12/1` represent the same rate).
6. Inspect the decoded samples and browser screenshot, then checksum the delivery copy. Report missing browser or physical checks precisely.

## Resume safely

A file's existence does not mean rendering finished. The renderer writes a hidden temporary PNG and atomically renames it only after rendering. It rejects structurally incomplete cached PNGs and regenerates them. The encoder additionally uses Pillow integrity checks before opening the output MP4. For a CRC-corrupted image with a complete PNG trailer, move that generated frame out of the cache and rerun the same render or its `--frames <start>:<end>` recovery range.

Inputs and rendering sources are hashed during preparation. If they change, use a fresh run directory rather than reusing old frames. The renderer checks those source hashes and binds output to a fingerprint. It reevaluates the whole frame timeline even when it skips rendering cached images; otherwise recovered footage can lose its first-half callouts or camera evidence.

The encoder uses a temporary MP4 and publishes it after successful flush/close. Do not hand off a partially encoded filename. Keep evidence and source frames for inspection; do not automatically clean the retained sandbox.

## Limits of the starter

Primitive screw threads are schematic; no automated collision solver, tool-access proof, physical thread engagement threshold, torque recommendation, load test, thermal validation or human comprehension study is bundled. Camera translation deltas are normalized by camera-to-target distance, rather than orthographic scale (camera orbit radius is otherwise arbitrary). Camera-delta thresholds are configurable sampling checks, not proof that framing is good. Captions are approximate sentence alignment; synthesized speech must be checked for intelligibility. The bundled browser harness covers Chromium-style CDP, not every player/device.
