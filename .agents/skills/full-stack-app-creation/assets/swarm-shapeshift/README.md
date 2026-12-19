# Swarm shape-shift example

A synthetic figure made of 5,200 particles that dissolves, dashes as a swarm, and holds the shape of a sledgehammer or a radiant star until told otherwise. Plain JavaScript and a 2D canvas: no packages, no network.

- Run: `python3 -m http.server <port> --bind 127.0.0.1 --directory app`, open it, then stop the server. Keys 1, 2, 3 choose the shape, A and D move, Shift dashes.
- Test: `node tests/swarm.test.mjs` and `node tests/shapes.test.mjs`; each prints `PASS`.
- `app/swarm.js`: the simulation. `app/shapes.js`: points, swing and pulse. Both are free of drawing, so a three.js or game renderer can use them as they are.

Method and lessons: [swarm-shapeshift.md](../../references/swarm-shapeshift.md).
