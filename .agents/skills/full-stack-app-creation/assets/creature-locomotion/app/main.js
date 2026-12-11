// Gecko locomotion playground: renders the simulation in locomotion.js with three.js.
// The simulation runs at a fixed 60 Hz; the frame slider replays it from the start, so any frame is reproducible.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { boxRoom, createSim, step, surfaceUnder, DEFAULT_RIG } from "./locomotion.js";

const $ = (s) => document.querySelector(s);
const ROOM = { min: [-3, 0, -2], max: [3, 3, 2] };
const START = { position: [0, 0.06, 0], up: [0, 1, 0], forward: [1, 0, 0] };
const DT = 1 / 60;

const view = $("#view");
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
view.append(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0e1216);
const camera = new THREE.PerspectiveCamera(50, 1, 0.01, 50);
const controls = new OrbitControls(camera, renderer.domElement);
scene.add(new THREE.HemisphereLight(0xffffff, 0x334455, 2.2));
const sun = new THREE.DirectionalLight(0xffffff, 1.4); sun.position.set(-2, 2.8, 1.5); scene.add(sun);

// room: the inside faces of a box, with a grid on each so motion reads
const size = ROOM.max.map((m, i) => m - ROOM.min[i]);
const centre = ROOM.max.map((m, i) => (m + ROOM.min[i]) / 2);
const roomMesh = new THREE.Mesh(new THREE.BoxGeometry(...size), new THREE.MeshStandardMaterial({ color: 0x8d97a3, side: THREE.BackSide, roughness: 0.9 }));
roomMesh.position.set(...centre); scene.add(roomMesh);
const grid = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(...size, 12, 6, 8)), new THREE.LineBasicMaterial({ color: 0x5c6670 }));
grid.position.copy(roomMesh.position); scene.add(grid);

const targetsGroup = new THREE.Group(); scene.add(targetsGroup);
const dotGeo = new THREE.SphereGeometry(0.008, 10, 6);
const dotMat = { planted: new THREE.MeshBasicMaterial({ color: 0x4cd964 }), swing: new THREE.MeshBasicMaterial({ color: 0xffb020 }) };
const dots = {};
for (const k of Object.keys(DEFAULT_RIG.hips)) { dots[k] = new THREE.Mesh(dotGeo, dotMat.planted); targetsGroup.add(dots[k]); }

let sim = null, nodes = {}, playing = true, rig = DEFAULT_RIG;
const room = boxRoom(ROOM.min, ROOM.max);
const Y = new THREE.Vector3(0, 1, 0);

// place a segment node: origin on joint a, its +Y toward joint b
function placeSegment(node, a, b) {
  const d = new THREE.Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
  node.position.set(...a);
  node.quaternion.setFromUnitVectors(Y, d.normalize());
}

function pose() {
  const body = nodes.body, head = nodes.head;
  const m = new THREE.Matrix4().makeBasis(new THREE.Vector3(...sim.fwd), new THREE.Vector3(...sim.up), new THREE.Vector3(...sim.right));
  for (const n of [body, head]) { n.position.set(...sim.p); n.quaternion.setFromRotationMatrix(m); }
  for (const [k, L] of Object.entries(sim.legs)) {
    placeSegment(nodes[`thigh_${k}`], L.hip, L.knee);
    placeSegment(nodes[`shin_${k}`], L.knee, L.foot);
    const f = nodes[`foot_${k}`]; f.position.set(...L.foot);
    const n = sim.feet[k].stepping ? sim.feet[k].stepping.n : sim.feet[k].normal;
    f.quaternion.setFromUnitVectors(Y, new THREE.Vector3(...n));
    dots[k].position.set(...L.target); dots[k].material = L.planted ? dotMat.planted : dotMat.swing;
  }
  let prev = sim.tailRoot;
  sim.tail.forEach((p, i) => { placeSegment(nodes[`tail_${i}`], prev, p); prev = p; });
}

function stats() {
  $("#s-surface").textContent = surfaceUnder(sim).name;
  $("#s-time").textContent = sim.t.toFixed(2) + " s";
  $("#s-steps").textContent = sim.log.steps;
  $("#s-slide").textContent = (sim.log.maxPlantedSlide * 1000).toFixed(4) + " mm";
  $("#s-reach").textContent = sim.log.unreachable;
  $("#s-pairs").textContent = sim.log.pairViolations;
  $("#frame").value = sim.frame; $("#frame-out").textContent = sim.frame;
}

function restart() {
  sim = createSim(room, START, rig);
  step(sim, DT); // one step so legs exist
}

function seek(frame) {
  restart();
  while (sim.frame < frame) step(sim, DT);
  pose(); stats(); followCam(true);
}

function followCam(snap) {
  if (!$("#follow").checked) return;
  const t = new THREE.Vector3(...sim.p);
  const back = new THREE.Vector3(...sim.fwd).multiplyScalar(-0.55).add(new THREE.Vector3(...sim.up).multiplyScalar(0.35)).add(new THREE.Vector3(...sim.right).multiplyScalar(0.35));
  const want = t.clone().add(back);
  // keep the camera inside the room
  want.x = Math.min(ROOM.max[0] - 0.05, Math.max(ROOM.min[0] + 0.05, want.x));
  want.y = Math.min(ROOM.max[1] - 0.05, Math.max(ROOM.min[1] + 0.05, want.y));
  want.z = Math.min(ROOM.max[2] - 0.05, Math.max(ROOM.min[2] + 0.05, want.z));
  if (snap) camera.position.copy(want); else camera.position.lerp(want, 0.08);
  controls.target.copy(t);
}

function resize() {
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
}

let last = performance.now(), acc = 0;
function frame(now) {
  acc += Math.min(0.1, (now - last) / 1000); last = now;
  if (playing) {
    while (acc >= DT) {
      if (sim.frame >= Number($("#frame").max)) { playing = false; updatePlay(); break; }
      step(sim, DT); acc -= DT;
    }
    pose(); stats(); followCam(false);
  } else acc = 0;
  targetsGroup.visible = $("#show-rays").checked;
  controls.update(); renderer.render(scene, camera);
  requestAnimationFrame(frame);
}

function updatePlay() {
  $("#play").textContent = playing ? "Pause" : "Play";
  $("#play").setAttribute("aria-pressed", String(playing));
}

$("#play").addEventListener("click", () => { playing = !playing; updatePlay(); });
$("#restart").addEventListener("click", () => { seek(0); });
$("#frame").addEventListener("input", (e) => { playing = false; updatePlay(); seek(Number(e.target.value)); });
window.addEventListener("resize", resize);

try {
  const [gltf, rigJson] = await Promise.all([
    new GLTFLoader().loadAsync("model/gecko.glb"),
    fetch("model/gecko.json").then((r) => r.json()),
  ]);
  // the GLB's own sizes override the defaults, so model and simulation share one set of numbers
  rig = { ...DEFAULT_RIG, ...rigJson };
  for (const n of gltf.scene.children.slice()) { nodes[n.name] = n; scene.add(n); }
  const missing = ["body", "head", ...Object.keys(rig.hips).flatMap((k) => [`thigh_${k}`, `shin_${k}`, `foot_${k}`]),
    ...Array.from({ length: rig.tailSegments }, (_, i) => `tail_${i}`)].filter((n) => !nodes[n]);
  if (missing.length) throw new Error("model is missing nodes: " + missing.join(", "));
  resize(); seek(0);
  // read-only handles for inspection and automated checks
  window.app = { get sim() { return sim; }, scene, nodes, room: ROOM, seek: (f) => { playing = false; updatePlay(); seek(f); renderer.render(scene, camera); } };
  document.body.dataset.state = "ready";
  requestAnimationFrame(frame);
} catch (err) {
  $("#msg").textContent = String(err.message || err);
  document.body.dataset.state = "error";
}
