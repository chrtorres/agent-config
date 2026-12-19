// Browser check with real keys. Serve the skill's assets/ folder first (index.html imports ../../swarm-shapeshift), then:
//   NODE_PATH=<dir with playwright-core> node tests/page.check.cjs <port> <chrome-executable> [screenshot-dir]
// Prints PASS with frame times, or throws.
const {chromium} = require('playwright-core'), assert = require('node:assert/strict'), [port, chrome, shots] = process.argv.slice(2);
(async () => { const b = await chromium.launch({executablePath: chrome, args: ['--use-angle=gl', '--ignore-gpu-blocklist']}); try {
  const p = await b.newPage({viewport: {width: 1280, height: 720}}), errors = []; p.on('pageerror', e => errors.push(e.message)); p.on('console', m => m.type() === 'error' && errors.push(m.text()));
  await p.goto(`http://127.0.0.1:${port}/rubble-shapeshift/app/index.html`); await p.waitForFunction(() => window.demo, null, {timeout: 60000}); await p.click('canvas');
  const k = p.keyboard, w = ms => p.waitForTimeout(ms), info = () => p.evaluate(() => demo.info()), shot = async n => shots && p.screenshot({path: `${shots}/${n}.png`});
  await w(800); let c = await info(); assert.equal(c.mode, 'whole'); await shot('1-figure');
  await k.down('w'); await w(500); await k.down('Shift'); await w(150); c = await info(); assert.ok(['break', 'rubble'].includes(c.mode), 'Shift breaks the figure: ' + c.mode);
  await w(1200); c = await info(); assert.ok(Math.hypot(c.head.x, c.head.z) > 6, 'the rockslide travels: ' + JSON.stringify(c.head)); await shot('2-rockslide');
  await k.up('w'); await w(1200); await shot('3-heap'); await k.up('Shift'); await w(1600); c = await info(); assert.ok(c.mode === 'whole' && c.whole === 1, 'stacks back up: ' + JSON.stringify(c));
  await k.press('Space'); await w(500); c = await info(); assert.ok(c.mode === 'rubble' && c.head.y > .8, 'Space leaps as stones: ' + c.head.y); await w(3200); c = await info(); assert.equal(c.mode, 'whole', 'and lands whole');
  for (const [key, form] of [['2', 'hammer'], ['3', 'star']]) { await k.press(key); await w(2600); c = await info(); assert.ok(c.form === form && c.whole === 1, form + ' is whole: ' + JSON.stringify(c)); await shot('4-' + form); }
  c = await info(); assert.ok(c.exposure < .05, 'the 600k-lumen star stops the view down: ' + c.exposure);
  const ft = await p.evaluate(() => new Promise(r => { const a = []; let l = performance.now(); const f = n => { a.push(n - l); l = n; a.length < 240 ? requestAnimationFrame(f) : r(a); }; requestAnimationFrame(f); }));
  await k.press('1'); await w(2600); c = await info(); assert.ok(c.form === 'body' && c.whole === 1, 'back to the figure'); assert.deepEqual(errors, []);
  ft.sort((a, b) => a - b); console.log(`PASS rubble page: break, rockslide, heap, stack up, leap, hammer, star at 600k lm; frame ms middle ${ft[ft.length >> 1].toFixed(1)}, worst ${ft.at(-1).toFixed(1)}`);
} finally { await b.close(); } })().catch(e => { console.error(e); process.exitCode = 1; });
