// The shapes the particles can hold: where each particle sits on a sledgehammer or a radiant star, and how each shape moves.
// No drawing and no library, so the tests run it in Node. Lengths in metres.
const TAU = Math.PI * 2, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), ease = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export const HAMMER = {grip: 1.32, over: .16, handle: .05, head: [.40, .19, .19], bevel: .055, slam: .95, hit: .46};      // head: half sizes; over: handle beyond the grip; hit: second of the slam when it lands
export const STAR = {points: 5, out: 1.0, inn: .42, thick: .24, height: 1.75, rays: .17, reach: .85, nova: .8};      // rays: share of the particles that stream outward
/** Points on the hammer, head at the origin and handle up +y: {p, n, part, up}. */
export function hammerPoints(count, rnd) {
  const {grip, over, handle, head: [a, b, c], bevel} = HAMMER, L = grip + over, side = TAU * handle * (L - b), collar = TAU * .085 * .16, shell = 8 * a * (b + c) + 8 * b * c, out = [];
  for (let i = 0; i < count; i++) {
    let r = (i + rnd()) / count * (side * 1.25 + collar + shell), p, n, part;
    if (r < side * 1.25) { const t = rnd() * TAU, y = b + (L - b) * rnd(), k = handle * (1 + .35 * ease(L - .12, L, y)); p = [Math.cos(t) * k, y, Math.sin(t) * k]; n = [Math.cos(t), 0, Math.sin(t)]; part = 'handle'; }
    else if (r < side * 1.25 + collar) { const t = rnd() * TAU; p = [Math.cos(t) * .085, b + rnd() * .1, Math.sin(t) * .085]; n = [Math.cos(t), 0, Math.sin(t)]; part = 'collar'; }
    else {      // a block with cut edges and a slightly wider striking face at each end
      const u = rnd() * 2 - 1, v = rnd() * 2 - 1, f = rnd() * shell, s = rnd() < .5 ? -1 : 1; if (f < 8 * b * c) { p = [s * a, u * b, v * c]; n = [s, 0, 0]; part = 'face'; } else if (f < 8 * b * c + 8 * a * b) { p = [u * a, v * b, s * c]; n = [0, 0, s]; part = 'head'; } else { p = [u * a, s * b, v * c]; n = [0, s, 0]; part = 'head'; }
      const over_ = Math.abs(p[1]) + Math.abs(p[2]) - (b + c - bevel); if (over_ > 0) { p[1] -= Math.sign(p[1]) * over_ / 2; p[2] -= Math.sign(p[2]) * over_ / 2; if (part === 'head') n = [0, Math.sign(p[1]) * Math.SQRT1_2, Math.sign(p[2]) * Math.SQRT1_2]; } const neck = 1 - .13 * ease(.86, .70, Math.abs(p[0]) / a) * ease(.15, .45, Math.abs(p[0]) / a); p[1] *= neck; p[2] *= neck;
    } out.push({p, n, part, up: 0});
  } return rank(out);
}
/** Points on the star, centre at the origin, facing +z and -z. Ray particles have `ray`: {a, t} and no fixed place. */
export function starPoints(count, rnd) {
  const {points, out: R, inn, thick, rays} = STAR, tip = k => { const a = Math.PI / 2 + k * Math.PI / points, r = k % 2 ? inn : R; return [Math.cos(a) * r, Math.sin(a) * r, 0]; }, out = [];
  for (let i = 0; i < count; i++) {
    if (rnd() < rays) { const k = Math.floor(rnd() * points * 4), a = Math.PI / 2 + k * TAU / (points * 4) + (rnd() - .5) * .05, long = k % 4 === 0 ? 1 : k % 2 ? .45 : .72; out.push({p: [Math.cos(a) * R, Math.sin(a) * R, 0], n: [0, 0, rnd() < .5 ? 1 : -1], part: 'ray', ray: {a, t: rnd(), long, from: k % 4 === 0 ? R * .98 : k % 4 === 2 ? inn * 1.05 : .66}, up: 0}); continue; }
    const k = Math.floor(rnd() * points * 2), s = rnd() < .5 ? -1 : 1, A = [0, 0, s * thick], B = tip(k), C = tip(k + 1); let u = rnd(), v = rnd(); if (u + v > 1) { u = 1 - u; v = 1 - v; } const p = [0, 1, 2].map(q => A[q] + (B[q] - A[q]) * u + (C[q] - A[q]) * v), e = [0, 1, 2].map(q => B[q] - A[q]), f = [0, 1, 2].map(q => C[q] - A[q]); let n = [e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]]; const l = Math.hypot(...n) * (Math.sign(n[2]) === s ? 1 : -1); n = n.map(x => x / l); out.push({p, n, part: 'star', up: 0});
  } return rank(out);
}
/** `up`: 0 for the lowest particle to 1 for the highest, which sets who settles first. */
function rank(list) { const y = list.map(o => o.p[1]), a = Math.min(...y), b = Math.max(...y); for (const o of list) o.up = (o.p[1] - a) / (b - a); return list; }
/** Where a ray particle is now, and how big (0 at both ends, so it never pops). */
export function rayAt(o, t) { const u = (o.ray.t + t * .42) % 1, r = o.ray.from + STAR.reach * o.ray.long * u; return {p: [Math.cos(o.ray.a) * r, Math.sin(o.ray.a) * r, 0], size: Math.sin(Math.PI * u) ** .7 * (1.1 - .5 * u)}; }

/** Grip height at which the lowest corner of the head just touches the ground. */
function touch(pitch, turn) { const [a, b, c] = HAMMER.head; let y = 0; for (const x of [-a, a]) for (const e of [-b, b]) for (const z of [-c, c]) y = Math.max(y, (HAMMER.grip - e) * Math.cos(pitch) + (-Math.sin(turn) * x + Math.cos(turn) * z) * Math.sin(pitch)); return y; }
/** The hammer's pose. go: share of full speed, hop: hop phase, slam: seconds since the slam began, or null.
 *  y: grip height, pitch: swing about the sideways axis (0 head down, negative back and over), turn: which way the head points. */
export function hammerPose(go, hop, slam) {
  const rest = HAMMER.grip + HAMMER.head[1], h = Math.abs(Math.sin(hop * Math.PI)); if (slam === null) return {y: rest + .3 * h * go, pitch: -.30 * go + .16 * go * Math.sin(hop * TAU), turn: 0};
  const D = Math.PI / 180, land = -(360 - 80), t = slam, H = HAMMER.hit, low = HAMMER.head[0] + HAMMER.grip * Math.cos(80 * D);      // on landing the striking face is flat on the ground
  const back = ease(0, .30, t), over = clamp((t - .30) / (H - .30), 0, 1) ** 1.7, home = ease(H + .16, HAMMER.slam, t);
  const pitch = (-140 * back + (land + 140) * over + (-360 - land) * home) * D, turn = Math.PI / 2 * (ease(0, .24, t) - ease(H + .2, HAMMER.slam, t));
  return {pitch, turn, y: Math.max(touch(pitch, turn), rest + (2.05 - rest) * back + (low - 2.05) * over + (rest - low) * home)};
}
/** The star's size and brightness; nova: seconds since the burst began, or null. */
export function starPulse(t, nova) { const b = 1 + .025 * Math.sin(t * 2.4); if (nova === null) return {scale: b, glow: 1 + .12 * Math.sin(t * 3.1)}; const u = nova / STAR.nova; return {scale: b * (1 - .3 * ease(0, .28, u) + .75 * ease(.28, .42, u) - .45 * ease(.42, 1, u)), glow: 1 + 2.6 * ease(.2, .36, u) * (1 - ease(.4, 1, u))}; }
