# Auto-rig a figure and retarget a clip library onto other skeletons

Use this to move clips from one skeleton to another, when the skeletons have different proportions, bone names or bone rolls. It runs in Blender, with no upload and no mocap footage. To get motion out of a video instead, use [motion clips from reference video](video-mocap-retarget.md).

[retarget_clips.py](../scripts/clip_retarget/retarget_clips.py) takes a figure on Rigify's basic-human metarig and its clips (`mannequin-clip/1` JSON). It makes two targets: the deform bones of the rig Rigify generates, and a game skeleton with the bone names that [rig.py](../scripts/video_mocap/rig.py) reads. It then retargets, bakes and exports `game_rig_clips.glb` with one animation per clip.

```sh
blender -b --factory-startup --python-exit-code 1 --python <skill>/scripts/clip_retarget/retarget_clips.py -- \
  --mannequin <copy-of-figure.blend> --apply-pose <apply_pose.py> --out DIR [--recipe r.json] [--clip NAME=clip.json]
python3 <skill>/scripts/clip_retarget/check_retarget.py DIR        # needs NumPy; no Blender
RECIPES=<skill>/tests/fixtures/clip-retarget <skill>/scripts/clip_retarget/build_version.sh \
  <version-dir> <figure.blend> <apply_pose.py> <skill>/scripts/video_mocap/rig.py <python-with-numpy> [clip.json]
```

**Prerequisite.** The figure and `apply_pose.py` come from the [posable mannequin](../../full-stack-app-creation/references/posable-mannequin.md) in full-stack-app-creation (`blender/make_mannequin.py` builds the figure). Work on a copy: generating a rig changes the file.

A recipe sets `armature`, `authored` (walk, wave, squat), `leg_scale`, `arm_scale`, `spine_scale` and `roll_span_deg`. An unknown key, clip or armature, or a scale outside 0.3–3, is refused with exit 2.

## Method

- For each source bone take the **world rotation change from rest**, `D = W_pose · W_rest⁻¹`. Set the target bone to `D · W_rest(target)`. Rolls, names and lengths then drop out.
- Pose **parents first**, on every frame, and update between bones.
- Scale hips travel by the leg-length ratio (thigh + shin).
- Rigify splits each limb in two. Map both halves (`DEF-thigh.L` and `DEF-thigh.L.001`) to the one source bone, and parent the second half to the first.
- Detach the target's action while posing a frame, then reattach it to key. Keep quaternion signs continuous between keys.

## What the checks prove

- Blender reads the **baked** action back: every mapped bone within 0.05°, hips within 0.1 mm, on every frame.
- `check_retarget.py` repeats it from the GLB with its own FK: 0.1° and 0.5 mm. It computes the source motion from the clip JSON, so a fault shared by the bake and its own check still shows. The source rest pose does come from Blender's report.

## Lessons

- **`q` and `−q` are the same rotation.** An angle taken from a quaternion difference without `abs(w)` reports up to 360° on a perfect match.
- Rigify needs the metarig active, and names its result `RIG-<metarig>`.
- `apply_clip` returns a curve count. Take the action from `armature.animation_data.action`.
- glTF: put one NLA track per clip and export `NLA_TRACKS`. The root bone gets a constant track; that is not a fault.

## Limits

- Feet are not locked to the floor on the target. Different leg proportions can slide or float; use the foot-lock IK in `video_mocap/retarget.py` when that matters.
- The authored clips are simple sine motions that exercise the retarget. They are not finished animation.
- Only Rigify basic-human sources are supported.

## Capture record

Captured 2026-12-10 from a learning track on posing and rigging. A cloud auto-rig and animation library was replaced by Rigify and locally authored clips.

**Comparison before extending** (skill-add rubric; outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| 3d-modeling | `video_mocap` retargets tracked dots onto one rig and supplies the GLB FK. It has no rig-to-rig retarget or auto-rig. | 0.75, 0.5, 0.5, 0.75, 0.5 | 60 % | Under 75 %, but extended: the track plan names the existing skills as destinations, this one scored highest, and the checker depends on its `rig.py`. |
| full-stack-app-creation | Supplies the figure and the clip format. Not rigging or retargeting. | 0.25, 0.5, 0.25, 0.5, 0.5 | 35 % | Not chosen; linked as the prerequisite. |

**Resource disposition.** Bundled: the three scripts, 2 passing and 4 FAULT recipes, and `tests/test_clip_retarget.py`. Kept outside: lab version folders, renders and `.blend` files. No environment-specific values are included.

**Feedback.** Paraphrase: "record the skills; verify against the completed work." A rebuild reproduced the reports, clips and GLBs exactly; three mutations and a 1° tampered clip were caught.
