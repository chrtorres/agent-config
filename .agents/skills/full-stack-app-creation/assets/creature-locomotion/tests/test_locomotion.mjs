// Node tests for app/locomotion.js (no browser): node tests/test_locomotion.mjs
import assert from "node:assert/strict";
import { boxRoom, createSim, step, surfaceUnder, twoBoneIK, v, DEFAULT_RIG } from "../app/locomotion.js";

const room = boxRoom([-3, 0, -2], [3, 3, 2]);
let n = 0; const t = (name, fn) => { fn(); n++; console.log("ok", name); };

t("raycast hits the nearest inside wall with its inward normal", () => {
  const h = room.raycast([0, 1, 0], [1, 0, 0]);
  assert.equal(h.name, "x-max"); assert.deepEqual(h.normal, [-1, 0, 0]); assert.ok(Math.abs(h.t - 3) < 1e-12);
  assert.equal(room.raycast([0, 1, 0], [1, 0, 0], 2.9), null);
});

t("two-bone IK reaches a reachable target exactly, with true bone lengths", () => {
  const hip = [0, 0, 0], tgt = [0.09, -0.05, 0.03];
  const r = twoBoneIK(hip, tgt, 0.07, 0.07, [0, 1, 0]);
  assert.ok(r.reached); assert.ok(v.dist(r.foot, tgt) < 1e-12);
  assert.ok(Math.abs(v.dist(hip, r.knee) - 0.07) < 1e-12 && Math.abs(v.dist(r.knee, r.foot) - 0.07) < 1e-12);
  assert.ok(v.dot(v.sub(r.knee, v.mul(tgt, 0.5)), [0, 1, 0]) > 0, "knee bends toward the pole");
  assert.equal(twoBoneIK(hip, [0.3, 0, 0], 0.07, 0.07, [0, 1, 0]).reached, false);
});

t("full walk: floor -> wall -> ceiling with no slide, reach or gait faults", () => {
  const s = createSim(room, { position: [0, 0.06, 0], up: [0, 1, 0], forward: [1, 0, 0] });
  const seen = new Set();
  for (let i = 0; i < 2700; i++) { step(s); if (surfaceUnder(s).d > 0.999) seen.add(surfaceUnder(s).name); }
  assert.deepEqual([...seen], ["floor", "x-max", "ceiling"]);
  assert.ok(s.log.maxPlantedSlide < 1e-9, "planted feet slid " + s.log.maxPlantedSlide);
  assert.equal(s.log.unreachable, 0); assert.equal(s.log.pairViolations, 0); assert.equal(s.log.swingBeyondReach, 0);
  assert.ok(s.log.steps > 200);
});

t("the walk is deterministic", () => {
  const a = createSim(room, { position: [0, 0.06, 0], up: [0, 1, 0], forward: [1, 0, 0] });
  const b = createSim(room, { position: [0, 0.06, 0], up: [0, 1, 0], forward: [1, 0, 0] });
  for (let i = 0; i < 900; i++) { step(a); step(b); }
  assert.deepEqual(a.p, b.p); assert.deepEqual(a.legs, b.legs);
});
console.log(`${n} tests passed`);
