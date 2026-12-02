# Multi-package development: worktrees, combined gates, review by evidence

Use when several feature packages (each built by a subagent or another model's CLI) land on one app. Captured from a long game-overhaul orchestration; values are placeholders.

## Package loop
1. One git worktree and branch per package, all cut from the current `<integration-branch>`; the main branch moves only after the owner's hands-on check.
2. A proven, scoped brief per package (see the `scoped-handoff` skill). Recipient returns a status word plus one paragraph; evidence goes to logs on disk.
3. Planner verifies with small commands: commit count and head, unit-test count rerun, gate result file, list of pre-existing test files touched (should be only authorized edits), save keys added or changed.
4. Independent reviewer (fresh agent, different model if available) works from a `REVIEW-BRIEF`, returns one-line findings; a revision brief fixes them; then merge.
5. Merge into the integration worktree, resolve trivial conflicts by keeping both sides, rerun unit tests, then run ONE combined gate. Per-branch passes do not prove the combination.

## Combined-gate failures
- A package built on an older base can fail the gate for a bug already fixed on integration: merge integration into the package first, rerun, then judge.
- Typical interaction bugs no single branch shows: a new footer button widens a row until a transparent HUD box overlays another control (fix: container `pointer-events:none`, visible children re-enable it); a test that clones a mesh breaks once another package makes that mesh skinned. Read the first failing case's locator/call log before touching code; decide test bug vs regression by reverting the suspected change inside the test and watching the check fail with the exact numbers.
- Check free memory and swap before blaming code for timeouts; serialize gates and heavy jobs with `flock <lock-file>` and run browser gates with GPU rendering when software rendering misses time limits on untouched code.

## Differential testing of a deterministic core
When a package edits a fixed-step deterministic core, tests passing is not equivalence. Run old and new builds on thousands of seeded input sequences with new mechanics off and require zero divergence in state traces; keep new mechanics opt-in so the original path is unchanged.

## Review by mutation
Ask the reviewer (or the fixer) to break the code in each way a finding names and show a test fails for each (`mutation-*.log`). A finding is fixed only when its mutation fails a test. Also no-op the visible output, not only the numeric claim. A survivor is a finding. Example, not a current pass: particle emission and the rig-pose write could both be replaced with no-ops while every existing test still passed; mutants of arc tolerance, phase keys, reaction direction, the camera cut, and reduced motion each failed a test.

## Presentation beside a deterministic core
A presentation package reads core events and must not change core results. Run the same seeded inputs with presentation off and on and require zero divergence in core state. Prove the driver by a one-constant mutant. A frame whose capture log says the character was idle does not show the effect, even when the capture command exits 0.

## A gate and the commit it covers
A gate result covers a later commit only when every committed source file is older than that result file. If a source is newer, rerun the gate. An author-written differential file is not that rerun.

## Quota and model availability
If a model CLI hits a usage limit, record the reset time and the session id in the handoff, move the package to an available model of comparable effort (rework the brief for it), and do not also resume the original session. Read the live subagent list rather than a remembered slug, keep a free model family in that pool, and follow `scoped-handoff`'s live model substitution. Optional cross-model reads wait for quota. Pick models by job: strongest available for deep correctness reviews of core logic, a medium or flash tier for routine edits and test authoring, a vision-oriented model for visual comparison of screenshots.

## Capture record for this extension
- **Comparison:** the user directed this skill be extended. Against the multi-package loop the existing reference scored 0.75, 1, 0.75, 0.5, 0.75 = 75%, so the new checks stay in this file.
- **User feedback preserved (paraphrased):** substitute a comparable available model, including the free family, when the assigned CLI is unavailable.
- **Observed results as examples, not current passes:** a presentation differential reported zero core divergence; five logic mutants were killed and two visible-output mutants survived; one dust frame was saved while the log said the character was idle.
- **Generalized categories:** model slug, package id, port, lock path.
