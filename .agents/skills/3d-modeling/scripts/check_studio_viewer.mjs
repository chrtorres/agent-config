// Browser checks for the studio graphics viewer (assets/studio-graphics-viewer).
// Usage: node check_studio_viewer.mjs <review-url> <outdir> <dir-containing-node_modules/playwright> [expect.json]
// expect.json (optional): {"clips": ["..."], "maps": 4, "morph": 1, "minTriangles": 1000,
//                          "statusIncludes": "unapproved", "links": ["../comparison.jpg"]}
// Without it, clips and maps are read from the page and only need to exist.
// For the synthetic fixture from create_studio_review_fixture.py use assets/studio-graphics-viewer/expect.fixture.json.
import { createRequire } from "node:module";
import { writeFileSync } from "node:fs";
const require = createRequire(process.argv[4] + "/");
const { chromium } = require("playwright");
const [url, out] = [process.argv[2], process.argv[3]];
import { readFileSync } from "node:fs";
const expect = process.argv[5] ? JSON.parse(readFileSync(process.argv[5], "utf8")) : {};
const checks = []; const check = (name, pass, detail = "") => checks.push({ name, pass: !!pass, detail: String(detail) });
const browser = await chromium.launch({ args: ["--use-angle=gl", "--enable-gpu", "--ignore-gpu-blocklist"] });
const page = await browser.newPage({ viewport: { width: 1500, height: 1000 } });
const errors = []; page.on("pageerror", e => errors.push(e.message)); page.on("console", m => m.type() === "error" && errors.push(m.text()));
const responses = {}; page.on("response", r => { responses[new URL(r.url()).pathname.split("/").pop()] = r.status(); });
await page.goto(url);
await page.waitForFunction(() => window.__review?.().loaded || window.__review?.().error, null, { timeout: 60000 });
await page.waitForTimeout(800);
const s = () => page.evaluate(() => window.__review());
const grab = () => page.evaluate(() => { const c = document.querySelector("canvas"), t = document.createElement("canvas"); t.width = 96; t.height = 96;
  const g = t.getContext("2d"); g.drawImage(c, 0, 0, 96, 96); return Array.from(g.getImageData(0, 0, 96, 96).data); });
const diff = (a, b) => a.reduce((sum, v, i) => sum + Math.abs(v - b[i]), 0) / a.length;
const litMean = a => { let s = 0, n = 0; for (let i = 0; i < a.length; i += 4) { const v = a[i] + a[i + 1] + a[i + 2]; if (v > 120) { s += v; n++; } } return n ? s / n / 3 : 0; };
const lum = () => page.evaluate(() => { const c = document.querySelector("canvas"), t = document.createElement("canvas"); t.width = 96; t.height = 96;
  const g = t.getContext("2d"); g.drawImage(c, 0, 0, 96, 96); const d = g.getImageData(0, 0, 96, 96).data; let sum = 0, lit = 0, r = 0, b = 0;
  for (let i = 0; i < d.length; i += 4) { const v = d[i] + d[i + 1] + d[i + 2]; sum += v; if (v > 120) { lit++; r += d[i]; b += d[i + 2]; } }
  return { mean: sum / (d.length / 4) / 3, lit, warm: lit ? r / Math.max(1, b) : 0 }; });
let st = await s();
for (const f of ["model.glb", "metadata.json", "viewer.js", "styles.css"]) check(`HTTP 200 ${f}`, responses[f] === 200, responses[f]);
check("model loaded", st.loaded && !st.error, st.error);
check("triangles drawn", st.triangles > (expect.minTriangles ?? 1000), st.triangles);
check("skin maps bound", expect.maps ? st.maps.length === expect.maps : st.maps.length > 0, st.maps);
check("environment light", st.environment);
check("filmic tone mapping", st.toneMapping === 4, st.toneMapping);
const clips = expect.clips ?? st.clips;
check("expected clips present", clips.length > 0 && clips.every(c => st.clips.includes(c)), st.clips);
if (expect.morph !== undefined) check(`morph at ${expect.morph}`, st.morph === expect.morph, st.morph);
check("metadata title shown", (await page.textContent("#title")).trim().length > 0);
check("status shows approval state", (await page.textContent("#status")).includes(expect.statusIncludes ?? "unapproved"));
let base = await lum(); check("skin render lit and warm", base.lit > 300 && base.warm > 1.15, JSON.stringify(base));
await page.screenshot({ path: `${out}/quarter-skin.png` });
for (const view of ["front", "side", "rear", "portrait"]) {
  await page.click(`[data-view=${view}]`); await page.waitForTimeout(250);
  const l = await lum(); check(`view ${view} renders`, (await s()).view === view && l.lit > 150, l.lit);
  await page.screenshot({ path: `${out}/${view}-skin.png` });
}
await page.click("#reset"); await page.waitForTimeout(200); check("reset returns to three-quarter", (await s()).view === "quarter");
await page.selectOption("#surface", "clay"); await page.waitForTimeout(250);
const clay = await lum(); check("clay is neutral grey", clay.warm < 1.12 && clay.lit > 300, JSON.stringify(clay));
await page.screenshot({ path: `${out}/quarter-clay.png` });
await page.selectOption("#surface", "skin"); await page.waitForTimeout(200); check("skin restored", (await lum()).warm > 1.15);
const dim = await grab(); await page.fill("#exposure", "1.6"); await page.dispatchEvent("#exposure", "input"); await page.waitForTimeout(200);
const bright = await grab(); check("exposure brightens", litMean(bright) > litMean(dim) * 1.08, `${litMean(dim).toFixed(1)} -> ${litMean(bright).toFixed(1)}`);
await page.fill("#exposure", "1"); await page.dispatchEvent("#exposure", "input");
await page.uncheck("#shadows"); check("shadows toggle off", !(await s()).shadows); await page.check("#shadows"); check("shadows toggle on", (await s()).shadows);
await page.uncheck("#detail"); await page.waitForTimeout(150); check("normal detail off renders", (await lum()).lit > 300); await page.check("#detail");
const solid = await grab(); await page.click("#wire"); await page.waitForTimeout(200); const wire = await grab(); check("wireframe changes image", diff(solid, wire) > 0.3, diff(solid, wire).toFixed(2)); await page.click("#wire");
if ((await s()).morph !== null) {
  await page.fill("#morph", "0"); await page.dispatchEvent("#morph", "input"); check("morph slider reaches 0", (await s()).morph === 0);
  await page.fill("#morph", "1"); await page.dispatchEvent("#morph", "input"); check("morph slider back to 1", (await s()).morph === 1);
}
const rest = (await s()).probe;
check("animated probe bone found", !!rest);
for (const clip of clips) {
  await page.selectOption("#clip", clip); await page.click("#play"); let peak = 0;
  for (let i = 0; i < 12; i++) { await page.waitForTimeout(120); const p = (await s()).probe; if (p) peak = Math.max(peak, Math.hypot(...p.map((v, k) => v - rest[k]))); }
  st = await s(); check(`${clip} plays`, st.playing && st.time > 0, st.time);
  check(`${clip} moves the probe bone`, peak > 0.002, peak.toFixed(4));
  if (clip === clips[0]) await page.screenshot({ path: `${out}/clip-playing.png` });
  await page.click("#play"); check(`${clip} stops`, !(await s()).playing);
}
for (const href of expect.links ?? []) {
  check(`link ${href} present`, !!(await page.$(`a[href="${href}"]`)));
  const res = await page.request.get(new URL(href, url).href); check(`link ${href} served`, res.status() === 200, res.status());
}
check("no page errors", errors.length === 0, errors.join(" | "));
writeFileSync(`${out}/browser-checks.json`, JSON.stringify({ url, passed: checks.filter(c => c.pass).length, total: checks.length, checks }, null, 2));
console.log(checks.filter(c => !c.pass).map(c => `FAIL ${c.name}: ${c.detail}`).join("\n") || "all passed", `${checks.filter(c => c.pass).length}/${checks.length}`);
await browser.close();
