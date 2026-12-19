// A shape made of particles that comes apart, travels as a swarm and grows into the same or another shape.
// No drawing and no library, so the tests run it in Node; app/index.html draws it on a plain canvas.
//
// Every particle knows its place on the skin and one number, its lag. On the body it sits on the skin. In the swarm it
// chases the spot where the head was `lag` seconds ago, so a fast head pulls a snake and a head at rest gathers a ball.
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export const SWARM = {
  count: 5200, loose: 1400, length: .084, lift: .05,
  release: .11, scatter: .04,            // head first, feet this many seconds later, with this much disorder
  lag: .5, lagBend: 2.6,                // longest lag in seconds; the bend keeps most particles near the front
  ball: .46, tube: .56,                  // ball radius in metres; how much it narrows at full speed
  gather: .12, rebuild: .42, grip: .2,   // pile up first, then top to bottom, each particle settling in `grip` seconds
  dash: 19, jump: 10.5, gravity: 19, hover: 1.05,
};
export function random(seed) { let s = seed >>> 0 || 1; return () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return (s >>> 0) / 4294967296; }; }

/** `height[i]` is each particle's height on the body, 0 feet to 1 head. */
export function createSwarm(height, seed = 5) {
  const n = height.length, m = n + SWARM.loose, rnd = random(seed), f = k => new Float32Array(m * k), s = {n, m, rnd, height, mode: 'body', t: 0, since: 99, p: f(3), v: f(3), size: f(1), tumble: f(1), grip: f(1), off: f(3), lag: f(1), pull: f(1), life: f(1), skin: new Float32Array(n * 3), jitter: f(1), next: 0, pile: .34, trail: [], head: {x: 0, y: 1.1, z: 0}, speed: 0};
  for (let i = 0; i < m; i++) {
    const a = rnd() * 2 * Math.PI, c = rnd() * 2 - 1, r = Math.cbrt(.25 + .75 * rnd()), q = Math.sqrt(1 - c * c); s.off.set([Math.cos(a) * q * r, c * r, Math.sin(a) * q * r], i * 3);
    s.lag[i] = rnd() ** SWARM.lagBend * SWARM.lag; s.pull[i] = 16 + 26 * rnd(); s.jitter[i] = rnd(); s.tumble[i] = rnd() * 6; s.size[i] = i < n ? .75 + .5 * rnd() : 0; s.grip[i] = i < n ? 1 : 0;
  } return s;
}
const where = (s, ago) => {      // the head's place some time ago
  const T = s.trail, t = s.t - ago; let i = T.length - 1; while (i > 0 && T[i][0] > t) i--; const a = T[i], b = T[i + 1]; if (!b) return a; const k = clamp((t - a[0]) / (b[0] - a[0]), 0, 1); return [0, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k, a[3] + (b[3] - a[3]) * k];
};
/** Throw `count` loose particles from around (x, y, z); they tumble, fall and shrink away. */
export function shed(s, count, x, y, z, {up = 2, out = 1.5, wide = .4, life = 1.2, vx = 0, vz = 0} = {}) {
  for (let c = 0; c < count; c++) { const i = s.n + s.next; s.next = (s.next + 1) % SWARM.loose; const a = s.rnd() * 6.283, r = wide * Math.sqrt(s.rnd()), o = out * (.3 + s.rnd()); s.p.set([x + Math.cos(a) * r, y + (s.rnd() - .3) * wide, z + Math.sin(a) * r], i * 3); s.v.set([vx + Math.cos(a) * o, up * (.25 + .95 * s.rnd()), vz + Math.sin(a) * o], i * 3); s.life[i] = life * (.6 + .8 * s.rnd()); s.size[i] = .7 + .5 * s.rnd(); }
}
export function dissolve(s, head) { if (s.mode === 'swarm') return; s.mode = 'swarm'; s.since = 0; s.trail = [[s.t - 1, head.x, head.y, head.z]]; Object.assign(s.head, head); }
export function rebuild(s) { if (s.mode === 'body') return; s.mode = 'body'; s.since = 0; s.grip.fill(0, 0, s.n); }
/** 1 when the whole body is back on the skin, 0 when none of it is. */
export const whole = s => { let k = 0; for (let i = 0; i < s.n; i++) k += s.grip[i]; return k / s.n; };

/** One step. In swarm mode move s.head first. s.skin holds each particle's place on the posed skin, in metres. */
export function stepSwarm(s, dt) {
  s.t += dt; s.since += dt; const {p, v, off, skin} = s, H = s.head;
  if (s.mode === 'swarm') { const l = s.trail.at(-1); s.speed += (Math.hypot(H.x - l[1], H.y - l[2], H.z - l[3]) / Math.max(dt, s.t - l[0]) - s.speed) * (1 - Math.exp(-dt * 14)); s.trail.push([s.t, H.x, H.y, H.z]); while (s.trail.length > 2 && s.trail[1][0] < s.t - 1) s.trail.shift(); }
  const fast = smooth(2, 10, s.speed), spin = s.t * 2.6;
  for (let i = 0; i < s.n; i++) {
    const a = i * 3, j = s.jitter[i]; let tx, ty, tz, w = s.pull[i];
    if (s.mode === 'swarm') {
      const wait = (1 - s.height[i]) * SWARM.release + j * SWARM.scatter; if (s.since < wait) { for (let k = 0; k < 3; k++) { v[a + k] += ((skin[a + k] - p[a + k]) / dt - v[a + k]) * .5; p[a + k] = skin[a + k]; } continue; } s.grip[i] = 0;
      const q = where(s, s.lag[i] * (.18 + .82 * fast)), late = s.lag[i] / SWARM.lag, r = SWARM.ball * (1 - (1 - SWARM.tube) * fast) * (1 + .5 * late * fast) * (1 + .22 * Math.sin(s.t * 5 + off[a] * 4 + off[a + 1] * 5)), c = Math.cos(spin * (.6 + j)), d = Math.sin(spin * (.6 + j)); tx = q[1] + (off[a] * c - off[a + 2] * d) * r; ty = Math.max(.04, q[2] + off[a + 1] * r); tz = q[3] + (off[a] * d + off[a + 2] * c) * r;
      w *= .7 + .3 * smooth(0, .2, s.since - wait) + .9 * fast * (1 - late);
    } else {
      const wait = SWARM.gather + (1 - s.height[i]) * SWARM.rebuild * .8 + j * SWARM.rebuild * .35, on = s.since - wait;
      if (on < 0) { const r = SWARM.ball * (1 + .7 * j); tx = H.x + off[a] * r; ty = Math.max(.04, s.pile + off[a + 1] * r * .75); tz = H.z + off[a + 2] * r; w *= .7; }      // a pile where it landed
      else { s.grip[i] = smooth(0, SWARM.grip, on); tx = skin[a]; ty = skin[a + 1]; tz = skin[a + 2]; w = 24 + 12 * j; }
    }
    for (let k = 0; k < 3; k++) { const to = k ? k > 1 ? tz : ty : tx; v[a + k] += ((to - p[a + k]) * w * w - v[a + k] * 1.7 * w) * dt; p[a + k] += v[a + k] * dt; }
    if (p[a + 1] < .03) { p[a + 1] = .03; v[a + 1] = Math.abs(v[a + 1]) * .2; }
    const g = s.grip[i]; if (g > 0) { const k = g >= 1 ? 1 : 1 - Math.exp(-dt * 40 * g * g); for (let q = 0; q < 3; q++) { p[a + q] += (skin[a + q] - p[a + q]) * k; if (g >= 1) v[a + q] = 0; } } else s.tumble[i] += dt * Math.min(14, 1.5 + Math.hypot(v[a], v[a + 1], v[a + 2]) * .9);
  }
  for (let i = s.n; i < s.m; i++) {
    if (s.life[i] <= 0) { s.size[i] = 0; continue; } const a = i * 3, j = s.jitter[i]; s.life[i] -= dt; const down = p[a + 1] <= .04; v[a + 1] -= 9 * dt; const drag = Math.exp(-dt * (down ? 9 : 1.9)); for (let k = 0; k < 3; k++) v[a + k] *= drag;
    if (!down) { v[a] += Math.sin(s.t * 7 + j * 40) * 5 * dt; v[a + 2] += Math.cos(s.t * 6 + j * 70) * 5 * dt; s.tumble[i] += dt * (4 + 6 * j); } for (let k = 0; k < 3; k++) p[a + k] += v[a + k] * dt; if (p[a + 1] < .035) { p[a + 1] = .035; v[a + 1] = 0; } if (s.life[i] < .3) s.size[i] = Math.min(s.size[i], s.life[i] / .3);
  }
}
