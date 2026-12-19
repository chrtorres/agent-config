# Provenance

## Origin

Captured 2026-12-11 from a long-running 3D-printing homelab project whose single `HANDOFF.md` had grown to 1,093 lines in
41 dated sections, each new session stacking a block on top. The user asked to "use PCA to reduce dimensionality of the
handoff", then asked how to keep it short going forward while retaining the full picture, then asked for this skill.
The original reduction was done by hand (TF-IDF + numpy SVD in a scratch script, archive by plain copy). The skill
replaces both with `scripts/handoff.py` (standard library only) and adds the checksummed snapshot and the format check.

Reproduction on the original project: the old archive copy was rebuilt into a checksummed snapshot, a reduction log entry
was appended, and `handoff.py check` on the 101-line live file printed PASS. `handoff.py themes` on the original
reproduced the hand-run component structure (PC1 build/printing ↔ concept design, ~6–7 % of variance; PC2 current
guide/bay thread ↔ older batches).

## Comparison with existing skills (skill-add rubric; weights 25/15/35/15/10)

| Candidate | Outcome | Invocation | Procedure | Resources | Validation | Score | Decision |
|---|---|---|---|---|---|---:|---|
| scoped-handoff | 0.25 — writes delegation briefs, not a project state file | 0.25 — mentions "a later session" | 0 — verbatim ledger/brief method | 0 — `brief.py` builds briefs | 0.25 — has a PROVEN check, different subject | 12.5 % | separate |
| tinkering | 0.25 — resumes projects from docs incl. HANDOFF.md | 0.25 — "picking up an in-progress project" | 0.25 — "summarize where things stand" only | 0 | 0 | 18.75 % | separate |

Both are below 75 %: a new focused skill. `scoped-handoff` stays the route for briefs to subagents; this skill says so and
its should-fail case tests that routing. Nothing in either existing skill was changed.

## Feedback captured

| Request (paraphrased) | Response in the skill | Observed | Limit |
|---|---|---|---|
| "Use PCA to reduce dimensionality of the handoff" | `themes` subcommand: TF-IDF + PCA over sections, readable term ends | Reproduced the hand-run themes on the original | Low variance per component is normal; it guides grouping, it does not choose content |
| Keep a short structure, retain the full picture, give the AI less to read | Two files: bounded live file rewritten in place + append-only archive with checksummed snapshots | Original 1,093 → 101 lines, `check` PASS, original bytes verifiable | `check` proves shape, not truth |
| Make it a skill to apply to any project | `init` / `archive` / `check` / `themes`, templates, format and reduce references | Unseen cases on other projects (see unseen-cases.json) | — |
| (standing preference) Anything saved to memory about a project must also be in its handoff | Record-progress step 5 | — | Relies on the agent following it |
| (2026-12-18 incident) Two drives marked "stays" vanished from every recap of a drive-allocation plan; the user caught it. Audit found: delta-only recaps, a "fewest moves" rule anchoring on current placement, START HERE not updated after decisions, and a reduction that had silently dropped four open hardware questions | Register section with Status column (checked), full-state recap rule, same-turn updates, freshness check (files newer than HANDOFF.md fail), `coverage` command with explicit `Dropped:` declarations | First real `coverage` run on the reduced network handoff: 158 unnamed items, of which 4 open questions + 2 facts restored, rest declared dropped by section; then PASS. `check` across 18 projects flagged 4 with unrecorded work | Recap discipline (rule 2) is still agent behaviour; `check` cannot read a chat reply |

## Resource disposition

| Resource | Disposition |
|---|---|
| Scratch TF-IDF/SVD script (numpy) | Regenerated as pure-Python `themes` (power iteration on the section Gram matrix); numpy not required |
| Archive-by-copy step | Replaced by `archive` (byte-exact, checksummed, idempotent) |
| The original project's handoff text | Excluded (private, project-specific); only its structure and numbers are described here |
| Templates | `assets/HANDOFF.template.md`, `assets/HANDOFF-ARCHIVE.template.md` (generic placeholders) |
| Tests | `tests/test_handoff.py`, synthetic "garden shed" fixtures |

Generalized: project names, paths and machine details. No credentials or identifiers are included.
