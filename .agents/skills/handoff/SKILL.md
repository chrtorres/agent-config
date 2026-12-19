---
name: handoff
description: Keep a project's handoff as two files — a short live HANDOFF.md (rewritten in place, fixed sections, ~150-line budget) and an append-only HANDOFF-ARCHIVE.md (dated log + byte-exact snapshots) — so the next session reads little but loses nothing. Use to start a handoff for a project, record progress at the end of a session, resume a project from its handoff, check one, or shrink an existing handoff that has grown too long (optionally with a PCA of its sections). Not for briefs sent to a subagent or another model; use scoped-handoff for those.
---

# Two-file project handoff

The live file answers "what is true now and what is next". The archive answers "what happened and why". The next session
reads the live file in full and opens the archive only where the live file points.

| File | Job | How it changes |
|---|---|---|
| `HANDOFF.md` | Current state, facts in force, open decisions | Rewritten in place. Old facts are replaced, not stacked |
| `HANDOFF-ARCHIVE.md` | Dated session log and snapshots of earlier live files | Appended at the end only. Never edited |

The full format and its reasons are in [references/format.md](references/format.md). The script
[scripts/handoff.py](scripts/handoff.py) (Python 3 standard library) implements `init`, `archive`, `check` and `themes`.

**Not this skill:** a brief for a subagent, another model or a delegated package goes to `scoped-handoff`. Write no
HANDOFF files for that request; say so and route it.

## Pick the mode

1. **No handoff yet** → `python3 scripts/handoff.py init <project-dir> --title "<name>"`, then fill the sections.
2. **Handoff in the two-file format** → resume or record progress (below).
3. **A single handoff that is long, or not in this format** → reduce it (below). Ask before rewriting a handoff someone
   else maintains; never delete the original content.

## Resume a project

Read `HANDOFF.md` in full. Open the archive only for a section the live file points to, or when you need the reason behind
a decision. State in one short paragraph where things stand and what you are picking up. If START HERE is stale or
contradicts the files on disk, trust the files and fix the handoff at the end of the session.

## Record progress (end of each session, or after each meaningful result)

1. Append a log entry to the END of `HANDOFF-ARCHIVE.md`: `## Log · YYYY-MM-DD — <title>`, then what was done, found and
   decided, the user's decisions in their words where they matter, and paths to evidence.
2. Rewrite START HERE (one section, dated today): **Where we are**, **Active work**, **Waiting on the user**,
   **Next steps**. Under 30 lines. Replace it; do not add a second one.
3. Update the theme sections: edit the facts that changed in place. A superseded fact is deleted here (it is already in
   the log), not struck through or kept as "previously".
4. Add rows to **Open decisions** for new questions; delete rows that were decided and write the decision as a fact in its theme.
5. Anything recorded elsewhere about the project (assistant memory, notes) must also be in the handoff.
6. Run `python3 scripts/handoff.py check <project-dir> --today YYYY-MM-DD` and fix every FAIL line.

When the live file nears its budget, move the least-used detail to the archive as a dated log entry and leave a one-line
pointer. Prefer pointing to an existing file (a version README, a build script, a photo) over copying its content.

## Reduce a long handoff

Follow [references/reduce.md](references/reduce.md). In short:

1. `python3 scripts/handoff.py archive <project-dir> --note "full handoff before reduction"` copies the current file into
   a checksummed snapshot at the end of the archive. Confirm it printed the byte count, before touching HANDOFF.md.
2. Find the themes: read the file, and for long files run `python3 scripts/handoff.py themes HANDOFF.md`. It splits the
   file into sections and runs a PCA over their words. Name each theme from the terms at the two ends of each component.
3. Write the new live file from the template [assets/HANDOFF.template.md](assets/HANDOFF.template.md): START HERE from the
   newest state, one section per theme holding only facts still in force, then Open decisions and Maintaining.
4. Check that nothing current was dropped: each open question, current measurement, rule the user set, and path still
   in use must be in the new file or behind a pointer to the archive.
5. Run `check`, then tell the user the before/after line counts and which themes you formed.

## Validation and delivery

- `check` must print `PASS`: budgets, one dated START HERE with its parts, required sections, at least one theme,
  no dated log headings in the live file, an archive entry for START HERE's date, and intact snapshots.
- `check` proves format, not truth. Reread START HERE against the files on disk before you hand it over.
- Tests: `python3 -m unittest discover -s tests -v` (synthetic fixtures only).
- Unseen-case status: [references/unseen-cases.json](references/unseen-cases.json). Origin, comparison with existing
  skills and limits: [references/provenance.md](references/provenance.md).
