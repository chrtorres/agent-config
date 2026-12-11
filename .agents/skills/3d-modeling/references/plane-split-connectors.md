# Split a part at a plane with plug, dowel or dovetail connectors

Use this when a finished, closed mesh is too big for the printer or should come apart, and the halves need a joint that locates (plug, dowel) or locks (dovetail) without glue. It reproduces in code what a slicer's cut tool does (plane cut, connectors, dovetail mode) and adds CAD checks the slicer does not report. For a designed multi-rail assembly use [assembly refinement](assembly-refinement.md); for choosing where to cut an assembly larger than the proven print window use [constrained-bed window tiling](constrained-bed-window-tiling.md), then split each cell with this tool.

## Choose the joint

| Joint | What it does | Choose it when |
| --- | --- | --- |
| `plug` | A peg on part A, a socket in part B. Locates against sliding; pulls apart along the plane normal. | Display parts that rest together or get glued; quick alignment. |
| `dowel` | Sockets in both halves and loose pins printed separately. | Both cut faces must stay flat for printing, or pins should be a different material or orientation (print pins lying down for strength). |
| `dovetail` | A flared tongue on A sliding into a matching groove in B along the slide axis. Resists pulling apart and sideways movement; slides out only along its axis. | Load across the seam, no glue, or a joint you want to take apart again. Rotate the cut plane (for example 45° about Z) to get the diagonal dovetail seen in slicer demos. |

## Run it

Blender 4.5 LTS (headless) is the only dependency. Units are the mesh's, normally millimetres.

```sh
blender -b --factory-startup --python-exit-code 1 --python "$skill_dir/scripts/split_with_connectors.py" -- \
  --input <part.stl|obj|ply|glb, or testblock:60 / testblob:60> --mode dovetail \
  --plane-point 0,0,0 --plane-normal 1,0,0 --plane-rotate-z 45 \
  --size 12 --depth 6 --flare 15 --clearance <c> --out <run-dir>
blender -b --factory-startup --python-exit-code 1 --python "$skill_dir/scripts/render_split_preview.py" -- <run-dir>
```

Options: `--shape circle|square|hexagon|triangle` (plug/dowel; size is across flats), `--connectors auto` (two connectors a third of the way along the longer section axis) or `u,v;u,v` in plane coordinates, `--slide-angle` to turn the dovetail's slide axis inside the plane, `--plane-tilt` to tilt the plane before rotating it. Outputs: `parts.glb` (nodes `part_A`, `part_B`, and `pins` for dowels), `report.json`, optional `parts.blend`, and three preview PNGs from the renderer (assembled, exploded, profile). Exit code 2 means a check failed.

## How it is built (why the gap is exact)

Every connector is one key solid K in the cut-plane frame (u, v, n):

- plug and dovetail: part A = (part ∩ upper half) ∪ (K ∩ part); part B = (part ∩ lower half) − grow(K, c)
- dowel: both halves − grow(K, c); K itself is the pin, shortened by c at each end

`grow` offsets every side face of the key's convex profile outward by exactly c along its own normal and moves the far end by c. A round key is a 48-gon measured across flats, so a vertex-to-face gap equals c instead of c minus the polygon sag. Intersecting the dovetail key with the part makes a through-dovetail follow the part's outside surface. All booleans use Blender's Exact solver on closed meshes.

## Checks in `report.json`

- `closed_manifold`: no non-manifold edges and positive volume in every output part.
- `overlap_*_mm3`: positive-volume intersection between mating parts at the assembled pose (must be 0).
- `gap_*_mm`: smallest distance from the key's vertices to the socket surface (must equal c within 0.002).
- Insertion path: the free move is sampled (11 steps of lift for plug/dowel, 21 steps along the slide axis for a dovetail); worst overlap must be 0.
- Retention: a sideways move of c + 0.3 must collide (`located`); for a dovetail, a straight pull of `pull_play_mm` + 0.3 must also collide (`retained`).
- `PASS` combines these. Two fault cases in the tests prove the checks can fail: a negative clearance (overlap) and a dovetail with no flare (not retained).

**Play is not the clearance.** A dovetail's flanks are tilted by the flare angle, so a gap of c on each flank allows c / sin(flare) of straight pull before the flanks touch: 0.58 mm at c = 0.15 mm and 15°. Shallow flares hold worse than the clearance suggests; steeper flares hold tighter but leave sharper tips to print.

## Prove the clearance physically before trusting it

The script's default `--clearance 0.15` is a starting value, not a measured fit. Clearance depends on the printer, nozzle, material and slicer profile. Before using a value on a real part:

1. Sketch a clearance coupon first (one dovetail pair and optionally one plug pair per clearance, for example 0.10 / 0.15 / 0.20 / 0.25 mm, each part marked with 1–4 edge notches) and get the user's answers before modelling it.
2. Make the coupon parts with this same script on small blocks, one run per clearance.
3. Pose each part cut face up: the socket opens upward and part A is flipped so the tongue points up. The flared walls then overhang only by the flare angle from vertical and need no supports. Confirm with [choose_print_pose.py](../scripts/choose_print_pose.py).
4. Print only with the user's authorization and inside the printer's proven window. Report slicer time, grams and the batch total plus a 10–15% buffer.
5. Score each pair (will not fit / snug / slides / loose) and record the chosen clearance against that printer and material. CAD checks, printed fit and load strength are three separate outcomes.

## Review

Render the previews, then build the interactive multipart review: copy the [viewer template](../assets/interactive-review-viewer/), use `parts.glb` as `model.glb`, and list `part_A`, `part_B` (and `pins`) in `metadata.json` with explode offsets along the plane normal. Convert offsets from Blender Z-up to glTF Y-up: (x, y, z) → (x, z, −y). Drive it with [check_multipart_viewer.py](../tests/check_multipart_viewer.py) as described in [multipart previews](multipart-preview.md).

## Limits

- Input must be a closed, manifold mesh; repair it first. A mesh made of several separate shells is joined before cutting.
- Profiles are convex (circle, square, hexagon, triangle, trapezoid). A plane that misses the part, or connectors placed outside the section, produce a part with no key and fail the gap check.
- The dovetail is a through-dovetail across the whole section. A stopped dovetail needs an end stop; see the rail example in [assembly refinement](assembly-refinement.md).
- Sampling checks probe representative moves; they are not a continuous collision proof.

## Capture record

Captured 2026-12-09 from a learning track that studied a slicer cut-tool demonstration (plane cut, 5 mm plug connectors with Keep orientation, dovetail mode, and a diagonal dovetail cut). Only the method was kept; no media, names or settings beyond the generic options were copied.

**Comparison before extending** (rubric from skill-add; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| 3d-modeling | `assembly-refinement.md` covers joint choice, clearance recording, overlap, insertion and retention checks for designed assemblies; `constrained-bed-window-tiling.md` and `plan_window_tiles.py` choose tile grids. Neither splits an arbitrary existing mesh or generates connectors with one clearance setting. | 0.75, 0.5, 0.5, 0.25, 0.75 | 55% | Extend, by the user's explicit direction to record the method in 3d-modeling. Below the 75% threshold on its own, so it is kept as one self-contained reference plus scripts rather than merged into existing steps. |
| tinkering | Printer-side checks, coupons and serial control; no geometry generation. | 0.25, 0.25, 0.25, 0.25, 0.25 | 25% | Not chosen; the coupon print stays under its own authorization. |

**Resource disposition.** Bundled: `scripts/split_with_connectors.py`, `scripts/render_split_preview.py`, `tests/test_split_with_connectors.py` (synthetic solids only). Regenerated on demand: GLBs, reports, previews, review folders. Kept outside the skill: the lab version folder, its browser screenshots and the coupon sketch. Not captured: printed-fit results (none exist yet).

**Feedback.** Paraphrase: "practice from the videos, and record into 3d-modeling only once verified against the completed work." Response: the method was built and checked in a lab version first (six cases passing, two fault cases failing as intended, multipart browser review 34 and 36 checks passing), then recorded with its own behavioural tests. Limit: no clearance value has been measured on a print yet.
