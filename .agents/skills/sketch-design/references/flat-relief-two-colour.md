# Flat engraved pieces: cards, plaques, badges, signs

Use for a flat part whose picture and lettering are all cut to one depth. Everything light on the sheet is level with the top; everything dark is cut in.

## 1. Draw

- **Lettering:** set every line of one text at the same letter size, then size the block by its widest line. Break lines where the sentence breaks, and add a check that lines, text and pictures keep clear distances from each other. Some fonts tuck a comma under the letter before it; once strokes are thickened the two merge, so look at each comma and set it apart by hand.
- **Small text:** thicken the strokes (`fatten`) until under 3 % of the cut is thinner than the nozzle, then check the plastic left standing between letters the same way.
- **A picture of a pet or person:** trace the outline and the dark areas from the photo, then add the few inner lines that make it readable. Detail has to be dropped as it shrinks: redraw eyes and toes for the size instead of scaling them, and say what was dropped.
- **Enlarging an approved design:** scale its saved polygons, so the part the user liked stays identical.
- **Sizes:** give width and height in the units the user speaks, naming the side ("left to right"). A percentage or "width" can mean two things; say which reading you used.

## 2. Build without booleans

Booleans on thousands of traced points left open edges on one card and not on another. Share the points instead:

```python
from relief_shapes import save_relief
save_relief("relief.json", body, cut, thickness, depth)
```

```sh
blender -b --factory-startup --python scripts/build_relief.py -- relief.json part.stl
```

It exits 1 on open edges. If that happens, save again with another `tol` (0.19 cured a case that failed at 0.22, 0.25 and 0.28). Then run `compare_model.py` as in [test-print.md](test-print.md). Compare the slicer's wall modes on the smallest letters: the variable-width mode kept them clean where the classic mode left stubs.

## 3. Two colours by height

One colour up to the cut floor, another for the raised faces: letters and dark areas then need no paint. This only separates things at **different heights**. Two colours side by side at the same height cannot be split this way; say so and offer paint, separate inlaid pieces or a multi-material printer.

Use the printer's own filament-change command if it is known to work. If not, the safest choice is one run in one colour with paint on the raised faces.

**Two separate prints: failed the one time it was tried.** The first colour printed well; the second was too high, then scraped, and the part ended up off the bed. A likely cause, not proven: the Z motors let go during the filament change and the arm sagged, so the second print no longer ran parallel to the first. Offer this only for a part that can be lost, say that it failed before, and stop at the first bad lines: turning the knobs or shifting Z between the two parts did not rescue it. An untested improvement is to keep the motors on (`M84 S0` at the start of part one). To make the two files from one sliced file:

```sh
<python> scripts/split_colours.py part.gcode <first Z of colour 2> one.gcode two.gcode --park X,Y --prime X,Y0,Y1
```

Before handing the files over, confirm that homing happens clear of the part, that the parking place and priming line are beside it, and that the raised layer is thick enough to hide the colour below (0.8 mm was planned for white on black).

Tell the user, in order: be there when part one ends, because the bed stays hot; heat only the nozzle; change the filament and push it through until the colour is clean; wipe the tip; do not move the part, cool the bed or turn the levelling knobs; start part two and watch its first lines.

## 4. Fit the real bed and the real deadline

- Ask where the clips are and which areas of the bed are damaged **before** agreeing the size and direction. Check the sliced extents, brim included, and the start and end moves.
- **When there is a finishing time,** compare it with the slicer time plus 15 %, heating and the colour change, and give the latest start time. Offer a faster version that looks the same from the front: less thickness first, then no raft. On a part only a few layers thick, solid was faster than sparse infill, so slice both.
- State which file is current each time one is replaced, and take the old one off the card, so the wrong file cannot be started.
- Skipping the test piece for time is the user's choice. Say what is then unproven.

## 5. First layer, from a photo

| What the photo shows | Meaning | Action on a bed with spring knobs |
|---|---|---|
| Flat lines that touch | Right height | Leave the knobs alone |
| Squiggles or coils | Bed too low there | **Loosen** the knob on that side: the spring pushes the bed up |
| Torn, scraped or see-through lines | Bed too high there | Tighten slightly |

Say "bed up" or "bed down" as well as the turning direction: "tighter" was taken to mean closer, which is the wrong way round. Adjust an eighth to a quarter turn at a time while the brim is printing, and restart if the nozzle digs into lines already laid. Level by the knobs: lowering the nozzle in the file to follow a tilted bed needs a guess at the tilt, and the user refused it.
