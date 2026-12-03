# Manifest and execution

## External prerequisites

Python 3.10+, the packages in `requirements.txt`, Blender 4.5+ with Workbench/STL import, and local eSpeak/eSpeak NG library plus its voice data. A PyAV build must provide libx264 and AAC. Fontconfig can discover installed fonts; alternatively pass installed TrueType fonts explicitly. Native playback checks require a Chromium-compatible browser with H.264/AAC support and the installed websocket-client package.

`constraints.txt` records the versions exercised during capture; it is not an assertion that other versions fail. Check the selected runtime without changing it. If installation is authorized, use the workspace's tool directory and an isolated environment with the bundled requirements/constraints. Do not copy a machine's installed libraries, browser, voice data, fonts or dependency trees into this skill.

The included smoke launcher requires an existing systemd user manager for its memory cap. Other platforms can execute the three stages below in their own memory-limited job. Do not silently drop the cap for expensive rendering.

## Execute a custom job

Copy/adapt `assets/example.json` into the task directory, then run:

```sh
python <skill-directory>/scripts/pipeline.py prepare --config <manifest.json> --run <new-run-directory>
blender -b -t 2 --python-exit-code 1 --python <skill-directory>/scripts/render.py -- --run <run-directory>
python <skill-directory>/scripts/pipeline.py encode --run <run-directory>
python <skill-directory>/scripts/pipeline.py verify --run <run-directory> --chrome <browser-executable>
```

Wrap the Blender command in the host's existing memory-limited job facility. The smoke launcher shows the systemd invocation. Override the discovered speech library with `prepare --speech-library <library-file>`. `--silent` is an explicit diagnostic mode and reports `narrated:false`; it is not a narrated tutorial. Supply `encode --font <regular.ttf> --bold-font <bold.ttf>` if font discovery is unsuitable. Use the encoder Python for prepare, encode, verify and smoke; Blender runs the renderer with its own interpreter.

The smoke launcher generates a synthetic plate STL from `scripts/create_fixture.py`, adapts the fixture manifest in its external output directory, and exercises copying/hashing/import of that mesh. The recipe replaces the need to bundle a generated binary object. The default example also supports direct primitive generation.

## Format version 1

The synthetic fixture is the executable schema example. Values in it are deliberately synthetic, not originating project dimensions or identities.

- `fps`: positive integer or rational string. `width` and `height`: even output pixel dimensions.
- `stages`: unique lowercase IDs, title, caption, narration, minimum seconds, evidence status (`schematic`, `trial`, `demonstration`, `verified`), and camera target/scale/azimuth/elevation. “Verified” must be supported by project evidence; the tool does not grant that status.
- `parts`: unique lowercase IDs, shape, color, location, rotation in degrees, optional label, optional local `label_anchor`, optional `label_stages`, and motion keys. Supported starter shapes: box, plate with central bore, nut, screw, STL.
- A screw's origin is its head seat, with shaft down local −Z; rotate it for upward insertion. A nut's origin is its bottom face. A plate's origin is its center. STL vertices are preserved; use explicit `mesh_rotation_deg` for baked print-pose corrections and separate object motion keys for assembly.
- STL `file` is resolved relative to the config (or a runtime-supplied absolute path), copied into the run input tree, and hashed. CAD models are caller inputs, not hidden dependencies on the originating project.
- Keys use a stage ID and normalized `u` between zero and one, with a location and/or rotation. Add an explicit hold key before a later move; otherwise interpolation starts at the preceding key. Keys use one absolute frame clock and smoothstep interpolation.
- Optional checks currently support `coincident_xy`: two object origins, a starting stage and tolerance. Use actual bore/anchor coordinates or add project-specific checks for more complex joints. This is an alignment assertion, not collision, strength or assembly-path proof.

Preparation pads each spoken stage with silence and rounds it up to whole frames. Audio block endpoints derive from the cumulative frame clock, avoiding drift when the sample rate is not divisible by fps. Complete sentence captions use approximate word-weighted timing.

## Outputs and adaptation

`prepared.json` records resolved config, frame clock, material/source identities and narration mode. `narration.wav`, `frames/`, `scene.blend`, `states.json`, render/verification reports and `tutorial.mp4` remain in the run directory. Browser verification creates a local review page and a settled screenshot; it serves only that directory on a dynamically assigned loopback port.

For an intricate existing assembly, write a task-local geometry adapter or extend the manifest shapes deliberately, keeping exact imported meshes and coordinate conventions. Do not copy the original task's names, board dimensions, screw choices or service identities into the shared example. For software procedures, use an appropriate screen capture/render adapter while preserving the timeline, instructional and delivery checks; that capture backend is not bundled here.
