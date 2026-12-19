# Reducing a long handoff

## 1. Keep everything first

Run `handoff.py archive <dir> --note "full handoff before reduction"`. The original goes into the archive byte for byte
inside a checksummed snapshot. Do this before editing HANDOFF.md, and confirm the printed byte count matches the file.
If an archive already exists, the snapshot is appended to its end; nothing earlier is touched.

## 2. Find the themes

Read the whole file once. For files over ~300 lines, also run:

```sh
python3 scripts/handoff.py themes HANDOFF.md [-k 5] [--level 3]
```

It splits the file at headings (down to `###` by default), weights each section's words by TF-IDF, centres them, and
finds the principal components (a PCA computed from the section-by-section similarity matrix, standard library only).
For each component it prints the share of variance explained, the ten terms at each end, and every section's scores.

How to use the output:
- Each end of a component is a candidate theme. In the captured project, PC1 separated "physical build and printing"
  (raft, gcode, frame, nut) from "concept design" (draft, trunk, planner), and PC2 separated the current thread
  (guides, bay, crossbars) from older print batches.
- Sections scoring strongly on the current thread's end feed START HERE; strongly on an old, finished thread → archive only.
- A low first component (under ~15 %) is normal for handoffs: many separate topics. Group by the readable term lists,
  not by the numbers. The PCA is a guide for grouping; you still decide what stays.

## 3. Write the new live file

Start from the template. For each theme, keep only facts still in force: current dimensions, hardware owned, rules the
user set, commands that still work, decisions in effect, file paths still used. Drop the story of how each was reached
(it is in the snapshot). Write START HERE from the newest state, not from the newest section's wording, if they differ.

## 4. Check you dropped nothing current

Go through the original's newest sections and its open-question lists. Each open question, measurement, standing rule,
outstanding risk and path still in use must appear in the new file, or behind a pointer to the archive section.
Watch for facts that read as settled but were only planned (for example "swap screws to X" versus "screws are X").

Then run `handoff.py coverage <dir>`. Each item it lists is either restored to the live file or declared in the archive
log below the snapshot (`Dropped: <item> — <reason>`, or `Dropped section: <heading> — <reason>` for a whole section).
It reads the archive, so write the declarations there, not in the live file.

## 5. Verify and report

Run `handoff.py check <dir> --today <date>`; fix every FAIL. Add a `## Log · <date> — handoff reduced` entry to the
archive saying what was done (the snapshot is above it). Tell the user the before/after line counts, the themes, and
that the original is in the archive.
