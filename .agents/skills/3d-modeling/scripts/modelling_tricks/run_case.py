"""Run one Track K case from its recipe; exit code is the case's (0 built and checked, 2 refused/failed).
usage: run_case.py <trick> <recipe.json> <out-dir>
Environment: BLENDER (default 'blender'), IMAGE_PY = a Python with scikit-image, SciPy, OpenCV (trace only;
default: the Python running this script)."""
import json, os, shutil, subprocess, sys
trick, recipe, out = sys.argv[1:4]
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")  # the make_*.py scripts live in scripts/
B = [os.environ.get("BLENDER", "blender"), "-b", "--factory-startup", "--python-exit-code", "1", "--python"]
IMG = os.environ.get("IMAGE_PY", sys.executable)
r = json.load(open(recipe))
os.makedirs(out, exist_ok=True)
run = lambda cmd: subprocess.run(cmd).returncode
if trick in ("stairs", "barrel", "boat"):
    sys.exit(run(B + [os.path.join(here, f"make_{trick}.py"), "--", "--recipe", recipe, "--out", out]))
if trick == "bend":
    cmd = B + [os.path.join(here, "make_ornament.py"), "--", "bend", "--angle", str(r["angle"]), "--out", out]
    if "lattice_u" in r:
        cmd += ["--lattice-u", str(r["lattice_u"])]
    json.dump(r, open(os.path.join(out, "recipe.json"), "w"))
    sys.exit(run(cmd))
if trick == "trace":
    json.dump(r, open(os.path.join(out, "recipe.json"), "w"))
    tool = os.path.join(here, "trace_drawing.py")
    e = run([IMG, "-I", tool, "make", out, "--seed", str(r.get("seed", 0)), "--variant", r.get("variant", "ornament"),
             "--stroke", str(r.get("stroke", 0.6))])
    if e:
        sys.exit(e)
    truth = os.path.join(out, "truth.json")
    if "shift_truth_stroke" in r:  # fault case: the truth no longer matches the drawing
        t = json.load(open(truth)); i = r["shift_truth_stroke"]
        t["strokes"][i] = [[x + r["shift_mm"], y] for x, y in t["strokes"][i]]
        json.dump(t, open(truth, "w"))
    e = run([IMG, "-I", tool, "trace", os.path.join(out, "drawing.png"), out, "--truth", truth])
    if e:
        sys.exit(e)
    sys.exit(run(B + [os.path.join(here, "make_ornament.py"), "--", "ornament", "--curves",
                      os.path.join(out, "curves.json"), "--wire", str(r.get("wire", 1.2)), "--out", out]))
sys.exit(f"unknown trick {trick}")
