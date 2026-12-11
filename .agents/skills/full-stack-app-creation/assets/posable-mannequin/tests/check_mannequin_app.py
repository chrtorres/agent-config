#!/usr/bin/env python3
"""Browser checks for the posable mannequin, with Blender as the independent judge.

python3 check_mannequin_app.py --review <review-dir> --fixture <dir with rig.json + mannequin.blend> --sandbox <dir>
                               [--chrome PATH] [--blender PATH]

Drives the real page over the Chrome DevTools Protocol (mouse, keyboard, file input; the app has no test
hooks), saves every pose, PNG and clip the page exports, then has Blender replay them with its own FK
(blender/verify_exports.py, which applies them with blender/apply_pose.py) and applies the thresholds from the brief. Needs Python websocket-client and
Pillow, a Chromium-family browser with WebGL, and Blender. The review is copied into the sandbox and served on
127.0.0.1; the server and browser are stopped at the end.
"""
import argparse, base64, colorsys, io, json, math, os, shutil, signal, subprocess, sys, tempfile, time, urllib.request
import numpy as np
import websocket
from PIL import Image, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
SERVE = os.path.join(HERE, "..", "tools", "serve.py")
VERIFY = os.path.join(HERE, "..", "blender", "verify_exports.py")
FRESH = os.path.join(HERE, "..", "blender", "check_fresh_metarig.py")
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


# ---------- small quaternion helpers (w, x, y, z), written independently of the app ----------

def qmul(a, b):
    aw, ax, ay, az = a; bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)


def axis_q(axis, deg):
    h = math.radians(deg) / 2
    v = [0, 0, 0]; v["xyz".index(axis)] = math.sin(h)
    return (math.cos(h), *v)


def euler_xyz(x, y, z):  # Blender XYZ Euler: X first, then Y, then Z
    return qmul(axis_q("z", z), qmul(axis_q("y", y), axis_q("x", x)))


def qangle(a, b):  # angle between two rotations, degrees
    d = abs(sum(i * j for i, j in zip(a, b)))
    return math.degrees(2 * math.acos(min(1.0, d)))


def qrot(q, v):
    w, x, y, z = q
    p = qmul(qmul(q, (0, *v)), (w, -x, -y, -z))
    return p[1:]


def dist(a, b):
    return math.dist(a, b)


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

    def frames(self, n=2):
        self.js("new Promise(r => { let k = %d; const f = () => (--k ? requestAnimationFrame(f) : r()); requestAnimationFrame(f); })" % n)

    def open(self, url, w=1400, h=950):
        self.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        self.call("Page.navigate", url=url)
        wait_for(lambda: self.js(f"location.href === {json.dumps(url)} && ['ready','error'].includes(document.body.dataset.state)"))
        self.frames(3)

    def key(self, k, mods=0, times=1):
        text = k if len(k) == 1 and not (mods & 2) else None
        for _ in range(times):
            down = {"type": "keyDown", "key": k, "modifiers": mods}
            if text:
                down["text"] = text
            self.call("Input.dispatchKeyEvent", **down)
            self.call("Input.dispatchKeyEvent", type="keyUp", key=k, modifiers=mods)
        self.frames()

    def click(self, sel):
        self.js(f"document.querySelector({json.dumps(sel)}).click()")
        self.frames()

    def value(self, sel, v, events=("input", "change")):
        self.js(f"(() => {{ const e = document.querySelector({json.dumps(sel)}); e.value = {json.dumps(str(v))}; "
                + "".join(f"e.dispatchEvent(new Event('{ev}', {{bubbles: true}}));" for ev in events) + "})()")
        self.frames()

    def drag(self, x0, y0, dx, dy, steps=10):
        self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x0, y=y0)
        self.call("Input.dispatchMouseEvent", type="mousePressed", x=x0, y=y0, button="left", buttons=1, clickCount=1)
        for i in range(1, steps + 1):
            self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x0 + dx * i / steps, y=y0 + dy * i / steps, button="left", buttons=1)
        self.call("Input.dispatchMouseEvent", type="mouseReleased", x=x0 + dx, y=y0 + dy, button="left", buttons=0, clickCount=1)
        self.frames(3)

    def set_file(self, sel, path):
        root = self.call("DOM.getDocument")["root"]["nodeId"]
        node = self.call("DOM.querySelector", nodeId=root, selector=sel)["nodeId"]
        self.call("DOM.setFileInputFiles", files=[path], nodeId=node)

    def shot(self, path=None, clip_sel=None):
        args = {"format": "png"}
        if clip_sel:
            r = self.js(f"(() => {{ const r = document.querySelector({json.dumps(clip_sel)}).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }})()")
            args["clip"] = {"x": r[0], "y": r[1], "width": r[2], "height": r[3], "scale": 1}
        data = base64.b64decode(self.call("Page.captureScreenshot", **args)["data"])
        if path:
            open(path, "wb").write(data)
        return Image.open(io.BytesIO(data)).convert("RGB")

    def message(self):
        return self.js("document.querySelector('#message').textContent")


def diff(a, b):
    return sum(ImageChops.difference(a, b).convert("L").histogram()[16:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", required=True)
    ap.add_argument("--fixture", required=True)
    ap.add_argument("--sandbox", required=True)
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser"))
    ap.add_argument("--blender", default=shutil.which("blender"))
    a = ap.parse_args()
    rig = json.load(open(os.path.join(a.fixture, "rig.json")))
    rest_bones = {b["name"]: b for b in rig["bones"]}
    sb = os.path.abspath(a.sandbox)
    shutil.rmtree(sb, ignore_errors=True)
    os.makedirs(sb)
    exports = os.path.join(sb, "exports")
    os.makedirs(exports)
    site = os.path.join(sb, "site")
    shutil.copytree(a.review, site)
    cfg = json.load(open(os.path.join(site, "mannequin.json")))
    json.dump({**cfg, "glb": "models/does-not-exist.glb"}, open(os.path.join(site, "missing-model.json"), "w"))
    json.dump({**cfg, "schema": "nope"}, open(os.path.join(site, "bad-schema.json"), "w"))
    bad_rig = json.load(open(os.path.join(site, "models", "rig.json")))
    bad_rig["bones"].append({**bad_rig["bones"][0], "name": "tail.001", "posable": True})
    json.dump(bad_rig, open(os.path.join(site, "models", "rig-mismatch.json"), "w"))
    json.dump({**cfg, "rig": "models/rig-mismatch.json"}, open(os.path.join(site, "rig-mismatch.json"), "w"))
    srv = subprocess.Popen([sys.executable, SERVE, "--directory", site, "--port", "0"], stdout=subprocess.PIPE, stderr=open(os.path.join(sb, "server.log"), "w"), text=True)
    base = srv.stdout.readline().strip()
    profile = tempfile.mkdtemp(prefix="mannequin-chrome-", dir=sb)
    chrome = subprocess.Popen([a.chrome, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
                               "--no-first-run", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=open(os.path.join(sb, "chrome.log"), "w"))
    docs, manifest = {}, {"poses": []}

    try:
        port_file = os.path.join(profile, "DevToolsActivePort")
        wait_for(lambda: os.path.exists(port_file) and open(port_file).read().strip())
        port = open(port_file).read().split()[0]
        page = next(t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json")) if t["type"] == "page")
        b = Browser(websocket.create_connection(page["webSocketDebuggerUrl"], timeout=120))
        b.call("Page.enable"); b.call("Runtime.enable"); b.call("DOM.enable")
        b.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=os.path.join(sb, "downloads"))
        url = base + "index.html"

        def export_pose(pid, png=None):
            b.click("#export-pose")
            d = b.js("fetch(document.querySelector('#download-link').href).then(r => r.json())")
            json.dump(d, open(os.path.join(exports, f"{pid}.pose.json"), "w"), indent=1)
            docs[pid] = d
            manifest["poses"].append({"id": pid, "file": f"{pid}.pose.json", **({"png": png} if png else {})})
            return d

        def export_png(name):
            b.click("#export-png")
            wait_for(lambda: b.js("document.querySelector('#download-link').dataset.kind === 'png' && document.querySelector('#download-link').download.endsWith('.png')"))
            data = b.js("fetch(document.querySelector('#download-link').href).then(r => r.arrayBuffer()).then(b => { let s = ''; const u = new Uint8Array(b); for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]); return btoa(s); })")
            path = os.path.join(exports, name)
            open(path, "wb").write(base64.b64decode(data))
            return path

        def B(doc, n):
            return tuple(doc["bones"][n]["rotation_quaternion_wxyz"])

        def same_pose(d1, d2, tol=2e-6):
            """Equal quaternion components (either sign) and root location; exports are rounded to 1e-6."""
            qd = max(min(max(abs(p - q) for p, q in zip(B(d1, n), B(d2, n))), max(abs(p + q) for p, q in zip(B(d1, n), B(d2, n)))) for n in d1["bones"])
            return qd <= tol and max(abs(p - q) for p, q in zip(d1["root_location"], d2["root_location"])) <= tol

        def head(doc, n):
            return doc["joints_world"][n]["head"]

        def screen(doc, p):
            """Project a Blender-space point with the exported camera into page pixels (independent of the app)."""
            c = doc["camera"]
            w, x, y, z = c["quaternion_wxyz"]
            v = qrot((w, -x, -y, -z), [p[i] - c["position"][i] for i in range(3)])
            r = b.js("(() => { const r = document.querySelector('#viewport canvas').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")
            t = math.tan(math.radians(c["yfov_deg"]) / 2)
            nx, ny = (v[0] / -v[2]) / (t * r[2] / r[3]), (v[1] / -v[2]) / t
            return r[0] + (nx + 1) / 2 * r[2], r[1] + (1 - ny) / 2 * r[3]

        def select(n):
            b.value("#selected", n, events=("change",))

        # 1. load
        b.open(url)
        check("page reaches ready", b.js("document.body.dataset.state") == "ready")
        opts = b.js("[...document.querySelectorAll('#selected option')].map(o => o.value)")
        posable = [x["name"] for x in rig["bones"] if x["posable"]]
        check("every posable Rigify bone is listed once", sorted(opts) == sorted(posable), f"{len(opts)}")
        check("feet start locked, hands free", b.js("[...document.querySelectorAll('#effectors li')].map(l => l.dataset.locked).join()") == "false,false,true,true")

        # 2. rest pose and camera
        b.key("1")
        rest = export_pose("rest")
        worst = max(dist(rest["joints_world"][n]["head"], rest_bones[n]["head"]) for n in posable)
        check("rest joints equal Blender's rig within 0.01 mm", worst <= 1e-5, f"{worst * 1000:.4f} mm")
        check("front view camera exported in Blender axes", dist(rest["camera"]["position"], [0, -4.4, 0.98]) < 1e-6, str(rest["camera"]["position"]))
        check("rest pose has identity rotations", all(qangle(B(rest, n), (1, 0, 0, 0)) < 1e-4 for n in posable))

        # 3. FK by number, undo, redo
        select("upper_arm.L")
        b.value("#rot-x", 40, events=("change",))
        fkn = export_pose("fk-number")
        check("typed X 40 gives Blender's XYZ-Euler quaternion", qangle(B(fkn, "upper_arm.L"), euler_xyz(40, 0, 0)) < 1e-3, f"{qangle(B(fkn, 'upper_arm.L'), euler_xyz(40, 0, 0)):.2e} deg")
        check("children keep their own rotation (FK)", qangle(B(fkn, "forearm.L"), (1, 0, 0, 0)) < 1e-3 and dist(head(fkn, "hand.L"), head(rest, "hand.L")) > 0.05)
        b.key("z", mods=2)
        check("Ctrl+Z returns to the rest pose", same_pose(export_pose("undo"), rest))
        b.key("Z", mods=2 | 8)
        check("Ctrl+Shift+Z redoes it", same_pose(export_pose("redo"), fkn))

        # 4. FK by slider
        select("spine.003")
        b.value("#rot-z-range", 25)
        fks = export_pose("fk-slider")
        check("slider Z 25 on the upper chest", qangle(B(fks, "spine.003"), euler_xyz(0, 0, 25)) < 1e-3)
        b.key("R", mods=8)
        check("Shift+R resets the whole pose", same_pose(export_pose("reset"), rest))

        # 5. FK by dragging a part in the view
        mid = [(head(rest, "forearm.R")[i] + rest["joints_world"]["forearm.R"]["tail"][i]) / 2 for i in range(3)]
        x, y = screen(rest, mid)
        b.drag(x, y, 0, 70)
        fkd = export_pose("fk-drag")
        check("clicking a part selects it", b.js("document.querySelector('#selected').value") == "forearm.R")
        check("dragging the forearm swings it about the elbow", qangle(B(fkd, "forearm.R"), (1, 0, 0, 0)) > 5 and qangle(B(fkd, "upper_arm.R"), (1, 0, 0, 0)) < 1e-3, f"{qangle(B(fkd, 'forearm.R'), (1, 0, 0, 0)):.1f} deg")
        check("the hand follows its forearm", dist(head(fkd, "hand.R"), head(rest, "hand.R")) > 0.03)

        # 6. IK by keyboard: reachable, then out of reach
        select("hand.L")
        b.key("ArrowUp", times=10)
        iku = export_pose("ik-up")
        tgt = iku["ik"]["hand.L"]["target"]
        want = [head(rest, "hand.L")[0], head(rest, "hand.L")[1], head(rest, "hand.L")[2] + 0.10]
        check("ten ArrowUp presses move the hand target 10 cm up", dist(tgt, want) < 1e-5, f"{dist(tgt, want):.2e}")
        check("IK reports the target reached", iku["ik"]["hand.L"]["state"] == "reached" and b.js("document.querySelector('[data-effector=\"hand.L\"]').dataset.state") == "reached")
        select("hand.R")
        b.key("ArrowLeft", mods=8, times=20)
        iks = export_pose("ik-stretched")
        check("1 m away is out of reach and says how far", iks["ik"]["hand.R"]["state"] == "stretched" and iks["ik"]["hand.R"]["gap_m"] > 0.3 and "cm short" in b.js("document.querySelector('[data-effector=\"hand.R\"] .ik-state').textContent"))

        # 7. foot lock: lower the hips 15 cm, feet stay
        b.key("R", mods=8)
        select("spine")
        b.key("ArrowDown", times=15)
        crouch = export_pose("crouch")
        check("hips go down 15 cm", abs(head(crouch, "spine")[2] - (head(rest, "spine")[2] - 0.15)) < 1e-5)
        check("both locked feet report on target", all(crouch["ik"][f]["state"] == "reached" for f in ("foot.L", "foot.R")))
        b.click("[data-lock='foot.L']")
        b.key("ArrowDown", times=5)
        unl = export_pose("crouch-unlocked")
        check("unlocked left foot follows the hips", abs(head(unl, "foot.L")[2] - (head(crouch, "foot.L")[2] - 0.05)) < 1e-4)
        check("locked right foot stays", dist(head(unl, "foot.R"), head(crouch, "foot.R")) < 1e-4)
        b.key("z", mods=2, times=5)  # each key press is one undo step
        check("five undos restore the pose before the five presses", same_pose(export_pose("undo-5"), crouch) and b.js("document.querySelector('[data-lock=\"foot.L\"]').checked") is False)
        b.key("z", mods=2)
        check("one more undo restores the lock", b.js("document.querySelector('[data-lock=\"foot.L\"]').checked") is True)
        b.key("y", mods=2, times=6)
        check("Ctrl+Y redoes all six", same_pose(export_pose("redo-6"), unl) and b.js("document.querySelector('[data-lock=\"foot.L\"]').checked") is False)

        # 8. mouse: hips handle, hand handle, orbit
        b.click("[data-lock='foot.L']")  # lock the left foot again
        b.key("R", mods=8)
        x, y = screen(rest, head(rest, "spine"))
        b.drag(x, y, 0, 45)
        mh = export_pose("mouse-hips")
        check("dragging the hips handle lowers the hips", head(mh, "spine")[2] < head(rest, "spine")[2] - 0.03)
        x, y = screen(mh, head(mh, "hand.L"))
        b.drag(x, y, -60, -45)  # towards the body and up: within reach
        mi = export_pose("mouse-ik")
        check("dragging the hand handle moves the wrist by IK", mi["ik"]["hand.L"]["state"] == "reached" and dist(head(mi, "hand.L"), head(mh, "hand.L")) > 0.03)
        r = b.js("(() => { const r = document.querySelector('#viewport canvas').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")
        b.drag(r[0] + r[2] * 0.85, r[1] + r[3] * 0.25, -120, 20)
        orb = export_pose("orbit")
        check("dragging empty space orbits the camera only", dist(orb["camera"]["position"], mi["camera"]["position"]) > 0.2 and same_pose(orb, mi))
        b.key("1")

        # 9. library and working-pose persistence
        b.value("#pose-name", "Reach", events=("input",))
        b.click("#save-pose")
        check("saved pose appears in the library", b.js("[...document.querySelectorAll('#library li')].map(l => l.dataset.name).join()") == "Reach")
        b.key("R", mods=8)
        select("upper_arm.R")
        b.value("#rot-z", 30, events=("change",))
        work = export_pose("work-before-reload")
        time.sleep(0.4)  # the working pose is saved 150 ms after the last edit
        b.open(url)
        check("reload restores the working pose", same_pose(export_pose("work-after-reload"), work))
        check("reload keeps the library", b.js("document.querySelectorAll('#library li').length") == 1)
        b.click("#library li button")
        check("loading a saved pose restores it", same_pose(export_pose("library-load"), mi, tol=1e-5))

        # 10. import: wrong file, clip file, real pose file
        before = export_pose("before-import")
        bad = os.path.join(sb, "bad.pose.json"); json.dump({"schema": "nope"}, open(bad, "w"))
        b.set_file("#import", bad)
        wait_for(lambda: "Not loaded" in b.message())
        check("a wrong file is refused with a reason", "schema" in b.message() and b.js("document.querySelector('#message').classList.contains('bad')"))
        check("a refused file leaves the pose alone", same_pose(export_pose("after-bad-import"), before))
        clipish = os.path.join(sb, "a.clip.json"); json.dump({"schema": "mannequin-clip/1"}, open(clipish, "w"))
        b.set_file("#import", clipish)
        wait_for(lambda: "clip" in b.message())
        check("a clip file is named as a clip, not loaded as a pose", "animation clip" in b.message())
        b.set_file("#import", os.path.join(exports, "crouch.pose.json"))
        wait_for(lambda: "Loaded crouch.pose.json" in b.message())
        imp = export_pose("imported-crouch")
        check("importing a pose file reproduces it", same_pose(imp, crouch, tol=1e-5) and max(dist(head(imp, n), head(crouch, n)) for n in posable) < 1e-5)

        # 11. PNG reference image from the three-quarter view, then an opaque one
        b.key("4")
        select("forearm.L")
        b.value("#rot-x", 50, events=("change",))
        png = export_png("pose-34.png")
        export_pose("png-pose", png=os.path.basename(png))
        im = Image.open(png)
        cw, ch = b.js("(() => { const c = document.querySelector('#viewport canvas'); return [c.width, c.height]; })()")
        check("PNG long edge is 1024 and keeps the view's shape", max(im.size) == 1024 and abs(im.size[0] / im.size[1] - cw / ch) < 0.01, f"{im.size}")
        alpha = im.getchannel("A")
        check("transparent PNG: corners clear, figure solid", alpha.getpixel((0, 0)) == 0 and int((np.asarray(alpha) > 127).sum()) > 0.02 * im.size[0] * im.size[1])
        b.click("#png-transparent")
        im2 = Image.open(export_png("pose-34-opaque.png"))
        check("opaque PNG: background filled", im2.getchannel("A").getpixel((0, 0)) == 255)
        b.click("#png-transparent")

        # 12. animation: three keys, scrub, paths, clip, playback
        b.key("1")
        b.key("R", mods=8)
        b.value("#frame", 1, events=("input",)); b.key("k")
        b.value("#frame", 24, events=("input",))
        select("upper_arm.L"); b.value("#rot-x", -70, events=("change",))
        select("spine"); b.key("ArrowDown", times=10)
        b.key("k")
        b.value("#frame", 48, events=("input",))
        select("upper_arm.R"); b.value("#rot-y", 40, events=("change",))
        b.key("k")
        check("keys list shows frames 1, 24, 48", b.js("[...document.querySelectorAll('#keys li')].map(l => l.dataset.frame).join()") == "1,24,48")
        b.value("#frame", 24, events=("input",))
        f24 = export_pose("frame-24")
        b.value("#frame", 12, events=("input",))
        f12 = export_pose("frame-12")
        ang = qangle(B(f12, "upper_arm.L"), (1, 0, 0, 0))
        check("frame 12 sits between its keys", 25 < ang < 45, f"{ang:.1f} deg")
        stage0 = b.shot(clip_sel="#stage")
        b.key("m")
        check("M turns motion paths on", b.js("document.querySelector('#paths').getAttribute('aria-pressed')") == "true")
        stage1 = b.shot(os.path.join(sb, "motion-paths.png"), clip_sel="#stage")
        check("motion paths are drawn", diff(stage0, stage1) > 300, f"{diff(stage0, stage1)}")
        b.click("#export-clip")
        clip = b.js("fetch(document.querySelector('#download-link').href).then(r => r.json())")
        json.dump(clip, open(os.path.join(exports, "clip.json"), "w"), indent=1)
        manifest["clip"] = "clip.json"
        check("clip has 3 keys and a 48-point path per hand and foot", [k["frame"] for k in clip["keys"]] == [1, 24, 48] and all(len(clip["paths"][e]) == 48 for e in ("hand.L", "hand.R", "foot.L", "foot.R")))
        check("path point on a key frame equals the pose there", max(dist(clip["paths"][e][23], head(f24, e)) for e in clip["paths"]) < 1e-5)
        b.key(" ")
        check("Space starts playback", b.js("document.body.dataset.playing") == "true")
        f0 = b.js("Number(document.querySelector('#frame').value)")
        time.sleep(0.8)
        f1 = b.js("Number(document.querySelector('#frame').value)")
        b.key(" ")
        check("playback advances frames and Space stops it", f1 != f0 and b.js("document.body.dataset.playing") == "false", f"{f0} -> {f1}")
        b.value("#frame", 48, events=("input",)); b.click("#delete-key")
        check("deleting a key removes it", b.js("[...document.querySelectorAll('#keys li')].map(l => l.dataset.frame).join()") == "1,24")

        # 13. palette: preset, generated, persistence
        s0 = b.shot(clip_sel="#stage")
        b.js("[...document.querySelectorAll('#presets button')].find(x => x.textContent === 'High contrast').click()")
        b.frames()
        sw = b.js("Object.fromEntries([...document.querySelectorAll('#swatches li')].map(l => [l.dataset.slot, l.dataset.color]))")
        check("preset palette applied", sw == {"Body": "#f2f2f2", "Joint": "#222222", "Accent": "#e0412b"})
        check("the figure changes colour", diff(s0, b.shot(clip_sel="#stage")) > 2000)
        b.value("#hue", 200, events=("input",)); b.value("#harmony", "triadic", events=("change",)); b.click("#generate")
        sw = b.js("Object.fromEntries([...document.querySelectorAll('#swatches li')].map(l => [l.dataset.slot, l.dataset.color]))")

        def hexd(h, s, l):
            return [round(c * 255) for c in colorsys.hls_to_rgb(h / 360 % 1, l, s)]
        want = {"Body": hexd(200, .35, .72), "Joint": hexd(200, .3, .32), "Accent": hexd(320, .6, .5)}
        got = {k: [int(v[i:i + 2], 16) for i in (1, 3, 5)] for k, v in sw.items()}
        check("generated triadic palette matches HSL maths", all(max(abs(p - q) for p, q in zip(got[k], want[k])) <= 1 for k in want), json.dumps(sw))
        time.sleep(0.4)
        b.open(url)
        check("reload keeps palette, paths toggle and keys", b.js("Object.fromEntries([...document.querySelectorAll('#swatches li')].map(l => [l.dataset.slot, l.dataset.color]))") == sw
              and b.js("document.querySelector('#paths').getAttribute('aria-pressed')") == "true" and b.js("document.querySelectorAll('#keys li').length") == 2)

        # 14. keyboard-only basics and layouts
        select("spine")
        b.key("]")
        check("] selects the next part", b.js("document.querySelector('#selected').value") == "spine.001")
        b.key("[")
        b.key("2")
        check("2 switches to the side view", dist(export_pose("side-view")["camera"]["position"], [4.4, 0, 0.98]) < 1e-6)
        b.shot(os.path.join(sb, "desktop.png"))
        b.open(url, w=480, h=900)
        check("narrow layout: no sideways scrolling", b.js("document.scrollingElement.scrollWidth <= innerWidth"))
        check("narrow layout: the 3D view keeps a usable height", b.js("document.querySelector('#viewport canvas').getBoundingClientRect().height") >= 250)
        b.shot(os.path.join(sb, "narrow.png"))

        # 15. error pages
        for cfgname, needle, label in (("missing-model.json", "does-not-exist", "missing model file"), ("bad-schema.json", "schema", "wrong config schema"),
                                       ("rig-mismatch.json", "tail.001", "rig that does not match the model")):
            b.open(base + "index.html?config=" + cfgname, w=1400, h=950)
            check(f"{label} shows an error page", b.js("document.body.dataset.state") == "error" and needle in b.js("document.querySelector('#error').textContent"))
        check("server bound to 127.0.0.1 only", base.startswith("http://127.0.0.1:"))
    finally:
        chrome.terminate()
        srv.send_signal(signal.SIGINT)
        for p in (chrome, srv):
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(profile, ignore_errors=True)

    # 16. browser data is self-consistent: bone lengths fixed, connected joints meet
    worst_len = worst_conn = 0.0
    for d in docs.values():
        for n, j in d["joints_world"].items():
            worst_len = max(worst_len, abs(dist(j["head"], j["tail"]) - rest_bones[n]["length"]))
            p = rest_bones[n]["parent"]
            if rest_bones[n]["connected"] and p in d["joints_world"]:
                worst_conn = max(worst_conn, dist(j["head"], d["joints_world"][p]["tail"]))
    check("bone lengths never change (0.1 mm)", worst_len <= 1e-4, f"{worst_len * 1000:.4f} mm")
    check("connected joints stay joined", worst_conn <= 1e-5, f"{worst_conn * 1000:.4f} mm")

    # 17. Blender replays every export with its own FK
    json.dump(manifest, open(os.path.join(exports, "manifest.json"), "w"), indent=1)
    out = os.path.join(sb, "blender-verify.json")
    run = subprocess.run([a.blender, "-b", os.path.join(a.fixture, "mannequin.blend"), "--python-exit-code", "1", "--python", VERIFY, "--",
                          "--manifest", os.path.join(exports, "manifest.json"), "--out", out], capture_output=True, text=True, timeout=600)
    open(os.path.join(sb, "blender-verify.log"), "w").write(run.stdout + run.stderr)
    check("Blender replay ran", run.returncode == 0 and os.path.exists(out), f"exit {run.returncode}")
    if os.path.exists(out):
        v = json.load(open(out))
        P = v["poses"]
        worst = max(p["max_joint_error_m"] for p in P.values())
        check(f"Blender puts every joint where the browser said, all {len(P)} poses (0.5 mm)", worst <= 5e-4, f"worst {worst * 1000:.4f} mm")
        check("Blender: reached hand target within 1 mm", P["ik-up"]["ik"]["hand.L"]["dist_to_target_m"] <= 1e-3 and P["mouse-ik"]["ik"]["hand.L"]["dist_to_target_m"] <= 1e-3,
              f"{P['ik-up']['ik']['hand.L']['dist_to_target_m'] * 1000:.4f} mm")
        s = P["ik-stretched"]["ik"]["hand.R"]
        check("Blender: out-of-reach arm is straight and aims at the target", s["bend_deg"] <= 0.5 and s["aim_error_deg"] <= 0.5, f"bend {s['bend_deg']:.3f} aim {s['aim_error_deg']:.3f}")
        feet = max(dist(P[k]["heads"][f], P["rest"]["heads"][f]) for k in ("crouch", "mouse-hips") for f in ("foot.L", "foot.R"))
        check("Blender: locked feet stay put when the hips move (1 mm)", feet <= 1e-3, f"{feet * 1000:.4f} mm")
        kn = [P["crouch"]["ik"][f] for f in ("foot.L", "foot.R")]
        check("Blender: knees bend forward in the crouch", all(k["mid_front_offset_m"] > 0.02 and k["bend_deg"] > P["rest"]["ik"]["foot.L"]["bend_deg"] + 20 for k in kn),
              ", ".join(f"{k['bend_deg']:.1f} deg / {k['mid_front_offset_m'] * 100:.1f} cm" for k in kn))
        u = P["crouch-unlocked"]["heads"]
        check("Blender: unlocked foot moved 5 cm, locked one stayed", abs(u["foot.L"][2] - (P["crouch"]["heads"]["foot.L"][2] - 0.05)) <= 1e-3 and dist(u["foot.R"], P["crouch"]["heads"]["foot.R"]) <= 1e-3)
        iou = P["png-pose"].get("silhouette_iou", 0)
        check("Blender render of the exported pose and camera matches the PNG (IoU >= 0.98)", iou >= 0.98, f"{iou:.4f}")
        c = v["clip"]
        check("Blender playback of the clip follows the browser's motion paths on every frame (1 mm)", c and c["max_path_error_m"] <= 1e-3 and c["frames"] == 48 and c["keys"] == [1, 24, 48],
              f"{c['max_path_error_m'] * 1000:.4f} mm over {c['frames']} frames" if c else "")

    # 18. the same pose file on a brand-new Rigify basic-human metarig (a user's own rig, not the mannequin file)
    out = os.path.join(sb, "fresh-metarig.json")
    run = subprocess.run([a.blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", FRESH, "--",
                          "--pose", os.path.join(exports, "crouch.pose.json"), "--out", out], capture_output=True, text=True, timeout=300)
    open(os.path.join(sb, "fresh-metarig.log"), "w").write(run.stdout + run.stderr)
    fr = json.load(open(out)) if os.path.exists(out) else {}
    check("the pose file drives a fresh Rigify basic-human metarig (0.5 mm)", run.returncode == 0 and fr.get("max_joint_error_m", 1) <= 5e-4,
          f"{fr.get('max_joint_error_m', float('nan')) * 1000:.4f} mm")

    passed = sum(1 for r in results if r[1])
    json.dump([{"check": n, "pass": ok, "detail": d} for n, ok, d in results], open(os.path.join(sb, "results.json"), "w"), indent=1)
    print(f"TOTAL {passed}/{len(results)}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
