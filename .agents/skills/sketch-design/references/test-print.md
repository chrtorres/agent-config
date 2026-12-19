# From approved sketch to test print

Use after the user has approved a sketch version. Use the 3d-modeling skill to build the part.

## 1. Prove that the model is the sketch

Save the sketch's height map with `save_heightmap()` from [compare_model.py](../scripts/compare_model.py), build the part, export the STL, then:

```sh
<python> scripts/compare_model.py part.stl heightmap.npz --sketch-x=x --sketch-y=y --out difference.png
```

`--sketch-x` and `--sketch-y` name the model axis each sketch axis follows, for example `--sketch-x=y --sketch-y=-x`. Do not prepare a print from a part that reports NO MATCH. Also check that the mesh is closed and is one piece.

## 2. Check that thin detail survives slicing

```sh
<python> scripts/plot_toolpath.py part.gcode                                  # list the layers
<python> scripts/plot_toolpath.py part.gcode layers.png <z> <z> --box x0,x1,y0,y1
```

Draw the first layer of the detail and its top layer, and look at them. If a line near the nozzle width is broken or missing, compare the slicer's wall modes before changing the design. A raft raises every layer, so list the heights first.

## 3. Keep supports, but make them break away

Choose what the user asked for: do not swap supports for none. To make a raft or support easier to remove, change these in order and say which you changed:

1. **Gap** between support and part. This matters most. Too small welds them together; too large leaves a rough or drooping underside.
2. **Contact area:** leave gaps between the last support lines, then make the lines slightly thinner. The nozzle itself cannot change during a print; line width and spacing do that job. Keep the width above the support layer's height, or the lines print weakly.
3. **Shape:** branch (organic) supports touch in fewer places than a solid wall.

Then measure the contact from the toolpath instead of guessing: line length in a box × line width ÷ box area.

If the slicer adds no branches where the user wants them, mark the place:

```sh
<python> scripts/support_3mf.py part.stl part.3mf x0,x1,y0,y1,z0,z1
```

Slice the 3MF with supports on and the organic style, then draw a layer to see that branches stand where intended and nowhere else. Keep them off working edges, engraved faces and holes.

Historical values, one printer, 0.4 mm nozzle, PLA. Use them as a starting point, not a rule:

| Raft gap | What happened |
|---|---|
| 0.14–0.15 mm | Peeled on a cool, small sample; welded on hotter, larger tiles |
| 0.25 mm | Peeled on most tiles; two of them still welded |
| 0.30 mm | Next step; not printed yet when this was written |

With 0.4 mm lines and 0.2 mm spaces, about 72 % of the raft's top was plastic. With 0.35 mm lines and 0.4 mm spaces it was about 49 %.

## 4. Print a small piece first

Cut the test pieces from the finished model, so that they share its exact surfaces: one for the finest detail and one for each kind of contact that has to release. Print them with the same recipe as the full part. Give the time with a 10–15 % buffer, the filament weight, and what to look at. Judge the result before slicing the full part.
