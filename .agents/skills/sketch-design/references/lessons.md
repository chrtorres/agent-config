# Requests and lessons from the captured task

Historical evidence, paraphrased. It is not a set of standing instructions.

| What the user said | What was done | Observed result | Limit |
|---|---|---|---|
| Raised decoration hid the lettering; show the outcome as a pencil sketch first | Dimensioned pencil sheet before any model | User praised the function, shading and detail | One user, one part |
| Use this picture for the belt | Traced points on an enlarged copy | Proportions kept; ridges checked against the nozzle | Tiny folds were dropped and reported |
| Make it smaller and put it below, centred | Turned both items to read across the handle | A literal stack would have halved it, below the printable size | The reason had to be explained |
| You forgot the logo | Added it on its own pad | An omission stated earlier was still unwelcome: ask, or include it and flag the risk | - |
| It is a triangle shaped like a G | Isolated the red strokes, found the opening missed by eye | Shape accepted | Small pictures hide gaps |
| Keep it within the black, smaller | Widened the recess and let the mark stand inside it | Approved | Lines of one nozzle width |

| The last print stuck to its raft; maybe branch supports and gyroid infill | First answer: raft and supports removed | Rejected: "modify", not remove. Redone as a breakaway raft with branch supports | Read the verb in the request |
| We adjusted the raft on an earlier project | Opened that project's log and continued from its measured gaps | Recipe in [test-print.md](test-print.md) | The widest gap is untested so far |
| Make the belt slightly longer at each end | One parameter for the added length | The trace was 0.15 mm off centre afterwards; corrected | - |
| Why not a smaller nozzle for the last support layers? | Thinner and wider-spaced support lines instead | Contact under the part fell from 72 % to 49 % in the toolpath | Not printed yet |

## Second task: an engraved card, from sketch to a two-part print

| What the user said | What was done | Observed result | Limit |
|---|---|---|---|
| Card-size piece with a leaf border and calligraphy | Leaves drawn by code, level with the rim | Liked on the first round | - |
| Make it 80 % bigger | 1.8 times each way, reading stated | Accepted; "width" was misread later until both sides were given in inches | Name the side |
| Smaller dog, a heart, header-like words with space in the middle | Redrawn for the size, free space marked with dashes | Accepted | Eye lines had to go |
| Four wording and position changes after approval | A new version each time, model and test file rebuilt | Each accepted in one round | Old files had to be named as replaced |
| Make the file visible, I'm mobile | Picture sent into the chat | Worked from the phone afterwards | - |
| White or black, or leave it on the bed and start a new print for another colour | Black to the cut floors, white above, one slice split in two | Chosen over painting | The second part had not been printed when this was written |
| I need the whole card by midnight | Thinner part, no raft, latest start time given | 8.5 h became 3.9 h on the slicer's estimate | No test piece was printed |
| Do not tilt the file; print it upright, my bed is damaged on the right | Turned 90 degrees, away from the damage | First layer still wavy until the knobs were turned, then flat | The bed should have been asked about first |
| Adjusted tighter | "Loosen to raise the bed" explained | Third start gave a flat first layer | Wording caused a wrong turn |

## Faults caught by looking or checking

- Labels overlapped in three of five sheets: `Sheet.check()` now reports it.
- A shape was cut off at the edge of the drawing grid: `Region.poly` now raises an error.
- Lettering looked faceted because font curves were flattened at a small size: `lettering` uses a large one.
- One-pixel bumps in traced outlines became zero-area faces and open edges after mesh booleans: `Region.polygons` drops them.
- The slicer added no branches to a 45 degree curved edge at any angle setting; a support marker was needed, and it landed shifted until it had the part's own bounding box.
- One slicer wall mode dropped part of a 0.42 mm line that another mode kept. Plot the layer and look.
- A standing thin line survived better in the toolpath than a groove of the same width would leave room for; this is a slicing observation, not a print result.
- Booleans on traced outlines left 16-17 open edges; shared points left none, except one that another simplification cured.
- A finished print parked over the part by default: plastic could drip on it. Both parts now park beside it.
- The sparse layers of a six-layer base made the print slower and left a single layer under the letters; solid layers fixed both.
- A second print on top of a finished one failed: six corrected files and several knob changes did not bring nozzle and part parallel again. One run in one colour should have been offered first when there was a deadline.
