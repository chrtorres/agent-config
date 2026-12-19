---
name: sketch-design
description: Draw a dimensioned pencil-style sketch of a physical part from a description, photo or reference picture, check that its details can be made, and revise it with the user until they approve it, before any 3D modelling; after approval, check the built model against the sketch, plan a small test print of the risky details, and for flat engraved cards, plaques or signs build the relief and split it into two colours by height. Use when someone asks to sketch, redesign or restyle a part, wants to see an idea before it is modelled or printed, or sends a picture or logo to work into a design. Not for building other 3D models or running the printer (use 3d-modeling), nor for diagrams, user interfaces or artwork that will not be made.
---

# Sketch a design before modelling it

Agree on the design on paper, where a change takes minutes. Each round gives one sheet (SVG and PNG) drawn to scale from real numbers, so the approved sketch can later drive the model directly. Nothing is modelled, sliced or printed until the user approves a named version.

## Procedure

1. **Read what exists, and the exact request.** "Modify", "make easier" and "adjust" mean keep the thing and change it. Never answer a request to improve something by removing it; if removal looks better, say why and ask. When the user points to an earlier project, open its records and reuse what worked. Read the project's handoff, the last version's numbers and any photo of the real part. State which object you think the user means if that is unclear. Work out what is wrong from the photo and the numbers, and separate faults of the design from faults of how it was made.
2. **Take the reference seriously.** Trace a picture; do not redraw it from memory. Use [trace_reference.py](scripts/trace_reference.py) to enlarge it with a pixel ruler, level it, or isolate one colour, then look at the result and read off points. What the user says about a shape outranks the trace: if they say it is a letter or a symbol, look again for the part that makes it one. If you leave out or simplify anything in the reference, say so in the same message.
3. **Settle the limits first.** Find the process limits before drawing: thinnest line and gap, overhang angle, bed size, wall thickness. Ask which parts of the bed are usable (clips, damage) and whether there is a finishing time before settling the size. For a 0.4 mm nozzle, plan on lines of at least 0.4 mm, with 0.8 mm for anything that must be strong.
4. **Draw from numbers.** Start from [the worked example](assets/example/make_sketch.py), copied to `<project>/version-NNN/sketch/`. Set `SKETCH_TOOLS` to this skill's `scripts/` directory, or copy the three modules next to it so the version stays self-contained. Keep all geometry in one block at the top and draw every view from it.
   - Show a top view with dimensions, a 3D view, a close-up of fine detail, and a side view or section when depth or thickness matters.
   - Say on the sheet that it is a sketch, which version it is, and that sizes are in mm.
   - Show the part the way it will be held or read, so lettering is upright.
5. **Check, then look.** The script must report no problems and no label clashes. Test lines and the gaps between them with `share_thinner_than`, and test walls and clearances. Then open the PNG and inspect it: overlapping labels, cut-off shapes, faceted curves, missing features. Fix these before the user sees the sheet.
6. **Show it and ask once.** Send the picture itself, in the chat if the user is on another device, not only a path. In the message: what changed, any choice you made for them, any trade-off in size, time or detail, and what stayed the same. End with one clear approval question.
7. **Revise in a new version.** Keep every earlier version. Make a small change through one named parameter, then re-run the centring and clearance checks, because a traced shape is rarely symmetrical. Change only what was asked and keep what the user praised. If a request collides with a limit (a logo too small to print, a belt too wide for the handle), solve it with the least change, and explain that change. When a message arrives mid-round, fold it into the sheet you are drawing. For a marked-up crop or a short "fix this", follow [marked-up revisions](references/marked-up-revisions.md): fix the newest version, find the cause, and measure the complaint before and after. If a change comes after approval, make it as a new version, rebuild everything made from the old one, and name the file that is now current.
8. **After approval.** Record the approved version in the handoff. Build from `Region.polygons()` and the numbers in `geometry.json`, not by measuring the picture. Then follow [from approved sketch to test print](references/test-print.md): compare the model with the sketch, look at the sliced layers, keep supports but make them break away, and offer a small test print of the risky areas before the full part. Copy files to a card or printer only when asked.
9. **Flat engraved pieces** (cards, plaques, signs): follow [flat relief and two colours](references/flat-relief-two-colour.md) for lettering, building without booleans, a second colour by height, deadlines and reading first-layer photos.

Requests and lessons behind these steps are in [lessons.md](references/lessons.md).

## Reproduction resources

- [region.py](scripts/region.py): shapes on a fine grid with gaps, wall thickness, thin-line share, lettering and clean polygons for a later build.
- [pencil.py](scripts/pencil.py): the sheet: pencil strokes, hatching, recesses, dimensions, leaders, label-clash check, PNG through headless Chrome.
- [view3d.py](scripts/view3d.py): hatched 3D view from a height map (top surface only).
- [trace_reference.py](scripts/trace_reference.py): enlarge, level or colour-isolate a reference picture.
- [see_through.py](scripts/see_through.py): background showing through a drawn object, before and after a change.
- [compare_model.py](scripts/compare_model.py): check a built STL against the sketch's height map; names a mirrored or turned export.
- [plot_toolpath.py](scripts/plot_toolpath.py): draw sliced layers at real line width and measure the plastic laid in a small area.
- [support_3mf.py](scripts/support_3mf.py): force supports onto chosen places the slicer skips.
- [relief_shapes.py](scripts/relief_shapes.py) and [build_relief.py](scripts/build_relief.py): closed mesh of a flat part with areas cut to one depth, without booleans (the second runs in Blender).
- [split_colours.py](scripts/split_colours.py): one sliced file into two prints, for a second colour from a chosen height.
- [assets/example/make_sketch.py](assets/example/make_sketch.py): a complete sheet for a made-up luggage tag.
- [requirements.txt](requirements.txt): host Python packages. Use an existing environment that has them; ask before installing. Blender is needed only for `build_relief.py`. PrusaSlicer 2.6 or newer is needed only for branch supports and the optional slicing test. Chrome or Chromium makes the PNG; without it the SVG is still written and opens in a browser. Set `CHROME` to a browser path to override discovery.
- [provenance.md](references/provenance.md), [unseen-cases.json](references/unseen-cases.json), [sketch tests](tests/test_sketch_design.py), [after-approval tests](tests/test_after_approval.py), [flat relief tests](tests/test_flat_relief.py), [see-through tests](tests/test_see_through.py).

## Validation and delivery

Run `<python> -m unittest discover -s tests` from this directory (set `PRUSA_SLICER` and `BLENDER` to those programs to include the slicing and building tests), then the example into a scratch folder and look at its PNG. Keep sketches and evidence in the project's version folder, never in this skill. All four workflows (sketching, the step to a test print, flat relief in two colours, marked-up revisions) are provisional until their unseen cases have been run in fresh sessions.
