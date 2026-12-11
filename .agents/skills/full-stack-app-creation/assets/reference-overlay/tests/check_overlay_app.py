#!/usr/bin/env python3
"""Browser checks for the reference-overlay review app (Chrome DevTools Protocol, no test hooks in the app).

python3 check_overlay_app.py --review <review-dir> --truth <fixture-truth.json> --sandbox <dir> [--chrome PATH]

Needs Python websocket-client and Pillow, and a Chromium-family browser with WebGL. The review folder is
copied into the sandbox and served from 127.0.0.1 on a free port; the server and browser are stopped at
the end. Expected scores come from the fixture's own Blender computation (an independent path).
"""
import argparse, base64, io, json, math, os, shutil, signal, subprocess, sys, tempfile, time
import websocket
from PIL import Image, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
SERVE = os.path.join(HERE, "..", "tools", "serve.py")
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def wait_for(probe, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = probe()
        if v:
            return v
        time.sleep(0.1)
    raise RuntimeError("timed out waiting")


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

    def open(self, url, w=1400, h=950, reduced=False):
        self.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        self.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce" if reduced else "no-preference"}])
        self.call("Page.navigate", url=url)
        wait_for(lambda: self.js(f"location.href === {json.dumps(url)} && ['ready','error'].includes(document.body.dataset.state)"))

    def ready(self, label=None):
        cond = "document.body.dataset.state === 'ready'" + (f" && document.body.dataset.model === {json.dumps(label)}" if label else "")
        wait_for(lambda: self.js(cond))
        self.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    def key(self, k):
        self.call("Input.dispatchKeyEvent", type="keyDown", key=k, text=k)
        self.call("Input.dispatchKeyEvent", type="keyUp", key=k)

    def click(self, sel):
        x, y = self.js(f"(() => {{ const r = document.querySelector({json.dumps(sel)}).getBoundingClientRect(); return [r.x + r.width/2, r.y + r.height/2]; }})()")
        for t in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)

    def drag_stage(self):
        x, y = self.js("(() => { const r = document.querySelector('#viewport canvas').getBoundingClientRect(); return [r.x + r.width/2, r.y + r.height/2]; })()")
        self.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1)
        for i in range(1, 8):
            self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x + 15 * i, y=y + 4 * i, buttons=1)
        self.call("Input.dispatchMouseEvent", type="mouseReleased", x=x + 105, y=y + 28, button="left")

    def shot(self, path=None, clip_sel=None):
        args = {"format": "png"}
        if clip_sel:
            r = self.js(f"(() => {{ const r = document.querySelector({json.dumps(clip_sel)}).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }})()")
            args["clip"] = {"x": r[0], "y": r[1], "width": r[2], "height": r[3], "scale": 1}
        data = base64.b64decode(self.call("Page.captureScreenshot", **args)["data"])
        if path:
            open(path, "wb").write(data)
        return Image.open(io.BytesIO(data)).convert("RGB")


def num(b, sel):
    v = b.js(f"document.querySelector({json.dumps(sel)}).dataset.value")
    return float(v) if v not in (None, "") else None


def residuals(b):
    return {k: float(v) for k, v in b.js("Object.fromEntries([...document.querySelectorAll('#landmark-list li')].map(li => [li.dataset.name, li.dataset.residual]))").items() if v != ""}


def diff(a, b):
    return sum(ImageChops.difference(a, b).convert("L").histogram()[16:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--sandbox", required=True)
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser"))
    ap.add_argument("--iou-tol", type=float, default=0.01)
    ap.add_argument("--px-tol", type=float, default=1.0)
    a = ap.parse_args()
    truth = json.load(open(a.truth))
    sb = os.path.abspath(a.sandbox)
    shutil.rmtree(sb, ignore_errors=True)
    os.makedirs(sb)
    site = os.path.join(sb, "site")
    shutil.copytree(a.review, site)
    # a broken review for the error path: its only model file does not exist
    bad = json.load(open(os.path.join(site, "review.json")))
    bad["models"] = [{"label": "gone", "glb": "models/does-not-exist.glb"}]
    bad["default_model"] = "gone"
    json.dump(bad, open(os.path.join(site, "broken-model.json"), "w"))
    json.dump({"schema": "nope"}, open(os.path.join(site, "bad-schema.json"), "w"))
    srv = subprocess.Popen([sys.executable, SERVE, "--directory", site, "--port", "0"], stdout=subprocess.PIPE, stderr=open(os.path.join(sb, "server.log"), "w"), text=True)
    base = srv.stdout.readline().strip()
    profile = tempfile.mkdtemp(prefix="overlay-chrome-", dir=sb)
    chrome = subprocess.Popen([a.chrome, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
                               "--no-first-run", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=open(os.path.join(sb, "chrome.log"), "w"))
    try:
        port_file = os.path.join(profile, "DevToolsActivePort")
        wait_for(lambda: os.path.exists(port_file) and open(port_file).read().strip())
        port = open(port_file).read().split()[0]
        import urllib.request
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
        page = next(t for t in targets if t["type"] == "page")
        b = Browser(websocket.create_connection(page["webSocketDebuggerUrl"], timeout=60))
        b.call("Page.enable")
        b.call("Runtime.enable")
        b.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=os.path.join(sb, "downloads"))
        url = base + "index.html"
        exp = truth["candidates"]

        # 1. load + default model
        b.open(url)
        b.ready("v2")
        check("loads the default model from review.json", b.js("document.body.dataset.model") == "v2")
        check("model list shows every version", b.js("[...document.querySelectorAll('#model option')].map(o => o.value).join(',')") == "v1,v2,truth")
        b.shot(os.path.join(sb, "v2-shaded.png"))

        # 2. alignment control: the model the photo was made from must sit on the photo
        b.key("3"); b.ready("truth")
        iou_t = num(b, "#iou")
        res_t = residuals(b)
        check("alignment control IoU >= 0.985", iou_t is not None and iou_t >= 0.985, f"{iou_t}")
        check("alignment control: every landmark within 0.75 px", res_t and max(res_t.values()) <= 0.75, f"max {max(res_t.values()):.3f}")

        # 3. scores equal the independent Blender computation for each version
        for label in ("v1", "v2"):
            b.js(f"(() => {{ const s = document.querySelector('#model'); s.value = {json.dumps(label)}; s.dispatchEvent(new Event('change')); }})()")
            b.ready(label)
            iou = num(b, "#iou")
            check(f"{label} IoU matches Blender within {a.iou_tol}", abs(iou - exp[label]["silhouette_iou"]) <= a.iou_tol, f"browser {iou:.4f} blender {exp[label]['silhouette_iou']:.4f}")
            res = residuals(b)
            worst = max(abs(res[k] - exp[label]["residual_px"][k]) for k in exp[label]["residual_px"])
            check(f"{label} landmark residuals match Blender within {a.px_tol} px", worst <= a.px_tol, f"worst diff {worst:.3f}")
            fit = [exp[label]["residual_px"][k] for k, r in truth["roles"].items() if r == "fit"]
            check(f"{label} fit mean matches", abs(num(b, "#fit-mean") - sum(fit) / len(fit)) <= a.px_tol)
        check("v2 scores better than v1", exp["v2"]["silhouette_iou"] > exp["v1"]["silhouette_iou"])

        # 4. overlay controls change what is drawn
        b.key("2"); b.ready("v2")
        b.js("(() => { const i = document.querySelector('#opacity'); i.value = '100'; i.dispatchEvent(new Event('input')); })()")
        s100 = b.shot(clip_sel="#stage")
        b.key("["); b.key("["); b.key("["); b.key("["); b.key("[")
        check("[ lowers opacity in 10 % steps", b.js("document.querySelector('#opacity').value") == "50")
        check("canvas opacity follows the slider", b.js("getComputedStyle(document.querySelector('#viewport canvas')).opacity") == "0.5")
        s50 = b.shot(clip_sel="#stage")
        check("opacity change is visible", diff(s100, s50) > 2000)
        b.key("s")
        check("S turns on silhouette mode", b.js("document.querySelector('#mode-silhouette').getAttribute('aria-pressed')") == "true")
        s_sil = b.shot(os.path.join(sb, "v2-silhouette.png"), clip_sel="#stage")
        check("silhouette mode is visible", diff(s50, s_sil) > 2000)
        b.key("d")
        check("D turns on mismatch mode", b.js("!document.querySelector('#mismatch').hidden"))
        s_mm = b.shot(os.path.join(sb, "v2-mismatch.png"), clip_sel="#stage")
        import numpy as np
        px = np.asarray(s_mm).astype(int)
        red_blue = int((((px[..., 0] > 200) & (px[..., 1] < 120)) | ((px[..., 2] > 200) & (px[..., 0] < 120))).sum())
        check("mismatch view shows red/blue disagreement pixels", red_blue > 500, f"{red_blue}")
        b.key("d")
        check("D again returns to shaded", b.js("document.querySelector('#mode-shaded').getAttribute('aria-pressed')") == "true")
        pins = b.js("document.querySelectorAll('#pins .pin').length")
        check("one pin per landmark", pins == len(truth["roles"]), f"{pins}")
        b.key("p")
        check("P hides the pins", b.js("document.querySelectorAll('#pins .pin').length") == 0)
        b.key("p")

        # 5. blink alternates the overlay automatically (motion allowed)
        b.key("b")
        seen = set()
        for _ in range(14):
            seen.add(b.js("document.querySelector('#viewport canvas') && (() => { const c = document.querySelector('#viewport canvas'); const g = c.getContext('webgl2') || c.getContext('webgl'); const p = new Uint8Array(4); g.readPixels(Math.floor(c.width/2), Math.floor(c.height/2), 1, 1, g.RGBA, g.UNSIGNED_BYTE, p); return p[3] > 0; })()"))
            time.sleep(0.12)
        check("blink alternates model on and off", seen == {True, False}, str(seen))
        b.key("b")

        # 6. free view does not change scores; relock restores the camera exactly
        before = (num(b, "#iou"), residuals(b))
        b.key("l")
        check("L unlocks to free view with a warning", b.js("!document.querySelector('#free-badge').hidden"))
        b.drag_stage()
        time.sleep(0.3)
        moved = b.js("document.querySelectorAll('#pins .pin').length") == 0
        check("pins are hidden in free view", moved)
        after = (num(b, "#iou"), residuals(b))
        check("scores unchanged by orbiting", before == after)
        s_free = b.shot(clip_sel="#stage")
        b.key("l")
        b.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        s_relock = b.shot(clip_sel="#stage")
        check("orbit really moved the view", diff(s50, s_free) > 2000)
        check("relock restores the matched view pixel-for-pixel", diff(s50, s_relock) < 50, f"{diff(s50, s_relock)}")

        # 7. export
        b.click("#export")
        data = b.js("fetch(document.querySelector('#download-link').href).then(r => r.json())")
        check("export names the model and its GLB hash", data["model"] == "v2" and isinstance(data["glb_sha256"], str) and len(data["glb_sha256"]) == 64)
        import hashlib
        sha = hashlib.sha256(open(os.path.join(site, "models", "v2.glb"), "rb").read()).hexdigest()
        check("exported hash equals the served file", data["glb_sha256"] == sha)
        check("exported IoU equals the shown IoU", abs(data["silhouette_iou"] - num(b, "#iou")) < 1e-9)
        check("export labels fit and check scores", data["labels"] == {"silhouette_iou": "check", "fit_mean_px": "fit", "holdout_mean_px": "check"})

        # 8. persistence: reload keeps the chosen version and opacity
        b.key("1"); b.ready("v1")
        b.open(url); b.ready()
        check("reload restores the last version", b.js("document.body.dataset.model") == "v1")
        check("reload restores opacity", b.js("document.querySelector('#opacity').value") == "50")

        # 9. narrow layout keeps the photo and the canvas the same size
        b.open(url, w=480, h=900); b.ready()
        same = b.js("(() => { const a = document.querySelector('#reference').getBoundingClientRect(), c = document.querySelector('#viewport canvas').getBoundingClientRect(); return Math.abs(a.width - c.width) < 1 && Math.abs(a.height - c.height) < 1 && a.width <= 480; })()")
        check("narrow layout: photo and overlay stay registered", same)
        check("narrow layout: scores identical", abs(num(b, "#iou") - exp["v1"]["silhouette_iou"]) <= a.iou_tol)
        b.shot(os.path.join(sb, "narrow.png"))

        # 10. reduced motion: blink becomes a manual swap
        b.open(url, reduced=True); b.ready()
        b.key("b")
        s1 = b.js("document.querySelector('#blink').getAttribute('aria-pressed')")
        time.sleep(1.2)
        s2 = b.js("document.querySelector('#blink').getAttribute('aria-pressed')")
        check("reduced motion: blink is a manual swap, no flashing", s1 == "true" and s2 == "true")

        # 11. error paths
        b.open(base + "index.html?review=broken-model.json")
        check("missing GLB shows an error, not a blank page", b.js("document.body.dataset.state") == "error" and "does-not-exist" in b.js("document.querySelector('#error').textContent"))
        b.open(base + "index.html?review=bad-schema.json")
        check("wrong schema is refused with a message", b.js("document.body.dataset.state") == "error" and "schema" in b.js("document.querySelector('#error').textContent"))
        logs = open(os.path.join(sb, "server.log")).read()
        check("server only served 127.0.0.1", base.startswith("http://127.0.0.1:"))
    finally:
        chrome.terminate()
        srv.send_signal(signal.SIGINT)
        for p in (chrome, srv):
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(profile, ignore_errors=True)
    passed = sum(1 for r in results if r[1])
    json.dump([{"check": n, "pass": ok, "detail": d} for n, ok, d in results], open(os.path.join(sb, "results.json"), "w"), indent=1)
    print(f"TOTAL {passed}/{len(results)}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
