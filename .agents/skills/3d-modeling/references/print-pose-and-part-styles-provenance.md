# Provenance: print pose and part styles

This is the capture record for [print-pose-and-part-styles.md](print-pose-and-part-styles.md),
`scripts/choose_print_pose.py` and `tests/test_choose_print_pose.py`. A matching printer-side
capture went into the tinkering skill (`references/stringing-and-overhang-diagnosis.md`,
`scripts/check_stringing.py`, `tests/test_check_stringing.py`).

## Source task (2026-12-08)

A print pack for a server sled went out with every part in its modelled pose. The user printed
the guide coupon and a guide rail and sent photos showing strings filling the guide's groove. The
user asked (paraphrased): *why did these come out stringy; we need smoother walls; are we not
testing the fill lines; do you need more material to learn from?* Mid-task they suggested tree
supports for everything.

What we found:

- **Main cause: pose.** The guide's ~13 mm lip was a cantilever printed into air. Its down-facing
  overhang was about 1590 mm² per guide. The coupon's overhang was about 1860 mm², because a dummy
  mating part also floated in the groove on a thin bridge.
- **Secondary cause: travel settings.** The slicer profile never applied the vendor-demo habits
  that had been written down earlier: avoid crossing perimeters, wipe, and retract on layer change.
- **Also found: inside-out meshes.** The mirrored right-hand guides had negative volume.

What we changed:

- Added a per-part pose choice to the slicing script. Least overhang wins, ties go to the lowest
  pose, a height cap applies, and flat tiles are kept flat.
- Cut guide overhang from about 1590 to 33 mm² and coupon overhang from 810 to 0. Rear clips went
  from 562 to 168 and handles from 3072 to 0.
- Dropped the dummy part from the coupon.
- Fixed the mirror's face winding.
- Applied the anti-string profile deltas.

How it was checked: all parts were re-sliced and every file passed the clip-safe window check (the
handles needed 50° instead of 45°). The tree-support suggestion was answered with "orient first,
supports only where an overhang remains, never inside sliding grooves".

**Physical result (2026-12-09):** the user reprinted the coupon and a guide rail in the new poses with the anti-string profile; both came out **clean** (no strings, lip intact). Lip stiffness and fit on the mating part were not yet reported.

**Limit at capture (superseded above):** the reprinted coupon had **not** come back when this was captured. These results are
CAD and toolpath evidence only, not proof of a clean print. In the new pose each layer hops the
groove once, which raised air travel per guide. Those hops are retracted and wiped, but only the
reprint will show whether they leave strings.

## Extend-or-create comparison

The user named both target skills ("update /3d-modeling and /tinkering"). That instruction
decides the target. The scores below are recorded for the record, using the skill-add weighting.

| Candidate | Outcome 25 | Scope 15 | Procedure 35 | Resources 15 | Validation 10 | Score | Action |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `3d-modeling` | 0.75 | 0.75 | 0.25 | 0.25 | 0.5 | 43.75 % | extended (user direction): owns print exports and pose/orientation constraints |
| `tinkering` | 0.5 | 0.5 | 0.25 | 0.5 | 0.5 | 41.25 % | extended (user direction): owns slicing, SD workflow, first-layer recipe |
| `product-refinement` | 0.25 | 0.25 | 0 | 0 | 0.25 | 12.5 % | rejected: no print method |

Both skills score below 75 %. Without the user's direction this would have been a new focused
skill. We split the capture by ownership instead: geometry and pose went to 3d-modeling, and
toolpath, profile and SD card went to tinkering.

## Resource disposition

| Item | Disposition |
| --- | --- |
| Pose selection logic (project slicing script) | **generalized** into `scripts/choose_print_pose.py` (pure numpy, CLI + JSON) |
| C-channel guide geometry | **regenerated** as a synthetic closed C-profile fixture inside the test |
| Project STLs and G-code | **excluded** (project evidence; they stay in the project's version directory) |
| User photos | **excluded** (private; summarized above) |
| Slicer profile values | **generalized** to relative deltas in the tinkering reference |

**Generalized categories:** project and part names, file paths, the printer's window coordinates
and the absolute temperatures.

## Validation run (2026-12-08)

- `tests/test_choose_print_pose.py`: 6 tests OK (the cantilever is detected; the channel stands on
  its back wall and not on its end; keep-flat is respected; a plain box stays; inside-out meshes
  are detected and still scored correctly; the CLI exit code works).
- Against the real project STLs (not bundled), the script reproduced the slicing script's choices:
  coupon `--rotate-y -90` 810 → 0, right guide `--rotate-y 90` 1589 → 33, handle `--rotate-x 180`
  3072 → 0, tile kept flat. It also flagged the pre-fix right guide as INSIDE OUT (exit 1).

## Extension (2026-12-13): flat-underside report

Captured from a printed duct adapter (fan flange, funnel, cone and stator vanes) checked for an upright print. The
walls were all at or under 45°, and the assistant first told the user "no supports". Building the solid showed that each
vane, starting 8 mm above the bed, had a flat bottom edge bridging ~27-28 mm from the cone to the wall. Response:
`choose_print_pose.py --flat-report` (+ `flat_undersides()`), a "Flat undersides" section in the reference, and the
rule to verify support claims on a built solid. Feedback pairing: user asked to "evaluate whether we need treebranch
supports" → the bridge was reported with a chamfer alternative (design change left to the user) → verified on the
real vane mesh (spans 30.7-31.8 mm including the parts buried in the cone and wall) → limit: span/width come from a
principal-axis extent, not a true clear-span measurement; merged meshes give the clean figure.
Tests: 3 added (vane bridge span 28.0 × 1.6 at z 8; bed-resting box reports none; CLI line). 9/9 OK.
