"""Build interactive multipart review folders (3d-modeling viewer template) for Track K models.
usage: make_review.py <version-dir> <viewer-template>
Writes <version-dir>/review/<case>/ with model.glb + metadata.json (explode offsets in glTF metres, Y up)."""
import json, math, os, shutil, sys

ver, tpl = sys.argv[1], sys.argv[2]


def gl(x, y, z):  # Blender Z-up -> glTF Y-up
    return [round(x, 4), round(z, 4), round(-y, 4)]


def barrel(rep):
    r = rep["recipe"]; parts = []
    for n in range(r["staves"]):
        a = 2 * math.pi * (n + 0.5) / r["staves"]
        parts.append({"node": f"stave_{n:02d}", "label": f"Stave {n + 1}", "offset": gl(0.12 * math.cos(a), 0.12 * math.sin(a), 0)})
    for n, _ in enumerate(r["hoops"]):
        parts.append({"node": f"hoop_{n}", "label": f"Hoop {n + 1}", "offset": gl(0, 0, 0.25 + 0.08 * n)})
    if rep["head_diameters_mm"]:
        parts += [{"node": "head_top", "label": "Top head", "offset": gl(0, 0, 0.6)},
                  {"node": "head_bottom", "label": "Bottom head", "offset": gl(0, 0, -0.25)}]
    return parts, f"{r['staves']} staves, gap {r['gap']} mm, D {r['belly_diameter']}/{r['end_diameter']} mm"


def boat(rep):
    r = rep["recipe"]; parts = []
    for side, sgn in (("port", 1), ("stbd", -1)):
        for p in range(r["planks"]):
            parts.append({"node": f"plank_{side}_{p}", "label": f"Plank {side} {p + 1}", "offset": gl(0, sgn * (0.25 + 0.12 * p), 0.05 * p)})
    for n, _ in enumerate(r["thwarts"]):
        parts.append({"node": f"thwart_{n}", "label": f"Thwart {n + 1}", "offset": gl(0, 0, 0.7)})
    parts += [{"node": "keel", "label": "Keel", "offset": gl(0, 0, -0.4)},
              {"node": "bow_transom", "label": "Bow transom", "offset": gl(0.5, 0, 0)},
              {"node": "stern_transom", "label": "Stern transom", "offset": gl(-0.5, 0, 0)}]
    return parts, f"{r['planks']} planks a side, gap {r['gap']} mm, {r['length']} x {r['beam']} mm"


def trace(rep):
    parts = [{"node": f"wire_{n}", "label": f"Traced wire {n + 1}", "offset": gl(0, 0, 0.012 * (n + 1))} for n in range(rep["curves"])]
    return parts, f"{rep['curves']} traced curves, wire {rep['wire_mm']} mm"


CASES = [("barrel", "cellar-barrel", "barrel.glb", barrel), ("boat", "rowboat", "boat.glb", boat),
         ("trace", "ornament-sheet", "ornament.glb", trace), ("trace", "leaf-veins", "ornament.glb", trace)]
for trick, case, glb, fn in CASES:
    run = os.path.join(ver, trick, case)
    rep = json.load(open(os.path.join(run, "report.json")))
    parts, pattern = fn(rep)
    rev = os.path.join(ver, "review", f"{trick}-{case}")
    shutil.rmtree(rev, ignore_errors=True)
    shutil.copytree(tpl, rev, ignore=shutil.ignore_patterns("workspace"))
    shutil.copy(os.path.join(run, glb), os.path.join(rev, "model.glb"))
    meta = {"title": f"Track K · {trick} · {case}",
            "status": "Lab study · measured checks " + ("passed" if rep["checks"]["PASS"] else "FAILED"),
            "facts": {"Version": os.path.basename(os.path.abspath(ver)), "Pattern": pattern,
                      "Units": "metres in the viewer (mm in the STL)", "Material": "unspecified"},
            "note": "Geometry checks (gaps, thickness, overlaps, watertightness) are in report.json next to the model.",
            "prompt": "Explode, then inspect single parts: stave/plank edges, gaps and thickness.",
            "parts": parts}
    json.dump(meta, open(os.path.join(rev, "metadata.json"), "w"), indent=1)
    print("review", rev, len(parts), "parts")
