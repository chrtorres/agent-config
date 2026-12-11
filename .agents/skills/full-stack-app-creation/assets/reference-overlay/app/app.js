// Reference overlay review.
//
// Shows a reference photo with a model version rendered on top from the camera that was matched to
// the photo, and scores the match at that camera:
//   * silhouette IoU: the model's hard mask (rendered off-screen at the photo's resolution) against
//     the reference mask that ships with the review;
//   * landmark residuals: each `lm_<name>` node in the GLB is projected with the reference camera and
//     compared, in photo pixels, with the hand-placed reference point of the same name.
// Scores never depend on the on-screen view: they always use the locked reference camera and the photo's
// own pixel grid, so free orbiting, window size and device pixel ratio cannot change them.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const reviewUrl = new URL(params.get("review") || "review.json", location.href);
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

const state = {
  review: null,
  W: 0, H: 0,                // reference image size in pixels; every score is in this grid
  refMask: null,             // Uint8Array, 1 where the reference silhouette is
  model: null, label: null, glbSha: null,
  scores: null,
  mode: "shaded",            // shaded | silhouette | mismatch
  opacity: 60,
  pins: true, locked: true, blink: false, blinkHidden: false,
  loadToken: 0,              // latest model request wins; older loads are dropped when they finish
};

// ---------- review contract ----------

function fail(message) {
  document.body.dataset.state = "error";
  $("status").textContent = "Cannot open this review";
  const box = $("error");
  box.hidden = false;
  box.textContent = message;  // textContent: review files are data, never markup
}

function checkReview(r) {
  const finite = (a, n) => Array.isArray(a) && a.length === n && a.every(Number.isFinite);
  if (!r || r.schema !== "reference-overlay/1") throw new Error("review.json: schema must be reference-overlay/1");
  const ref = r.reference || {};
  if (!ref.image || !(ref.width > 0) || !(ref.height > 0)) throw new Error("review.json: reference.image, width and height are required");
  const c = r.camera || {};
  if (!finite(c.position, 3) || !finite(c.quaternion_xyzw, 4) || !(c.yfov_deg > 0 && c.yfov_deg < 180))
    throw new Error("review.json: camera needs position[3], quaternion_xyzw[4] and yfov_deg");
  if (!Array.isArray(r.models) || !r.models.length) throw new Error("review.json: models must list at least one GLB");
  for (const lm of r.landmarks || [])
    if (!lm.name || !Number.isFinite(lm.x) || !Number.isFinite(lm.y) || !["fit", "holdout"].includes(lm.role))
      throw new Error(`review.json: landmark ${JSON.stringify(lm.name)} needs x, y and role fit|holdout`);
  return r;
}

async function loadImage(src) {
  const img = new Image();
  img.decoding = "async";
  img.src = src;
  await img.decode();
  return img;
}

// ---------- three.js setup ----------

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setClearColor(0x000000, 0);   // transparent where there is no model, so the photo shows through
$("viewport").appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.add(new THREE.HemisphereLight(0xffffff, 0x404858, 1.6));
const sun = new THREE.DirectionalLight(0xffffff, 2.2);
sun.position.set(2, 4, 3);
scene.add(sun);
const refCamera = new THREE.PerspectiveCamera();   // the matched camera: used for every score
const viewCamera = new THREE.PerspectiveCamera();  // what the screen shows; equals refCamera while locked
const controls = new OrbitControls(viewCamera, renderer.domElement);
controls.enabled = false;
controls.addEventListener("change", () => render());
const silhouetteMaterial = new THREE.MeshBasicMaterial({ color: 0x39d0ff });
const maskMaterial = new THREE.MeshBasicMaterial({ color: 0xffffff });
const loader = new GLTFLoader();

function applyCamera(cam, c, W, H) {
  cam.fov = c.yfov_deg;
  cam.aspect = W / H;          // the stage keeps the photo's aspect, so this never changes with the window
  cam.near = c.near ?? 0.01;
  cam.far = c.far ?? 100;
  cam.position.fromArray(c.position);
  cam.quaternion.set(...c.quaternion_xyzw);
  cam.updateProjectionMatrix();
  cam.updateMatrixWorld(true);
}

function layout() {
  if (!state.W) return;
  const wrap = document.querySelector(".stage-wrap");
  const narrow = matchMedia("(max-width: 900px)").matches;
  const aw = wrap.clientWidth;
  const ah = narrow ? innerHeight * 0.7 : wrap.clientHeight;
  const s = Math.min(aw / state.W, ah / state.H);
  const w = Math.max(1, Math.floor(state.W * s)), h = Math.max(1, Math.floor(state.H * s));
  const stage = $("stage");
  stage.style.width = `${w}px`;
  stage.style.height = `${h}px`;
  renderer.setPixelRatio(devicePixelRatio);
  renderer.setSize(w, h, false);
  drawPins();
  render();
}

function render() {
  const showModel = state.model && !state.blinkHidden && state.mode !== "mismatch";
  if (state.model) state.model.visible = showModel;
  scene.overrideMaterial = state.mode === "silhouette" ? silhouetteMaterial : null;
  renderer.render(scene, viewCamera);
  if (state.model) state.model.visible = true;
  const canvas = renderer.domElement;
  canvas.style.opacity = String(state.opacity / 100);
  $("mismatch").hidden = !(state.mode === "mismatch" && state.locked && state.scores);
  $("mismatch").style.opacity = String(Math.max(state.opacity, 35) / 100);
}

// ---------- scoring ----------

function modelMask() {
  // Hard-edged mask at the photo's resolution from the reference camera. A render target has no MSAA, so
  // edge pixels are in or out, matching how the reference mask was made.
  const { W, H } = state;
  const rt = new THREE.WebGLRenderTarget(W, H);
  const buf = new Uint8Array(W * H * 4);
  const prevBg = scene.background;
  scene.background = new THREE.Color(0x000000);
  scene.overrideMaterial = maskMaterial;
  renderer.setRenderTarget(rt);
  renderer.render(scene, refCamera);
  renderer.readRenderTargetPixels(rt, 0, 0, W, H, buf);
  renderer.setRenderTarget(null);
  scene.background = prevBg;
  scene.overrideMaterial = null;
  rt.dispose();
  // GL rows start at the bottom; flip to the image's top-left origin.
  const mask = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) {
    const src = (H - 1 - y) * W * 4, dst = y * W;
    for (let x = 0; x < W; x++) mask[dst + x] = buf[src + x * 4] > 127 ? 1 : 0;
  }
  return mask;
}

function drawMismatch(mask) {
  // Red: in the photo only (model too small there). Blue: model only (model too big there).
  const { W, H, refMask } = state;
  const c = $("mismatch");
  c.width = W; c.height = H;
  const ctx = c.getContext("2d");
  const img = ctx.createImageData(W, H);
  for (let i = 0; i < W * H; i++) {
    const r = refMask[i], m = mask[i], o = i * 4;
    if (r && !m) img.data.set([255, 70, 70, 255], o);
    else if (m && !r) img.data.set([70, 150, 255, 255], o);
    else if (r && m) img.data.set([255, 255, 255, 60], o);
  }
  ctx.putImageData(img, 0, 0);
}

function score() {
  const { W, H, review } = state;
  const out = { iou: null, landmarks: [], fitMean: null, holdoutMean: null, worst: null };
  if (state.refMask) {
    const mask = modelMask();
    let inter = 0, union = 0;
    for (let i = 0; i < mask.length; i++) { inter += mask[i] & state.refMask[i]; union += mask[i] | state.refMask[i]; }
    out.iou = union ? inter / union : 0;
    drawMismatch(mask);
  }
  const nodes = new Map();
  state.model.updateMatrixWorld(true);
  state.model.traverse((n) => { if (n.name.startsWith("lm_")) nodes.set(n.name.slice(3), n); });
  const v = new THREE.Vector3();
  for (const lm of review.landmarks || []) {
    const node = nodes.get(lm.name);
    const row = { name: lm.name, role: lm.role, ref: [lm.x, lm.y], model: null, residual: null };
    if (node) {
      node.getWorldPosition(v).project(refCamera);
      row.model = [(v.x + 1) / 2 * W, (1 - v.y) / 2 * H];
      row.residual = Math.hypot(row.model[0] - lm.x, row.model[1] - lm.y);
    }
    out.landmarks.push(row);
  }
  const mean = (role) => {
    const r = out.landmarks.filter((l) => l.role === role && l.residual !== null);
    return r.length ? r.reduce((s, l) => s + l.residual, 0) / r.length : null;
  };
  out.fitMean = mean("fit");
  out.holdoutMean = mean("holdout");
  out.worst = out.landmarks.filter((l) => l.residual !== null).sort((a, b) => b.residual - a.residual)[0] || null;
  out.missing = out.landmarks.filter((l) => l.residual === null).map((l) => l.name);
  return out;
}

// ---------- UI ----------

function fmt(x, d = 2) { return x === null || x === undefined ? "–" : x.toFixed(d); }

function setCell(id, value, text) {
  $(id).dataset.value = value === null || value === undefined ? "" : String(value);
  $(id).textContent = text;
}

function showScores() {
  const s = state.scores;
  setCell("iou", s.iou, s.iou === null ? "n/a (no mask)" : fmt(s.iou, 4));
  setCell("fit-mean", s.fitMean, fmt(s.fitMean, 1));
  setCell("holdout-mean", s.holdoutMean, fmt(s.holdoutMean, 1));
  setCell("worst", s.worst ? s.worst.residual : null, s.worst ? `${s.worst.name} ${fmt(s.worst.residual, 1)}` : "–");
  const list = $("landmark-list");
  list.replaceChildren(...s.landmarks.map((l) => {
    const li = document.createElement("li");
    li.className = l.residual === null ? `${l.role} missing` : l.role;
    li.dataset.name = l.name;
    li.dataset.residual = l.residual === null ? "" : String(l.residual);
    li.textContent = l.residual === null ? `${l.name}: missing lm_${l.name} in this GLB` : `${l.name} (${l.role}): ${fmt(l.residual, 1)} px`;
    return li;
  }));
  drawPins();
}

function drawPins() {
  const svg = $("pins");
  const { W, H } = state;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("preserveAspectRatio", "none");
  const ns = "http://www.w3.org/2000/svg";
  const el = (tag, attrs) => { const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
  const kids = [];
  // Pins only mean something in the photo's frame, so they are hidden in free view.
  if (state.pins && state.locked && state.scores) {
    // Pins live in photo pixels; scale strokes and text by photo px per screen px so they read the same at any size.
    const k = W / Math.max(1, $("stage").clientWidth);
    for (const l of state.scores.landmarks) {
      const col = l.role === "fit" ? "#5aa9ff" : "#ffa94d";
      const g = el("g", { class: "pin", "data-name": l.name });
      g.append(el("circle", { cx: l.ref[0], cy: l.ref[1], r: 7 * k, fill: "none", stroke: col, "stroke-width": 2 * k }));
      if (l.model) {
        g.append(el("line", { x1: l.ref[0], y1: l.ref[1], x2: l.model[0], y2: l.model[1], stroke: col, "stroke-width": 1.5 * k }));
        g.append(el("circle", { cx: l.model[0], cy: l.model[1], r: 3.5 * k, fill: col }));
      }
      const t = el("text", { x: l.ref[0] + 9 * k, y: l.ref[1] - 8 * k, fill: "#fff", "font-size": 12 * k, "paint-order": "stroke", stroke: "#000", "stroke-width": 3 * k });
      t.textContent = l.residual === null ? `${l.name} ?` : `${l.name} ${l.residual.toFixed(1)}`;
      g.append(t);
      kids.push(g);
    }
  }
  svg.replaceChildren(...kids);
}

function setPressed(id, on) { $(id).setAttribute("aria-pressed", on ? "true" : "false"); }

function setMode(mode) {
  state.mode = mode;
  for (const m of ["shaded", "silhouette", "mismatch"]) setPressed(`mode-${m}`, m === mode);
  save();
  render();
}

function setOpacity(v) {
  state.opacity = Math.max(0, Math.min(100, v));
  $("opacity").value = String(state.opacity);
  $("opacity-out").value = `${state.opacity}%`;
  $("opacity-out").textContent = `${state.opacity}%`;
  save();
  render();
}

let blinkTimer = null;
function toggleBlink() {
  if (reducedMotion) {
    // No automatic flashing: each press swaps between photo-only and overlay.
    state.blinkHidden = !state.blinkHidden;
    setPressed("blink", state.blinkHidden);
    render();
    return;
  }
  state.blink = !state.blink;
  setPressed("blink", state.blink);
  clearInterval(blinkTimer);
  state.blinkHidden = false;
  if (state.blink) blinkTimer = setInterval(() => { state.blinkHidden = !state.blinkHidden; render(); }, 500);
  render();
}

function setLocked(on) {
  state.locked = on;
  setPressed("lock", on);
  $("lock").textContent = on ? "Camera locked" : "Free view";
  $("stage").classList.toggle("free", !on);
  $("free-badge").hidden = on;
  controls.enabled = !on;
  if (on) {
    viewCamera.copy(refCamera);
  } else if (state.model) {
    const box = new THREE.Box3().setFromObject(state.model);
    controls.target.copy(box.getCenter(new THREE.Vector3()));
    controls.update();
  }
  drawPins();
  render();
}

function storageKey() { return `reference-overlay:${state.review.title || reviewUrl.pathname}`; }
function save() {
  if (!state.review) return;
  try { localStorage.setItem(storageKey(), JSON.stringify({ model: state.label, opacity: state.opacity, mode: state.mode })); } catch { /* storage may be off */ }
}
function restore() {
  try { return JSON.parse(localStorage.getItem(storageKey()) || "{}") || {}; } catch { return {}; }
}

async function sha256(buf) {
  if (!crypto.subtle) return null;  // only in secure contexts (http://localhost counts)
  const d = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function loadModel(label) {
  const entry = state.review.models.find((m) => m.label === label);
  if (!entry) return;
  const token = ++state.loadToken;
  $("status").textContent = `Loading ${label}…`;
  document.body.dataset.state = "loading";
  try {
    const res = await fetch(new URL(entry.glb, reviewUrl));
    if (!res.ok) throw new Error(`${entry.glb}: HTTP ${res.status}`);
    const buf = await res.arrayBuffer();
    const gltf = await loader.parseAsync(buf, new URL(".", new URL(entry.glb, reviewUrl)).href);
    const digest = await sha256(buf);
    if (token !== state.loadToken) return;  // a newer selection arrived while this one loaded
    if (state.model) scene.remove(state.model);
    state.model = gltf.scene;
    scene.add(state.model);
    state.label = label;
    state.glbSha = digest;
    $("model").value = label;
    $("model-note").textContent = entry.note || "";
    state.scores = score();
    showScores();
    if (!state.locked) setLocked(false);
    render();
    save();
    document.body.dataset.state = "ready";
    document.body.dataset.model = label;
    $("status").textContent = `Ready · ${label} · IoU ${fmt(state.scores.iou, 4)}`;
  } catch (err) {
    if (token !== state.loadToken) return;
    // Keep the last good model and its scores; report the failed version.
    document.body.dataset.state = state.model ? "ready" : "error";
    $("status").textContent = `Could not load ${label}: ${err.message}`;
    if (state.model) $("model").value = state.label;
    else fail(`Could not load ${label}: ${err.message}`);
  }
}

function exportScores() {
  const s = state.scores, r = state.review;
  if (!s) return;
  const entry = r.models.find((m) => m.label === state.label);
  const data = {
    schema: "reference-overlay-scores/1",
    review: r.title || null,
    model: state.label, glb: entry.glb, glb_sha256: state.glbSha,
    reference: r.reference.image, image_px: [state.W, state.H], camera: r.camera,
    silhouette_iou: s.iou, fit_mean_px: s.fitMean, holdout_mean_px: s.holdoutMean,
    worst: s.worst ? { name: s.worst.name, residual_px: s.worst.residual } : null,
    missing_landmarks: s.missing,
    landmarks: s.landmarks.map((l) => ({ name: l.name, role: l.role, reference_px: l.ref, model_px: l.model, residual_px: l.residual })),
    labels: { silhouette_iou: "check", fit_mean_px: "fit", holdout_mean_px: "check" },
  };
  const a = $("download-link");
  if (a.href) URL.revokeObjectURL(a.href);
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], { type: "application/json" }));
  a.download = `overlay-scores-${state.label}.json`;
  a.click();
}

function bindControls() {
  $("model").addEventListener("change", (e) => loadModel(e.target.value));
  $("opacity").addEventListener("input", (e) => setOpacity(Number(e.target.value)));
  $("mode-shaded").addEventListener("click", () => setMode("shaded"));
  $("mode-silhouette").addEventListener("click", () => setMode(state.mode === "silhouette" ? "shaded" : "silhouette"));
  $("mode-mismatch").addEventListener("click", () => setMode(state.mode === "mismatch" ? "shaded" : "mismatch"));
  $("blink").addEventListener("click", toggleBlink);
  $("pins-toggle").addEventListener("click", () => { state.pins = !state.pins; setPressed("pins-toggle", state.pins); drawPins(); });
  $("lock").addEventListener("click", () => setLocked(!state.locked));
  $("export").addEventListener("click", exportScores);
  addEventListener("keydown", (e) => {
    if (e.target.closest("select, input") || e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (/^[1-9]$/.test(k)) { const m = state.review.models[Number(k) - 1]; if (m) loadModel(m.label); }
    else if (k === "[") setOpacity(state.opacity - 10);
    else if (k === "]") setOpacity(state.opacity + 10);
    else if (k === "s") $("mode-silhouette").click();
    else if (k === "d") $("mode-mismatch").click();
    else if (k === "b") toggleBlink();
    else if (k === "p") $("pins-toggle").click();
    else if (k === "l") setLocked(!state.locked);
    else return;
    e.preventDefault();
  });
  new ResizeObserver(layout).observe(document.querySelector(".stage-wrap"));
  addEventListener("resize", layout);
}

async function main() {
  // A second canvas for the mismatch view, in photo pixels like the pins.
  const mm = document.createElement("canvas");
  mm.id = "mismatch";
  mm.hidden = true;
  $("stage").insertBefore(mm, $("pins"));
  try {
    const res = await fetch(reviewUrl);
    if (!res.ok) throw new Error(`${reviewUrl.pathname}: HTTP ${res.status}`);
    state.review = checkReview(await res.json());
  } catch (err) {
    return fail(err.message);
  }
  const r = state.review;
  document.title = r.title ? `${r.title} · reference overlay` : document.title;
  $("title").textContent = r.title || "Reference overlay review";
  try {
    const img = await loadImage(new URL(r.reference.image, reviewUrl).href);
    if (img.naturalWidth !== r.reference.width || img.naturalHeight !== r.reference.height)
      throw new Error(`reference image is ${img.naturalWidth}×${img.naturalHeight}, review.json says ${r.reference.width}×${r.reference.height}`);
    $("reference").src = img.src;
    state.W = r.reference.width; state.H = r.reference.height;
    if (r.reference.mask) {
      const m = await loadImage(new URL(r.reference.mask, reviewUrl).href);
      if (m.naturalWidth !== state.W || m.naturalHeight !== state.H) throw new Error("reference mask size differs from the reference image");
      const c = document.createElement("canvas");
      c.width = state.W; c.height = state.H;
      const ctx = c.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(m, 0, 0);
      const px = ctx.getImageData(0, 0, state.W, state.H).data;
      state.refMask = new Uint8Array(state.W * state.H);
      for (let i = 0; i < state.refMask.length; i++) state.refMask[i] = px[i * 4] > 127 ? 1 : 0;
    }
  } catch (err) {
    return fail(err.message || "reference image could not be decoded");
  }
  applyCamera(refCamera, r.camera, state.W, state.H);
  viewCamera.copy(refCamera);
  const select = $("model");
  select.replaceChildren(...r.models.map((m, i) => { const o = document.createElement("option"); o.value = m.label; o.textContent = `${i + 1}. ${m.label}`; return o; }));
  bindControls();
  const saved = restore();
  const labels = r.models.map((m) => m.label);
  if (Number.isFinite(saved.opacity)) setOpacity(saved.opacity); else setOpacity(state.opacity);
  if (["shaded", "silhouette", "mismatch"].includes(saved.mode)) setMode(saved.mode);
  layout();
  const first = labels.includes(saved.model) ? saved.model : (labels.includes(r.default_model) ? r.default_model : labels[0]);
  await loadModel(first);
}

main();
