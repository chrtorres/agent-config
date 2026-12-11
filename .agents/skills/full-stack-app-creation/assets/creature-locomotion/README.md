# Creature locomotion playground (runnable example)

A buildless three.js page in which a gecko walks across the floor of a box room, climbs a wall and crosses the
ceiling, all procedurally:
- ray-cast foot targets;
- analytic two-bone IK legs;
- a diagonal-pair gait;
- the body turning onto the surface ahead;
- a tail that follows with fixed segment lengths.

The simulation runs at a fixed 60 Hz, so the frame slider replays any frame exactly. The procedure is in
[creature-locomotion.md](../../references/creature-locomotion.md).

| Path | What it is |
|---|---|
| `app/locomotion.js` | The simulation. Plain ES module with no three.js, so it runs under Node too. |
| `app/main.js`, `index.html`, `styles.css` | Rendering, follow camera, frame slider, and a stats panel showing slide, reach and gait counters. |
| `app/vendor/` | three.js r187 subset (MIT, `vendor/LICENSE`). No CDN. |
| `app/model/gecko.glb`, `gecko.json` | Our own gecko from simple shapes, one named node per part, plus the rig sizes the app loads. |
| `tools/make_gecko.py` | Blender 4.5: rebuilds the GLB and `gecko.json`. |
| `tools/serve.py` | Serves the app on 127.0.0.1 on a free port. |
| `tests/test_locomotion.mjs` | Node tests: raycast, IK exactness, the full walk with no slide, reach or gait faults, and determinism. |
| `tests/check_gecko_app.py` | 17 browser checks judged from the rendered node matrices with the checker's own geometry. Needs `requirements.txt` and a Chromium-family browser with WebGL. |
| `reproduce.sh` | GLB → Node tests → browser checks → a no-gating fault that must fail. |

```sh
./reproduce.sh <new-dir> <python-with-requirements>   # about 30 s
python3 tools/serve.py --directory app                 # open the printed URL + index.html; Ctrl+C stops it
```

Expected output:
- `rig file reproduced`
- `4 tests passed`
- `TOTAL 17/17`
- `fault caught:`, followed by the planted-foot checks failing.

Limits:
- The world is a box room, which has only concave corners. Convex edges, such as walking over the top of a box, are not handled.
- Re-exporting the GLB is not byte-identical. The rig file is, and the checks pass on the re-export.
