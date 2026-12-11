#!/usr/bin/env python3
"""Browser checks for the gecko locomotion playground, judged from the rendered scene.

python3 check_gecko_app.py --app <app-dir> --sandbox <dir> [--chrome PATH]

Serves a copy of the app on 127.0.0.1, drives it over the Chrome DevTools Protocol, and reads the *rendered*
three.js nodes (world matrices of body, thighs, shins, feet, tail). This script then checks them with its own
geometry, not the app's: segment lengths, feet on a wall when planted, planted feet not moving, body clear of
every wall, which surface the body is on, the diagonal gait rule, and the tail's segment lengths. Needs Python
websocket-client and Pillow and a Chromium-family browser with WebGL. Exit 0 only when every check passes.
"""
import argparse, base64, io, json, math, os, shutil, subprocess, sys, tempfile, time, urllib.request
import websocket
from PIL import Image, ImageStat

HERE = os.path.dirname(os.path.abspath(__file__))
SERVE = os.path.join(HERE, "..", "tools", "serve.py")
results = []
ROOM_MIN, ROOM_MAX = (-3, 0, -2), (3, 3, 2)


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def wait_for(probe, timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = probe()
        if v:
            return v
        time.sleep(0.05)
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

    def shot(self, path):
        data = base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])
        open(path, "wb").write(data)
        return Image.open(io.BytesIO(data))


SNAP = """(() => {
  const a = window.app; const out = {frame: a.sim.frame, nodes: {}, planted: {}, stepping: {}};
  a.scene.updateMatrixWorld(true);
  for (const [n, o] of Object.entries(a.nodes)) { const e = o.matrixWorld.elements; out.nodes[n] = e.slice(); }
  for (const [k, f] of Object.entries(a.sim.feet)) { out.planted[k] = !f.stepping; }
  return out; })()"""


def pos(m):
    return (m[12], m[13], m[14])


def col(m, i):  # column i of a column-major 4x4 (three.js elements)
    return (m[4 * i], m[4 * i + 1], m[4 * i + 2])


def gap_to_walls(p):
    return min(min(p[i] - ROOM_MIN[i], ROOM_MAX[i] - p[i]) for i in range(3))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--app", required=True); ap.add_argument("--sandbox", required=True)
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser"))
    a = ap.parse_args()
    sb = os.path.abspath(a.sandbox); shutil.rmtree(sb, ignore_errors=True); os.makedirs(sb)
    site = os.path.join(sb, "site"); shutil.copytree(a.app, site)
    rig = json.load(open(os.path.join(site, "model", "gecko.json")))
    srv = subprocess.Popen([sys.executable, SERVE, "--directory", site, "--port", "0"], stdout=subprocess.PIPE,
                           stderr=open(os.path.join(sb, "server.log"), "w"), text=True)
    base = srv.stdout.readline().strip()
    profile = tempfile.mkdtemp(prefix="gecko-chrome-", dir=sb)
    chrome = subprocess.Popen([a.chrome, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}", "--no-first-run",
                               "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=open(os.path.join(sb, "chrome.log"), "w"))
    try:
        pf = os.path.join(profile, "DevToolsActivePort")
        wait_for(lambda: os.path.exists(pf) and open(pf).read().strip())
        port = open(pf).read().split()[0]
        page = next(t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json")) if t["type"] == "page")
        b = Browser(websocket.create_connection(page["webSocketDebuggerUrl"], timeout=300))
        b.call("Page.enable"); b.call("Runtime.enable")
        b.call("Emulation.setDeviceMetricsOverride", width=1280, height=800, deviceScaleFactor=1, mobile=False)
        b.call("Page.navigate", url=base + "index.html")
        wait_for(lambda: b.js("document.body && ['ready','error'].includes(document.body.dataset.state)"))
        check("app loads the gecko GLB and its rig", b.js("document.body.dataset.state") == "ready", b.js("document.querySelector('#msg').textContent"))

        # 1. it plays: frames advance on their own
        f0 = b.js("window.app.sim.frame"); time.sleep(1.0); f1 = b.js("window.app.sim.frame")
        check("playback advances the simulation", f1 > f0 + 20, f"{f0} -> {f1}")
        b.js("document.querySelector('#play').click()")

        # 2. sweep the walk: every 10th frame, plus every frame through the floor->wall corner
        frames = sorted(set(list(range(1, 2701, 10)) + list(range(640, 800))))
        snaps = []
        for f in frames:
            b.js(f"window.app.seek({f})"); snaps.append(b.js(SNAP))
        json.dump(snaps[::20], open(os.path.join(sb, "snapshots-sample.json"), "w"))
        seg_err = foot_gap = 0.0; body_gap = 9.0; tail_err = 0.0; gait_bad = 0; tail_in = 9.0
        legs = ("FL", "FR", "RL", "RR")
        for s in snaps:
            N = s["nodes"]
            for k in legs:
                hip, knee, foot = pos(N[f"thigh_{k}"]), pos(N[f"shin_{k}"]), pos(N[f"foot_{k}"])
                seg_err = max(seg_err, abs(math.dist(hip, knee) - rig["thigh"]), abs(math.dist(knee, foot) - rig["shin"]))
                if s["planted"][k]:
                    foot_gap = max(foot_gap, gap_to_walls(foot))
                # the thigh's +Y axis must point from hip to knee
                y = col(N[f"thigh_{k}"], 1); d = [q - p for p, q in zip(hip, knee)]; L = math.hypot(*d) or 1
                seg_err = max(seg_err, 1 - sum(i * j for i, j in zip(y, d)) / L / (math.hypot(*y) or 1))
            body_gap = min(body_gap, gap_to_walls(pos(N["body"])))
            for i in range(rig["tailSegments"]):
                tail_in = min(tail_in, gap_to_walls(pos(N[f"tail_{i}"])))
            for i in range(1, rig["tailSegments"]):
                tail_err = max(tail_err, abs(math.dist(pos(N[f"tail_{i - 1}"]), pos(N[f"tail_{i}"])) - rig["tailSegment"]))
            lifted = {k for k in legs if not s["planted"][k]}
            if lifted and not (lifted <= {"FL", "RR"} or lifted <= {"FR", "RL"}):
                gait_bad += 1
        check("leg segments keep their modelled lengths and point hip->knee->foot (0.1 mm)", seg_err < 1e-4, f"{seg_err:.2e}")
        check("every planted foot is on a wall, floor or ceiling (1 mm)", foot_gap < 1e-3, f"{foot_gap * 1000:.4f} mm")
        check("the body never gets closer than 0.9 x body height to any surface", body_gap >= 0.9 * rig["bodyHeight"] - 1e-6, f"{body_gap:.4f} m")
        check("tail segments keep their length (0.1 mm)", tail_err < 1e-4, f"{tail_err:.2e}")
        check("the tail never goes through a wall", tail_in > 0, f"closest {tail_in * 1000:.2f} mm")
        check("gait: lifted feet always belong to one diagonal pair", gait_bad == 0, f"{gait_bad} frames")

        # 3. no foot sliding: through the dense corner window, a planted foot stays put until it lifts
        dense = [s for s in snaps if 640 <= s["frame"] < 800]
        slide = 0.0; plants = 0
        for k in legs:
            anchor = None
            for s in dense:
                p = pos(s["nodes"][f"foot_{k}"])
                if s["planted"][k]:
                    if anchor is None:
                        anchor = p; plants += 1
                    slide = max(slide, math.dist(anchor, p))
                else:
                    anchor = None
        check("planted feet do not slide through the floor->wall corner (0.1 mm)", slide < 1e-4 and plants >= 8, f"{slide * 1000:.4f} mm over {plants} plants")

        # 4. floor -> wall -> ceiling, judged from the rendered body's up axis
        def up_at(f):
            s = next(x for x in snaps if x["frame"] == f); u = col(s["nodes"]["body"], 1); L = math.hypot(*u); return [c / L for c in u]
        ups = {f: up_at(f) for f in (301, 1101, 2501)}
        check("on the floor at frame 301 (up = +Y)", ups[301][1] > 0.999, str([round(c, 3) for c in ups[301]]))
        check("on the wall at frame 1101 (up = -X)", ups[1101][0] < -0.999, str([round(c, 3) for c in ups[1101]]))
        check("on the ceiling at frame 2501 (up = -Y)", ups[2501][1] < -0.999, str([round(c, 3) for c in ups[2501]]))
        stat = b.js("({slide: window.app.sim.log.maxPlantedSlide, reach: window.app.sim.log.unreachable, pairs: window.app.sim.log.pairViolations})")
        shown = b.js("[document.querySelector('#s-slide').textContent, document.querySelector('#s-reach').textContent, document.querySelector('#s-pairs').textContent]")
        check("the stats panel shows the simulation's own counters", shown == [f"{stat['slide'] * 1000:.4f} mm", str(stat["reach"]), str(stat["pairs"])], str(shown))

        # 5. it renders: three views with real content
        for f, name in ((301, "floor"), (1101, "wall"), (2501, "ceiling")):
            b.js(f"window.app.seek({f})"); b.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            im = b.shot(os.path.join(sb, f"{name}.png")).convert("L").crop((0, 0, 960, 800))
            check(f"{name} view renders (not blank)", ImageStat.Stat(im).stddev[0] > 8, f"stddev {ImageStat.Stat(im).stddev[0]:.1f}")
        # 6. replay is exact: seeking to the same frame twice gives the same pose
        b.js("window.app.seek(1500)"); s1 = b.js(SNAP); b.js("window.app.seek(700)"); b.js("window.app.seek(1500)"); s2 = b.js(SNAP)
        check("seeking replays the same frame exactly", s1 == s2)
    finally:
        chrome.terminate(); srv.terminate(); chrome.wait(10); srv.wait(10)
    passed = sum(1 for r in results if r[1])
    json.dump([{"check": n, "pass": ok, "detail": d} for n, ok, d in results], open(os.path.join(sb, "results.json"), "w"), indent=1)
    print(f"TOTAL {passed}/{len(results)}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
