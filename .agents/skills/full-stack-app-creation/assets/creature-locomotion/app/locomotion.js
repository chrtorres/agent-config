// Procedural creature locomotion, independent of rendering (runs in the page and under Node).
// Units: metres, seconds. Axes: Y up (glTF/three.js). The world is the inside of a box room.
//
// Each fixed step (dt = 1/60 s):
//  1. The body moves forward along its own forward vector.
//  2. Every hip casts rays toward the surface: straight "down" along -up, and a forward-down diagonal for the
//     front legs, so they "see" a wall before the body reaches it. The body's up vector turns toward the average
//     normal of those hits, and the body sits at a fixed height above their average point. A concave corner
//     (floor -> wall -> ceiling) therefore becomes a smooth pitch-up.
//  3. A foot stays planted (fixed world point) until its ideal target is more than `stepDistance` away. Feet step
//     in diagonal pairs (front-left + rear-right, then front-right + rear-left): a pair may lift only when the
//     other pair is fully planted. A step is an arc lifted along the surface normal.
//  4. Each leg is solved with analytic two-bone IK (hip -> knee -> foot), knee pushed outward and up.
//  5. The tail is a chain of points following the body with a fixed segment length (secondary motion).

export const v = {
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: (a) => Math.hypot(a[0], a[1], a[2]),
  norm: (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
  lerp: (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t],
  dist: (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]),
};

// Inside of an axis-aligned box: each wall is a plane with an inward normal.
export function boxRoom(min, max) {
  const planes = [];
  for (let ax = 0; ax < 3; ax++) {
    const nLo = [0, 0, 0]; nLo[ax] = 1; planes.push({ n: nLo, d: min[ax], ax, name: ["x-min", "floor", "z-min"][ax] });
    const nHi = [0, 0, 0]; nHi[ax] = -1; planes.push({ n: nHi, d: max[ax], ax, name: ["x-max", "ceiling", "z-max"][ax] });
  }
  return {
    min, max, planes,
    // nearest hit of a ray from inside the room: {point, normal, t, name} or null within maxT
    raycast(o, dir, maxT = Infinity) {
      let best = null;
      for (const p of planes) {
        const dd = dir[p.ax];
        if (Math.abs(dd) < 1e-12 || Math.sign(dd) === Math.sign(p.n[p.ax])) continue; // moving away from that wall
        const t = (p.d - o[p.ax]) / dd;
        if (t >= 0 && t <= maxT && (!best || t < best.t)) best = { t, point: v.add(o, v.mul(dir, t)), normal: p.n, name: p.name };
      }
      return best;
    },
  };
}

export const DEFAULT_RIG = {
  bodyHeight: 0.06, speed: 0.25, lookAhead: 0.25, turnDistance: 0.25, stepDistance: 0.05, stepTime: 0.18, lift: 0.03, turnRate: 6.0,
  thigh: 0.07, shin: 0.07,
  // hips in the body frame: [forward, up, right]
  hips: { FL: [0.08, 0, -0.05], FR: [0.08, 0, 0.05], RL: [-0.08, 0, -0.05], RR: [-0.08, 0, 0.05] },
  reach: 0.06,       // how far out (sideways) and forward/back from the hip the ideal foot lands
  tailSegments: 8, tailSegment: 0.035,
};

const PAIRS = { A: ["FL", "RR"], B: ["FR", "RL"] };

export function createSim(room, start, rig = DEFAULT_RIG) {
  const s = {
    room, rig, t: 0, frame: 0,
    p: start.position.slice(), up: v.norm(start.up), fwd: v.norm(start.forward), surf: v.norm(start.up),
    feet: {}, tail: [], log: { maxPlantedSlide: 0, unreachable: 0, pairViolations: 0, steps: 0, worstReach: 0, swingBeyondReach: 0, worstSwingReach: 0 },
  };
  s.right = v.norm(v.cross(s.fwd, s.up));
  for (const k of Object.keys(rig.hips)) {
    const tgt = idealTarget(s, k);
    s.feet[k] = { planted: tgt.point, normal: tgt.normal, stepping: null, plantedAt: tgt.point };
  }
  let prev = s.p;
  for (let i = 0; i < rig.tailSegments; i++) { prev = v.sub(prev, v.mul(s.fwd, rig.tailSegment)); s.tail.push(prev); }
  return s;
}

function hipWorld(s, k) {
  const h = s.rig.hips[k];
  return v.add(s.p, v.add(v.mul(s.fwd, h[0]), v.add(v.mul(s.up, h[1]), v.mul(s.right, h[2]))));
}

// Where this foot would like to be: rays from a point beside the hip along -up, forward-down and back-down;
// the hit nearest the hip wins. In a concave corner the plain -up ray can run far before it lands (measured: a
// target 3x the leg length away), while one of the diagonals finds the closer surface.
function idealTarget(s, k) {
  const h = s.rig.hips[k], side = Math.sign(h[2]), front = h[0] > 0;
  const hip = hipWorld(s, k);
  const origin = v.add(hip, v.add(v.mul(s.right, side * s.rig.reach), v.mul(s.fwd, (front ? 1 : -1) * 0.01)));
  const down = v.mul(s.up, -1), maxT = 2 * (s.rig.thigh + s.rig.shin);
  let best = null;
  for (const dir of [down, v.norm(v.add(s.fwd, down)), v.norm(v.sub(down, s.fwd))]) {
    const hit = s.room.raycast(origin, dir, maxT);
    if (hit && (!best || v.dist(hit.point, hip) < v.dist(best.point, hip))) best = hit;
  }
  // Fallback when every ray lands beyond comfortable reach: the closest point on any wall (measured: in the
  // floor->wall corner the rays kept choosing a far floor point and the walk deadlocked)
  const comfy = 0.9 * (s.rig.thigh + s.rig.shin);
  if (!best || v.dist(best.point, hip) > comfy) {
    for (const pl of s.room.planes) {
      const q = hip.slice(); q[pl.ax] = pl.d;
      if (!best || v.dist(q, hip) < v.dist(best.point, hip)) best = { point: q, normal: pl.n, t: 0, name: pl.name };
    }
  }
  return best;
}

// Analytic two-bone IK. Returns {knee, foot, reached}. The knee bends toward `pole`.
export function twoBoneIK(hip, target, a, b, pole) {
  let d = v.sub(target, hip); let L = v.len(d);
  const reached = L <= a + b - 1e-9 && L >= Math.abs(a - b) + 1e-9;
  L = Math.min(Math.max(L, Math.abs(a - b) + 1e-6), a + b - 1e-6);
  const dir = v.norm(d);
  const cosA = (a * a + L * L - b * b) / (2 * a * L); const sinA = Math.sqrt(Math.max(0, 1 - cosA * cosA));
  const bend = v.norm(v.sub(pole, v.mul(dir, v.dot(pole, dir))));
  const knee = v.add(hip, v.add(v.mul(dir, a * cosA), v.mul(bend, a * sinA)));
  const foot = v.add(hip, v.mul(dir, L));
  return { knee, foot, reached };
}

export function step(s, dt = 1 / 60) {
  const r = s.rig;
  // Feet lead the body: when a planted foot is near the end of its reach, the body slows and stops turning
  // until that foot steps (measured: at the floor->wall corner the pitch-up outran the steps and planted feet
  // were pulled up to 1.25x out of reach, so the IK foot slid off its planted point).
  let gate = 0;
  for (const [k, f] of Object.entries(s.feet)) if (!f.stepping) gate = Math.max(gate, v.dist(hipWorld(s, k), f.planted) / (r.thigh + r.shin));
  const go = Math.min(1, Math.max(0, (0.97 - gate) / 0.07));
  s.log.minGo = Math.min(s.log.minGo ?? 1, go);
  // 1-2. move along the surface the body is on; a wall ahead (forward probe) turns the body onto it.
  // The pitch follows how close that wall is: 0 at lookAhead, fully onto the wall at bodyHeight. So the body
  // rounds a concave corner (floor -> wall -> ceiling) while staying bodyHeight off every surface.
  // (Measured on the first versions: averaging the feet's hit normals walked through the wall, and a body
  // floating off the averaged corner plane deadlocked with feet out of reach.)
  s.p = v.add(s.p, v.mul(s.fwd, r.speed * dt * go));
  const plane = (n) => s.room.planes.find((pl) => v.dot(pl.n, n) > 0.999);
  const gap = (pl) => s.p[pl.ax] * pl.n[pl.ax] - pl.d * pl.n[pl.ax];
  const ahead = s.room.raycast(s.p, s.fwd, r.lookAhead + r.bodyHeight);
  // The turn advances with the same gated distance the body travels (not with the remaining gap, which stops
  // shrinking once the body touches the wall: measured, the body then pivoted in place and feet left reach).
  // Once a turn has started it keeps its target wall until done (measured: mid-turn the forward probe can miss
  // the wall it is turning onto, the turn reset to 0, and the next frame jumped by 0.8 and dragged planted feet).
  if (!s.turnTo && ahead && v.dot(ahead.normal, s.surf) < 0.5 && gap(plane(ahead.normal)) < r.lookAhead) s.turnTo = ahead.normal;
  if (s.turnTo) {
    // ...never behind the distance-based schedule, so the turn is complete by the time the body is bodyHeight
    // from the wall (otherwise the front hips reached the wall mid-turn and the walk deadlocked in the corner)
    const byGap = (r.lookAhead - gap(plane(s.turnTo))) / (r.lookAhead - r.bodyHeight);
    s.turn = Math.min(1, Math.max((s.turn || 0) + (r.speed * dt * go) / r.turnDistance, byGap));
    const ease = s.turn * s.turn * (3 - 2 * s.turn);
    s.up = v.norm(v.lerp(s.surf, s.turnTo, ease));
    if (s.turn >= 1) { s.surf = s.turnTo; s.turnTo = null; s.turn = 0; }
  } else {
    s.up = s.surf.slice();
  }
  s.fwd = v.norm(v.cross(s.up, s.right));
  // stay exactly bodyHeight off the surface we are on, and at least bodyHeight off every other wall
  const on = plane(s.surf);
  s.p = v.add(s.p, v.mul(on.n, r.bodyHeight - gap(on)));
  for (const pl of s.room.planes) if (gap(pl) < r.bodyHeight) s.p = v.add(s.p, v.mul(pl.n, r.bodyHeight - gap(pl)));
  // 3. feet: finish steps, then let a pair start a new one
  const lifted = (k) => !!s.feet[k].stepping;
  for (const [k, f] of Object.entries(s.feet)) {
    if (f.stepping) {
      f.stepping.u += dt / r.stepTime;
      if (f.stepping.u >= 1) { f.planted = f.stepping.to; f.normal = f.stepping.n; f.plantedAt = f.planted; f.stepping = null; s.log.steps++; }
    }
  }
  for (const [pair, legs] of Object.entries(PAIRS)) {
    const other = PAIRS[pair === "A" ? "B" : "A"];
    if (other.some(lifted) || legs.some(lifted)) continue;
    const want = legs.map((k) => [k, idealTarget(s, k)]);
    // step when a foot is left too far behind, or when its planted point is getting out of the leg's reach
    // (measured: at the floor->wall corner the body pitches up and planted feet ended up 323 frames out of reach)
    const tooFar = (k) => v.dist(hipWorld(s, k), s.feet[k].planted) > 0.9 * (r.thigh + r.shin);
    if (want.some(([k, t]) => t && (v.dist(t.point, s.feet[k].planted) > r.stepDistance || tooFar(k)))) {
      for (const [k, t] of want) if (t) s.feet[k].stepping = { from: s.feet[k].planted, to: t.point, n: t.normal, u: 0 };
      break; // one pair per frame
    }
  }
  if (PAIRS.A.some(lifted) && PAIRS.B.some(lifted)) s.log.pairViolations++;
  // 4. IK for every leg; a planted foot must stay exactly where it was put
  s.legs = {};
  for (const [k, f] of Object.entries(s.feet)) {
    let tgt = f.planted;
    if (f.stepping) {
      const u = Math.min(1, f.stepping.u);
      tgt = v.add(v.lerp(f.stepping.from, f.stepping.to, u), v.mul(f.stepping.n, r.lift * Math.sin(Math.PI * u)));
    }
    const hip = hipWorld(s, k), side = Math.sign(r.hips[k][2]);
    const pole = v.add(v.mul(s.up, 1), v.mul(s.right, side * 1.5));
    const ik = twoBoneIK(hip, tgt, r.thigh, r.shin, pole);
    // reach is tracked separately for planted feet (must always reach: that is what "no sliding" needs) and for
    // feet in the air (a swing arc may briefly pass beyond reach; the foot then trails its arc point)
    const ratio = v.dist(hip, tgt) / (r.thigh + r.shin);
    if (f.stepping) { s.log.swingBeyondReach += ratio > 1 ? 1 : 0; s.log.worstSwingReach = Math.max(s.log.worstSwingReach, ratio); }
    else { s.log.unreachable += ik.reached ? 0 : 1; s.log.worstReach = Math.max(s.log.worstReach, ratio); }
    // foot slide = how far the leg's actual foot (after IK) is from where the foot was planted
    if (!f.stepping) s.log.maxPlantedSlide = Math.max(s.log.maxPlantedSlide, v.dist(ik.foot, f.planted));
    s.legs[k] = { hip, knee: ik.knee, foot: ik.foot, target: tgt, planted: !f.stepping };
  }
  // 5. tail: each point keeps its distance to the one in front (follows, swings, settles)
  // Each point keeps its segment length to the one in front and stays inside the room. The room is a convex
  // box, so: point the segment away from any wall it would cross (drop the into-wall part of its direction),
  // then restore the length. (Measured: pushing a point out of a wall stretched segments by 31 mm; restoring the
  // length afterwards put points back through the wall by 40 mm.)
  const lo = s.room.min.map((m) => m + 0.005), hi = s.room.max.map((m) => m - 0.005);
  // the tail root sits behind the body; just after a corner "behind" can be inside the floor (measured -40 mm)
  let lead = v.sub(s.p, v.mul(s.fwd, 0.1)).map((c, ax) => Math.min(hi[ax], Math.max(lo[ax], c)));
  s.tailRoot = lead;
  for (let i = 0; i < s.tail.length; i++) {
    let d = v.norm(v.sub(s.tail[i], lead));
    for (let pass = 0; pass < 3; pass++) {
      const q = v.add(lead, v.mul(d, r.tailSegment));
      let changed = false;
      for (let ax = 0; ax < 3; ax++) {
        if ((q[ax] < lo[ax] && d[ax] < 0) || (q[ax] > hi[ax] && d[ax] > 0)) { d[ax] = 0; changed = true; }
      }
      if (!changed) break;
      d = v.norm(d);
    }
    s.tail[i] = v.add(lead, v.mul(d, r.tailSegment));
    lead = s.tail[i];
  }
  s.t += dt; s.frame++;
  return s;
}

// Which surface the body is on: the room plane whose inward normal is closest to the body's up vector.
export function surfaceUnder(s) {
  let best = null;
  for (const p of s.room.planes) { const d = v.dot(p.n, s.up); if (!best || d > best.d) best = { name: p.name, d }; }
  return best;
}
