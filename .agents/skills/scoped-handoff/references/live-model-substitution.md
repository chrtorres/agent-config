# Substituting a model from the live list

Use when the assigned model is over quota, uninstalled, or refused, and when the list of models a subagent may use changes during a run. This extends [model tier assignment](model-tier-assignment.md) and lesson 5 of [delegation lessons](delegation-lessons.md). Values are roles. Re-read the live slug list at use time; do not treat a previous session's names as the current list.

## Pick from the list you can actually launch

1. Read the live list before launching. A name the user asked for that is not on that list is unavailable. Say so, and use the nearest listed slug of the same family and effort. Record both the requested name and the slug used.
2. Keep a free model family in the same pool as the paid substitute. Procedural work (audits, tight surface or test edits, revision from a findings list) uses a medium or flash tier. Conceptual work (new subsystems, presentation or interaction design) uses a high tier. Prefer a different family from the author for an independent review.
3. Rework only the brief header (model line, sandbox note, return format) and re-run `check` until it prints `PROVEN`. Do not paraphrase in-scope requirements.
4. Do not restart a recipient that has already started when the list grows but the closer slug is still absent. Move only work that has not started.
5. Two build lanes is the default. A read-only review is not a lane and does not start a browser or gate. A revision may edit its own worktree; its one gate waits on the shared lock.

## What the planner rechecks

Agent-reported numbers are leads. Before accepting a package:

- Rerun the unit tests. Quote the count you observed.
- Treat a gate result as covering a later commit only when every committed source file is older than that result file. If any source is newer, the gate does not cover the commit.
- A differential file written by the author is not a rerun. The reviewer reruns it.
- A captured frame whose own log says the character was idle does not show the effect you asked for.

## Visible-effect survivors

A mutation review lists survivors, not only kills. Include a no-op of the visible output, not only of the numeric claim. Example, not a current pass: tests still passed when particle emission was replaced with a no-op and when the rig-pose write was replaced with a no-op, while mutants of arc tolerance, phase keys, reaction direction, camera cut, and reduced-motion each failed a test. Those two survivors are findings until a test fails when that output is removed.

## Capture record

- **Comparison:** user directed this skill be extended. Against this session's delegation method the existing skill scored 1, 0.75, 0.75, 0.5, 0.75 = 77.5%, so the extension stays here.
- **User feedback preserved (paraphrased):** when Claude or Codex is unavailable, use a comparable Cursor model, with a lighter model for procedural jobs and a stronger one for conceptual design, and include the free Gemini family as well.
- **Observed outcome:** four briefs were re-proved after the model line changed; running recipients were left in place when a later list still lacked the named effort slug.
- **Generalized categories:** model slug, vendor, effort name, lock path, port, package id.
- **Limits:** the live list changes. This note does not pin a slug.
