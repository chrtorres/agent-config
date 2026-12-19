// A body made of rigid chunks: it breaks into rubble that falls, tumbles and piles up under gravity,
// travels as a rockslide, leaps as a cloud of stones and stacks itself back into a shape.
// No drawing and no library, so tests/rubble.test.mjs runs it in Node; the page draws it.
//
// Every body chunk has a place on the current shape (`goal`, `goalQ`, set by the page each step) and is in one state:
//   LOCK  sits on its place.          FREE  real physics: gravity, bounce, friction, other chunks, sleep.
//   FLY   a thrown stone: gravity plus a light correction so it lands near a moving target.
//   HOME  arcs from where it lies to its place, bottom of the shape first.
// Debris chunks (after the body chunks) are only ever FREE, live for a while and shrink away.
export const OFF = 0, LOCK = 1, FLY = 2, FREE = 3, HOME = 4;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export const RUB = {
  gravity: 16, bounce: .18, friction: 11, spin: .55, sleep: .14,      // stones: m/s², share of speed kept on a hard landing, ground drag per second
  break: .24, jag: .1,                    // seconds from the top of a shape to its bottom; height of the broken edge in metres
  dash: 15, jump: 9.5, hop: [.2, .4], rest: [.03, .14], pile: .62, lead: 1,      // rockslide: each stone rests, then is thrown to land where the head will be
  build: .5, flight: [.24, .36], arc: [.22, .38],      // rebuild: spread of start times bottom to top; flight time; arc height
  debris: 520,
};
export function random(seed) { let s = seed >>> 0 || 1; return () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return (s >>> 0) / 4294967296; }; }
/** The jagged edge where the body is broken: 0..1 per 12.5 cm cell. The same sum runs in the page's shader. */
export function jag(x, y, z) {
  const f = v => { const a = Math.floor(v * 8) * .1031; return a - Math.floor(a); }; let a = f(x), b = f(y), c = f(z); const d = a * (c + 31.32) + b * (b + 31.32) + c * (a + 31.32); a += d; b += d; c += d; const r = (a + b) * c; return r - Math.floor(r);
}
export const key = (s, i) => { const a = i * 3; return s.goal[a + 1] + jag(s.goal[a], s.goal[a + 1], s.goal[a + 2]) * RUB.jag; };

/** n body chunks with sizes size[i] in metres (about the chunk's width). */
export function createRubble(size, seed = 9) {
  const n = size.length, m = n + RUB.debris, rnd = random(seed), f = k => new Float32Array(m * k);
  const s = {n, m, rnd, mode: 'whole', since: 0, cut: 99, p: f(3), v: f(3), q: f(4), w: f(3), r: f(1), size: f(1), state: new Uint8Array(m), age: f(1), T: f(1), a: f(3), aq: f(4), arc: f(1), off: f(2), wait: f(1), still: f(1), gather: new Uint8Array(m), touch: new Uint8Array(m), life: f(1), tag: new Uint8Array(m), loft: new Uint8Array(m), start: new Float32Array(n),
    goal: new Float32Array(n * 3), goalQ: new Float32Array(n * 4), head: {x: 0, y: 0, z: 0}, vel: {x: 0, y: 0, z: 0}, moving: false, next: 0, hits: 0};
  for (let i = 0; i < m; i++) { s.size[i] = i < n ? size[i] : 0; s.r[i] = s.size[i] * .5; s.q[i * 4 + 3] = 1; const a = rnd() * 6.283, d = Math.sqrt(rnd()); s.off.set([Math.cos(a) * d, Math.sin(a) * d], i * 2); s.wait[i] = RUB.rest[0] + (RUB.rest[1] - RUB.rest[0]) * rnd(); s.state[i] = i < n ? LOCK : OFF; }
  for (let i = 0; i < n; i++) s.goalQ[i * 4 + 3] = 1;
  return s;
}
/** Share of the body chunks on their places. */
export const whole = s => { let k = 0; for (let i = 0; i < s.n; i++) k += s.state[i] === LOCK; return k / s.n; };

const free = (s, i) => { s.state[i] = FREE; s.age[i] = 0; s.still[i] = 0; s.loft[i] = 0; };
/** Break the shape from the top down. vel: how the body was moving, so the pieces keep going. */
export function crumble(s, vel = {x: 0, y: 0, z: 0}) {
  if (s.mode === 'break' || s.mode === 'rubble') return; let top = -99, low = 99; for (let i = 0; i < s.n; i++) { const k = key(s, i); top = Math.max(top, k); low = Math.min(low, k); }
  for (let i = 0; i < s.n; i++) if (s.state[i] === HOME) { free(s, i); const a = i * 3; s.v[a] = vel.x; s.v[a + 1] = 0; s.v[a + 2] = vel.z; }
  Object.assign(s, {mode: 'break', since: 0, top: top + .01, low: low - .05, cut: top + .01, carry: {...vel}});
}
/** Every chunk back to its place, from the bottom of the shape up. */
export function build(s) {
  if (s.mode === 'whole' || s.mode === 'build') return; let lo = 99, hi = -99; for (let i = 0; i < s.n; i++) { const k = key(s, i); lo = Math.min(lo, k); hi = Math.max(hi, k); }
  for (let i = 0; i < s.n; i++) s.start[i] = (key(s, i) - lo) / Math.max(.2, hi - lo) * RUB.build + .04 * s.rnd();
  s.mode = 'build'; s.since = 0;
}
/** The rubble jumps: every stone is thrown with the head, the higher ones a little later and slower, so they come down as a column. */
export function leap(s, vy) {
  const H = s.head; for (let i = 0; i < s.n; i++) { const st = s.state[i]; if (st !== FREE && st !== FLY) continue; const a = i * 3, late = s.rnd(); s.state[i] = FLY; s.loft[i] = 1; s.age[i] = 0; s.T[i] = 9; s.v[a] = s.vel.x * (.82 + .2 * late) + (H.x - s.p[a]) * 1.4 + (s.rnd() - .5) * 1.2; s.v[a + 1] = vy * (.72 + .3 * (1 - late)); s.v[a + 2] = s.vel.z * (.82 + .2 * late) + (H.z - s.p[a + 2]) * 1.4 + (s.rnd() - .5) * 1.2; }
}
/** Throw `count` loose stones from around (x, y, z). tag says what they are made of, for the page's colours. */
export function spray(s, count, x, y, z, {up = 3, out = 2, wide = .3, life = 1.6, vx = 0, vz = 0, size = [.03, .07], tag = 0} = {}) {
  for (let c = 0; c < count; c++) {
    const i = s.n + s.next, a = i * 3; s.next = (s.next + 1) % RUB.debris; const t = s.rnd() * 6.283, d = wide * Math.sqrt(s.rnd()), o = out * (.3 + s.rnd()), k = size[0] + (size[1] - size[0]) * s.rnd() ** 2;
    s.p.set([x + Math.cos(t) * d, Math.max(y, k * .6), z + Math.sin(t) * d], a); s.v.set([vx + Math.cos(t) * o, up * (.3 + .9 * s.rnd()), vz + Math.sin(t) * o], a); s.w.set([(s.rnd() - .5) * 24, (s.rnd() - .5) * 24, (s.rnd() - .5) * 24], a);
    s.size[i] = k; s.r[i] = k * .5; s.life[i] = life * (.6 + .8 * s.rnd()); s.tag[i] = tag; free(s, i);
  }
}

const turn = (s, i, dt) => {      // q += ½ ω q dt
  const a = i * 4, b = i * 3, x = s.w[b] * dt * .5, y = s.w[b + 1] * dt * .5, z = s.w[b + 2] * dt * .5, q = s.q, qx = q[a], qy = q[a + 1], qz = q[a + 2], qw = q[a + 3];
  q[a] += x * qw + y * qz - z * qy; q[a + 1] += y * qw + z * qx - x * qz; q[a + 2] += z * qw + x * qy - y * qx; q[a + 3] += -x * qx - y * qy - z * qz; const l = Math.hypot(q[a], q[a + 1], q[a + 2], q[a + 3]); for (let k = 0; k < 4; k++) q[a + k] /= l;
};
function slerp(out, o, A, ai, B, bi, t) {
  let ax = A[ai], ay = A[ai + 1], az = A[ai + 2], aw = A[ai + 3], bx = B[bi], by = B[bi + 1], bz = B[bi + 2], bw = B[bi + 3], c = ax * bx + ay * by + az * bz + aw * bw; if (c < 0) { bx = -bx; by = -by; bz = -bz; bw = -bw; c = -c; }
  let k0 = 1 - t, k1 = t; if (c < .9995) { const h = Math.acos(c), sn = Math.sin(h); k0 = Math.sin(k0 * h) / sn; k1 = Math.sin(k1 * h) / sn; }
  out[o] = ax * k0 + bx * k1; out[o + 1] = ay * k0 + by * k1; out[o + 2] = az * k0 + bz * k1; out[o + 3] = aw * k0 + bw * k1; const l = Math.hypot(out[o], out[o + 1], out[o + 2], out[o + 3]); for (let k = 0; k < 4; k++) out[o + k] /= l;
}
/** Send chunk i flying so it lands on the ground at (tx, tz) in T seconds. */
function throwTo(s, i, tx, tz, T) {
  const a = i * 3, g = RUB.gravity, ty = s.r[i]; s.state[i] = FLY; s.loft[i] = 0; s.age[i] = 0; s.T[i] = T; s.v[a] = (tx - s.p[a]) / T; s.v[a + 1] = (ty - s.p[a + 1]) / T + .5 * g * T; s.v[a + 2] = (tz - s.p[a + 2]) / T;
  s.w[a] += (s.rnd() - .5) * 16; s.w[a + 1] += (s.rnd() - .5) * 10; s.w[a + 2] += (s.rnd() - .5) * 16;
}
const target = (s, i, T, out) => { const H = s.head, V = s.vel, o = i * 2, R = RUB.pile * (s.moving ? 1.15 : 1), sp = Math.hypot(V.x, V.z) || 1; out[0] = H.x + V.x * T * RUB.lead + s.off[o] * R + V.x / sp * (s.moving ? .35 : 0); out[1] = H.z + V.z * T * RUB.lead + s.off[o + 1] * R + V.z / sp * (s.moving ? .35 : 0); return out; };
const tgt = [0, 0];

// ------------------------------------------------------------------ collisions between loose stones
// A grid on the ground plane, just big enough for where the stones are (heaps are low, so 9 cells beat 27). Two passes push stones apart; only the first exchanges speed.
const CELLS = 1 << 15, cellHead = new Int32Array(CELLS), cellNext = new Int32Array(1 << 14), cx_ = new Int32Array(1 << 14), cz_ = new Int32Array(1 << 14), zz = new Uint8Array(1 << 14);
function collide(s, list, count, pass) {
  const {p, v, r} = s; let big = 0, x0 = 1e9, z0 = 1e9, x1 = -1e9, z1 = -1e9; for (let k = 0; k < count; k++) { const i = list[k], a = i * 3; big = Math.max(big, r[i]); x0 = Math.min(x0, p[a]); x1 = Math.max(x1, p[a]); z0 = Math.min(z0, p[a + 2]); z1 = Math.max(z1, p[a + 2]); }
  let h = Math.max(.02, big * 2); while (((x1 - x0) / h + 3) * ((z1 - z0) / h + 3) > CELLS) h *= 1.5; const W = Math.floor((x1 - x0) / h) + 3, D = Math.floor((z1 - z0) / h) + 3; cellHead.fill(-1, 0, W * D);
  for (let k = 0; k < count; k++) { const i = list[k], x = Math.floor((p[i * 3] - x0) / h) + 1, z = Math.floor((p[i * 3 + 2] - z0) / h) + 1, c = x + z * W; cx_[k] = x; cz_[k] = z; zz[k] = s.still[i] > .3 ? 1 : 0; cellNext[k] = cellHead[c]; cellHead[c] = k; }
  for (let k = 0; k < count; k++) {      // only awake stones look for neighbours; a sleeping one does not give way, so heaps stand
    if (zz[k]) continue; const i = list[k], a = i * 3, ri = r[i], mi = ri * ri * ri;
    for (let dx = -1; dx <= 1; dx++) for (let dz = -1; dz <= 1; dz++) {
      for (let e = cellHead[cx_[k] + dx + (cz_[k] + dz) * W]; e >= 0; e = cellNext[e]) {
        const sj = zz[e]; if (!sj && e <= k) continue; const j = list[e], b = j * 3, nx = p[b] - p[a], ny = p[b + 1] - p[a + 1], nz = p[b + 2] - p[a + 2], R = ri + r[j], d2 = nx * nx + ny * ny + nz * nz; if (d2 >= R * R || d2 < 1e-12) continue;
        const d = Math.sqrt(d2), ux = nx / d, uy = ny / d, uz = nz / d, mj = sj ? 1e9 : r[j] * r[j] * r[j], M = mi + mj, o = R - d;
        p[a] -= ux * o * mj / M; p[a + 1] -= uy * o * mj / M; p[a + 2] -= uz * o * mj / M; p[b] += ux * o * mi / M; p[b + 1] += uy * o * mi / M; p[b + 2] += uz * o * mi / M;
        if (uy > .35) s.touch[j] = 1; else if (uy < -.35) s.touch[i] = 1; if (pass) continue;
        const rx = v[b] - v[a], ry = v[b + 1] - v[a + 1], rz = v[b + 2] - v[a + 2], vn = rx * ux + ry * uy + rz * uz; s.hits++;
        if (vn < 0) { const e_ = vn < -1.5 ? RUB.bounce : 0, J = -(1 + e_) * vn / (1 / mi + 1 / mj), tx = rx - vn * ux, ty = ry - vn * uy, tz = rz - vn * uz, f = .35 * (mi * mj / M); v[a] -= (J * ux - f * tx) / mi; v[a + 1] -= (J * uy - f * ty) / mi; v[a + 2] -= (J * uz - f * tz) / mi; v[b] += (J * ux - f * tx) / mj; v[b + 1] += (J * uy - f * ty) / mj; v[b + 2] += (J * uz - f * tz) / mj; if (vn < -1.5) s.still[j] = 0; }
      }
    }
  }
  for (let k = 0; k < count; k++) { const i = list[k]; if (p[i * 3 + 1] < r[i]) { p[i * 3 + 1] = r[i]; if (v[i * 3 + 1] < 0) v[i * 3 + 1] = 0; s.touch[i] = 1; } }
}
const loose = new Int32Array(1 << 14);

/** One step. Move s.head and s.vel first; the page sets goal and goalQ for every body chunk. */
export function stepRubble(s, dt) {
  s.since += dt; const {p, v, q, w, r, state, goal, goalQ} = s, g = RUB.gravity, H = s.head;
  // break: each chunk above the edge lets go, with a little push out, the body's speed, and a slump inward so the heap has no hollow middle
  if (s.mode === 'break') { s.cut = s.top - (s.top - s.low) * s.since / RUB.break; for (let i = 0; i < s.n; i++) if (state[i] === LOCK && key(s, i) > s.cut) { free(s, i); const a = i * 3, b = i * 4, nx = 2 * (q[b] * q[b + 1] - q[b + 3] * q[b + 2]), ny = 1 - 2 * (q[b] * q[b] + q[b + 2] * q[b + 2]), nz = 2 * (q[b + 1] * q[b + 2] + q[b + 3] * q[b]), kick = .05 + .35 * s.rnd(); v[a] += nx * kick + s.carry.x * .6 + (H.x - p[a]) * 1.6; v[a + 1] += ny * kick * .3 - .4; v[a + 2] += nz * kick + s.carry.z * .6 + (H.z - p[a + 2]) * 1.6; w[a] = (s.rnd() - .5) * 8; w[a + 1] = (s.rnd() - .5) * 5; w[a + 2] = (s.rnd() - .5) * 8; s.gather[i] = 0; } if (s.since > RUB.break) { s.mode = 'rubble'; s.cut = -99; } }
  if (s.mode === 'build') { let low = 99, all = true; for (let i = 0; i < s.n; i++) { const st = state[i]; if (st !== LOCK) { all = false; low = Math.min(low, key(s, i)); } if ((st === FREE || st === FLY) && s.since >= s.start[i]) { const a = i * 3; state[i] = HOME; s.age[i] = 0; s.a.set([p[a], p[a + 1], p[a + 2]], a); s.aq.set(q.subarray(i * 4, i * 4 + 4), i * 4); const d = Math.hypot(goal[a] - p[a], goal[a + 2] - p[a + 2]); s.T[i] = RUB.flight[0] + (RUB.flight[1] - RUB.flight[0]) * s.rnd() + .03 * Math.min(4, d); s.arc[i] = RUB.arc[0] + (RUB.arc[1] - RUB.arc[0]) * s.rnd() + .05 * Math.min(4, d); } } s.cut = all ? 99 : low - .002; if (all) s.mode = 'whole'; }
  else if (s.mode === 'whole') s.cut = 99;
  let count = 0;
  for (let i = 0; i < s.m; i++) {
    const st = state[i]; if (st === OFF) continue; const a = i * 3; s.age[i] += dt;
    // LOCK: a place that jumps (first frame, a teleport) gives no speed
    if (st === LOCK) { const jump = Math.abs(goal[a] - p[a]) + Math.abs(goal[a + 1] - p[a + 1]) + Math.abs(goal[a + 2] - p[a + 2]) > .3; for (let k = 0; k < 3; k++) { v[a + k] = jump ? 0 : v[a + k] + ((goal[a + k] - p[a + k]) / dt - v[a + k]) * .4; p[a + k] = goal[a + k]; } q.set(goalQ.subarray(i * 4, i * 4 + 4), i * 4); w[a] = w[a + 1] = w[a + 2] = 0; continue; }
    if (st === HOME) { const u = Math.min(1, s.age[i] / s.T[i]), e = u * u * (3 - 2 * u), h = s.arc[i] * 4 * u * (1 - u); for (let k = 0; k < 3; k++) { const was = p[a + k]; p[a + k] = s.a[a + k] + (goal[a + k] - s.a[a + k]) * (k === 1 ? u : e) + (k === 1 ? h : 0); v[a + k] = (p[a + k] - was) / dt; } slerp(q, i * 4, s.aq, i * 4, goalQ, i * 4, smooth(.1, .9, u)); if (u >= 1) { state[i] = LOCK; s.age[i] = 0; } continue; }
    v[a + 1] -= g * dt;
    if (st === FLY) {
      if (s.loft[i]) { if (v[a + 1] < 0 && p[a + 1] < H.y + .4) free(s, i); }
      else { const left = s.T[i] - s.age[i]; if (left > .04) { target(s, i, left, tgt); const k = 1 - Math.exp(-dt * 5); v[a] += ((tgt[0] - p[a]) / left - v[a]) * k; v[a + 2] += ((tgt[1] - p[a + 2]) / left - v[a + 2]) * k; } if (left < 0 || (v[a + 1] < 0 && p[a + 1] < r[i] * 3)) free(s, i); }
      for (let k = 0; k < 3; k++) p[a + k] += v[a + k] * dt; turn(s, i, dt); if (p[a + 1] < r[i]) { p[a + 1] = r[i]; free(s, i); } continue;
    }
    // FREE: a real stone
    if (i >= s.n) { s.life[i] -= dt; if (s.life[i] <= 0) { state[i] = OFF; continue; } }
    const sleeping = s.still[i] > .3; if (!sleeping) { for (let k = 0; k < 3; k++) p[a + k] += v[a + k] * dt; turn(s, i, dt); } else { v[a] = v[a + 1] = v[a + 2] = 0; }
    s.touch[i] = sleeping ? 1 : 0; if (p[a + 1] < r[i]) {      // a sleeping stone fell asleep on something
    p[a + 1] = r[i]; if (v[a + 1] < 0) v[a + 1] = v[a + 1] < -1.5 ? -v[a + 1] * RUB.bounce : 0; s.touch[i] = 1; }
    loose[count++] = i;
  }
  if (count) { collide(s, loose, count, 0); collide(s, loose, count, 1); }
  for (let c = 0; c < count; c++) {
    const i = loose[c], a = i * 3; if (!s.touch[i]) { w[a] *= .999; continue; }
    const drag = Math.exp(-dt * RUB.friction); v[a] *= drag; v[a + 2] *= drag; const sp = Math.hypot(v[a], v[a + 1], v[a + 2]), k = RUB.spin;      // a stone on something rolls a little, then stops
    w[a] += (v[a + 2] / r[i] - w[a]) * k; w[a + 1] *= drag; w[a + 2] += (-v[a] / r[i] - w[a + 2]) * k; if (sp < RUB.sleep) s.still[i] += dt; else s.still[i] = 0;
    if (i >= s.n || s.mode !== 'rubble' || s.age[i] < s.wait[i]) continue;
    const dx = H.x - p[a], dz = H.z - p[a + 2], d = Math.hypot(dx, dz);      // the rockslide: rested stones are thrown on
    if (s.moving) { s.gather[i] = 0; const T = RUB.hop[0] + (RUB.hop[1] - RUB.hop[0]) * s.rnd() + .03 * Math.min(6, d); target(s, i, T, tgt); throwTo(s, i, tgt[0], tgt[1], T); }
    else if (d > RUB.pile * 1.25 && s.gather[i] < 1 && s.still[i] > .1) { s.gather[i]++; const T = .3 + .08 * Math.sqrt(d), o = i * 2; throwTo(s, i, H.x + s.off[o] * RUB.pile * .45, H.z + s.off[o + 1] * RUB.pile * .45, T); }      // a stone that rolled off the heap is tossed back on top, once
  }
}
