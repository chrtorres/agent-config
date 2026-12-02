# Delegation lessons

Operational lessons from running a multi-package overhaul through scoped briefs, independent reviews and revision rounds. Each lesson names the failure that taught it. Values here are placeholders; substitute your own.

## 1. Brief checklist (what the fresh-eyes read kept catching)

A cheap agent that sees only the brief, and answers in under 150 words which IDs it cannot act on, what it would guess and which statements contradict, found real gaps in three of three briefs. Add these before sending:

- **Say where "the budget/spec/table the other package wrote" lives.** A brief that cites a deliverable of another package must name the file, not the package.
- **Resolve rule conflicts in the header.** "Preview stays on port X" and "never use port X" both appeared; say the port belongs to the owner and the recipient never starts, stops or loads anything there.
- **Name the check that proves it.** "The existing browser check passes unchanged" needs its script name and how to run it. "A save made mid-task resumes" needs how to make the fixture (use the pre-change build).
- **Name the asset to load** when two similar files exist, and what to strip from it (for example a clip whose licence is undecided).
- **Do not point at a test that does not exist.** If the requirement names a test no repository file has, say so and say what to write.
- **Allow reading code you could grep.** A recipient told "do not open the plan" should still be told it may read the repository.
- **Put output-format rules where they cannot conflict**: if requirements ask for labelled evidence (simulated input, visual review, untested) and the return is one paragraph, say the labels go inside the paragraph.

The read also incurs the harness's startup context; measure that overhead rather than estimating cost from brief length alone. Reuse a previous clarity result only for an unchanged brief that was both proven and cleared by a fresh reader; re-run the proof against current sources. Follow step 7 of the skill for changed scope, contracts or instructions.

## 2. Independent review briefs

Reuse the package's ledger as the requirement list and add a header with a **focus**, not a generic "review this".

- Give the reviewer the commit range and worktree, forbid edits there (scratch files go in an evidence folder), and forbid browser suites and servers when another job owns the machine.
- Ask for a status word and at most eight one-line findings, `file:line — defect — concrete failure`.
- Make the focus testable. Strong focuses that found real defects: **mutation checks** (break the logic a new test claims to guard and see whether any test fails; list survivors) and **differential runs** (load the old and new core from two commits, drive both with the same thousands of seeded inputs with new behaviour off, compare full state each step; also prove the driver can fail by running a deliberate one-constant mutant).
- A reviewer of the same model family as the author is acceptable when its task is concrete like this; a different family is better when available. Do not wait for one.
- Findings are written to a file by the orchestrator and become the source for the revision brief.
- Include changed pre-existing tests in the review scope. A test changed after review needs independent review again before production, including when the orchestrator made the edit directly. See [test changes after review](../../full-stack-app-creation/references/multi-package-integration-gates.md#test-changes-after-review) for the required evidence and independent expectations.

## 3. Revision briefs from findings

Write the findings to a file, `draft` a ledger from it, set `out` with a reason for any finding you decline (for example behaviour that belongs to a later package, or a default shared by every existing suite), and assemble with a header that says: worktree and head commit, one new commit, evidence folder, which findings are code defects and which are test defects, and the exact verification (unit tests, the reviewer's reproduction script re-run, one gate).

- For a test defect the brief must require the fixer to apply the reviewer's mutation, see a test fail, and revert it, saving the logs. Verify by counting failures in those logs.
- Run `check` with `--allow-source-refs` because the brief legitimately cites the findings file's line references.
- Prefer a fresh agent with the scoped brief over resuming the author: it starts from a small context.

## 4. Return format and harness limits

- Recipients end with one status word and one paragraph. Some harnesses refuse report documents written by subagents; then the agent pastes a long report into its final message. Say in the brief: do not write or paste a report; evidence goes in log and result files; the orchestrator writes any review record.
- "Interim" completion notices (the agent stopped to wait on its own background job) are not results. Do nothing until the hand-back arrives.
- Agent-reported numbers are leads, not facts. Verify with small commands: commit list, uncommitted count, diff stat, which existing files changed, forbidden-file grep, unit-test rerun, gate result file. Say in your summary which figures you reran and which are agent-reported.
- A recipient that stops at a decision outside its brief (for example an old test that hard-codes retired data) is behaving correctly. Decide, widen the authorization in one sentence, and resume it; do not let it edit silently.

## 5. Model unavailable

When an assigned model is out of quota, uninstalled or refused: note it in the handoff, swap to the plan's listed alternative at a comparable effort, rework only the header (model line, tool-specific sandbox paragraph, return format) and re-run `check`. Retry the original model later for work that suits it. A quota error can appear with an empty last-message file and no commits; read the log tail, not just the exit code. Ask the user only when no available model fits.

## 6. Merging reviewed packages

- Merge into a dedicated integration branch in its own worktree, never into the default branch.
- Expect trivial conflicts in shared registries (order lists, save-key lists, test inventories, docs): keep both sides' entries and re-run the unit tests.
- **Run one combined gate after merging several packages.** Packages whose own gates passed still failed together: a new button widened a footer row until a transparent container from another package covered another button and swallowed its clicks; a new capture-based test passed in its own build and failed when other content changed the scene. Treat a combined-gate failure as a new task with its own proven brief (reproduce with one script, compare the package build against the merged build, name the package, fix the root cause, never loosen the threshold).
- A gate that stops at its first failing stage leaves later stages unrun; say so rather than calling them cleared.
- Update the handoff after each step: what is merged, what is verified, what is agent-reported, what is untested, and the exact command to resume.

## 7. Cost accounting

- Measure startup context and work tokens separately when telemetry permits. Fixed tool schemas, instructions and skill discovery can dominate a tiny task; a short brief alone does not make delegation cheap. Label estimates and measurements separately.
- Give each recipient a narrow role and only the tools its task needs where the harness supports it. A brief reader usually needs read access alone; a reviewer needs evidence storage and the commands its checks require; a builder needs edits within its assigned scope. Do not remove global skills or connections merely to lower startup cost without the user's authorization.
- Do tiny, bounded fixes directly when starting an agent would dominate the work. Keep independent review before production; direct authoring does not waive it. Use one agent per substantial package and combine reviews only when the focus and independence remain clear.
- Reviews are cheap relative to authoring (about a third) and found real defects in every package reviewed. Do not skip them to save tokens.
- Revision rounds with scoped briefs cost about half an authoring run.

## 8. Restart from retained evidence

1. Inspect each assigned worktree's head, commits and uncommitted changes, retained logs, exit markers and review findings. Check current listeners, processes and heavy-job locks before launching work. A previous handoff's "running" state is historical until verified.
2. Identify what completed, what stopped and what remains unverified. Preserve partial changes and useful logs; rerun checks when source identity changed, evidence is incomplete or a failure remains unresolved. Do not redo a completed audit solely because a session ended.
3. Resume from the same scoped ledger with a header naming the retained evidence, existing worktree, exact remaining work and any owner feedback still awaiting acceptance. Reassemble and require `PROVEN` after header or source changes. Apply the fresh-eyes rule when instructions changed.
4. Confirm the original worker is stopped before replacing it. Do not launch a duplicate worker or recreate an existing worktree. Reuse the shared heavy-job lock, and distinguish queued or interim work from a completed result.
5. Update the checkpoint with source identities, evidence paths, review state and the next action. Production remains gated on outstanding independent review and owner acceptance.

## Capture record

- **Comparison:** the user directed that this skill be updated; extension was chosen over a new skill, so no duplication score is recorded. Overlap with the skill's procedure is partial; the material above is new.
- **User feedback preserved (paraphrased):** keep returns to a status word plus one paragraph; verify against the work, not the story; summarize per recipient while proving the instructions are unchanged; do not wait for an unavailable model, swap or ask.
- **Verification:** `scripts/brief.py` tests cover the clean round trip and one injected fault per guarantee; the hard-line-break splitting used by findings files is tested in `tests/test_brief.py`.
- **Limits:** the fresh-eyes read, review briefs and revision briefs are procedures, not scripts; their quality depends on the focus written in the header.
- **Later approved extension:** narrow tool access, measured startup overhead, direct tiny fixes with independent review, reuse of unchanged clarity results, and evidence-first restarts. Project paths, model names, ports, budgets and package identifiers are generalized; historical cost ratios above are observations, not forecasts.
