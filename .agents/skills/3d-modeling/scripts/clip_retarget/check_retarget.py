"""Check a retargeted GLB without Blender.  python3 check_retarget.py OUT_DIR [--rig-py <video_mocap/rig.py>]

Source side: forward kinematics in NumPy from OUT_DIR/clips/*.clip.json and the rest pose in report.json, with
linear keys (shorter arc), to get every mapped bone's world rotation change from rest and the hips travel.
Target side: 3d-modeling's video_mocap/rig.py reads game_rig_clips.glb and does its own FK on the animation.
The two must agree on every frame: 0.1 deg, 0.5 mm. Writes OUT_DIR/independent.json; exit 2 on disagreement.
"""
import argparse, glob, importlib.util, json, os, sys
import numpy as np

a = argparse.ArgumentParser(); a.add_argument("out")
a.add_argument("--rig-py", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "video_mocap", "rig.py"))
args = a.parse_args()
spec = importlib.util.spec_from_file_location("rig", args.rig_py); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
rep = json.load(open(os.path.join(args.out, "report.json"))); rest, gmap, ratio = rep["source_rest"], rep["map"], rep["leg_ratio"]["game_rig"]
C = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)                # Blender Z-up -> glTF Y-up
mat = lambda q: R.q_mat(np.array([q[1], q[2], q[3], q[0]], float) / np.linalg.norm(q))
REST = {n: mat(v["wxyz"]) for n, v in rest.items()}
depth = lambda n: 0 if rest[n]["parent"] is None else 1 + depth(rest[n]["parent"])
ORDER = sorted(rest, key=depth)


def keyed(clip):
    """Per frame: ({bone: wxyz}, root_location), linear between keys, constant outside."""
    keys, prev = clip["keys"], {}
    ks = []
    for k in keys:
        q = {}
        for n, v in k["bones"].items():
            v = np.array(v, float); v = -v if n in prev and prev[n] @ v < 0 else v; q[n] = prev[n] = v
        ks.append((k["frame"], q, np.array(k["root_location"], float)))
    out = []
    for f in range(clip["frame_start"], clip["frame_end"] + 1):
        i = max([j for j, k in enumerate(ks) if k[0] <= f], default=0); j = min(i + 1, len(ks) - 1)
        u = 0 if i == j or f <= ks[i][0] else (f - ks[i][0]) / (ks[j][0] - ks[i][0])
        out.append(({n: (1 - u) * ks[i][1][n] + u * ks[j][1][n] for n in ks[i][1]}, (1 - u) * ks[i][2] + u * ks[j][2]))
    return out


def source_changes(q):
    W = {}
    for n in ORDER:
        p = rest[n]["parent"]
        base = W[p] @ REST[p].T @ REST[n] if p else REST[n]
        W[n] = base @ mat(q[n]) if n in q else base
    return {n: W[n] @ REST[n].T for n in W}


def ang(A, B):
    d = A.T @ B
    return np.degrees(np.arctan2(np.linalg.norm([d[2, 1] - d[1, 2], d[0, 2] - d[2, 0], d[1, 0] - d[0, 1]]), np.trace(d) - 1))


def unit(M):
    return M[:3, :3] / np.linalg.norm(M[:3, :3], axis=0)


rig = R.Rig(os.path.join(args.out, "game_rig_clips.glb")); doc = rig.doc; result, ok = {}, True
anims = {x["name"]: x for x in doc["animations"]}
for path in sorted(glob.glob(os.path.join(args.out, "clips", "*.clip.json"))):
    name = os.path.basename(path)[:-len(".clip.json")]; clip = json.load(open(path)); poses = keyed(clip)
    tracks = {}
    if name not in anims:
        result[name] = {"error": "no such animation in the GLB"}; ok = False; continue
    for ch in anims[name]["channels"]:
        s = anims[name]["samplers"][ch["sampler"]]
        tracks[(doc["nodes"][ch["target"]["node"]]["name"], ch["target"]["path"])] = (
            R.accessor(doc, rig.blob, s["input"])[:, 0], R.accessor(doc, rig.blob, s["output"]))
    times = max((t for t, _ in tracks.values()), key=len)
    start, count = times[0], len(poses); duration = (times[-1] - times[0]) * clip["fps"] + 1
    er = eh = 0.0; worst = None
    for i, (q, loc) in enumerate(poses):
        t = start + i / clip["fps"]; rot, hips = {}, None
        for (bone, what), (ts, vs) in tracks.items():
            k = int(np.argmin(np.abs(ts - t)))
            if what == "rotation":
                rot[bone] = vs[k]
            elif what == "translation" and bone == "hips":
                hips = vs[k]
        local = rig.rest_local["hips"][:3, 3] if hips is None else hips
        parent = rig.above @ rig.rest_local["root"]
        W = rig.fk(rot, (parent @ np.append(local, 1))[:3]); D = source_changes(q)
        for g, b in gmap.items():
            e = ang(C @ D[b] @ C.T, unit(W[g]) @ unit(rig.rest_world[g]).T)
            if e > er:
                er, worst = e, (g, i)
        want = C @ (REST["spine"] @ loc) * ratio
        eh = max(eh, np.linalg.norm(W["hips"][:3, 3] - rig.rest_world["hips"][:3, 3] - want))
    good = bool(er < 0.1 and eh < 5e-4 and abs(duration - count) < 0.01); ok &= good
    result[name] = {"frames": count, "glb_frames": round(float(duration), 3), "max_rotation_err_deg": round(float(er), 4), "worst": worst,
                    "max_hips_err_mm": round(float(eh) * 1000, 4), "pass": good}
extra = sorted(set(anims) - set(result)); ok &= not extra
json.dump({"pass": ok, "extra_animations": extra, "clips": result}, open(os.path.join(args.out, "independent.json"), "w"), indent=1)
for n, r in result.items():
    print(n, r)
print("INDEPENDENT", "pass" if ok else "FAIL", extra or ""); sys.exit(0 if ok else 2)
