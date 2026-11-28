"""Round trip: create a shot from scratch, render it, measure it back, and check the recipe returns.

Needs Blender on PATH (or --blender) and the MediaPipe pose model (--model). Everything is synthetic and
works in a temporary directory in memory; nothing is kept unless --keep is given.

  .venv/bin/python -B tests/recreate_roundtrip.py --model <pose_landmarker_full.task> [--blender blender] [--keep DIR]

Checks (tolerances in brackets):
- render twice: same frames to within one level on at most 1 % of pixels (GPU arithmetic and the denoiser
  are not bit-reproducible);
- unpinned: the result is flagged ROUGH (a single view cannot separate camera height from pitch);
- camera height pinned: pitch [1.5 deg], distance [8 %]; slow-motion factor from the fall [8 %];
- horizon pinned: camera height [0.08 m], distance [8 %];
- clip cut to open mid-move, horizon pinned: camera height [0.1 m], distance [0.2 m];
- the pose model finds the rendered performer on at least 80 % of frames.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np

TOOLS = Path(__file__).resolve().parents[1]/"tools"
sys.path.insert(0, str(TOOLS))
import recipe as R  # noqa: E402
import recreate as RC  # noqa: E402
import shots  # noqa: E402

TRUTH = {"lens": "fisheye_equidistant", "fov_deg": 110., "height_m": .5, "pitch_deg": 8., "distance_m": 3.,
         "offset_m": .2}
SLOW, RISE, HEIGHT = 6., .65, 1.8


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--model", type=Path, required=True)
    cli.add_argument("--blender", default="blender")
    cli.add_argument("--keep", type=Path)
    args = cli.parse_args()
    checks = {}
    root = "/dev/shm" if Path("/dev/shm").is_dir() else None
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        work = Path(scratch)
        recipe = RC.new_recipe("backflip", HEIGHT, RISE, SLOW, 30., dict(TRUTH), width=1280, height=720)
        R.save(recipe, work/"shot.json")
        # Repeatability on a few frames.
        settings = work/"s.json"
        settings.write_text(json.dumps({"scale": .25, "frames": 4, "samples": 16}))
        for k in (1, 2):
            subprocess.run([args.blender, "-b", "--factory-startup", "--python", str(TOOLS/"blender_scene.py"), "--",
                            str(work/"shot.json"), str(work/f"rep{k}"), str(settings)], check=True, capture_output=True)
        worst = 0.
        for a, b in zip(sorted((work/"rep1").glob("*.png")), sorted((work/"rep2").glob("*.png"))):
            diff = np.abs(cv2.imread(str(a)).astype(int)-cv2.imread(str(b)).astype(int))
            if diff.max() > 1:
                worst = 1.
            worst = max(worst, float((diff.max(2) > 0).mean()))
        checks["repeatable"] = {"ok": worst <= .01, "differing_pixel_share": round(worst, 5)}
        RC.render(work/"shot.json", work/"shot.mp4", scale=.75, samples=16, blender=args.blender, look=False)

        def measured(clip, **pins):
            got, report = RC.measure(clip, args.model, HEIGHT, fov=TRUTH["fov_deg"], lens=TRUTH["lens"], **pins)
            return got, report

        free, report = measured(work/"shot.mp4")
        cam = free["camera"]
        # Without a pin the camera is only roughly known: the result must say so.
        checks["unpinned_is_flagged"] = {"ok": "ROUGH" in report["method"],
                                         "camera": {k: round(cam[k], 3) for k in ("pitch_deg", "height_m", "distance_m")}}
        checks["tracked"] = {"ok": report["tracked_frames"] >= .8*report["frames"],
                             "share": round(report["tracked_frames"]/report["frames"], 3)}
        pinned, report = measured(work/"shot.mp4", camera_height=TRUTH["height_m"])
        cam = pinned["camera"]
        checks["camera_height_pinned"] = {"ok": abs(cam["pitch_deg"]-TRUTH["pitch_deg"]) < 1.5
                                          and abs(cam["distance_m"]/TRUTH["distance_m"]-1) < .08,
                                          "camera": {k: round(cam[k], 3) for k in ("pitch_deg", "distance_m")},
                                          "method": report["method"]}
        slow = pinned["timing"]["slow_motion"]
        checks["slow_motion"] = {"ok": abs(slow/SLOW-1) < .08, "measured": slow}
        f = R.focal_pixels(TRUTH, int(recipe["frame"]["width"]*.75))
        horizon = recipe["frame"]["height"]*.75/2+f*np.radians(TRUTH["pitch_deg"])
        level, report = measured(work/"shot.mp4", horizon_y=horizon)
        cam = level["camera"]
        checks["horizon_pinned"] = {"ok": abs(cam["height_m"]-TRUTH["height_m"]) < .08
                                    and abs(cam["distance_m"]/TRUTH["distance_m"]-1) < .08,
                                    "camera": {k: round(cam[k], 3) for k in ("height_m", "distance_m")}}
        # Open the clip mid-move: start after the standing second.
        stand_seconds = .25*SLOW
        shots.extract(work/"shot.mp4", stand_seconds+.3*SLOW*.35, 1e9, work/"moving.mp4")
        moving, report = measured(work/"moving.mp4", horizon_y=horizon, use_standing=False)
        cam = moving["camera"]
        checks["opens_mid_move"] = {"ok": abs(cam["height_m"]-TRUTH["height_m"]) < .1
                                    and abs(cam["distance_m"]-TRUTH["distance_m"]) < .2,
                                    "camera": {k: round(cam[k], 3) for k in ("pitch_deg", "height_m", "distance_m")},
                                    "method": report["method"]}
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for name in ("shot.json", "shot.mp4", "moving.mp4"):
                shutil.copy(work/name, args.keep/name)
    passed = all(c["ok"] for c in checks.values())
    print(json.dumps({"passed": passed, "checks": checks}, indent=1))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
