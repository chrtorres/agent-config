# Provenance: hardware geometry from documents and photos (added 2026-12-13)

Captured from a homelab sled design where cooling sketches had omitted a riser card and an NVMe adapter beside a
flat-mounted GPU. Comparison: tinkering already covers resuming hardware projects, inspecting devices and evaluating
hardware (outcome 0.75, inputs 0.75, procedure 0.5, resources 0.25, validation 0.5 → 61.25 %); 3d-modeling covers
photo-based reconstruction of shapes, not measuring built hardware (≈ 30 %). The user directed the update into
tinkering ("/skill-add to update ... /tinkering"); added as a focused reference + script rather than a new skill.

| Feedback (sanitized) | Response | Observed | Limit |
|---|---|---|---|
| "None of the sketches account for the riser ... We need precision and correctness" | Located the riser and adapter, rebuilt the geometry | Riser/adapter/plug added to the plan and end views | Plan positions from photos stay ± 10 mm |
| "Just look it up. We've recorded this in the project" | Searched the project (only placeholders), then the board manual, GPU product brief and PCIe standard | Riser slot positions scaled from the manual figure ± 1.5 mm | No vendor drawing for the riser exists |
| Sent one level photo with a flash drive and a printed part for scale, "Look it up" | Looked up the drive's length; level-camera solve | Camera height from the two references agreed within 0.8 mm; GPU board height ± 0.2 mm | Board top datum taken from the build, not visible |

Resources: `scripts/level_photo_heights.py` (generalized from the task's one-off script: inputs are JSON, no paths or
part names), `tests/test_level_photo_heights.py` (synthetic camera, 3 tests OK). The task's photos, manual PDFs and
project scripts are excluded (project evidence). Generalized: project/part names, paths, camera model.
