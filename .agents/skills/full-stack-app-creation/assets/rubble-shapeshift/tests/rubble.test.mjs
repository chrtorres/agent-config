// node tests/rubble.test.mjs   (prints PASS or the failures)
// A stand-in body: a 1.8 m column of 2200 chunks. Run the browser check with the real figure as well.
import {RUB, LOCK, FREE, FLY, HOME, OFF, createRubble, stepRubble, crumble, build, leap, spray, whole, key} from '../app/rubble.js';
const fails = [], ok = (c, m) => { if (!c) fails.push(m); }, DT = 1 / 60, N = 2200;
const sizes = Array.from({length: N}, (_, i) => .045 + .03 * ((i * 7919) % 100) / 100);
function body(s, x = 0, z = 0) { for (let i = 0; i < N; i++) { const a = i * 2.399, h = i / N * 1.8, r = .2; s.goal.set([x + Math.cos(a) * r, .05 + h, z + Math.sin(a) * r], i * 3); const c = Math.cos(a / 2), sn = Math.sin(a / 2); s.goalQ.set([0, 0, 0, 1], i * 4); } }
const run = (s, sec, each) => { for (let t = 0; t < sec; t += DT) { each?.(t); stepRubble(s, DT); } };
const stats = s => { let bad = 0, low = 0, top = 0, far = 0, speed = 0, nan = 0; for (let i = 0; i < s.n; i++) { const a = i * 3, y = s.p[a + 1]; if (!Number.isFinite(y + s.p[a] + s.p[a + 2])) nan++; if (y < s.r[i] - 1e-3) low++; top = Math.max(top, y); far = Math.max(far, Math.hypot(s.p[a] - s.head.x, s.p[a + 2] - s.head.z)); speed += Math.hypot(s.v[a], s.v[a + 1], s.v[a + 2]) / s.n; } return {low, top, far, speed, nan}; };
const overlap = s => { const all = []; for (let i = 0; i < s.n; i++) for (let j = i + 1; j < s.n; j++) { const a = i * 3, b = j * 3, R = s.r[i] + s.r[j], d = Math.hypot(s.p[a] - s.p[b], s.p[a + 1] - s.p[b + 1], s.p[a + 2] - s.p[b + 2]); if (d < R) all.push((R - d) / R); } all.sort((a, b) => a - b); return {p95: all[Math.floor(all.length * .95)] ?? 0, worst: all.at(-1) ?? 0}; };
const fresh = () => { const s = createRubble(sizes, 3); body(s); stepRubble(s, DT); return s; };

{ // 1. Standing still: the body breaks from the top down and falls into a heap at the feet.
  const s = fresh(); crumble(s); let firstTop = null, firstLow = null; run(s, .3, t => { for (let i = 0; i < N; i++) if (s.state[i] === FREE) { if (s.goal[i * 3 + 1] > 1.6) firstTop ??= t; if (s.goal[i * 3 + 1] < .2) firstLow ??= t; } });
  ok(firstTop !== null && firstLow !== null && firstTop < firstLow, `break order: head first (top ${firstTop}, feet ${firstLow})`); ok(s.mode === 'rubble', `break ends as rubble (${s.mode})`);
  run(s, 3.8); const q = stats(s); ok(q.nan === 0, 'no NaN'); ok(q.low === 0, `${q.low} chunks under the ground`); ok(q.top < .75, `heap height ${q.top.toFixed(2)} m < 0.75`); ok(q.far < 1.6, `heap radius ${q.far.toFixed(2)} m < 1.6`); ok(q.speed < .2, `heap at rest (mean speed ${q.speed.toFixed(2)} m/s)`);
  const o = overlap(s); ok(o.p95 < .45, `touching stones sink into each other by under 45 % of their reach in 95 % of contacts (two push passes a step; more costs frame time) (${(o.p95 * 100).toFixed(0)} %, worst ${(o.worst * 100).toFixed(0)} %)`);
  let stacked = 0; for (let i = 0; i < N; i++) stacked += s.p[i * 3 + 1] > s.r[i] * 2.2; ok(stacked > N * .15, `a heap, not a carpet: ${stacked} stones resting on others`);
  console.log(`heap: top ${q.top.toFixed(2)} m, radius ${q.far.toFixed(2)} m, ${stacked} stacked, overlap p95 ${(o.p95 * 100).toFixed(0)} %`);
  // 2. Rebuild: every chunk back on its place, the bottom first, in about a second.
  build(s); const when = new Float32Array(N).fill(-1); let t = 0; while (s.mode !== 'whole' && t < 3) { stepRubble(s, DT); t += DT; for (let i = 0; i < N; i++) if (when[i] < 0 && s.state[i] === LOCK) when[i] = t; }
  ok(s.mode === 'whole' && whole(s) === 1, `rebuild completes (${s.mode}, ${whole(s)})`); ok(t < 1.3, `rebuild in ${t.toFixed(2)} s < 1.3`);
  const lowT = [], highT = []; for (let i = 0; i < N; i++) (s.goal[i * 3 + 1] < .6 ? lowT : s.goal[i * 3 + 1] > 1.3 ? highT : []).push(when[i]); const mean = l => l.reduce((a, b) => a + b, 0) / l.length; ok(mean(lowT) + .15 < mean(highT), `bottom settles before top (${mean(lowT).toFixed(2)} vs ${mean(highT).toFixed(2)} s)`);
  let cutOk = true; for (let i = 0; i < N; i++) if (key(s, i) < s.cut && s.state[i] !== LOCK) cutOk = false; ok(cutOk, 'the broken edge never shows a place whose chunk is not home');
  console.log(`rebuild ${t.toFixed(2)} s, bottom ${mean(lowT).toFixed(2)} s, top ${mean(highT).toFixed(2)} s`);
}
{ // 3. Rockslide: the head runs 15 m/s for 1.5 s and the stones keep up by being thrown on, not by floating.
  const s = fresh(); crumble(s, {x: 0, y: 0, z: -4}); run(s, .3); s.moving = true; s.vel = {x: 0, y: 0, z: -RUB.dash}; let airborneMax = 0, floating = 0;
  run(s, 1.5, () => { s.head.z -= RUB.dash * DT; let air = 0; for (let i = 0; i < N; i++) { if (s.state[i] === FLY) air++; if (s.state[i] === FREE && s.p[i * 3 + 1] > 1.2 && s.v[i * 3 + 1] > 0 && !s.touch[i]) floating++; } airborneMax = Math.max(airborneMax, air); });
  let near = 0; for (let i = 0; i < N; i++) near += Math.hypot(s.p[i * 3] - s.head.x, s.p[i * 3 + 2] - s.head.z) < 3.5; ok(near > N * .8, `${near} of ${N} stones within 3.5 m of a head moving 15 m/s`); ok(airborneMax > N * .3, `stones are thrown, at most ${airborneMax} in the air at once`);
  // stop: they pile up where it stopped
  s.moving = false; s.vel = {x: 0, y: 0, z: 0}; run(s, 3.8); const q = stats(s); ok(q.far < 1.9 && q.speed < .25, `stops into a heap (radius ${q.far.toFixed(2)} m, speed ${q.speed.toFixed(2)})`);
  console.log(`rockslide: ${near}/${N} keep up, ${airborneMax} airborne at peak; stop heap radius ${q.far.toFixed(2)} m`);
  // 4. Leap: thrown up with the head and coming down together
  s.vel = {x: 0, y: 0, z: -6}; s.moving = true; s.head.y = 0; leap(s, RUB.jump);      // the page counts a head in the air or running as moving
  let peak = 0, hy = 0, hv = RUB.jump; run(s, 1.4, () => { hv -= RUB.gravity * DT; hy = Math.max(0, hy + hv * DT); s.head.y = hy; s.head.z -= 6 * DT; let m = 0; for (let i = 0; i < N; i++) m += s.p[i * 3 + 1] / N; peak = Math.max(peak, m); });
  ok(peak > 1.3, `the cloud of stones rises (mean height ${peak.toFixed(2)} m)`); let near2 = 0; for (let i = 0; i < N; i++) near2 += Math.hypot(s.p[i * 3] - s.head.x, s.p[i * 3 + 2] - s.head.z) < 2.5; ok(near2 > N * .8, `lands together (${near2} within 2.5 m)`);
}
{ // 5. Debris lives, falls, stops and goes.
  const s = fresh(); spray(s, 300, 0, .2, 0, {up: 5, out: 4, life: 1}); ok([...s.state.slice(N)].filter(x => x === FREE).length === 300, 'debris thrown'); run(s, 2.5); ok([...s.state.slice(N)].every(x => x === OFF), 'debris gone after its life');
}
{ // 6. Same seed, same stones.
  const a = fresh(), b = fresh(); for (const s of [a, b]) { crumble(s); run(s, 1); } ok(a.p.every((x, i) => x === b.p[i]), 'deterministic');
}
{ // 7. Speed: one 1/60 s step (the page's rate) with every stone loose and full debris.
  const s = fresh(); crumble(s); run(s, .5); spray(s, RUB.debris, 0, .2, 0, {life: 9}); const t0 = performance.now(); run(s, .5); const ms = (performance.now() - t0) / 30; ok(ms < 8, `worst-case step ${ms.toFixed(2)} ms < 8 (the page check measures real frames)`); console.log(`step ${ms.toFixed(2)} ms with ${N} stones + ${RUB.debris} debris`);
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'PASS'); process.exitCode = fails.length ? 1 : 0;
