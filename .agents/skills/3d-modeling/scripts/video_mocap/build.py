"""Rebuild a clip library from reference footage listed in a project's sources/clips manifests.

    python build.py --project <dir with sources.json and clips.json> --rig <rigged.glb> \
        --work <empty-work-dir> --model <pose_landmarker_heavy.task> [--skip-fetch] [--skip-capture]

Outputs land in the project directory: clips/, evidence/<clip>.check.json, <rig>-mocap.glb,
mocap-clips.json, and review/model.glb when a review/ folder exists.

Steps: fetch footage into <work>/sources, track dots into <work>/dots, retarget each
clip into <project>/clips, append the clips to the rig GLB, and refresh review/ when present.
Footage and dots stay in <work>; only clips, checks and the GLB land in this version.
Needs curl, yt-dlp (for the YouTube references) and the footage-editor Python
environment (MediaPipe, PyAV, OpenCV, SciPy).
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(*cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--rig", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--skip-capture", action="store_true")
    args = ap.parse_args()
    work = Path(args.work)
    VERSION = Path(args.project).resolve()
    rig = Path(args.rig).resolve()
    (VERSION / "evidence").mkdir(exist_ok=True)
    (work / "sources").mkdir(parents=True, exist_ok=True)
    (work / "dots").mkdir(exist_ok=True)
    sources = json.loads((VERSION / "sources.json").read_text())["sources"]
    clips = json.loads((VERSION / "clips.json").read_text())["clips"]
    py = sys.executable

    if not args.skip_fetch:
        for key, src in sources.items():
            dest = work / "sources" / src["file"]
            if dest.exists():
                continue
            if src["kind"] == "commons":
                run("curl", "-sSfL", "-A", "reference-motion-client/1.0 (research use)", "-o", dest, src["url"])
            else:
                run("yt-dlp", "--no-update", "-q", "-f", "bv*[height<=1080][ext=mp4]/bv*[height<=1080]",
                    "-o", dest, "--", src["id"])

    dots = {}
    for clip in clips:
        key = (clip["source"], clip["crop"], tuple(clip["dots_t"]), bool(clip.get("turns")), bool(clip.get("stabilize")))
        name = f"{clip['source']}-{clip['dots_t'][0]:g}"
        dots.setdefault(key, work / "dots" / f"{name}.npz")
        out = dots[key]
        if not args.skip_capture and not out.exists():
            cmd = [py, "-I", HERE / "capture.py", "--src", work / "sources" / sources[clip["source"]]["file"],
                   "--t0", clip["dots_t"][0], "--t1", clip["dots_t"][1], "--model", args.model, "--out", out]
            if clip["crop"]:
                cmd += ["--crop", clip["crop"]]
            if clip.get("turns"):
                cmd.append("--turns")
            if clip.get("stabilize"):
                cmd.append("--stabilize")
            run(*cmd)
        clip["dots"] = out

    (VERSION / "clips").mkdir(exist_ok=True)
    for clip in clips:
        out = VERSION / "clips" / f"{clip['name']}.json"
        run(py, "-I", HERE / "retarget.py", "--rig", rig, "--dots", clip["dots"],
            "--name", clip["name"], "--out", out, *clip["retarget"])
        shutil.move(out.with_suffix(".check.json"), VERSION / "evidence" / f"{clip['name']}.check.json")

    run(py, "-I", HERE / "inject.py", "--rig", rig,
        "--out", VERSION / (rig.stem + "-mocap.glb"), "--manifest", VERSION / "mocap-clips.json",
        *[VERSION / "clips" / f"{c['name']}.json" for c in clips])
    if not (VERSION / "review").is_dir():
        return
    shutil.copy(VERSION / (rig.stem + "-mocap.glb"), VERSION / "review" / "model.glb")
    meta_path = VERSION / "review" / "metadata.json"
    if not meta_path.exists():
        return
    meta = json.loads(meta_path.read_text())
    for c in json.loads((VERSION / "mocap-clips.json").read_text())["clips"]:
        meta["rig"]["clips"][c["clip"]] = c["duration_s"]
    meta_path.write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
