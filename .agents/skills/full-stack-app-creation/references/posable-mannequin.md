# Posable figure in the browser, with poses Blender can use

Use this when someone needs to pose a figure for reference or animation in a browser and carry the result into Blender: drag parts (FK), reach with hands and feet (IK), keep feet planted while the body moves, save poses, export a reference image, and key a short clip. It replaces paid posing apps and add-ons with free parts: Blender's built-in Rigify metarig for the skeleton and your own browser code. The runnable app, Blender scripts and checks are in [assets/posable-mannequin](../assets/posable-mannequin/README.md). To drive a rig from filmed motion instead, use 3d-modeling's [video mocap retarget](../../3d-modeling/references/video-mocap-retarget.md).

## Rig and contract

- **Skeleton:** Rigify's basic-human metarig, unchanged (helper bones such as pelvis, breast and heel stay for Rigify but are not posable). Build it with `blender/make_mannequin.py`; it parents one part per bone, so the GLB needs no skinning, and writes `rig.json`: each bone's head, tail, length, parent, connection, Blender rest rotation (`bone.matrix_local`) and the IK chains.
- **Review folder:** `mannequin.json` (`mannequin-review/1`: `glb`, `rig`, `frames`, `fps`, `title`) beside `models/`. `tools/build_review.py` writes it.
- **Pose file** `mannequin-pose/1`: per bone Blender's `rotation_quaternion` (w, x, y, z) and XYZ Euler in degrees, the root bone's pose `location`, `joints_world` (the browser's own head and tail positions, for checking), IK state and targets, the camera in Blender axes, and the palette.
- **Clip file** `mannequin-clip/1`: keys (frame, bones, root location), `fps`, frame range, the interpolation rule, and the per-frame wrist and ankle paths.

## The maths that makes the numbers portable

- Bridge formats with the **world rotation relative to rest**, D = W_pose · W_rest⁻¹. It does not depend on how a format orients bone axes (glTF export changes them), so it is the safe quantity to convert.
- Blender's pose rotation is B = R⁻¹ · D_parent⁻¹ · D · R, with R the bone's rest rotation in armature space. Show and export B (and its XYZ Euler, which is three.js order `ZYX`), so typed numbers mean the same in both programs.
- Axes: a Blender vector is C·v with C = +90° about X. A world rotation becomes C·D·C⁻¹, but a **camera object** becomes C·R (both cameras look down local −Z with +Y up). Getting this wrong was the first failure seen: every viewport projection was off and drags missed.
- **IK:** turn the limb rigidly so the root-to-effector line points at the target while keeping the elbow or knee on its current side (the rest-pose side, carried by the parent, when the limb is straight), then bend only in that plane. Restore the effector's world rotation so a planted foot stays flat. Out of reach, straighten towards the target and report the gap.
- **Locks:** after every edit, re-solve each locked hand or foot except the one being edited; a free one just rides along and its old target is cleared (a stale "reached" status was the second failure seen).
- **Interpolation:** linear on each local quaternion component with the shorter arc, renormalised. A local quaternion is a fixed L·B·R product, a linear orthogonal map of B, so this equals Blender's LINEAR keys on B once the key signs are made continuous. `apply_pose.py` does that.

## Prove it before trusting it

1. Check rest joints against the rig Blender wrote (0.01 mm).
2. Export from the real page, then have **Blender** apply each pose with its own FK and compare every joint with the browser's claim (0.5 mm). Use the same `apply_pose.py` a user runs.
3. In Blender, check reached IK targets (1 mm), straight and aimed limbs when out of reach, planted feet when the hips move (1 mm) and knees bending forward.
4. Render the exported pose from the exported camera in Blender (Workbench, flat, anti-aliasing off so it samples pixel centres like the WebGL resolve) at the PNG's size, and compare silhouettes (IoU ≥ 0.98; 0.993 observed, 0.988 with Blender's 1.5 px filter on).
5. Key a clip in Blender from the clip file and compare wrist and ankle positions with the browser's paths on every frame (1 mm).
6. Apply a pose file to a fresh basic-human metarig, so it is not tied to one `.blend`.
7. Drive the page with real mouse, keyboard and file input: part and handle drags, orbit leaving the pose alone, undo/redo counts (each key press is one step), library and working-pose persistence, import refusals, PNG transparency and size, playback, palettes, narrow layout, error pages.
8. Inject a fault: a 3° error in one bone's rest rotation in the app's `rig.json` must fail the Blender checks (observed 13.2 mm, 5.2 mm).

## Limits

Two-bone IK per limb and planted feet, not full-body IK of any part. No joint limits. Engineering checks only; ease of posing has not been measured with a person. Pose files fit the metarig; driving a generated Rigify control rig, or retargeting clips, needs its own mapping.

## Capture record

Captured 2026-12-09 from a learning track item: a free replacement for a paid posing add-on and a posable-mannequin app shown in the learning videos. Built and verified in a lab folder first, then recorded here at the user's direction.

**Comparison** (skill-add rubric; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| full-stack-app-creation | Browser 3D review apps, animated playback review, browser QA over CDP and the reference overlay's Blender-as-judge pattern exist; no posing, IK, pose export or Blender replay of browser edits. | 0.5, 0.5, 0.25, 0.25, 0.5 | 37.5% | Extend by the user's explicit direction; one reference plus a self-contained asset. |
| 3d-modeling | `video_mocap` retargets filmed motion onto metarig-named rigs offline; no interactive posing. | 0.25, 0.5, 0.25, 0.25, 0.25 | 28.75% | Not chosen; linked for filmed motion. |

Both are below 75%, which would normally mean a separate skill; the user named full-stack-app-creation as the destination for the learning plan's app items.

**Resource disposition.** Bundled: app source, vendored three.js r187 subset with its licence, the Blender rig builder, the user-facing `apply_pose.py`, the Blender measurement scripts, standard-library tools, the 72-check harness, `reproduce.sh` and the exact Python package versions used by the checks. Regenerated: the rig, GLB, `.blend`, review folders, exports, screenshots and results. Not bundled: lab evidence and browser profiles.

**Feedback.** Paraphrases: "start with full-stack-app-creation"; "if a paid tool is suggested use the open source or free equivalent (or create a script to perform the same action)". Response: the skeleton is Blender's built-in Rigify metarig and the posing, IK and export are our own code; 72/72 checks passed in the lab and the fault run failed as intended, then the same files were re-run from an isolated copy of this skill. Limit: no human usability test yet.
