# The two-file handoff format

## Why two files

One growing handoff mixes three things: what is true now, what happened, and why. Each session adds a dated block on
top, older blocks are marked "superseded" but stay, and the next reader has to replay the history to find the present.
In the project this was captured from, the single file reached ~1,100 lines across 41 dated sections. Splitting the
present from the history lets the next session read ~100 lines and still recover any reason from the archive.

## HANDOFF.md (live)

Fixed order. `handoff.py check` enforces the parts marked **(checked)**.

1. `# <Project> handoff` and one line saying the archive holds the history.
2. `## ▶ START HERE · YYYY-MM-DD — <one line>` **(checked: exactly one, first `##` section, dated, ≤ 30 lines)**.
   It must contain **Where we are**, **Waiting on** (the user) and **Next steps** **(checked, case-insensitive)**,
   and should contain **Active work**. Replaced every session.
3. Theme sections, `## <theme>` **(checked: at least one)**. Facts in force, grouped by subject: hardware and dimensions,
   rules the user set, tools and commands, design decisions. No dates in their headings **(checked)**: a dated heading is a
   log entry and belongs in the archive. A date inside the text is fine (e.g. "decided 2026-12-11").
   **Register** (`## <Name> register`, required when the project tracks items) — one table row per item: #, item, Now,
   Planned, **Status** **(checked: Status column, no empty status, START HERE mentions the register)**. Recaps and plans
   walk every row; "stays" needs a reason.
4. `## Open decisions` **(checked)** — a table: decision, what it blocks.
5. `## Maintaining this file` **(checked)** — the routine, one short paragraph.

Budget: 150 lines in total by default **(checked, `--budget`)**. Pick themes that match how the work splits; 3–6 is typical.

Writing rules:
- Facts, not stories. "Left seam screws are M3×8" belongs here; how you got there belongs in the log.
- Replace, don't stack. Delete a superseded fact; never keep "previously …" lines.
- Point, don't paste. Name the file, section or line range instead of copying detail that lives elsewhere.
- Mark uncertainty in place: "estimate", "unverified", "placeholder until <measurement>".
- The live file must name `HANDOFF-ARCHIVE.md` somewhere **(checked)**.

## HANDOFF-ARCHIVE.md (append-only)

- Header from the template, then entries in time order, newest at the end.
- One `## Log · YYYY-MM-DD — <title>` per session. `check` requires a heading containing START HERE's date **(checked)**.
- Snapshot blocks written by `handoff.py archive`:
  `<!-- snapshot sha256=<hex> bytes=<n> -->`, the original file byte for byte, then `<!-- end snapshot -->`.
  `check` recomputes each checksum **(checked)**, so an edited archive is caught.
- Never edit or delete earlier entries. To correct one, append a new entry that says what was wrong.

## What `check` does not do

It catches one kind of staleness: project files newer than HANDOFF.md **(checked)**. It cannot tell whether START HERE is true, whether a theme dropped something important, or whether the log entry says
anything useful. Those need a read against the files on disk. A PASS means the shape is right. After a rewrite or reduction, `coverage`
proves every named item of the previous version is kept or declared dropped.
