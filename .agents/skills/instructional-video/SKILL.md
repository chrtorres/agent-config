---
name: instructional-video
description: Create narrated instructional MP4s that explain assembly or technical procedures using actual assets, staged animation, clear insertion paths and captions, and verified playback. Use when a user cannot visualize how parts fit or asks for a video tutorial; distinguish demonstrated motion from physically verified fit.
---

# Instructional video

Turn the user's point of confusion into a video they can pause and follow. Prefer the actual supplied meshes, parts, interface or recorded evidence over a generic illustration. Capture output and evidence in the current project's versioned directory. A tutorial of existing geometry does not require a fresh geometry-approval loop; changing printable geometry or operating real hardware is a separate task governed by its existing authorization.

## Procedure

1. **Audit the explanation before filming.** Read the source geometry, build instructions and current project decisions. Resolve ambiguous part names and counts. For every joint, identify the fastener length, head seat, nut pocket, insertion direction, access/tool path and assembly order. Check the entire insertion path, not just the final pose. A shaft cannot slide through a solid floor; a head wider than the slot cannot simply drop through. Explain discovered conflicts rather than animating impossible motion. Read [assembly and visual design](references/assembly-and-visual-design.md).
2. **Define the instructional contract.** State what the viewer should understand, which steps are shown, format, audio, pacing and requested camera continuity. Honor “one shot” and MP4-only delivery when requested. Do useful work without a new confirmation round when the request already authorizes the tutorial. Keep known facts, conditional alternatives and untested physical fit visibly distinct. Do not infer that the user has extra fasteners, tools or compatible components.
3. **Write a short timeline.** Show overview → identify pieces → orient them → expose the joint → load nuts → insert screws → seat/tighten → repeat → final checks. Adapt the sequence to the actual problem. State screw sizes and directions on screen at the moment they move. Hold close-ups long enough to read. Use meaningful colors consistently, leader lines and a clearly labeled section view when the assembled exterior hides the mechanism. Preserve complete instructions in captions: never split “Do not” from the action it negates.
4. **Build and render.** Reuse actual geometry at its real scale; restore print flips explicitly. Stage waiting parts away from the work area. Use a single integer frame clock for objects, camera, narration and labels. Ease a continuous camera between wide and detailed views when requested. Keep critical geometry inside the usable area after title/subtitle overlays. Evaluate all object tracks and projected labels even when resuming cached frames. The bundled [manifest](references/manifest.md) and [synthetic fixture](assets/example.json) provide a configurable Blender starter, not an engineering model of the user's product.
5. **Encode and inspect.** Render atomically, reject incomplete PNGs, and bind resumed output to the input/source fingerprint. Synthesize narration locally or adapt the audio step to an authorized input; do not silently replace missing narration with silence. Encode H.264/AAC MP4 with fast-start metadata. Verify every frame's count/timestamp, audio duration and non-silence, camera continuity and declared alignments. Then test native-browser metadata, seeking, painted frame changes, controls and play/pause when the browser is available. Inspect rendered chapter images and decoded output, including callout/caption collisions. Read [validation and recovery](references/validation-and-recovery.md).
6. **Deliver the actual file.** Copy the verified MP4 to the user's delivery location and compare checksums. Keep source, timeline, input identities and QA externally. Update project handoffs with any corrected instructions and conditional fit limits. Return the requested MP4 link; do not replace it with a preview page or a plan. Never describe animation checks as proof of actual fit, strength, cooling or safe operation.

## Runnable resources

The bundle is self-contained apart from declared runtimes and the user's material inputs. Nothing installs dependencies or contacts an external speech service.

- [pipeline.py](scripts/pipeline.py): prepare a frame-aligned spoken timeline, encode captions/audio and invoke validation.
- [render.py](scripts/render.py): manifest-driven Blender scene, imported STL support, screw/nut primitives, motion, camera, projected callouts, alignment assertions and atomic resumable frames.
- [core.py](scripts/core.py): manifest validation, sentence-preserving captions, animation interpolation, fingerprint and PNG-integrity contracts.
- [verify.py](scripts/verify.py) and [browser helpers](scripts/browser_helpers.py): complete decode and actual native-browser/media-range checks.
- [check_requirements.py](scripts/check_requirements.py), [requirements](requirements.txt) and [tested versions](constraints.txt): inspect the selected environment; ask before installing missing tools under the workspace's approved tool location.
- [create_fixture.py](scripts/create_fixture.py): generate a synthetic watertight plate STL to exercise the real import path without private meshes.
- [smoke.py](scripts/smoke.py): copy the bundle to isolated storage and run the synthetic end-to-end example; [tests](tests/test_core.py) exercise failure and recovery contracts.
- [capture provenance](references/capture-provenance.md): comparison, feedback and resource disposition, including what was generalized and excluded.

## Run and verify

```sh
python <skill-directory>/scripts/check_requirements.py --blender <blender-executable> --chrome <browser-executable>
python -m unittest discover -s <skill-directory>/tests -v
python <skill-directory>/scripts/smoke.py --output <new-evidence-directory> --blender <blender-executable> --chrome <browser-executable>
```

Use the Python environment containing the declared encoder dependencies. The renderer uses Blender's own Python. The smoke launcher uses an existing systemd user manager to cap memory; on other platforms run the documented stages in an equivalent externally limited job. No runtime installation is implied. Supply the browser explicitly or report browser checks as unrun. Fresh reports and artifacts belong outside this skill.

For a custom job, follow the commands and input contracts in [manifest and execution](references/manifest.md). Font and speech runtimes are discovered or supplied as parameters. Keep generated geometry, media and logs out of the shared bundle. This is a portable starter for adapting an instructional film; it does not reproduce the originating private assembly without that assembly's own CAD and hardware evidence.
