// Posable mannequin.
//
// Poses a rig built from Blender's Rigify basic-human metarig and writes poses that Blender can apply
// unchanged. The browser works in three.js world space (Y up); every number shown or exported is in
// Blender's space (Z up, -Y front, metres) and Blender's own bone axes, so it means the same thing there.
//
// Conventions used throughout:
//   * C is the fixed rotation from three.js world axes to Blender world axes (+90 degrees about X):
//     a Blender vector is C·v, a Blender world rotation is C·R·C⁻¹.
//   * D(bone) is the bone's world rotation relative to its rest pose: D = W_pose · W_rest⁻¹. It does not
//     depend on how each file format orients a bone's local axes, which is why it is the bridge between them.
//   * B(bone) is Blender's pose-bone rotation (rotation_quaternion): B = R⁻¹ · D_parent⁻¹ · D · R, where R is
//     the bone's rest rotation in armature space (bone.matrix_local in Blender, shipped in rig.json).
//   * Interpolation between keys is component-wise linear on each bone's local quaternion, renormalised,
//     taking the shorter arc. Each three.js local quaternion equals a fixed L·B·R product, which is a linear
//     orthogonal map of B, so this is exactly what Blender does with LINEAR keys on B after a sign fix.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const configUrl = new URL(params.get("config") || "mannequin.json", location.href);

const X = new THREE.Vector3(1, 0, 0);
const qC = new THREE.Quaternion().setFromAxisAngle(X, Math.PI / 2);  // three.js world -> Blender world
const qCi = qC.clone().invert();
const toB = (v) => v.clone().applyQuaternion(qC);
const fromB = (v) => v.clone().applyQuaternion(qCi);
const rotToB = (q) => qC.clone().multiply(q).multiply(qCi);
const rotFromB = (q) => qCi.clone().multiply(q).multiply(qC);
const wxyz = (q) => [q.w, q.x, q.y, q.z];
const fromWxyz = (a) => new THREE.Quaternion(a[1], a[2], a[3], a[0]);
const arr = (v) => [v.x, v.y, v.z];
const r6 = (x) => Math.round(x * 1e6) / 1e6;
const EFFECTORS = ["hand.L", "hand.R", "foot.L", "foot.R"];
const VIEWS = {  // camera positions in three.js space; the figure faces +Z here (-Y in Blender)
  front: [0, 0.98, 4.4], side: [4.4, 0.98, 0], back: [0, 0.98, -4.4], "three-quarter": [2.8, 1.55, 3.3],  // level views look at y = 0.98
};
const PRESETS = {
  Maple: { Body: "#d9b98c", Joint: "#8a6a48", Accent: "#c0603c" },
  "Studio grey": { Body: "#b8bcc4", Joint: "#5d636e", Accent: "#4f7cc9" },
  Clay: { Body: "#c98f6b", Joint: "#7a4b36", Accent: "#e1c16e" },
  "High contrast": { Body: "#f2f2f2", Joint: "#222222", Accent: "#e0412b" },
};

const state = {
  config: null, rig: null, rigBones: new Map(), glbSha: null, storeKey: "",
  bones: new Map(),          // name -> THREE.Bone
  parts: new Map(),          // bone name -> meshes (part + joint sphere), for picking and highlight
  posable: [],               // posable bone names, parents before children
  restLocal: new Map(),      // name -> {q, p} local transform at rest, for reset
  restWorldQ: new Map(),     // name -> world quaternion at rest (three.js)
  restB: new Map(),          // name -> rest rotation in Blender armature space
  restHeadB: new Map(), restTailB: new Map(),
  restBend: new Map(),       // effector -> rest bend direction of its limb (three.js), the pole when a limb is straight
  selected: "spine",
  locks: {}, ik: {},         // per effector: lock {on, pos, quat}; last IK result {state, gap, target}
  history: [], future: [],
  keys: new Map(),           // frame -> local snapshot
  frame: 1, playing: false, paths: false, pathData: null,
  palette: { name: "Maple", colors: { ...PRESETS.Maple } },
};

// ---------- scene ----------

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.autoClear = false;
const scene = new THREE.Scene();
const overlay = new THREE.Scene();  // handles and motion paths, drawn on top and never exported
const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 50);
let controls, model;
const BG = new THREE.Color("#2b2e34");
scene.add(new THREE.HemisphereLight(0xfff4e6, 0x3a3020, 1.6));
const sun = new THREE.DirectionalLight(0xffffff, 2.2);
sun.position.set(2.5, 4, 3);
scene.add(sun);
const grid = new THREE.GridHelper(4, 16, 0x5a5e66, 0x3c4048);
scene.add(grid);

let renderQueued = false;
function requestRender() {
  if (renderQueued) return;
  renderQueued = true;
  requestAnimationFrame(() => { renderQueued = false; draw(); });
}
function draw() {
  updateOverlay();
  renderer.setRenderTarget(null);
  renderer.setClearColor(BG, 1);
  renderer.clear();
  renderer.render(scene, camera);
  renderer.clearDepth();
  renderer.render(overlay, camera);
}

// ---------- contract checks ----------

function fail(message) {
  document.body.dataset.state = "error";
  $("status").textContent = "Cannot open the mannequin";
  const box = $("error");
  box.hidden = false;
  box.textContent = message;  // data, never markup
}

function say(text, bad = false) {
  const m = $("message");
  m.textContent = text;
  m.classList.toggle("bad", bad);
}

function checkConfig(c) {
  if (!c || c.schema !== "mannequin-review/1") throw new Error("mannequin.json: schema must be mannequin-review/1");
  if (typeof c.glb !== "string" || typeof c.rig !== "string") throw new Error("mannequin.json: glb and rig paths are required");
  if (!Number.isInteger(c.frames) || c.frames < 2 || c.frames > 1000) throw new Error("mannequin.json: frames must be an integer from 2 to 1000");
  if (!(c.fps > 0)) throw new Error("mannequin.json: fps must be positive");
  return c;
}

function checkRig(r) {
  if (!r || r.schema !== "mannequin-rig/1" || !Array.isArray(r.bones) || !r.ik_chains || !r.root) throw new Error("rig.json: schema must be mannequin-rig/1 with bones, root and ik_chains");
  return r;
}

async function fetchOk(url, what) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${what}: ${url.pathname} returned HTTP ${res.status}`);
  return res;
}

// ---------- rig maths ----------

const bone = (n) => state.bones.get(n);
const worldQ = (n) => bone(n).getWorldQuaternion(new THREE.Quaternion());
const worldP = (n) => bone(n).getWorldPosition(new THREE.Vector3());
const parentOf = (n) => state.rigBones.get(n).parent;

function D3(n) { return worldQ(n).multiply(state.restWorldQ.get(n).clone().invert()); }
function DB(n) { return n ? rotToB(D3(n)) : new THREE.Quaternion(); }

function getB(n) {
  const R = state.restB.get(n);
  const q = R.clone().invert().multiply(DB(parentOf(n)).invert()).multiply(DB(n)).multiply(R).normalize();
  if (q.w < 0) q.set(-q.x, -q.y, -q.z, -q.w);  // same rotation; keeps exported numbers stable
  return q;
}

function setWorldQ(n, q) {
  const b = bone(n);
  b.quaternion.copy(b.parent.getWorldQuaternion(new THREE.Quaternion()).invert().multiply(q)).normalize();
  b.updateWorldMatrix(false, true);
}

function setB(n, B) {
  const R = state.restB.get(n);
  const D = DB(parentOf(n)).multiply(R).multiply(B).multiply(R.clone().invert());
  setWorldQ(n, rotFromB(D).multiply(state.restWorldQ.get(n)));
}

function rootLocB() {  // Blender pose location of the root bone, in its rest frame
  const r = state.rig.root;
  const head = toB(worldP(r)).sub(state.restHeadB.get(r));
  return head.applyQuaternion(state.restB.get(r).clone().invert());
}

function setRootWorld(p3) {
  const b = bone(state.rig.root);
  b.position.copy(b.parent.worldToLocal(p3.clone()));
  b.updateWorldMatrix(false, true);
}

function limbOf(n) {
  for (const [eff, c] of Object.entries(state.rig.ik_chains)) if (n === c.upper || n === c.lower || n === c.effector) return eff;
  return null;
}

// Two-bone IK in world space. The limb first turns rigidly so its root-to-effector line points at the target
// while keeping the elbow/knee on the same side as before (the rest-pose side, carried by the parent, when the
// limb is straight), then bends only in that plane: a hinge, like a real elbow or knee. The effector keeps
// its world orientation, so a planted foot stays flat. Out of reach, the limb straightens towards the target.
function solveIK(eff, target, keepQ = worldQ(eff)) {
  const c = state.rig.ik_chains[eff];
  const a = worldP(c.upper), b = worldP(c.lower), e = worldP(c.effector);
  const l1 = b.distanceTo(a), l2 = e.distanceTo(b);
  const pole = state.restBend.get(eff).clone().applyQuaternion(D3(parentOf(c.upper)));
  const perp = (v, u) => v.clone().sub(u.clone().multiplyScalar(v.dot(u)));
  const ua = e.clone().sub(a).normalize();
  let w = perp(b.clone().sub(a), ua);
  if (w.length() < 1e-3 * l1) w = perp(pole, ua);
  w.normalize();
  const dt = target.clone().sub(a), dist = dt.length();
  if (dist < 1e-6) return { state: "stretched", gap: 0 };
  const u = dt.clone().divideScalar(dist);
  let v = perp(w, u);
  if (v.length() < 1e-6) v = perp(pole, u);
  v.normalize();
  const basis = (x, y) => new THREE.Matrix4().makeBasis(x, y, x.clone().cross(y));
  const R1 = new THREE.Quaternion().setFromRotationMatrix(basis(u, v).multiply(basis(ua, w).transpose()));
  setWorldQ(c.upper, R1.multiply(worldQ(c.upper)));
  const reach = l1 + l2, d = Math.min(Math.max(dist, Math.abs(l1 - l2) + 1e-6), reach - 1e-9);
  const x = (l1 * l1 - l2 * l2 + d * d) / (2 * d), h = Math.sqrt(Math.max(0, l1 * l1 - x * x));
  const bWant = a.clone().add(u.clone().multiplyScalar(x)).add(v.clone().multiplyScalar(h));
  const bNow = worldP(c.lower);
  setWorldQ(c.upper, new THREE.Quaternion().setFromUnitVectors(bNow.sub(a).normalize(), bWant.clone().sub(a).normalize()).multiply(worldQ(c.upper)));
  const eNow = worldP(c.effector), eWant = a.clone().add(u.clone().multiplyScalar(d));
  setWorldQ(c.lower, new THREE.Quaternion().setFromUnitVectors(eNow.sub(bWant).normalize(), eWant.sub(bWant).normalize()).multiply(worldQ(c.lower)));
  setWorldQ(c.effector, keepQ);
  const gap = dist - reach;
  return { state: gap > 1e-6 ? "stretched" : "reached", gap: Math.max(0, gap), target: target.clone() };
}

function capture(eff) { state.locks[eff].pos = worldP(eff); state.locks[eff].quat = worldQ(eff); }

// Re-plant every locked hand or foot except the one being edited. Called after each edit, so moving the
// hips or turning the spine keeps locked feet where they were.
function enforceLocks(except = null) {
  for (const eff of EFFECTORS) {
    const L = state.locks[eff];
    if (eff === except) continue;
    // a free hand or foot simply rides along with the body; its old IK target no longer applies
    state.ik[eff] = L.on ? solveIK(eff, L.pos, L.quat) : { state: "free", gap: 0, target: worldP(eff) };
  }
}

// ---------- snapshots, history, pose documents ----------

function snapshot() {
  const q = {};
  for (const n of state.posable) q[n] = bone(n).quaternion.toArray();
  const locks = {};
  for (const eff of EFFECTORS) { const L = state.locks[eff]; locks[eff] = { on: L.on, pos: L.pos.toArray(), quat: L.quat.toArray() }; }
  return { q, p: bone(state.rig.root).position.toArray(), locks };
}

function applyLocal(s) {
  for (const n of state.posable) if (s.q[n]) bone(n).quaternion.fromArray(s.q[n]);
  bone(state.rig.root).position.fromArray(s.p);
  model.updateMatrixWorld(true);
}

function restore(s) {
  applyLocal(s);
  for (const eff of EFFECTORS) {
    const L = s.locks[eff], T = state.locks[eff];
    T.on = L.on; T.pos.fromArray(L.pos); T.quat.fromArray(L.quat);
    state.ik[eff] = { state: "free", gap: 0, target: T.pos.clone() };
  }
}

function beginEdit() {
  state.history.push(snapshot());
  if (state.history.length > 200) state.history.shift();
  state.future = [];
}

function afterEdit() {
  refreshUI();
  saveWork();
  requestRender();
}

function undo(redo = false) {
  const from = redo ? state.future : state.history, to = redo ? state.history : state.future;
  if (!from.length) return say(redo ? "Nothing to redo" : "Nothing to undo");
  to.push(snapshot());
  restore(from.pop());
  afterEdit();
}

function poseDoc(name = "") {
  const bones = {};
  const joints = {};
  for (const n of state.posable) {
    const B = getB(n);
    bones[n] = { rotation_quaternion_wxyz: wxyz(B).map(r6), rotation_euler_xyz_deg: eulerDeg(B).map((v) => Math.round(v * 1000) / 1000) };
    const head = toB(worldP(n));
    const tail = head.clone().add(state.restTailB.get(n).clone().sub(state.restHeadB.get(n)).applyQuaternion(DB(n)));
    joints[n] = { head: arr(head).map(r6), tail: arr(tail).map(r6) };
  }
  const ik = {};
  for (const eff of EFFECTORS) {
    const I = state.ik[eff];
    ik[eff] = { locked: state.locks[eff].on, state: I.state, gap_m: r6(I.gap), target: arr(toB(I.target || worldP(eff))).map(r6) };
  }
  // The camera is an object, not a rotation of world vectors: its Blender orientation is C·R (not C·R·C⁻¹),
  // because both programs' cameras look down their local -Z with +Y up.
  const camQ = qC.clone().multiply(camera.quaternion);
  return {
    schema: "mannequin-pose/1", name, created: new Date().toISOString(),
    rig: { source: state.rig.source, glb_sha256: state.glbSha, root: state.rig.root },
    coordinates: "blender: Z up, -Y front, metres; rotations are pose-bone rotation_quaternion (w, x, y, z)",
    root_location: arr(rootLocB()).map(r6), bones, joints_world: joints, ik,
    camera: { position: arr(toB(camera.position)).map(r6), quaternion_wxyz: wxyz(camQ).map(r6), yfov_deg: camera.fov, aspect: r6(camera.aspect) },
    palette: state.palette,
  };
}

function depthOrder(names) {
  const depth = (n) => (parentOf(n) ? 1 + depth(parentOf(n)) : 0);
  return [...names].sort((a, b) => depth(a) - depth(b));
}

function checkPoseDoc(doc) {
  if (!doc || typeof doc !== "object") throw new Error("not a JSON object");
  if (doc.schema === "mannequin-clip/1") throw new Error("this is an animation clip, not a pose");
  if (doc.schema !== "mannequin-pose/1") throw new Error("schema must be mannequin-pose/1");
  if (!doc.bones || typeof doc.bones !== "object") throw new Error("bones are missing");
  for (const [n, v] of Object.entries(doc.bones)) {
    if (!state.posable.includes(n)) throw new Error(`unknown bone ${JSON.stringify(n).slice(0, 40)}`);
    const q = v && v.rotation_quaternion_wxyz;
    if (!Array.isArray(q) || q.length !== 4 || !q.every(Number.isFinite) || Math.abs(Math.hypot(...q) - 1) > 1e-3)
      throw new Error(`${n}: rotation_quaternion_wxyz must be four numbers of length 1`);
  }
  const loc = doc.root_location;
  if (loc !== undefined && !(Array.isArray(loc) && loc.length === 3 && loc.every(Number.isFinite))) throw new Error("root_location must be three numbers");
  return doc;
}

function applyPoseDoc(doc) {
  for (const n of state.posable) { const r = state.restLocal.get(n); bone(n).quaternion.copy(r.q); bone(n).position.copy(r.p); }
  model.updateMatrixWorld(true);
  for (const n of depthOrder(state.posable)) {
    const v = doc.bones[n];
    if (v) setB(n, fromWxyz(v.rotation_quaternion_wxyz).normalize());
  }
  const r = state.rig.root, loc = new THREE.Vector3().fromArray(doc.root_location || [0, 0, 0]);
  setRootWorld(fromB(state.restHeadB.get(r).clone().add(loc.applyQuaternion(state.restB.get(r)))));
  for (const eff of EFFECTORS) { capture(eff); state.ik[eff] = { state: "free", gap: 0, target: worldP(eff) }; }
}

// ---------- editing actions ----------

function eulerDeg(B) {
  // Blender's XYZ Euler applies X, then Y, then Z (matrix Rz·Ry·Rx), which is three.js order "ZYX".
  const e = new THREE.Euler().setFromQuaternion(B, "ZYX");
  return [e.x, e.y, e.z].map(THREE.MathUtils.radToDeg);
}

function setEuler(n, deg) {
  setB(n, new THREE.Quaternion().setFromEuler(new THREE.Euler(...deg.map(THREE.MathUtils.degToRad), "ZYX")));
  const limb = limbOf(n);
  if (limb) { capture(limb); state.ik[limb] = { state: "free", gap: 0, target: worldP(limb) }; }
  enforceLocks(limb);
}

function moveEffector(eff, target) {
  const keep = state.locks[eff].on ? state.locks[eff].quat.clone() : worldQ(eff);
  state.ik[eff] = solveIK(eff, target, keep);
  if (state.locks[eff].on) { state.locks[eff].pos.copy(target); state.locks[eff].quat.copy(keep); }
  enforceLocks(eff);
}

function moveRoot(p3) {
  setRootWorld(p3);
  enforceLocks(null);
}

function resetBone(n) {
  beginEdit();
  setEuler(n, [0, 0, 0]);
  if (n === state.rig.root) moveRoot(fromB(state.restHeadB.get(n)));
  afterEdit();
}

function resetPose() {
  beginEdit();
  applyPoseDoc({ bones: {}, root_location: [0, 0, 0] });
  afterEdit();
}

// ---------- picking and dragging ----------

const raycaster = new THREE.Raycaster();
const handles = new Map();  // name (effector or root) -> mesh
let drag = null;

function ndc(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  return new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
}

function viewPlaneHit(ev, through) {
  raycaster.setFromCamera(ndc(ev), camera);
  const n = camera.getWorldDirection(new THREE.Vector3());
  const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(n, through);
  return raycaster.ray.intersectPlane(plane, new THREE.Vector3());
}

function onPointerDown(ev) {
  if (ev.button !== 0 || state.playing) return;
  raycaster.setFromCamera(ndc(ev), camera);
  const h = raycaster.intersectObjects([...handles.values()], false)[0];
  let target = null;
  if (h) target = { kind: h.object.userData.handle === state.rig.root ? "root" : "ik", name: h.object.userData.handle };
  else {
    const p = raycaster.intersectObject(model, true).find((i) => i.object.userData.bone);
    if (p) target = { kind: "fk", name: p.object.userData.bone };
  }
  if (!target) return;  // empty space: OrbitControls handles the drag
  controls.enabled = false;
  renderer.domElement.setPointerCapture(ev.pointerId);
  select(target.kind === "root" ? state.rig.root : target.name);
  const head = target.kind === "fk" ? worldP(target.name) : (target.kind === "root" ? worldP(state.rig.root) : worldP(target.name));
  const start = viewPlaneHit(ev, head);
  drag = { ...target, head, start, startQ: target.kind === "fk" ? worldQ(target.name) : null, began: false };
}

function onPointerMove(ev) {
  if (!drag) return;
  const p = viewPlaneHit(ev, drag.head);
  if (!p || !drag.start) return;
  if (!drag.began) { if (p.distanceTo(drag.start) < 1e-4) return; beginEdit(); drag.began = true; }
  if (drag.kind === "ik") moveEffector(drag.name, drag.head.clone().add(p.clone().sub(drag.start)));
  else if (drag.kind === "root") moveRoot(drag.head.clone().add(p.clone().sub(drag.start)));
  else {
    // FK swing: turn the part about its joint so the grabbed point follows the pointer in the view plane.
    const from = drag.start.clone().sub(drag.head), to = p.clone().sub(drag.head);
    if (from.length() < 1e-3 || to.length() < 1e-3) return;
    const turn = new THREE.Quaternion().setFromUnitVectors(from.normalize(), to.normalize());
    setWorldQ(drag.name, turn.multiply(drag.startQ));
    const limb = limbOf(drag.name);
    if (limb) { capture(limb); state.ik[limb] = { state: "free", gap: 0, target: worldP(limb) }; }
    enforceLocks(limb);
  }
  refreshUI(false);
  requestRender();
}

function onPointerUp(ev) {
  if (!drag) return;
  if (drag.began) afterEdit();
  drag = null;
  controls.enabled = true;
  try { renderer.domElement.releasePointerCapture(ev.pointerId); } catch { /* already released */ }
}

function nudge(dx, dy, dz) {
  const n = state.selected, cq = camera.quaternion;
  const delta = new THREE.Vector3(1, 0, 0).applyQuaternion(cq).multiplyScalar(dx)
    .add(new THREE.Vector3(0, 1, 0).applyQuaternion(cq).multiplyScalar(dy))
    .add(new THREE.Vector3(0, 0, -1).applyQuaternion(cq).multiplyScalar(dz));
  if (EFFECTORS.includes(n)) {
    beginEdit();
    const I = state.ik[n];
    const from = I.state === "stretched" && I.target ? I.target : worldP(n);
    moveEffector(n, from.clone().add(delta));
  } else if (n === state.rig.root) {
    beginEdit();
    moveRoot(worldP(n).add(delta));
  } else return say("Arrow keys move a hand, a foot or the hips; select one of those first");
  afterEdit();
}

// ---------- animation ----------

function sortedKeys() { return [...state.keys.keys()].sort((a, b) => a - b); }

function interpolated(f) {
  const ks = sortedKeys();
  if (!ks.length) return null;
  if (f <= ks[0]) return state.keys.get(ks[0]);
  if (f >= ks.at(-1)) return state.keys.get(ks.at(-1));
  let i = 0;
  while (ks[i + 1] < f) i++;
  const k0 = state.keys.get(ks[i]), k1 = state.keys.get(ks[i + 1]), t = (f - ks[i]) / (ks[i + 1] - ks[i]);
  const q = {};
  for (const n of state.posable) {
    const a = k0.q[n], b = [...k1.q[n]];
    const dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
    if (dot < 0) for (let j = 0; j < 4; j++) b[j] = -b[j];  // shorter arc
    const v = a.map((x, j) => x + (b[j] - x) * t), len = Math.hypot(...v);
    q[n] = v.map((x) => x / len);
  }
  return { q, p: k0.p.map((x, j) => x + (k1.p[j] - x) * t), locks: k0.locks };
}

function showFrame(f) {
  state.frame = f;
  const s = interpolated(f);
  if (s) {
    applyLocal(s);
    for (const eff of EFFECTORS) { capture(eff); state.ik[eff] = { state: "free", gap: 0, target: worldP(eff) }; }
  }
  refreshUI(false);
  requestRender();
}

function setKey() {
  state.keys.set(state.frame, snapshot());
  computePaths();
  afterEdit();
  say(`Keyed frame ${state.frame}`);
}

function deleteKey() {
  if (!state.keys.delete(state.frame)) return say(`No key on frame ${state.frame}`);
  computePaths();
  afterEdit();
  say(`Deleted the key on frame ${state.frame}`);
}

// Motion paths: the wrist and ankle positions on every frame of the clip, found by posing the rig on each
// frame and reading the joints, then putting the working pose back.
function computePaths() {
  if (!state.keys.size) { state.pathData = null; buildPathLines(); return; }
  const keep = snapshot(), out = {};
  for (const eff of EFFECTORS) out[eff] = [];
  for (let f = 1; f <= state.config.frames; f++) {
    applyLocal(interpolated(f));
    for (const eff of EFFECTORS) out[eff].push(worldP(eff));
  }
  applyLocal(keep);
  state.pathData = out;
  buildPathLines();
}

const pathGroup = new THREE.Group();
overlay.add(pathGroup);
function buildPathLines() {
  pathGroup.clear();
  if (!state.pathData) return;
  const keyed = sortedKeys();
  const colors = { "hand.L": 0xff9d5c, "hand.R": 0x7fc8ff, "foot.L": 0xffd36e, "foot.R": 0x9be39b };
  for (const [eff, pts] of Object.entries(state.pathData)) {
    const mat = new THREE.LineBasicMaterial({ color: colors[eff], depthTest: false });
    pathGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
    const kp = keyed.map((f) => pts[f - 1]);
    pathGroup.add(new THREE.Points(new THREE.BufferGeometry().setFromPoints(kp), new THREE.PointsMaterial({ color: colors[eff], size: 7, sizeAttenuation: false, depthTest: false })));
  }
}

function clipDoc() {
  const keep = snapshot();
  const keys = sortedKeys().map((f) => {
    applyLocal(state.keys.get(f));
    const bones = {};
    for (const n of state.posable) bones[n] = wxyz(getB(n)).map(r6);
    return { frame: f, root_location: arr(rootLocB()).map(r6), bones };
  });
  applyLocal(keep);
  const paths = {};
  if (state.pathData) for (const [eff, pts] of Object.entries(state.pathData)) paths[eff] = pts.map((p) => arr(toB(p)).map(r6));
  return {
    schema: "mannequin-clip/1", created: new Date().toISOString(),
    rig: { source: state.rig.source, glb_sha256: state.glbSha, root: state.rig.root },
    fps: state.config.fps, frame_start: 1, frame_end: state.config.frames,
    interpolation: "LINEAR on rotation_quaternion components, shorter arc between neighbouring keys, renormalised; constant before the first and after the last key",
    keys, path_point: "bone head (wrist for hands, ankle for feet), Blender world metres", paths,
  };
}

let lastTick = 0;
function playLoop(t) {
  if (!state.playing) return;
  if (t - lastTick >= 1000 / state.config.fps) {
    lastTick = t;
    showFrame(state.frame >= state.config.frames ? 1 : state.frame + 1);
  }
  requestAnimationFrame(playLoop);
}

function togglePlay() {
  if (!state.playing && state.keys.size < 2) return say("Key at least two frames to play");
  state.playing = !state.playing;
  $("play").setAttribute("aria-pressed", String(state.playing));
  $("play").textContent = state.playing ? "Pause" : "Play";
  document.body.dataset.playing = String(state.playing);
  if (state.playing) requestAnimationFrame(playLoop);
}

// ---------- export ----------

function offer(blob, filename, kind, extra = {}) {
  const a = $("download-link");
  if (a.href) URL.revokeObjectURL(a.href);
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.dataset.kind = kind;
  for (const [k, v] of Object.entries(extra)) a.dataset[k] = String(v);
  a.click();
}

const slug = (s) => (s || "pose").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "pose";

function exportPose() {
  const doc = poseDoc($("pose-name").value.trim());
  offer(new Blob([JSON.stringify(doc, null, 1)], { type: "application/json" }), `${slug(doc.name)}.pose.json`, "pose");
  say("Pose JSON downloaded");
}

function exportClip() {
  if (!state.keys.size) return say("Key at least one frame first", true);
  offer(new Blob([JSON.stringify(clipDoc(), null, 1)], { type: "application/json" }), "clip.json", "clip");
  say("Clip JSON downloaded");
}

// The PNG uses the current view's camera and aspect at a fixed resolution, rendered off-screen without the
// floor, handles or paths. Edge pixels are un-premultiplied so the transparent version composites cleanly.
async function exportPng() {
  const long = Number($("png-size").value), transparent = $("png-transparent").checked;
  const w = camera.aspect >= 1 ? long : Math.round(long * camera.aspect), h = camera.aspect >= 1 ? Math.round(long / camera.aspect) : long;
  const aspect = camera.aspect;
  camera.aspect = w / h;  // the rounded pixel size, so Blender's render of the same camera lines up exactly
  camera.updateProjectionMatrix();
  const rt = new THREE.WebGLRenderTarget(w, h, { samples: 4 });
  rt.texture.colorSpace = THREE.SRGBColorSpace;
  grid.visible = false;
  renderer.setRenderTarget(rt);
  renderer.setClearColor(BG, transparent ? 0 : 1);
  renderer.clear();
  renderer.render(scene, camera);
  const px = new Uint8Array(w * h * 4);
  renderer.readRenderTargetPixels(rt, 0, 0, w, h, px);
  renderer.setRenderTarget(null);
  grid.visible = true;
  rt.dispose();
  camera.aspect = aspect;
  camera.updateProjectionMatrix();
  const canvas = document.createElement("canvas");
  canvas.width = w; canvas.height = h;
  const ctx = canvas.getContext("2d"), img = ctx.createImageData(w, h);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const s = ((h - 1 - y) * w + x) * 4, d = (y * w + x) * 4, a = px[s + 3];
      const k = transparent && a > 0 && a < 255 ? 255 / a : 1;
      img.data[d] = Math.min(255, px[s] * k); img.data[d + 1] = Math.min(255, px[s + 1] * k); img.data[d + 2] = Math.min(255, px[s + 2] * k);
      img.data[d + 3] = a;
    }
  }
  ctx.putImageData(img, 0, 0);
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  offer(blob, `${slug($("pose-name").value.trim())}-${w}x${h}.png`, "png", { width: w, height: h });
  requestRender();
  say(`PNG exported, ${w} × ${h}`);
}

// ---------- library, palette and persistence ----------

const store = {
  get(k, d) { try { const v = localStorage.getItem(state.storeKey + k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(state.storeKey + k, JSON.stringify(v)); } catch { say("Browser storage is full or blocked; this change was not kept", true); } },
};

function library() { return store.get("library", []); }

function savePose() {
  const name = $("pose-name").value.trim() || `Pose ${library().length + 1}`;
  const lib = library().filter((p) => p.name !== name);
  lib.push(poseDoc(name));
  store.set("library", lib);
  renderLibrary();
  say(`Saved "${name}"`);
}

function renderLibrary() {
  const ul = $("library");
  ul.replaceChildren();
  for (const p of library()) {
    const li = document.createElement("li");
    li.dataset.name = p.name;
    const span = document.createElement("span");
    span.textContent = p.name;
    const load = document.createElement("button");
    load.textContent = "Load";
    load.setAttribute("aria-label", `Load ${p.name}`);
    load.onclick = () => { beginEdit(); applyPoseDoc(checkPoseDoc(p)); afterEdit(); say(`Loaded "${p.name}"`); };
    const del = document.createElement("button");
    del.textContent = "Delete";
    del.setAttribute("aria-label", `Delete ${p.name}`);
    del.onclick = () => { store.set("library", library().filter((x) => x.name !== p.name)); renderLibrary(); say(`Deleted "${p.name}"`); };
    li.append(span, load, del);
    ul.append(li);
  }
}

async function importPose(file) {
  let doc;
  try {
    doc = checkPoseDoc(JSON.parse(await file.text()));
  } catch (e) {
    return say(`Not loaded: ${String(e.message).slice(0, 160)}. The pose is unchanged.`, true);
  }
  beginEdit();
  applyPoseDoc(doc);
  if (doc.name) $("pose-name").value = String(doc.name).slice(0, 60);
  afterEdit();
  say(`Loaded ${file.name}`);
}

function hsl(h, s, l) { return "#" + new THREE.Color().setHSL(((h % 360) + 360) % 360 / 360, s, l, THREE.SRGBColorSpace).getHexString(THREE.SRGBColorSpace); }

function generatePalette() {
  const h = Number($("hue").value), mode = $("harmony").value;
  const off = { complementary: 180, analogous: 35, triadic: 120 }[mode];
  return { name: `Generated (${mode}, hue ${h})`, colors: { Body: hsl(h, 0.35, 0.72), Joint: hsl(h, 0.3, 0.32), Accent: hsl(h + off, 0.6, 0.5) } };
}

function applyPalette(p) {
  state.palette = { name: p.name, colors: { ...p.colors } };
  model.traverse((o) => { if (o.isMesh && o.material.userData.slot) o.material.color.set(p.colors[o.material.userData.slot]); });
  const ul = $("swatches");
  ul.replaceChildren();
  for (const [slot, hex] of Object.entries(p.colors)) {
    const li = document.createElement("li");
    li.dataset.slot = slot;
    li.dataset.color = hex;
    const i = document.createElement("i");
    i.style.background = hex;
    li.append(i, document.createTextNode(slot));
    ul.append(li);
  }
  for (const b of $("presets").children) b.setAttribute("aria-pressed", String(b.textContent === p.name));
  saveSettings();
  requestRender();
}

function saveSettings() {
  store.set("settings", { palette: state.palette, paths: state.paths, pngSize: $("png-size").value, pngTransparent: $("png-transparent").checked, hue: $("hue").value, harmony: $("harmony").value });
}

let saveTimer = 0;
function saveWork() {  // the working pose and keys, so a reload continues where you were
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => store.set("work", { glb_sha256: state.glbSha, pose: snapshot(), keys: [...state.keys.entries()], frame: state.frame, selected: state.selected }), 150);
}

// ---------- UI ----------

function select(n) {
  if (!state.posable.includes(n)) return;
  state.selected = n;
  $("selected").value = n;
  for (const [b, meshes] of state.parts) for (const m of meshes) m.material.emissive.setHex(b === n ? 0x3a2a10 : 0x000000);
  refreshUI(false);
  requestRender();
}

function refreshUI(full = true) {
  const deg = eulerDeg(getB(state.selected));
  ["x", "y", "z"].forEach((ax, i) => {
    const num = $(`rot-${ax}`);
    if (document.activeElement !== num) num.value = deg[i].toFixed(1);
    $(`rot-${ax}-range`).value = String(Math.round(deg[i]));
  });
  for (const li of $("effectors").children) {
    const eff = li.dataset.effector, I = state.ik[eff], L = state.locks[eff];
    li.dataset.state = I.state;
    li.dataset.gap = I.gap.toFixed(6);
    li.dataset.locked = String(L.on);
    li.querySelector("input").checked = L.on;
    li.querySelector(".ik-state").textContent = I.state === "stretched" ? `${(I.gap * 100).toFixed(1)} cm short` : I.state === "reached" ? "on target" : L.on ? "planted" : "free";
  }
  $("frame").value = String(state.frame);
  $("frame-out").textContent = String(state.frame);
  if (full) {
    const ol = $("keys");
    ol.replaceChildren();
    for (const f of sortedKeys()) {
      const li = document.createElement("li");
      li.dataset.frame = f;
      if (f === state.frame) li.setAttribute("aria-current", "true");
      const b = document.createElement("button");
      b.textContent = f;
      b.setAttribute("aria-label", `Go to key on frame ${f}`);
      b.onclick = () => showFrame(f);
      li.append(b);
      ol.append(li);
    }
  } else for (const li of $("keys").children) li.toggleAttribute("aria-current", Number(li.dataset.frame) === state.frame);
  $("undo").disabled = !state.history.length;
  $("redo").disabled = !state.future.length;
}

function updateOverlay() {
  if (!model) return;
  for (const [n, h] of handles) {
    h.position.copy(worldP(n));
    if (n !== state.rig.root) h.material.color.setHex(state.locks[n].on ? 0xe0a458 : 0xffffff);
    h.scale.setScalar(n === state.selected ? 1.35 : 1);
  }
  pathGroup.visible = state.paths;
}

function onRotationInput(ax, value, commit) {
  if (!Number.isFinite(value)) return;
  if (!rotEditing) { beginEdit(); rotEditing = true; }
  const deg = eulerDeg(getB(state.selected));
  deg["xyz".indexOf(ax)] = Math.max(-180, Math.min(180, value));
  setEuler(state.selected, deg);
  refreshUI(false);
  requestRender();
  if (commit) { rotEditing = false; afterEdit(); }
}
let rotEditing = false;

function onKey(ev) {
  const tag = ev.target.tagName;
  if ((tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") && ev.key !== "Escape") return;
  if (document.body.dataset.state !== "ready") return;
  const k = ev.key, step = ev.shiftKey ? 0.05 : 0.01;
  if ((ev.ctrlKey || ev.metaKey) && (k === "z" || k === "Z")) { ev.preventDefault(); return undo(ev.shiftKey); }
  if ((ev.ctrlKey || ev.metaKey) && (k === "y" || k === "Y")) { ev.preventDefault(); return undo(true); }
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
  const views = { 1: "front", 2: "side", 3: "back", 4: "three-quarter" };
  if (views[k]) return setView(views[k]);
  const moves = { ArrowLeft: [-step, 0, 0], ArrowRight: [step, 0, 0], ArrowUp: [0, step, 0], ArrowDown: [0, -step, 0], PageUp: [0, 0, step], PageDown: [0, 0, -step] };
  if (moves[k]) { ev.preventDefault(); return nudge(...moves[k]); }
  if (k === " ") { ev.preventDefault(); return togglePlay(); }
  if (k === "k" || k === "K") return setKey();
  if (k === "m" || k === "M") return togglePaths();
  if (k === "r") return resetBone(state.selected);
  if (k === "R") return resetPose();
  if (k === "," || k === ".") return showFrame(Math.min(state.config.frames, Math.max(1, state.frame + (k === "," ? -1 : 1))));
  if (k === "[" || k === "]") { const i = state.posable.indexOf(state.selected); return select(state.posable[(i + (k === "[" ? -1 : 1) + state.posable.length) % state.posable.length]); }
  if (k === "Escape") ev.target.blur?.();
}

function togglePaths() {
  state.paths = !state.paths;
  $("paths").setAttribute("aria-pressed", String(state.paths));
  if (state.paths && !state.keys.size) say("Motion paths appear once frames are keyed");
  saveSettings();
  requestRender();
}

function setView(name) {
  camera.position.fromArray(VIEWS[name]);
  controls.target.set(0, 0.98, 0);
  controls.update();
  for (const b of $("views").children) b.setAttribute("aria-pressed", String(b.dataset.view === name));
  requestRender();
}

function layout() {
  const box = $("viewport").getBoundingClientRect();
  const w = Math.max(1, Math.floor(box.width)), h = Math.max(1, Math.floor(box.height));
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  requestRender();
}

function wire() {
  const el = renderer.domElement;
  el.addEventListener("pointerdown", onPointerDown);  // registered before OrbitControls so a part hit can disable it
  el.addEventListener("pointermove", onPointerMove);
  el.addEventListener("pointerup", onPointerUp);
  el.addEventListener("pointercancel", onPointerUp);
  controls = new OrbitControls(camera, el);
  controls.addEventListener("change", requestRender);
  new ResizeObserver(layout).observe($("viewport"));
  window.addEventListener("keydown", onKey);
  for (const b of $("views").children) b.onclick = () => setView(b.dataset.view);
  $("selected").onchange = (e) => select(e.target.value);
  for (const ax of "xyz") {
    $(`rot-${ax}-range`).addEventListener("input", (e) => onRotationInput(ax, Number(e.target.value), false));
    $(`rot-${ax}-range`).addEventListener("change", (e) => onRotationInput(ax, Number(e.target.value), true));
    $(`rot-${ax}`).addEventListener("change", (e) => onRotationInput(ax, Number(e.target.value), true));
  }
  $("undo").onclick = () => undo(false);
  $("redo").onclick = () => undo(true);
  $("reset-bone").onclick = () => resetBone(state.selected);
  $("reset-pose").onclick = resetPose;
  $("save-pose").onclick = savePose;
  $("export-pose").onclick = exportPose;
  $("import").onchange = (e) => { if (e.target.files[0]) importPose(e.target.files[0]); e.target.value = ""; };
  $("export-png").onclick = exportPng;
  $("png-size").onchange = $("png-transparent").onchange = saveSettings;
  $("frame").addEventListener("input", (e) => showFrame(Number(e.target.value)));
  $("key").onclick = setKey;
  $("delete-key").onclick = deleteKey;
  $("play").onclick = togglePlay;
  $("paths").onclick = togglePaths;
  $("export-clip").onclick = exportClip;
  $("generate").onclick = () => applyPalette(generatePalette());
  for (const name of Object.keys(PRESETS)) {
    const b = document.createElement("button");
    b.textContent = name;
    b.onclick = () => applyPalette({ name, colors: PRESETS[name] });
    $("presets").append(b);
  }
}

// ---------- start ----------

async function start() {
  try {
    state.config = checkConfig(await (await fetchOk(configUrl, "mannequin.json")).json());
    document.title = state.config.title || document.title;
    $("title").textContent = state.config.title || "Posable mannequin";
    state.storeKey = `mannequin:${state.config.title || "default"}:`;
    $("frame").max = String(state.config.frames);
    const rigUrl = new URL(state.config.rig, configUrl), glbUrl = new URL(state.config.glb, configUrl);
    state.rig = checkRig(await (await fetchOk(rigUrl, "rig.json")).json());
    const buf = await (await fetchOk(glbUrl, "Model")).arrayBuffer();
    state.glbSha = [...new Uint8Array(await crypto.subtle.digest("SHA-256", buf))].map((b) => b.toString(16).padStart(2, "0")).join("");
    const gltf = await new GLTFLoader().parseAsync(buf, new URL(".", glbUrl).href);
    model = gltf.scene;
  } catch (e) {
    return fail(String(e.message || e));
  }
  scene.add(model);
  model.updateMatrixWorld(true);
  model.traverse((o) => {
    const name = o.userData.name || o.name;
    if (o.isBone) state.bones.set(name, o);
    if (o.isMesh) {
      const m = /^(part|joint)_(.+)$/.exec(name);
      if (m) {
        o.userData.bone = m[2];
        o.material = o.material.clone();  // own material so the selected part can be highlighted alone
        o.material.userData.slot = o.material.name.replace(/\.\d+$/, "");
        if (!state.parts.has(m[2])) state.parts.set(m[2], []);
        state.parts.get(m[2]).push(o);
      }
    }
  });
  for (const b of state.rig.bones) state.rigBones.set(b.name, b);
  const missing = state.rig.bones.filter((b) => b.posable && !state.bones.has(b.name)).map((b) => b.name);
  if (missing.length) return fail(`rig.json and the model do not match: the model has no bone ${missing.slice(0, 3).join(", ")}`);
  state.posable = depthOrder(state.rig.bones.filter((b) => b.posable).map((b) => b.name));
  for (const n of state.posable) {
    const b = state.rigBones.get(n);
    state.restLocal.set(n, { q: bone(n).quaternion.clone(), p: bone(n).position.clone() });
    state.restWorldQ.set(n, worldQ(n));
    state.restB.set(n, fromWxyz(b.rest_quaternion_wxyz));
    state.restHeadB.set(n, new THREE.Vector3().fromArray(b.head));
    state.restTailB.set(n, new THREE.Vector3().fromArray(b.tail));
  }
  for (const [eff, c] of Object.entries(state.rig.ik_chains)) {
    const a = worldP(c.upper), b = worldP(c.lower), e = worldP(c.effector), u = e.clone().sub(a).normalize();
    state.restBend.set(eff, b.clone().sub(a).sub(u.multiplyScalar(b.clone().sub(a).dot(u))).normalize());
    state.locks[eff] = { on: eff.startsWith("foot"), pos: e.clone(), quat: worldQ(eff) };
    state.ik[eff] = { state: "free", gap: 0, target: e.clone() };
  }
  // handles
  const hgeo = new THREE.SphereGeometry(0.035, 20, 12);
  for (const n of [...EFFECTORS, state.rig.root]) {
    const h = new THREE.Mesh(hgeo, new THREE.MeshBasicMaterial({ color: n === state.rig.root ? 0x5aa9ff : 0xffffff, depthTest: false, transparent: true, opacity: 0.85 }));
    h.userData.handle = n;
    h.renderOrder = 2;
    overlay.add(h);
    handles.set(n, h);
  }
  // part list and hand/foot rows
  for (const n of state.posable) {
    const o = document.createElement("option");
    o.value = n;
    o.textContent = state.rigBones.get(n).label;
    $("selected").append(o);
  }
  for (const eff of EFFECTORS) {
    const li = document.createElement("li");
    li.dataset.effector = eff;
    const label = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.dataset.lock = eff;
    cb.onchange = () => { beginEdit(); state.locks[eff].on = cb.checked; capture(eff); afterEdit(); };
    label.append(cb, ` Lock ${state.rigBones.get(eff).label.toLowerCase()}`);
    const st = document.createElement("span");
    st.className = "ik-state";
    li.append(label, st);
    $("effectors").append(li);
  }
  $("viewport").append(renderer.domElement);
  wire();
  // restore settings and the working pose (only if it was made on this exact model)
  const s = store.get("settings", null);
  if (s) {
    if (s.pngSize) $("png-size").value = s.pngSize;
    $("png-transparent").checked = s.pngTransparent !== false;
    if (s.hue) $("hue").value = s.hue;
    if (s.harmony) $("harmony").value = s.harmony;
    state.paths = !!s.paths;
    $("paths").setAttribute("aria-pressed", String(state.paths));
  }
  renderLibrary();
  applyPalette(s && s.palette && s.palette.colors ? s.palette : state.palette);
  const work = store.get("work", null);
  if (work && work.glb_sha256 === state.glbSha) {
    state.keys = new Map(work.keys);
    restore(work.pose);
    state.frame = work.frame || 1;
    if (work.selected) state.selected = work.selected;
    computePaths();
  }
  setView("three-quarter");
  layout();
  select(state.selected);
  refreshUI();
  document.body.dataset.state = "ready";
  document.body.dataset.playing = "false";
  $("status").textContent = `${state.posable.length} posable parts · Rigify basic-human bone names`;
  requestRender();
}

start();
