# Infill pattern study: measured time, grams and crossings per part

Use this to choose an infill pattern for a given part from numbers instead of reputation. It slices the same part
with each pattern. The base profile stays the same and only `fill_pattern` changes. Every value is then read
back from the G-code.

```sh
python3 <skill>/scripts/infill_study.py --profile <base.ini> --parts <part.stl> [...] --density 20% --out <dir> \
  [--patterns grid,rectilinear,gyroid,cubic,honeycomb,concentric,adaptivecubic,triangles] [--slicer prusa-slicer]
```

It writes `infill_table.csv` and `infill_table.json`, plus one G-code per pattern. Each row records:
- time and grams, from the slicer's own estimate lines;
- the total length of internal infill;
- the time and grams relative to the fastest and lightest pattern for that part;
- the mean number of self-crossings per layer. These are places where the infill path crosses itself inside a layer, so the nozzle drags over fresh plastic. The script counts them from the G-code on every N-th layer (`--sample-every`), using grid buckets.

The JSON table loads directly into the [print cost A/B app](../../full-stack-app-creation/references/print-cost-ab.md), which prices every row with the user's $/kg, watts and $/kWh.

## Reading the result

The study needs at least two contrasting parts, for example a large closed shell and a small structural bracket. The pattern matters very differently for each.

What one run showed (historical example, not a current pass). Setup: PrusaSlicer 2.4, 0.2 mm layers, 4 walls, a 5-layer raft, 20 % density.
- **Grams barely change with the pattern.** Most patterns were within 2 % of each other, because walls, top and bottom layers and the raft dominate the weight.
- **Time changes a lot, and depends on the part.** Gyroid cost +27 % on a 60 mm shell but only +7 % on a bracket. Honeycomb was the slowest everywhere, at +20–53 %. Adaptive cubic was the fastest and lightest on the shell, because it cut the infill length by 25 %.
- **Crossings follow the pattern.** Rectilinear, gyroid, concentric and honeycomb never crossed themselves. Grid, cubic and triangles crossed 20–35 times per layer.

## Limits

- The study measures time, material and crossings, not strength. Strength needs a printed crush or bend coupon, printed under the user's authorization.
- The slicer's estimates are not wall-clock times. Add the usual 10–15 % buffer.
- The patterns available depend on the slicer version. For example, PrusaSlicer 2.4 has no lightning infill.
- The OrcaSlicer command line rejected profiles flattened from its bundled vendor set ("process not compatible with printer"). Export a working profile from the GUI first, or measure that pattern by hand.

## Capture record

Captured 2026-12-09 from a learning track built on a short video that compared infill patterns. Only the comparison method was kept. Our own lab parts and the user's proven profile were used. Neither is bundled.

**Comparison before extending** (skill-add rubric; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| tinkering | Slicer-side tooling already lives here: `check_stringing.py`, `check_print_window.py`, `vendor_gcode_profile.py` and the texture-displacement coupon workflow. Nothing compares infill patterns. | 0.75, 0.75, 0.5, 0.5, 0.75 | 65 % | Extend tinkering, the plan's destination. Below 75 %, so it is a self-contained reference plus a script. |
| 3d-modeling | Geometry generation and print previews, not slicing. | 0.25, 0.25, 0.25, 0.25, 0.25 | 25 % | Not chosen. |

**Resource disposition.**
- Bundled: `scripts/infill_study.py` (standard library only), and `tests/test_infill_study.py`, which has crossing-counter unit tests plus a slice of a synthetic block when PrusaSlicer is present.
- Kept outside the skill: the lab parts, the profile and the 16 lab G-codes.

**Feedback.** Paraphrase: "verify against the completed work, not just by the agent's word."
- Response: the lab run was read back from its own G-code. The patterns that should not cross measured 0 crossings, and those that should measured more than 0.
- A mutation that skipped crossing pairs failed 3 tests.
- Limit: no strength data yet.
