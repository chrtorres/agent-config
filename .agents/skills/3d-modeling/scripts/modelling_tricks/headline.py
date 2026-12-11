"""One-line measured headline per case, and a contact sheet of previews.
usage: headline.py <trick> <case-dir>  |  headline.py --overview <trick-dir>
A case that was refused has no report (or a failing one) and exits 1 so the caller prints the refusal."""
import json, os, sys
if sys.argv[1] == "--overview":
    import cv2, numpy as np
    out = sys.argv[2]; ims = []
    for k in sorted(os.listdir(out)):
        for name in ("preview.png", "overlay.png"):
            p = os.path.join(out, k, name)
            if os.path.isfile(p) and not k.startswith("FAULT"):
                im = cv2.imread(p); h, w = im.shape[:2]; im = cv2.resize(im, (400, int(400 * h / w)))
                im = cv2.copyMakeBorder(im, 0, max(0, 400 - im.shape[0]), 0, 0, cv2.BORDER_CONSTANT, value=(60, 60, 60))[:400]
                cv2.rectangle(im, (0, 0), (400, 34), (40, 40, 40), -1)
                cv2.putText(im, f"{k} {name[:-4]}", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 1, cv2.LINE_AA)
                ims.append(im)
    if ims:
        while len(ims) % 3:
            ims.append(np.zeros_like(ims[0]))
        cv2.imwrite(os.path.join(out, "overview.jpg"), np.vstack([np.hstack(ims[i:i + 3]) for i in range(0, len(ims), 3)]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    sys.exit()
t, d = sys.argv[1], sys.argv[2]
r = json.load(open(os.path.join(d, "report.json")))
if not r.get("checks", {}).get("PASS", False):
    sys.exit(1)
if t == "stairs":
    print(f"{r['steps_measured']} steps, rise {r['rise_per_step_mm'][0]:g} / run {round(r['run_per_step_mm'][0], 3):g} mm, 2R+T {r['walk_rule_2rise_plus_run_mm']:g}")
elif t == "barrel":
    print(f"{r['staves_measured']} staves, gap out/in {r['belly_gap_outside_mm'][0]:g}/{r['belly_gap_inside_mm'][0]:g} mm, wall {r['wall_thickness_mm']:g}, "
          f"D {r['belly_diameter_mm']:g}/{r['end_diameter_mm']:g}, {len(r['hoop_heights_mm'])} hoops, overlaps {len(r['overlapping_pairs'])}")
elif t == "boat":
    print(f"{r['planks_measured']} planks, midship gaps {r['midship_gaps_mm'][0] if r['midship_gaps_mm'] else '-'} mm, wall {r['wall_thickness_mm']:g}, "
          f"beam {r['hull_beam_mm']:g}, overall {r['overall_mm'][0]:g} x {r['overall_mm'][1]:g} x {r['overall_mm'][2]:g}, mirror err {r['mirror_error_mm']:g}, overlaps {len(r['overlapping_pairs'])}")
elif t == "trace":
    tr = json.load(open(os.path.join(d, "trace_report.json")))
    print(f"{tr['curves']} curves ({tr['closed']} closed), trace err max {tr['max_err_mm']} / mean {tr['mean_err_mm']} mm, truth covered {tr['truth_covered_pct']} %, wire tube err {r['tube_radius_err_mm']} mm")
elif t == "bend":
    print(f"target {r['target_angle_deg']:g} deg -> measured {r['measured_angle_deg']} deg, lattice u {r['lattice_u']}, layer length vs exact {r['top_bottom_length_vs_exact']}")
