#!/usr/bin/env python3
"""Check a reference-overlay review.json and the files it names (standard library only).

python3 validate_review.py <review.json>   -> prints problems, exit 1 if any
"""
import json, math, os, struct, sys


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise ValueError(f"{path} is not a PNG")
    return struct.unpack(">II", head[16:24])


def validate(review_path):
    out = []
    base = os.path.dirname(os.path.abspath(review_path))
    try:
        r = json.load(open(review_path))
    except (OSError, ValueError) as e:
        return [f"cannot read review.json: {e}"]
    fin = lambda a, n: isinstance(a, list) and len(a) == n and all(isinstance(x, (int, float)) and math.isfinite(x) for x in a)
    if r.get("schema") != "reference-overlay/1":
        out.append("schema must be reference-overlay/1")
    ref = r.get("reference") or {}
    W, H = ref.get("width"), ref.get("height")
    for key in ("image", "mask"):
        if key == "mask" and not ref.get("mask"):
            continue
        p = os.path.join(base, ref.get(key) or "")
        try:
            size = png_size(p)
            if size != (W, H):
                out.append(f"reference.{key} is {size[0]}x{size[1]}, review says {W}x{H}")
        except (OSError, ValueError) as e:
            out.append(f"reference.{key}: {e}")
    c = r.get("camera") or {}
    if not fin(c.get("position"), 3):
        out.append("camera.position needs 3 finite numbers")
    q = c.get("quaternion_xyzw")
    if not fin(q, 4) or abs(math.sqrt(sum(x * x for x in q)) - 1) > 1e-3:
        out.append("camera.quaternion_xyzw needs 4 finite numbers of unit length")
    if not (isinstance(c.get("yfov_deg"), (int, float)) and 0 < c["yfov_deg"] < 180):
        out.append("camera.yfov_deg must be between 0 and 180")
    names = set()
    for lm in r.get("landmarks") or []:
        n = lm.get("name")
        if not n or n in names:
            out.append(f"landmark name missing or repeated: {n!r}")
        names.add(n)
        if lm.get("role") not in ("fit", "holdout"):
            out.append(f"landmark {n}: role must be fit or holdout")
        x, y = lm.get("x"), lm.get("y")
        if not (isinstance(x, (int, float)) and isinstance(y, (int, float)) and W and H and 0 <= x <= W and 0 <= y <= H):
            out.append(f"landmark {n}: x, y must lie inside the {W}x{H} image")
    if not any(lm.get("role") == "holdout" for lm in r.get("landmarks") or []):
        out.append("at least one holdout landmark is needed for an independent check")
    models = r.get("models") or []
    if not models:
        out.append("models must list at least one GLB")
    labels = [m.get("label") for m in models]
    if len(set(labels)) != len(labels):
        out.append("model labels must be unique")
    for m in models:
        p = os.path.join(base, m.get("glb") or "")
        try:
            with open(p, "rb") as f:
                if f.read(4) != b"glTF":
                    out.append(f"model {m.get('label')}: {m.get('glb')} is not a binary glTF")
        except OSError as e:
            out.append(f"model {m.get('label')}: {e}")
    if r.get("default_model") and r["default_model"] not in labels:
        out.append("default_model is not one of the model labels")
    return out


if __name__ == "__main__":
    problems = validate(sys.argv[1])
    print("\n".join(problems) if problems else "ok")
    sys.exit(1 if problems else 0)
