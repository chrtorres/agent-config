"""Append retargeted clips to a copy of a rigged GLB as glTF animations.

    python inject.py --rig <rigged.glb> --out <rigged-mocap.glb> --manifest <mocap-clips.json> <clip.json> ...

The mesh, skin, materials and existing clips are copied byte for byte; new
animation data is appended to the binary chunk. Each new animation carries
its loop flag, foot contacts and measured timing in `extras`, which three.js
exposes as `AnimationClip.userData`. Nothing refers to source footage.
"""
import argparse
import json
import struct
from pathlib import Path

import numpy as np

TITLES = {"idle": "Mocap idle", "walk": "Mocap walk", "run": "Mocap run", "standing_jump": "Mocap standing jump",
          "landing": "Mocap landing", "running_jump": "Mocap running jump", "backflip": "Mocap backflip",
          "run_stop": "Mocap run stop"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rig", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("clips", nargs="+")
    args = ap.parse_args()

    raw = Path(args.rig).read_bytes()
    jlen = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20 + jlen])
    blen = struct.unpack_from("<I", raw, 20 + jlen)[0]
    blob = bytearray(raw[28 + jlen:28 + jlen + blen])
    index = {n.get("name"): i for i, n in enumerate(doc["nodes"])}
    manifest = []

    def add(array, kind, minmax=False):
        nonlocal blob
        while len(blob) % 4:
            blob.append(0)
        data = np.ascontiguousarray(array, dtype="<f4").tobytes()
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        blob.extend(data)
        acc = {"bufferView": len(doc["bufferViews"]) - 1, "componentType": 5126,
               "count": int(array.shape[0]), "type": kind}
        if minmax:
            acc["min"] = [float(array.min())]
            acc["max"] = [float(array.max())]
        doc["accessors"].append(acc)
        return len(doc["accessors"]) - 1

    for path in args.clips:
        clip = json.loads(Path(path).read_text())
        rate, frames = clip["rate"], clip["frames"]
        times = np.arange(frames, dtype=np.float64) / rate
        if clip["loop"]:
            # Close the loop: the last key repeats the first pose one frame later.
            times = np.append(times, frames / rate)
        t_acc = add(times.reshape(-1, 1), "SCALAR", minmax=True)
        samplers, channels = [], []
        rot = np.array(clip["rotations"])
        hips = np.array(clip["hips"])
        if clip["loop"]:
            rot = np.concatenate([rot, rot[:1]])
            hips = np.concatenate([hips, hips[:1]])
        for j, name in enumerate(clip["joints"]):
            q = rot[:, j]
            for f in range(1, len(q)):
                if np.dot(q[f], q[f - 1]) < 0:
                    q[f] = -q[f]
            samplers.append({"input": t_acc, "output": add(q, "VEC4"), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": index[name], "path": "rotation"}})
        samplers.append({"input": t_acc, "output": add(hips, "VEC3"), "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": index["hips"], "path": "translation"}})
        extras = {"loop": clip["loop"], "inPlace": True, "rate": rate,
                  "contacts": clip["contacts"], "measured": clip["measured"]}
        title = TITLES.get(clip["name"], "Mocap " + clip["name"])
        doc["animations"].append({"name": title, "samplers": samplers, "channels": channels, "extras": extras})
        manifest.append({"clip": title, "key": clip["name"], "duration_s": round(float(times[-1]), 4), **extras})

    while len(blob) % 4:
        blob.append(0)
    doc["buffers"][0]["byteLength"] = len(blob)
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    out = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob))
    out += struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\x00") + bytes(blob)
    Path(args.out).write_bytes(out)
    Path(args.manifest).write_text(json.dumps({"clips": manifest}, indent=1))
    print(f"{args.out}: {len(manifest)} clips appended, {len(out) / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
