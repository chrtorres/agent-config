# Capture record: motion clips from reference video

**Routing.** The user directed this capture to 3d-modeling, which owns rigged GLB assets, animated review and recreate-from-clip. Duplication check: no existing skill covered retargeting tracked landmarks onto a skeleton. The closest material, recreate-from-clip and footage-motion, measures a performer for rendering or for image edits. That made it related but not a duplicate, and the explicit user target took precedence.

**Worked example (historical).** Seven in-place clips (idle, walk, run, standing jump, landing, running jump, backflip) were built on a 37-joint game character from the reference videos listed in the example manifests. The browser check passed 53 of 53. Pose error with the rig's own lengths was ≤ 4.3% at p95. The largest single-frame step was ≤ 4.7% for every clip except a 1900 film (6.0%). The owner accepted this set. Rebuilding it from the bundled scripts reproduced the GLB byte for byte (same SHA-256). [Example manifests](../assets/video-mocap-example/)

**Feedback and responses (paraphrased).**
- "I'm not uploading videos of myself; make the movement from other videos." The response was openly licensed reference footage with attribution kept outside the clips.
- A later rebuild from different, lower-quality footage passed its automated checks, but the owner said the clips "do not pass the check for me and look uncoordinated" and restored the original reference set. **Lesson:** automated checks do not judge coordination; source quality dominates; keep the accepted set and its references until the owner approves a replacement.
- "The running is pretty smooth; make sure it only improves." The game's procedural gait stays until a clip beats it on the same rubric and wins a side-by-side comparison.

- "These do not support your claim that movement was restored." The evidence folder had been rewritten by intermediate rebuilds and held no record of the restore. The response was a hash-matched rebuild, a hash of the served file, a fresh browser check, regenerated plots and a written restore record. That procedure is now in the reference.

**Resource disposition.**
- **Bundled:** capture, retarget, rig, inject, build, the browser check and the three inspection tools (contact sheet and ruler, dot overlay, retarget plot), which were scratch helpers during the task. All were generalized to a rig path and a project directory.
- **Bundled as an example:** the manifests. They hold public source identifiers, crop and segment numbers and licences, and no account or machine values.
- **Excluded:** the footage, the tracked dots, the character GLB and the review page. These come from the caller.
- **Regenerated:** the MediaPipe model, from the public model store.
- **Generalized:** filesystem paths, the Playwright location (`PLAYWRIGHT_MODULE`), the evidence directory (`MOCAP_EVIDENCE`), the character's skin-node name and its cloth checks (now optional).
