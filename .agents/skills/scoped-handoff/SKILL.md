---
name: scoped-handoff
description: Hand work to another agent or model with a short brief that is proven to carry the same instructions as the full plan. Use whenever delegating a task, package or review to a subagent, a different model or a later session, so the source documents are read in full once and never re-read by each recipient.
---

# Scoped handoff

The planner reads the source documents in full, once. Each recipient gets a brief that covers only its own part. The brief is not trusted until a check proves that no instruction was dropped or reworded.

## Rules

1. **Read once.** The planner reads each source document in full one time. A recipient is never told to open the plan, handoff or any other document the brief was made from.
2. **Summarize the story, copy the obligations.** Background, history and other people's work are summarized in a few lines. Scope items, acceptance criteria, hard constraints and interface contracts are copied word for word.
3. **Nothing leaves silently.** Every line of the source ranges is either in the brief or listed as out of scope with a reason.
4. **Point, don't paste, for optional detail.** Where a recipient may need more, give a path and line range to open only if needed.
5. **Small return.** The recipient ends with one status word (STARTED, INCOMPLETE or COMPLETE) and one short paragraph at most. Detail goes in a report file on disk.
6. **Verify the work, not the story.** The planner checks results with small-output commands (diff stats, test reruns, targeted searches) and does not read the recipient's transcript.

## Procedure

1. Read the sources in full. Note the line ranges that govern this recipient: its own section, the shared rules, the report format.
2. Draft the ledger. Each bullet, numbered entry, table row and paragraph in those ranges becomes one item with an ID:

   `python3 scripts/brief.py draft --package <id> --section <file>:<start>-<end> [--section ...] --ledger <ledger.json>`
3. Scope it. In the ledger, set `"scope": "out"` and a `"reason"` on each item this recipient does not need. Leave everything else `"in"`. When unsure, leave it in.
4. Write the header file: who the recipient is, a few lines of context, the workspace, the interfaces it must use (exact names and signatures), optional pointers, and the return format. This is the only part written from scratch.
5. Assemble. In-scope items are appended verbatim with their IDs:

   `python3 scripts/brief.py assemble --ledger <ledger.json> --header <header.md> --brief <BRIEF.md>`
6. Prove it:

   `python3 scripts/brief.py check --ledger <ledger.json> --brief <BRIEF.md> [--also-replaces <other-doc>] -v`

   Send the brief only when this prints `PROVEN`. Re-run the check after any edit to the brief or the sources.
7. Fresh-eyes read, for high-effort or contract-changing work. Give the brief alone to a new, cheap agent with no other context and only the tools needed to read it. Ask it to answer in under 150 words: which IDs it could not act on from the brief alone, and what it would have to guess. Fix the header, re-run step 6, and repeat until it reports nothing. A read done in the planner's own context does not count. An unchanged brief previously proven and cleared by a fresh reader may reuse that clarity result; re-run step 6 against the current sources. Changed scope, contracts or instructions require a new read when this step applies.
8. Send the brief. Keep the ledger and brief beside the recipient's report so the review can cite IDs.
9. Review against the ledger: each in-scope ID is done, partial or not done, checked against the work on disk.

## Beyond the first brief

[references/delegation-lessons.md](references/delegation-lessons.md) covers the rest of a delegation's life: a brief checklist built from what fresh-eyes reads kept catching, independent review briefs with mutation and differential focuses, revision briefs drafted from a findings file, return-format limits, swapping an unavailable model, merging reviewed packages and running a combined gate, startup cost and narrow tool access, and restarting from retained evidence. Read it before sending a second brief to the same work.

## What the check proves, and what it does not

`check` fails unless all of these hold:

- every ledger item is word-for-word text from a source file;
- every word in the declared source ranges belongs to some item;
- every in-scope item appears word for word in the brief, with its ID;
- every out-of-scope item has a reason;
- the brief does not name a source file.

It does not judge whether an out-of-scope decision was right, or whether the header is clear. The `-v` list of out-of-scope items is short on purpose so a person can audit it, and step 7 covers clarity. The size figures are estimates (characters divided by four).

## Where the method comes from

- Fresh-context review (step 7) follows the Elephant-Goldfish Model: the planner holds context, the reviewer sees only the document.
- Pointers with line ranges (rule 4) follow the progressive-disclosure pattern used by session-memory tools: a small index first, full detail only on demand.
- The smallest brief that fully does the job, with what was left out named, follows the "smallest complete change" discipline.

## Tests

`python3 -m unittest discover -s tests -p "test_brief.py"` builds a synthetic plan, proves a clean brief, and injects one fault per guarantee (reworded requirement, dropped source line, missing reason, paraphrased ledger item, brief that sends the recipient to the source).

- [references/model-tier-assignment.md](references/model-tier-assignment.md): choosing model tier and effort per package, including small and mid tiers, with guards and escalation rules.
- [references/live-model-substitution.md](references/live-model-substitution.md): swapping from the live model list, including a free family, and the planner checks that a gate, a differential, and a visible effect were actually shown.
