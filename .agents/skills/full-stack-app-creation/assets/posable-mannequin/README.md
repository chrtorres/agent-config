# Posable mannequin (runnable example)

A buildless browser mannequin on Blender's Rigify basic-human metarig: FK by dragging parts or typing Blender-axis rotations, two-bone IK on hands and feet, locked feet when the hips move, undo/redo, a pose library, pose JSON in Blender's own numbers, a reference PNG of the current view, a keyframed clip with motion paths, and palettes. The procedure is in [posable-mannequin.md](../../references/posable-mannequin.md).

| Path | What it is |
|---|---|
| `app/` | `index.html`, `app.js`, `styles.css` and a vendored three.js r187 subset (MIT, `app/vendor/LICENSE`). No build, no CDN. |
| `blender/make_mannequin.py` | Blender 4.5: adds the Rigify basic-human metarig, parents one ellipsoid part and ball joint per bone, writes `mannequin.glb`, `mannequin.blend` and `rig.json` (rest data in Blender axes). |
| `blender/apply_pose.py` | Applies a pose or clip JSON to any armature with basic-human names and rest pose. The checks import it, so it is what gets tested. |
| `blender/verify_exports.py` | Replays every export with Blender's FK; reports joint error, IK distances and angles, PNG silhouette IoU against its own render, and clip path error. |
| `blender/check_fresh_metarig.py` | Applies a pose file to a brand-new metarig in a factory-startup Blender. |
| `tools/build_review.py`, `tools/serve.py` | Assemble a review folder; serve it on 127.0.0.1 (free port). Standard library. |
| `tests/check_mannequin_app.py` | 72 checks: the page over the Chrome DevTools Protocol (mouse, keyboard, file input), then Blender as the judge. Needs `requirements.txt`, a Chromium-family browser with WebGL, and Blender. |
| `reproduce.sh` | Rig → review → checks → a 3° rest-rotation fault that must fail. |

```sh
./reproduce.sh <new-dir> <python-with-requirements>      # about 2 minutes
python3 tools/serve.py --directory <new-dir>/review      # open the printed URL; Ctrl+C stops it
blender -b <file.blend> --python blender/apply_pose.py -- --armature <name> --pose <x.pose.json> --save <out.blend>
```

Expected: `TOTAL 72/72`, then `fault caught:` with the Blender joint and IK checks failing. In the capture run Blender placed every joint of 26 exported poses within 0.0017 mm of the browser, the PNG matched Blender's render at IoU 0.993, and the clip's motion paths matched Blender playback within 0.0014 mm.
