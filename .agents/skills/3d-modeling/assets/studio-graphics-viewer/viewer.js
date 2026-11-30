// Studio graphics review viewer: image-based studio light, soft shadows,
// filmic tone mapping and a physical skin material over baked maps, with a
// grey-clay switch for judging surface detail. Reads metadata.json:
//   title, status, note, facts {label: value}, links [{label, href}],
//   skinMaterial (glTF material name to restyle, default "Skin"),
//   probeBone (bone whose position automated checks track; default: first
//   bone any clip animates).
import * as THREE from "three";
import { OrbitControls } from "./vendor/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "./vendor/examples/jsm/loaders/GLTFLoader.js";

const $ = id => document.getElementById(id);
const host = $("viewer");
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
host.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0d0f12);
const camera = new THREE.PerspectiveCamera(28, 1, 0.05, 50);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

// A small emissive studio, prefiltered once, supplies soft image-based light.
function studioEnvironment() {
  const room = new THREE.Scene();
  room.add(new THREE.Mesh(new THREE.BoxGeometry(12, 8, 12),
    new THREE.MeshBasicMaterial({ color: 0x1a1c20, side: THREE.BackSide })));
  const panel = (w, h, colour, strength, position) => {
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(colour).multiplyScalar(strength), side: THREE.DoubleSide }));
    mesh.position.set(...position); mesh.lookAt(0, 1, 0); room.add(mesh);
  };
  panel(5, 4, 0xfff2e6, 9, [3.5, 3.2, 4.5]);     // key softbox
  panel(6, 5, 0xdfe9ff, 3, [-5, 2, 3]);          // fill
  panel(3, 3, 0xeaf1ff, 8, [-3, 3.5, -5]);       // rim
  panel(8, 8, 0xffffff, 1.2, [0, 3.9, 0]);       // ceiling bounce
  const pmrem = new THREE.PMREMGenerator(renderer);
  const texture = pmrem.fromScene(room, 0.03).texture;
  pmrem.dispose();
  return texture;
}
scene.environment = studioEnvironment();
scene.environmentIntensity = 1.15;

const key = new THREE.DirectionalLight(0xfff1e4, 3.0);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
key.shadow.bias = -0.0004; key.shadow.normalBias = 0.012; key.shadow.radius = 5;
Object.assign(key.shadow.camera, { left: -1.4, right: 1.4, top: 2.2, bottom: -0.4, near: 0.5, far: 12 });
scene.add(key, key.target);
const rim = new THREE.DirectionalLight(0xdbe8ff, 1.3); scene.add(rim, rim.target);
function aimLights(degrees) {
  const a = THREE.MathUtils.degToRad(degrees);
  key.position.set(Math.sin(a) * 4, 4.2, Math.cos(a) * 4); key.target.position.set(0, 0.9, 0);
  rim.position.set(-Math.sin(a) * 3.5, 3.4, -Math.cos(a) * 3.5); rim.target.position.set(0, 1.1, 0);
}
aimLights(35);

const ground = new THREE.Mesh(new THREE.CircleGeometry(6, 64), new THREE.ShadowMaterial({ opacity: 0.45 }));
ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);

const state = { probe: null, skin: null, clay: null, bodies: [], mixer: null, actions: [], action: null, height: 1.7, loaded: false, error: null };
const views = {
  front:    h => [[0, h * 0.52, h * 2.55], [0, h * 0.52, 0]],
  quarter:  h => [[h * 1.55, h * 0.56, h * 2.0], [0, h * 0.52, 0]],
  side:     h => [[h * 2.55, h * 0.52, 0], [0, h * 0.52, 0]],
  rear:     h => [[0, h * 0.52, -h * 2.55], [0, h * 0.52, 0]],
  portrait: h => [[h * 0.22, h * 0.93, h * 0.62], [0, h * 0.91, 0]],
};
let currentView = "quarter";
function setView(name) {
  const [position, target] = views[name](state.height);
  camera.position.set(...position); controls.target.set(...target); controls.update(); currentView = name;
}

function resize() {
  const { width, height } = host.getBoundingClientRect();
  renderer.setSize(Math.max(1, width), Math.max(1, height), false);
  camera.aspect = Math.max(1, width) / Math.max(1, height); camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(host); resize();

function skinMaterial(source) {
  const material = new THREE.MeshPhysicalMaterial({
    map: source.map, normalMap: source.normalMap, roughnessMap: source.roughnessMap, aoMap: source.aoMap,
    roughness: 1, metalness: 0, aoMapIntensity: 0.9,
    specularIntensity: 0.55, ior: 1.4,
    sheen: 0.45, sheenRoughness: 0.55, sheenColor: new THREE.Color(0.55, 0.2, 0.14), // warm grazing falloff
    clearcoat: 0.06, clearcoatRoughness: 0.3,
  });
  material.normalScale.set(1, 1);
  return material;
}

let meta = {};
function showMetadata(m) {
  meta = m || {};
  $("title").textContent = meta.title || "Graphics review"; $("status").textContent = meta.status || ""; $("note").textContent = meta.note || "";
  for (const [name, value] of Object.entries(meta.facts || {})) {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = name; dd.textContent = value; $("facts").append(dt, dd);
  }
  for (const link of meta.links || []) {
    const a = document.createElement("a"); a.href = link.href; a.textContent = link.label;
    if (link.newTab) { a.target = "_blank"; a.rel = "noopener"; }
    $("links").append(a);
  }
}
fetch("metadata.json").then(r => r.json()).catch(() => ({})).then(m => { showMetadata(m); loadModel(); });

function loadModel() { new GLTFLoader().load("model.glb", gltf => {
  const model = gltf.scene; scene.add(model);
  model.traverse(node => {
    if (!node.isMesh) return;
    node.castShadow = node.receiveShadow = true; node.frustumCulled = false;
    if (node.material.name === (meta.skinMaterial || "Skin")) {
      state.skin ??= skinMaterial(node.material);
      state.clay ??= new THREE.MeshPhysicalMaterial({ color: 0x8d8f93, roughness: 0.6, normalMap: node.material.normalMap, aoMap: node.material.aoMap });
      node.material = state.skin; state.bodies.push(node);
    } else {
      node.material.envMapIntensity = 1.2;
    }
  });
  const box = new THREE.Box3().setFromObject(model);
  state.height = box.max.y - box.min.y; ground.position.y = box.min.y;
  setView("quarter");

  const morphBody = state.bodies.find(mesh => mesh.morphTargetDictionary);
  if (morphBody) {
    $("morph-label").hidden = false;
    $("morph-name").textContent = Object.keys(morphBody.morphTargetDictionary)[0] || "Morph";
    $("morph").value = morphBody.morphTargetInfluences[0];
    $("morph").addEventListener("input", event => {
      for (const mesh of state.bodies) if (mesh.morphTargetInfluences) mesh.morphTargetInfluences[0] = Number(event.target.value);
    });
  }
  state.mixer = new THREE.AnimationMixer(model);
  // Morph weights stay on the slider, so clips drive bones only.
  for (const clip of gltf.animations) {
    clip.tracks = clip.tracks.filter(track => !track.name.endsWith(".morphTargetInfluences"));
    state.actions.push(state.mixer.clipAction(clip)); $("clip").add(new Option(clip.name, clip.name));
  }
  state.mixer.addEventListener("finished", () => { $("play").setAttribute("aria-pressed", "false"); $("play").textContent = "Play"; });
  $("loading").remove(); state.loaded = true;
  // Exporters often key every bone, so pick the bone whose keys actually move the most.
  const travel = {};
  for (const clip of gltf.animations) for (const t of clip.tracks) {
    const node = t.name.split(".")[0]; let lo = Infinity, hi = -Infinity;
    for (const v of t.values) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    travel[node] = Math.max(travel[node] ?? 0, hi - lo);
  }
  let best = 0;
  model.traverse(n => {
    if (!n.isBone) return;
    if (meta.probeBone ? n.name.startsWith(meta.probeBone) && !state.probe : (travel[n.name] ?? 0) > best) { state.probe = n; best = travel[n.name] ?? 0; }
  });
}, undefined, error => { state.error = String(error); $("loading").textContent = "Model failed to load"; }); }

function play(on) {
  state.action?.stop();
  if (on && state.actions.length) {
    state.action = state.actions[$("clip").selectedIndex];
    state.action.setLoop($("loop").checked ? THREE.LoopRepeat : THREE.LoopOnce, Infinity);
    state.action.clampWhenFinished = true; state.action.reset().play();
  }
  $("play").setAttribute("aria-pressed", String(on)); $("play").textContent = on ? "Stop" : "Play";
}
$("play").addEventListener("click", () => play($("play").getAttribute("aria-pressed") !== "true"));
$("clip").addEventListener("change", () => play($("play").getAttribute("aria-pressed") === "true"));
$("loop").addEventListener("change", () => play($("play").getAttribute("aria-pressed") === "true"));
for (const button of document.querySelectorAll("[data-view]")) button.addEventListener("click", () => setView(button.dataset.view));
$("reset").addEventListener("click", () => setView("quarter"));
const toggle = (id, apply) => $(id).addEventListener("click", () => {
  const on = $(id).getAttribute("aria-pressed") !== "true"; $(id).setAttribute("aria-pressed", String(on)); apply(on);
});
toggle("rotate", on => { controls.autoRotate = on; });
toggle("wire", on => { for (const m of [state.skin, state.clay]) if (m) m.wireframe = on; });
$("surface").addEventListener("change", event => { for (const mesh of state.bodies) mesh.material = state[event.target.value]; });
$("detail").addEventListener("change", event => {
  const scale = event.target.checked ? 1 : 0;
  for (const m of [state.skin, state.clay]) m?.normalScale.set(scale, scale);
});
$("shadows").addEventListener("change", event => { key.castShadow = event.target.checked; ground.visible = event.target.checked; });
$("exposure").addEventListener("input", event => { renderer.toneMappingExposure = Number(event.target.value); });
$("light").addEventListener("input", event => aimLights(Number(event.target.value)));

const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = clock.getDelta();
  state.mixer?.update(dt * Number($("speed").value));
  controls.update(); renderer.render(scene, camera);
});

// Read-only state for automated checks.
window.__review = () => ({
  loaded: state.loaded, error: state.error, view: currentView,
  triangles: renderer.info.render.triangles, calls: renderer.info.render.calls,
  bodies: state.bodies.length, surface: $("surface").value,
  maps: state.skin ? ["map", "normalMap", "roughnessMap", "aoMap"].filter(k => state.skin[k]) : [],
  clips: state.actions.map(a => a.getClip().name), playing: !!state.action?.isRunning(),
  time: state.action?.time ?? 0, morph: state.bodies.find(m => m.morphTargetInfluences)?.morphTargetInfluences[0] ?? null,
  environment: !!scene.environment, toneMapping: renderer.toneMapping, exposure: renderer.toneMappingExposure,
  shadows: key.castShadow, probe: state.probe ? state.probe.position.toArray().concat(state.probe.quaternion.toArray()) : null,
});
