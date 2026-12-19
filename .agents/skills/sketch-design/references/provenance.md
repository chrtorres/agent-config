# Provenance

Captured on request, under the name the user gave, from one task: five sketch rounds for an engraved 3D-printed hand tool, ending in approval and a model built from the sketch's own shapes.

## Comparison with existing skills

Score = outcome 25, invocation 15, procedure 35, resources 15, validation 10, each times a coverage factor.

| Candidate | Factors | Score | Decision |
|---|---|---:|---|
| 3d-modeling | .25, .25, .25, .25, .25 | 25% | Related: it starts from requirements and reviews a rendered model. It has no drawn-sheet stage or sheet tools |
| product-refinement | .25, .25, .25, 0, .25 | 20% | General revision loop only |
| plan-session | .25, 0, .25, 0, 0 | 15% | Plans software features |

All are below 75%, so this is a separate skill that hands over to 3d-modeling after approval. Nothing in the other skills was changed.

## Update, same day: from approved sketch to test print

The user named this skill as the target, which takes precedence over the score. The added material was compared with 3d-modeling (.5, .25, .25, .25, .5 = 33.75%) and tinkering (.25, .25, .25, .25, .25 = 25%): neither compares a model with a sketch, draws sliced layers, or forces supports. Building, general slicing, print-window and stringing checks stay in those skills and are only referred to by name.

## Second update: flat relief and two colours

The user named this skill again. Compared with the new material before the update: this skill (.5, .5, .25, .25, .5 = 38.75 %), 3d-modeling (.25, .25, .25, .25, .25 = 25 %), tinkering (.25, .25, .25, .25, .25 = 25 %, first-layer and print-window checks only). The user's choice of target decides. Existing scripts and their behaviour are unchanged.

Status of the evidence: the sketch, mesh, slicing and split checks passed; the first colour's first layer printed flat on the third start; the second colour then **failed in print**: clean near the front, scraped and torn towards the back, and the part was found off the bed. The two-file method has no successful print.

## Resources

| Resource | Disposition |
|---|---|
| Shape grid, pencil drawing, 3D view | Bundled, generalized from the task scripts into modules with parameters |
| Reference tracing | Bundled as a command-line tool; rewritten from one-off commands |
| Task sketches, name, emblem, logo, photos, sizes | Excluded: personal or third-party content. The luggage tag example is synthetic |
| Fonts | Not bundled: a handwriting font is used if installed, otherwise the browser's cursive font; lettering takes any font file |
| Chrome/Chromium, NumPy, OpenCV, Matplotlib | External, listed in requirements.txt |
| Model comparison | Bundled; rewritten to read an STL directly, so it needs no Blender |
| Layer drawing, support marker | Bundled; generalized from the task scripts, tested on made-up solids |
| Breakaway raft and support values | Kept as labelled history in test-print.md; the printer profiles are not bundled |
| Blender build script and print files | Excluded: specific to the task; 3d-modeling covers building |
| Relief outlines, boolean-free build | Bundled; generalized from the task scripts to any flat part |
| Colour split | Bundled; parking, priming and temperatures are options or read from the file |
| Tilt correction of print files | Excluded: needs a guessed tilt and was refused |
| Card design, message, names, pet photo and trace, printer profile | Excluded: personal or specific to the task |

Generalized values: names, emblem, message, photo, project and version folders, tool paths, fonts, browser location, bed positions.

## Added: marked-up revisions

[marked-up-revisions.md](marked-up-revisions.md) and [see_through.py](../scripts/see_through.py), under the user's explicit direction. Generalized from a character sheet; the sheet, figure and generator are excluded as private. The comparison score and feedback are in that file.
