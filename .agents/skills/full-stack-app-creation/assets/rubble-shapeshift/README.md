# Rubble shape-shift example

A synthetic crystal figure (capsules, 1,500 chunks) that breaks into rubble with real physics, travels as a rockslide, leaps as a cloud of stones and stacks itself back up as the figure, a sledgehammer or a radiant star. The star is a light in lumens (6k / 60k / 600k menu) with bloom.

- **Prerequisite:** three.js r180. Copy `build/three.module.js` and `build/three.core.js` from the `three@0.180.0` npm package into `app/vendor/`. They are not bundled. Other revisions may rename the shader chunks that the page patches (`normal_fragment_begin`, `emissivemap_fragment`, `dithering_fragment`, `project_vertex`).
- **Run:** serve the skill's `assets/` folder, because the page imports `../../swarm-shapeshift/app/shapes.js`: `python3 -m http.server <port> --bind 127.0.0.1 --directory <skill>/assets`. Open `/rubble-shapeshift/app/index.html`, then stop the server.
- **Tests:**
  - `node tests/rubble.test.mjs` checks the physics in Node and prints `PASS`.
  - `node tests/faults.test.mjs` plants three faults and checks each one is caught.
  - `NODE_PATH=<playwright-core dir> node tests/page.check.cjs <port> <chrome> [shots-dir]` drives the page with real keys.
- **Files:** `app/rubble.js` holds the physics with no drawing. `app/glow.js` holds the HDR bloom and its NaN guard. `app/index.html` holds the figure, the crystal material, the cut-away mesh, the lumen light and the input.

Method and lessons: [rigid-rubble-shapeshift.md](../../references/rigid-rubble-shapeshift.md). Look and brightness: [crystal look and radiance](../../../3d-modeling/references/crystal-look-and-radiance.md).
