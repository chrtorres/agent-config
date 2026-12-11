// Print cost and profile A/B. Everything runs in the page: files are read with FileReader, never uploaded.
import { parseGcode, formatDuration, costOf } from "./gcode.js";

const $ = (s) => document.querySelector(s);
const files = []; // {name, info} in the order added
let infill = null; // rows from infill_table.json
const KEYS = ["price-kg", "watts", "price-kwh", "buffer"];

function numbers() {
  const v = (id) => Math.max(0, Number($("#" + id).value) || 0);
  return { priceKg: v("price-kg"), watts: v("watts"), priceKwh: v("price-kwh"), buffer: v("buffer") };
}

function money(x) {
  return x.toFixed(2);
}

function td(text, cls) {
  const c = document.createElement("td");
  c.textContent = text; // file names and settings are untrusted text: never innerHTML
  if (cls) c.className = cls;
  return c;
}

function renderCost() {
  const n = numbers();
  const body = $("#cost tbody");
  body.replaceChildren();
  let st = 0, sg = 0, sm = 0, se = 0;
  files.forEach((f, i) => {
    const c = costOf(f.info, n);
    st += f.info.timeS; sg += f.info.grams; sm += c.material; se += c.energy;
    const tr = document.createElement("tr");
    tr.dataset.file = f.name;
    tr.append(td(f.name), td(f.info.slicer || "unknown"), td(formatDuration(f.info.timeS), "n"),
      td(formatDuration(c.bufferedS), "n"), td(f.info.grams.toFixed(2), "n"), td(money(c.material), "n"),
      td(money(c.energy), "n"), td(money(c.material + c.energy), "n total"));
    const rm = document.createElement("td");
    const b = document.createElement("button");
    b.textContent = "Remove"; b.className = "small"; b.setAttribute("aria-label", "Remove " + f.name);
    b.addEventListener("click", () => { files.splice(i, 1); renderAll(); });
    rm.append(b); tr.append(rm); body.append(tr);
  });
  const buf = st * (1 + n.buffer / 100);
  $("#sum-time").textContent = files.length ? formatDuration(st) : "";
  $("#sum-time-buf").textContent = files.length ? formatDuration(buf) : "";
  $("#sum-g").textContent = files.length ? sg.toFixed(2) : "";
  $("#sum-mat").textContent = files.length ? money(sm) : "";
  $("#sum-en").textContent = files.length ? money(se) : "";
  $("#sum-total").textContent = files.length ? money(sm + se) : "";
  $("#cost-empty").hidden = files.length > 0;
  $("#cost tfoot").hidden = files.length === 0;
  $("#export-csv").disabled = $("#clear").disabled = files.length === 0;
}

function renderDiff() {
  const head = $("#diff thead"), body = $("#diff tbody");
  head.replaceChildren(); body.replaceChildren();
  const show = files.length >= 2;
  $("#diff-empty").hidden = show;
  if (!show) return;
  const hr = document.createElement("tr");
  const th0 = document.createElement("th"); th0.textContent = "Setting"; th0.scope = "col"; hr.append(th0);
  files.forEach((f) => { const t = document.createElement("th"); t.scope = "col"; t.textContent = f.name; hr.append(t); });
  head.append(hr);
  const keys = [...new Set(files.flatMap((f) => Object.keys(f.info.settings)))].sort();
  const only = $("#only-diff").checked, q = $("#filter").value.trim().toLowerCase();
  let shown = 0;
  for (const k of keys) {
    const vals = files.map((f) => f.info.settings[k]);
    const differs = new Set(vals.map((v) => v ?? "—")).size > 1;
    if ((only && !differs) || (q && !k.toLowerCase().includes(q))) continue;
    const tr = document.createElement("tr");
    tr.dataset.key = k;
    if (differs) tr.className = "differs";
    const th = document.createElement("th"); th.scope = "row"; th.textContent = k; tr.append(th);
    vals.forEach((v) => tr.append(td(v ?? "—")));
    body.append(tr); shown++;
  }
  if (!shown) {
    const tr = document.createElement("tr");
    const c = td(only ? "No settings differ" + (q ? " for this filter" : "") : "No settings match", "none");
    c.colSpan = files.length + 1; tr.append(c); body.append(tr);
  }
}

function renderInfill() {
  const head = $("#infill thead"), body = $("#infill tbody");
  head.replaceChildren(); body.replaceChildren();
  $("#inf-empty").hidden = !!infill;
  if (!infill) return;
  const n = numbers();
  const cols = ["part", "pattern", "time", "grams", "crossings_per_layer", "material", "energy", "total"];
  const hr = document.createElement("tr");
  cols.forEach((c) => { const t = document.createElement("th"); t.scope = "col"; t.textContent = c.replaceAll("_", " "); hr.append(t); });
  head.append(hr);
  // cheapest pattern per part gets marked: that is the question the table answers
  const best = {};
  const rows = infill.map((r) => {
    const c = costOf({ timeS: r.time_s, grams: r.grams }, n);
    const total = c.material + c.energy;
    if (!(r.part in best) || total < best[r.part]) best[r.part] = total;
    return { r, c, total };
  });
  for (const { r, c, total } of rows) {
    const tr = document.createElement("tr");
    tr.dataset.part = r.part; tr.dataset.pattern = r.pattern;
    if (total === best[r.part]) tr.className = "best";
    tr.append(td(r.part), td(r.pattern), td(formatDuration(r.time_s), "n"), td(Number(r.grams).toFixed(2), "n"),
      td(String(r.crossings_per_layer), "n"), td(money(c.material), "n"), td(money(c.energy), "n"), td(money(total), "n total"));
    body.append(tr);
  }
}

function renderAll() {
  renderCost(); renderDiff(); renderInfill();
}

function say(text, bad) {
  const m = $("#msg");
  m.textContent = text; m.className = bad ? "bad" : "";
}

async function addFiles(list) {
  const bad = [];
  for (const file of list) {
    const text = await file.text();
    const info = parseGcode(text);
    if (!info.ok) { bad.push(`${file.name}: ${info.error}`); continue; }
    const at = files.findIndex((f) => f.name === file.name);
    if (at >= 0) files[at] = { name: file.name, info }; else files.push({ name: file.name, info });
  }
  renderAll();
  say(bad.length ? "Not added: " + bad.join("; ") : `${files.length} file(s) loaded.`, bad.length > 0);
}

function exportCsv() {
  const n = numbers();
  const esc = (s) => /[",\n]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s;
  const lines = ["file,slicer,time_s,time_with_buffer_s,grams,material,energy,total"];
  for (const f of files) {
    const c = costOf(f.info, n);
    lines.push([esc(f.name), esc(f.info.slicer || ""), f.info.timeS, Math.round(c.bufferedS), f.info.grams,
      money(c.material), money(c.energy), money(c.material + c.energy)].join(","));
  }
  const a = $("#download-link");
  a.href = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/csv" }));
  a.download = "print-costs.csv";
  a.click();
}

// inputs persist between visits (this browser only)
for (const k of KEYS) {
  const saved = localStorage.getItem("cost-app:" + k);
  if (saved !== null) $("#" + k).value = saved;
  $("#" + k).addEventListener("input", () => { localStorage.setItem("cost-app:" + k, $("#" + k).value); renderCost(); renderInfill(); });
}
$("#files").addEventListener("change", (e) => { addFiles([...e.target.files]); e.target.value = ""; });
const drop = $("#drop");
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); addFiles([...e.dataTransfer.files]); });
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#files").click(); } });
$("#only-diff").addEventListener("change", renderDiff);
$("#filter").addEventListener("input", renderDiff);
$("#export-csv").addEventListener("click", exportCsv);
$("#clear").addEventListener("click", () => { files.length = 0; renderAll(); say("Cleared."); });
$("#infill-file").addEventListener("change", async (e) => {
  const f = e.target.files[0]; e.target.value = "";
  if (!f) return;
  try {
    const rows = JSON.parse(await f.text());
    if (!Array.isArray(rows) || !rows.every((r) => r.part && r.pattern && Number.isFinite(r.time_s) && Number.isFinite(r.grams)))
      throw new Error("expected a list of rows with part, pattern, time_s and grams");
    infill = rows; renderInfill(); say(`Infill table: ${rows.length} rows.`);
  } catch (err) {
    say(`${f.name}: ${err.message}`, true);
  }
});
renderAll();
document.body.dataset.state = "ready";
