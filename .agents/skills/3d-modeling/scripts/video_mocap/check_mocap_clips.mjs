// Browser acceptance for retargeted in-place "Mocap ..." clips in a model.glb review page (three.js).
// usage: PLAYWRIGHT_MODULE=<path to playwright/index.mjs> MOCAP_EVIDENCE=<out dir> node check_mocap_clips.mjs <review-url> [expected-count]
import {writeFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
const {chromium} = await import(process.env.PLAYWRIGHT_MODULE || "playwright");

const here = new URL((process.env.MOCAP_EVIDENCE || process.cwd()).replace(/\/?$/, "/"), "file://");
const expected = Number(process.argv[3] || 0);
const base = new URL(process.argv[2]);
const browser = await chromium.launch({args: ["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]});
const checks = [], errors = [];
const add = (name, pass, detail) => checks.push({name, pass: !!pass, detail});
try {
  const page = await browser.newPage({viewport: {width: 1450, height: 1000}});
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(base.href);
  await page.locator("#loading").waitFor({state: "hidden", timeout: 120000});

  const asset = await page.evaluate(async () => {
    const T = await import("three");
    const {GLTFLoader} = await import("./vendor/examples/jsm/loaders/GLTFLoader.js");
    const gltf = await new GLTFLoader().loadAsync("model.glb");
    const model = gltf.scene;
    model.updateMatrixWorld(true);
    const out = {clips: [], names: gltf.animations.map(c => c.name)};
    const skins = [];
    model.traverse(o => { if (o.isSkinnedMesh) { o.frustumCulled = false; skins.push(o); } });
    const hips = model.getObjectByName("hips");
    const p = new T.Vector3(), h = new T.Vector3();
    // Boot sole vertices: weighted only to foot/toe bones and near the floor in bind pose.
    const soles = {L: [], R: []}, all = [];
    for (const mesh of skins) {
      const {position, skinIndex, skinWeight} = mesh.geometry.attributes;
      for (let i = 0; i < position.count; i++) {
        mesh.getVertexPosition(i, p).applyMatrix4(mesh.matrixWorld);
        let side = null, only = true;
        for (let j = 0; j < 4; j++) {
          if (skinWeight.getComponent(i, j) <= 0) continue;
          const name = mesh.skeleton.bones[skinIndex.getComponent(i, j)].name;
          const m = /^(foot|toe)([LR])$/.exec(name);
          if (!m) only = false; else side = m[2];
        }
        if (only && side && p.y < .03) soles[side].push([mesh, i]);
        if (i % 3 === 0) all.push([mesh, i]);
      }
    }
    out.soleCounts = {L: soles.L.length, R: soles.R.length};
    const lowest = list => {
      let y = Infinity;
      for (const [mesh, i] of list) y = Math.min(y, mesh.getVertexPosition(i, p).applyMatrix4(mesh.matrixWorld).y);
      return y;
    };
    for (const clip of gltf.animations.filter(c => c.name.startsWith("Mocap"))) {
      const mixer = new T.AnimationMixer(model);
      const action = mixer.clipAction(clip).play();
      const data = clip.userData || {};
      const rate = data.rate || 60;
      const frames = Math.round(clip.duration * rate);
      const step = Math.max(1, Math.round(rate / 30));
      let finite = true, reach = 0, minFoot = Infinity, idleBand = [Infinity, -Infinity];
      const contactLow = [];
      const inContact = (side, t) => (data.contacts?.[side] || []).some(([a, b]) => t >= a + .02 && t <= b - .02);
      for (let f = 0; f <= frames; f += step) {
        const t = Math.min(f / rate, clip.duration);
        action.time = t; mixer.update(0); model.updateMatrixWorld(true);
        model.traverse(o => { if (o.isBone && !o.matrixWorld.elements.every(Number.isFinite)) finite = false; });
        hips.getWorldPosition(h);
        for (const [mesh, i] of all) reach = Math.max(reach, mesh.getVertexPosition(i, p).applyMatrix4(mesh.matrixWorld).distanceTo(h));
        const yl = lowest(soles.L), yr = lowest(soles.R);
        minFoot = Math.min(minFoot, yl, yr);
        const low = Math.min(yl, yr);
        idleBand = [Math.min(idleBand[0], low), Math.max(idleBand[1], low)];
        for (const [side, y] of [["L", yl], ["R", yr]]) if (inContact(side, t)) contactLow.push(y);
      }
      mixer.stopAllAction(); mixer.uncacheRoot(model);
      const text = JSON.stringify({name: clip.name, userData: data});
      out.clips.push({name: clip.name, duration: clip.duration, rate, tracks: clip.tracks.length, finite, reach,
        minFoot, idleBand, contactMax: contactLow.length ? Math.max(...contactLow) : null, contactFrames: contactLow.length,
        loop: data.loop, inPlace: data.inPlace, measured: data.measured,
        clean: !/https?:|\.mp4|\.webm|\.ogv|youtube|wikimedia|source/i.test(text)});
    }
    return out;
  });
  add("original five rig studies remain", ["Bind pose", "Cloth run and stop", "Crouch", "Idle", "T-pose"].every(n => asset.names.includes(n)), asset.names);
  add("expected mocap clips load as AnimationClips", expected ? asset.clips.length === expected : asset.clips.length > 0, asset.clips.map(c => c.name));
  add("boot sole vertices found on both feet", asset.soleCounts.L > 10 && asset.soleCounts.R > 10, asset.soleCounts);
  for (const c of asset.clips) {
    add(`${c.name}: every bone transform finite`, c.finite);
    add(`${c.name}: no vertex further than 1.3 m from the hips`, c.reach < 1.3, +c.reach.toFixed(3));
    add(`${c.name}: boots never pass more than 2 cm below the floor`, c.minFoot > -.02, +c.minFoot.toFixed(4));
    if (c.contactFrames) add(`${c.name}: planted boots within 3 cm of the floor`, c.contactMax < .03, +c.contactMax.toFixed(4));
    add(`${c.name}: in place, with loop flag and timing, no source references`, c.inPlace === true && typeof c.loop === "boolean" && c.measured && c.clean);
  }
  const idle = asset.clips.find(c => c.name === "Mocap idle");
  if (idle) add("idle: feet on the ground plane within ±2 cm", idle.idleBand[0] > -.02 && idle.idleBand[1] < .02, idle.idleBand.map(v => +v.toFixed(4)));

  // The live viewer: cloth reacts to the athletic clips, playback loops, screenshots for review.
  const inspect = () => page.evaluate(async () => (await import("./viewer.js")).inspectLayout());
  const choose = label => page.locator("#clip").selectOption({label});
  const seek = time => page.locator("#motion-time").evaluate((input, time) => {
    input.value = String(time); input.dispatchEvent(new Event("input", {bubbles: true}));
  }, time);
  await choose("Bind pose"); await seek(0);
  const rest = (await inspect()).cloth;
  const shots = Object.fromEntries(asset.clips.map(c => [c.name, c.duration / 2]));
  for (const [label, t] of Object.entries(shots)) {
    await choose(label); await seek(t);
    const state = await inspect();
    // Cloth check only when the review exposes a live cloth state (inspectLayout().cloth.scarf).
    const moved = rest?.scarf ? Math.max(...state.cloth.scarf.map((p, i) => Math.hypot(...p.map((v, k) => v - rest.scarf[i][k])))) : null;
    if (rest?.scarf && !/idle/i.test(label)) add(`${label}: scarf responds`, moved > .03, +moved.toFixed(3));
    add(`${label}: frame drawn within triangle budget`, state.triangles <= 25000, state.triangles);
    await page.screenshot({path: fileURLToPath(new URL(`${label.replace("Mocap ", "").replace(/ /g, "-")}.png`, here))});
  }
  await page.locator("#rear").click();
  const loopClip = asset.clips.find(c => c.loop) || asset.clips[0];
  await choose(loopClip.name); await seek(loopClip.duration * .7);
  await page.screenshot({path: fileURLToPath(new URL("loop-rear.png", here))});
  await page.locator("#motion-loop").check();
  await page.locator("#play-motion").click();
  await page.waitForTimeout(1500);
  const playing = await inspect();
  add("looped clip keeps playing past its length", playing.motion.playing, playing.motion);
  await page.locator("#play-motion").click();
  add("no page errors", errors.length === 0, errors);
} catch (error) {
  add("check completed", false, String(error.stack || error));
} finally {
  await browser.close();
}
const passed = checks.filter(c => c.pass).length;
await writeFile(new URL("mocap-checks.json", here), JSON.stringify({passed, total: checks.length, checks}, null, 1));
console.log(`${passed}/${checks.length} passed`);
for (const c of checks.filter(c => !c.pass)) console.log("FAIL", c.name, JSON.stringify(c.detail));
process.exit(passed === checks.length ? 0 : 1);
