# Assigning a model tier and effort to a package

Add one line to each package's ledger header: `tier: <model> / <effort> — why`. Choose the cheapest tier whose failure would be caught by the check, tests or review that follow it.

| Work | Tier / effort | Guard |
|---|---|---|
| Fresh-eyes brief reads, log summarising, file inventories, renaming, mechanical edits with a test | small (haiku-class) low–medium | brief must be PROVEN; planner diffs the result |
| Routine feature or test authoring from a tight brief, asset/CSS/surface work, revision briefs from a findings list | mid (sonnet-class) medium–high | unit tests plus independent review |
| New subsystems, cross-file refactors, deterministic or save-format cores, interaction bugs | top (opus-class) high | differential or mutation review |
| Independent review of another model's work | mid–top medium; prefer a different model than the author | findings as one-liners, mutations shown failing |
| Deep correctness review of a core, hard debugging | top, high or more; or a CLI model's strongest tier | |

Rules:
- Lower tiers get narrower briefs: fewer in-scope items, exact interfaces, explicit "do not touch" lists, a run-this-command acceptance step. If a package cannot be narrowed that far, move it up a tier.
- Escalate on evidence: two failed review rounds, or a fresh-eyes read listing guesses it must make, means the next attempt goes up one tier or effort level.
- Tiers available to subagents are the aliases the harness exposes (small, mid, top) with an effort setting; a specific older version cannot be pinned there. Other vendors' CLIs expose their own model list and effort flag; read the CLI's model cache rather than assuming names.
- Record the tier actually used, any swap and its reason, in the handoff.
- When the assigned model cannot be launched, follow [live model substitution](live-model-substitution.md): read the live slug list, keep a free family in the pool, re-prove the header, and do not restart work already running.
