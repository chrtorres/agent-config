#!/usr/bin/env python3
"""Browser checks for the print cost and profile A/B app, judged by an independent Python reading of the files.

python3 check_cost_app.py --app <app-dir> --gcode a.gcode b.gcode [...] --infill infill_table.json --sandbox <dir> [--chrome PATH]

Serves a copy of the app on 127.0.0.1, drives the real page over the Chrome DevTools Protocol (file inputs, typing,
clicks, reload, download), and compares every number the page shows with values this script computes itself from
the same G-code and JSON. Needs Python websocket-client and a Chromium-family browser. Server and browser are
stopped at the end. Exit 0 only when every check passes."""
import argparse, base64, csv, io, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
import websocket

HERE = os.path.dirname(os.path.abspath(__file__))
SERVE = os.path.join(HERE, "..", "tools", "serve.py")
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def wait_for(probe, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = probe()
        if v:
            return v
        time.sleep(0.05)
    raise RuntimeError("timed out waiting")


# ---------- independent reading (not the app's code) ----------
def py_read(path):
    t = g = None; settings = {}
    for line in open(path, errors="replace"):
        if not line.startswith(";"):
            continue
        s = line[1:].strip()
        dur = lambda txt: sum(int(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u] for n, u in re.findall(r"(\d+)\s*([dhms])", txt))
        if s.startswith("estimated printing time (normal mode)"):
            t = dur(s.split("=", 1)[1])
        elif "total estimated time:" in s:  # OrcaSlicer style
            t = dur(s.split("total estimated time:", 1)[1].split(";")[0])
        elif s.startswith("filament used [g]"):
            g = float(s.split("=", 1)[1])
        elif s.startswith("total filament weight [g]"):  # OrcaSlicer style
            g = float(s.split(":", 1)[1])
        else:
            m = re.match(r"^([a-z][a-z0-9_]*)\s*=\s*(.*)$", s)
            if m and m.group(1) != "prusaslicer_config":  # "begin"/"end" markers, not a setting
                settings[m.group(1)] = m.group(2)
    return t, g, settings


def py_cost(t, g, price_kg, watts, price_kwh, buf):
    tb = t * (1 + buf / 100)
    return tb, g / 1000 * price_kg, watts * tb / 3600 / 1000 * price_kwh


class Browser:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m["result"]

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")

    def settle(self):
        self.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    def open(self, url, w=1300, h=950):
        self.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        self.call("Page.navigate", url=url)
        wait_for(lambda: self.js("document.body && document.body.dataset.state === 'ready'"))

    def set_files(self, sel, paths):
        root = self.call("DOM.getDocument")["root"]["nodeId"]
        node = self.call("DOM.querySelector", nodeId=root, selector=sel)["nodeId"]
        self.call("DOM.setFileInputFiles", files=paths, nodeId=node)

    def type_into(self, sel, text):
        self.js(f"(() => {{ const e = document.querySelector({json.dumps(sel)}); e.focus(); e.select && e.select(); }})()")
        self.call("Input.insertText", text=text)
        self.settle()

    def shot(self, path):
        open(path, "wb").write(base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"]))


def table(b, sel):
    return b.js(f"[...document.querySelectorAll('{sel} tbody tr')].map(tr => [...tr.children].map(c => c.textContent))")


def fmt(sec):
    sec = round(sec); h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True); ap.add_argument("--gcode", nargs="+", required=True)
    ap.add_argument("--infill", required=True); ap.add_argument("--sandbox", required=True)
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser"))
    a = ap.parse_args()
    sb = os.path.abspath(a.sandbox); shutil.rmtree(sb, ignore_errors=True); os.makedirs(sb)
    site = os.path.join(sb, "site"); shutil.copytree(a.app, site)
    bad = os.path.join(sb, "not-gcode.gcode"); open(bad, "w").write("hello\n; just a note\n")
    gpaths = [os.path.abspath(p) for p in a.gcode]
    srv = subprocess.Popen([sys.executable, SERVE, "--directory", site, "--port", "0"], stdout=subprocess.PIPE,
                           stderr=open(os.path.join(sb, "server.log"), "w"), text=True)
    base = srv.stdout.readline().strip()
    profile = tempfile.mkdtemp(prefix="cost-chrome-", dir=sb)
    chrome = subprocess.Popen([a.chrome, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
                               "--no-first-run", "about:blank"], stdout=subprocess.DEVNULL, stderr=open(os.path.join(sb, "chrome.log"), "w"))
    try:
        port_file = os.path.join(profile, "DevToolsActivePort")
        wait_for(lambda: os.path.exists(port_file) and open(port_file).read().strip())
        port = open(port_file).read().split()[0]
        page = next(t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json")) if t["type"] == "page")
        b = Browser(websocket.create_connection(page["webSocketDebuggerUrl"], timeout=120))
        b.call("Page.enable"); b.call("Runtime.enable"); b.call("DOM.enable")
        dl = os.path.join(sb, "downloads"); os.makedirs(dl)
        b.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=dl)
        url = base + "index.html"
        b.open(url)
        b.js("localStorage.clear()"); b.open(url)
        check("page loads with empty states", b.js("!document.querySelector('#cost-empty').hidden && !document.querySelector('#diff-empty').hidden && document.querySelector('#export-csv').disabled"))

        # 1. a file that is not sliced G-code is refused with a reason, nothing added
        b.set_files("#files", [bad]); wait_for(lambda: b.js("document.querySelector('#msg').textContent.length > 0"))
        msg = b.js("document.querySelector('#msg').textContent")
        check("non-G-code file is refused with a reason", "not-gcode.gcode" in msg and "no slicer time" in msg and b.js("document.querySelector('#msg').className") == "bad", msg)
        check("refused file adds no row", len(table(b, "#cost")) == 0)

        # 2. real files: every number against the independent reading
        b.set_files("#files", gpaths); wait_for(lambda: len(table(b, "#cost")) == len(gpaths))
        rows = table(b, "#cost")
        P = dict(price_kg=20.0, watts=120.0, price_kwh=0.15, buf=12.0)
        ref = {os.path.basename(p): py_read(p) for p in gpaths}
        ok = True; worst = ""
        for r in rows:
            t, g, _ = ref[r[0]]; tb, mat, en = py_cost(t, g, **P)
            exp = [fmt(t), fmt(tb), f"{g:.2f}", f"{mat:.2f}", f"{en:.2f}", f"{mat + en:.2f}"]
            if r[2:8] != exp:
                ok = False; worst = f"{r[0]}: page {r[2:8]} vs {exp}"
        check("every row's time, buffered time, grams, material, energy and total match an independent reading", ok, worst or f"{len(rows)} rows")
        tt = sum(v[0] for v in ref.values()); gg = sum(v[1] for v in ref.values())
        tb, mat, en = py_cost(tt, gg, **P)
        foot = b.js("['#sum-time','#sum-time-buf','#sum-g','#sum-mat','#sum-en','#sum-total'].map(s => document.querySelector(s).textContent)")
        check("batch totals match (time, +12 % buffer, grams, cost)", foot == [fmt(tt), fmt(tb), f"{gg:.2f}", f"{mat:.2f}", f"{en:.2f}", f"{mat + en:.2f}"], str(foot))

        # 3. settings diff: exactly the keys that differ, with the right values in each column
        diff = b.js("[...document.querySelectorAll('#diff tbody tr')].map(tr => tr.dataset.key)")
        names = [os.path.basename(p) for p in gpaths]
        keys = sorted(set().union(*[set(ref[n][2]) for n in names]))
        exp_keys = [k for k in keys if len({ref[n][2].get(k, "—") for n in names}) > 1]
        check("'only differences' lists exactly the settings that differ", diff == exp_keys, f"{diff}")
        vals = b.js("[...document.querySelectorAll('#diff tbody tr')].map(tr => [...tr.querySelectorAll('td')].map(c => c.textContent))")
        check("each differing setting shows each file's own value", all(v == [ref[n][2].get(k, "—") for n in names] for k, v in zip(diff, vals)))
        b.js("document.querySelector('#only-diff').click()"); b.settle()
        allrows = b.js("document.querySelectorAll('#diff tbody tr').length")
        check("unticking shows every setting", allrows == len(keys), f"{allrows} vs {len(keys)}")
        b.type_into("#filter", "bridge")
        fk = b.js("[...document.querySelectorAll('#diff tbody tr')].map(tr => tr.dataset.key)")
        check("filter narrows to matching settings", fk == [k for k in keys if "bridge" in k], str(fk))
        b.type_into("#filter", ""); b.js("document.querySelector('#only-diff').click()"); b.settle()

        # 4. changing a number re-prices immediately, and survives a reload
        b.type_into("#price-kg", "31.5"); b.type_into("#watts", "95")
        P2 = dict(price_kg=31.5, watts=95.0, price_kwh=0.15, buf=12.0)
        t, g, _ = ref[names[0]]; _, mat, en = py_cost(t, g, **P2)
        r0 = next(r for r in table(b, "#cost") if r[0] == names[0])
        check("editing price and power re-prices the row", r0[5:8] == [f"{mat:.2f}", f"{en:.2f}", f"{mat + en:.2f}"], str(r0[5:8]))
        b.open(url)
        check("numbers persist after reload", b.js("[document.querySelector('#price-kg').value, document.querySelector('#watts').value]") == ["31.5", "95"])
        check("files are not kept after reload (nothing stored but the numbers)", len(table(b, "#cost")) == 0)

        # 5. CSV export equals what is shown
        b.set_files("#files", gpaths); wait_for(lambda: len(table(b, "#cost")) == len(gpaths))
        b.js("document.querySelector('#export-csv').click()")
        f = wait_for(lambda: next((os.path.join(dl, x) for x in os.listdir(dl) if x.endswith(".csv")), None))
        time.sleep(0.3)
        rows_csv = list(csv.DictReader(open(f)))
        ok = len(rows_csv) == len(gpaths)
        for r in rows_csv:
            t, g, _ = ref[r["file"]]; tb, mat, en = py_cost(t, g, **P2)
            ok &= int(r["time_s"]) == t and int(r["time_with_buffer_s"]) == round(tb) and abs(float(r["grams"]) - g) < 1e-9 and r["total"] == f"{mat + en:.2f}"
        check("exported CSV holds the same values", ok, os.path.basename(f))

        # 6. remove one file
        b.js(f"document.querySelector('#cost tbody tr[data-file={json.dumps(names[0])}] button').click()"); b.settle()
        check("Remove drops that file only", [r[0] for r in table(b, "#cost")] == names[1:])
        b.set_files("#files", gpaths[:1]); wait_for(lambda: len(table(b, "#cost")) == len(gpaths))

        # 7. infill table priced with the same numbers; cheapest pattern per part marked
        rows_inf = json.load(open(a.infill))
        b.set_files("#infill-file", [os.path.abspath(a.infill)]); wait_for(lambda: len(table(b, "#infill")) == len(rows_inf))
        shown = b.js("[...document.querySelectorAll('#infill tbody tr')].map(tr => ({part: tr.dataset.part, pattern: tr.dataset.pattern, best: tr.className === 'best', total: tr.lastElementChild.textContent}))")
        ok = True; best = {}
        for r in rows_inf:
            _, mat, en = py_cost(r["time_s"], r["grams"], **P2)
            best[r["part"]] = min(best.get(r["part"], 1e9), round(mat + en, 10))
        for r, s in zip(rows_inf, shown):
            _, mat, en = py_cost(r["time_s"], r["grams"], **P2)
            ok &= s["total"] == f"{mat + en:.2f}" and s["best"] == (round(mat + en, 10) == best[r["part"]])
        check("infill rows priced like the cost table, cheapest per part marked", ok, f"{len(shown)} rows")
        badj = os.path.join(sb, "bad.json"); open(badj, "w").write('{"rows": 3}')
        b.set_files("#infill-file", [badj]); b.settle()
        check("a wrong JSON is refused with a reason and the table is kept", "expected a list" in b.js("document.querySelector('#msg').textContent") and len(table(b, "#infill")) == len(rows_inf))

        # 8. keyboard and layout
        b.js("document.activeElement && document.activeElement.blur()")
        order = []
        for _ in range(8):
            b.call("Input.dispatchKeyEvent", type="keyDown", key="Tab", code="Tab", windowsVirtualKeyCode=9)
            b.call("Input.dispatchKeyEvent", type="keyUp", key="Tab", code="Tab", windowsVirtualKeyCode=9)
            order.append(b.js("document.activeElement.id || document.activeElement.tagName"))
        check("Tab reaches the four numbers and the drop zone in order", order[:5] == ["price-kg", "watts", "price-kwh", "buffer", "drop"], str(order))
        b.shot(os.path.join(sb, "wide.png"))
        b.open(url, w=390, h=844)
        b.set_files("#files", gpaths); wait_for(lambda: len(table(b, "#cost")) == len(gpaths))
        over = b.js("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("phone width: no sideways page scroll", over <= 0, f"{over}px")
        b.shot(os.path.join(sb, "phone.png"))
    finally:
        chrome.terminate(); srv.terminate()
        chrome.wait(10); srv.wait(10)
    passed = sum(1 for r in results if r[1])
    json.dump([{"check": n, "pass": ok, "detail": d} for n, ok, d in results], open(os.path.join(sb, "results.json"), "w"), indent=1)
    print(f"TOTAL {passed}/{len(results)}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
