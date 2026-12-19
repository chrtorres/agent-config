# Print pose and part styles

Use this before slicing a print pack, and again whenever a printed part comes back stringy, droopy
or tangled. A model can be correct and still print badly if it is sliced in the pose it was
modelled in. The modelled pose is usually the pose the part sits in when assembled, and nothing
makes that a good printing pose.

## The rule

1. For every STL, measure the **down-facing overhang area** in each candidate pose with
   [`scripts/choose_print_pose.py`](../scripts/choose_print_pose.py). It scores the modelled pose,
   X ±90°, X 180° and Y ±90°, and prints the slicer flags (`--rotate-x/--rotate-y`) to apply.
2. Among poses within 10 % of the lowest overhang, take the **lowest** one, and never stand a part
   up taller than max(its modelled height, ~40 mm). Without the height cap a long rail "wins" by
   standing on its end. That pose is wobbly and slow, and its layer lines run across the part's
   length.
3. Leave the modelled pose only when the change clearly helps: it should remove more than 25 % of
   the overhang and more than about 50 mm². Small horizontal holes bridge fine and need no special
   pose.
4. Put the pose choice **in the slicing script**, not in someone's head, and record the
   pose and before/after overhang per file in the slice report.
5. Run the printer-side travel check (`tinkering/scripts/check_stringing.py`) on old and new
   G-code. The two checks answer different questions. The pose check finds plastic laid into air.
   The travel check finds hot nozzle hops over air.

## Part styles

Each style below is a pattern seen in one print pack. Test any new part with the script rather
than matching it to a style by eye.

| Style | Typical geometry | Print pose | What to watch |
| --- | --- | --- | --- |
| **Flat lapped tiles** | plates with half-laps, tongues, nut pockets | as modelled (or the deliberate flip the tiling plan chose); pass them to `--keep-flat` | the lap step is designed flat; do not let an overhang score stand a tile on edge |
| **Channels / guides / C-sections** | a groove with a lip cantilevered over it | stand on the **back wall**, groove opening upward | the lip turns into a fin rising from the bed. Its layer lines now run across its bending direction, so flex-test the lip on a coupon. Each layer hops the groove once, so the travel/retraction settings matter |
| **Handles, hooks, pull tabs** | a face that overhangs the part's base | usually flipped (X 180°) so the broad face is on the bed | a flip changes the footprint; re-check the clip-safe window (we had to go from 45° to 50° on the diagonal) |
| **Snap clips / latches** | fingers, small catches | lowest-overhang pose that keeps the finger's bending along the layer lines | a residual overhang of ~100–200 mm² can remain; decide between a pose and a support deliberately |
| **Fit coupons** | a short slice of the real part | same pose as the real part | do **not** fuse a dummy mating part into the coupon. A dummy floating in the groove on a thin bridge is unprintable. Test against the real mating part |

## Mirrored parts

Mirroring vertices (left → right) without reversing the faces turns a mesh **inside out**: its
signed volume goes negative. Slicers often repair this silently, but every normal-based check
then gives the wrong answer. Reverse the faces in the build whenever you mirror (in Blender:
`bmesh.ops.reverse_faces`). `choose_print_pose.py` exits non-zero on any negative volume.

## Supports

- Orient first. Most "needs support" parts stop needing it in the right pose.
- Tree (organic) supports suit a real remaining overhang on an outside surface. Check that your
  slicer version has them: some older CLI builds have only grid/snug, and another slicer may
  provide tree supports.
- Never put supports **inside sliding grooves, sockets or mating faces**. Scars there change the
  fit the coupon is meant to measure.
- Avoid supports **inside closed ducts, funnels and shrouds**: they are hard to pull out and leave a rough
  airflow surface. Keep inner walls at or under 45° and check flat undersides (next section) instead.

## Flat undersides: bridges a wall-angle check misses

"Every wall leans 45° or less, so no supports" is not enough. A vane, rib, fin or shelf that **starts above the bed**
has a flat bottom edge: held at both ends it prints as a bridge, held at one end it is a cantilever. Before telling the
user a part needs no supports, build the actual solid and run:

```sh
python3 scripts/choose_print_pose.py part.stl --flat-report
```

It lists every flat down-facing patch above the bed in the chosen pose (height, span, width, area). Read the spans:

- Short bridges between solid anchors (PLA, roughly up to 30 mm at 1-2 mm wide) usually print clean; report them
  rather than hiding them, and give the alternative (a 45° chamfer or fillet under the edge, or starting the feature on
  the bed). Changing the shape is a design change: ask.
- One-end-held patches are cantilevers: they need a different pose, a chamfer or supports.
- Separate shells sharing a face (display bands, unioned-later parts) show their joints as false flat patches, and
  features buried in a neighbour report their buried length too. For clear spans, check a merged mesh.

## Diagnosing a "stringy" print from photos

- **Strings or a tangle under or inside an overhanging feature**, where the feature is missing or
  droopy: plastic was laid into air. Fix the **pose**; retraction will not help.
- **Fine hairs between separate walls, with every feature present**: these are travel strings.
  Fix the travel settings (see the tinkering skill's stringing reference).
- Confirm with numbers before reprinting. Check overhang in the shipped pose, then air travel and
  unretracted crossings in the G-code.

Capture record: [print-pose-and-part-styles-provenance.md](print-pose-and-part-styles-provenance.md).
