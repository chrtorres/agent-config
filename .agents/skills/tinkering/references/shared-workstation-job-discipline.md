# Shared workstation job discipline

Use when several heavy jobs (browser gates, Blender bakes, local model runs, slicers) share one machine with limited memory, or when delegated agents run in parallel on a homelab or workstation. Values below are placeholders.

## Before a heavy job

1. `free -h`. Record available memory and swap used next to the job's evidence. If swap is nearly full, timeouts say nothing about the code under test: do not classify them as regressions unless the baseline passes under the same conditions, and do not wrap the job in a shell timeout shorter than the job's real duration (killing it shows up as false failures).
2. Take the shared lock: `flock <lock-file> <command>`. One lock file serves every heavy job on the machine (gates, bakes). A second job waits instead of thrashing memory. Keep to at most two concurrent packages of work; a third is acceptable only when its gate runs queue behind the lock.
3. Cap memory for jobs that can balloon: `systemd-run --user` with a memory maximum (the 3d-modeling skill's `run_capped.py`).
4. Use the cheapest renderer that answers the question (Workbench or EEVEE previews, unit tests, a single suite) and run the full gate once at the end.

## While jobs run

- Never use the address a person's own preview or saves depend on. Test on other ports and temporary origins; a changed host or port is a different storage origin.
- Software rendering is not the target machine: use the GPU form of a browser gate there and keep both results; label frame times measured headless as indicative.
- Interim "agent stopped, waiting on its own background work" notices are not results.
- A read-only review is not a build lane and does not take the GPU. A revision may edit its own worktree; only its final gate waits on the lock, so it does not become a third simultaneous heavy job.
- A visual capture can time out, then crash on a missing position, then exit 0 while the frame log still says idle. Read that log before calling the effect captured. Confirm the preview port is closed after the lock is released; a listener can outlive the script's cleanup for a moment.

## After a job

- Stop every server you started and confirm with `ss -ltnp`. Never `pkill -f` or `pgrep -f` with a pattern that matches your own shell; find PIDs and kill them explicitly.
- Do not delete untracked files, extra worktrees or evidence you did not create; list them for the owner.
- Update the project's handoff with what ran, what passed, the exact resume command, and what is untested.

## Installing a command-line tool for delegation

Install approved tools under the workspace's tools directory, not globally; the CLI will not be on PATH, so record its full path in memory and the handoff. Check sign-in status before relying on it. A quota error can appear after a long silent start with an empty output file and no commits: read the log tail. When the tool is unavailable, swap to an available model per the delegation skill instead of waiting.

## Capture record

- **Comparison:** the user directed that this skill be updated; extension was chosen, with no duplication score recorded. The skill's existing references cover audio, device, printer and filming diagnostics; this reference adds multi-job machine etiquette learned during a long parallel build.
- **User feedback preserved (paraphrased):** keep servers from lingering; check memory before a gate; keep the owner's preview origin stable; keep handoffs current so work survives a session ending.
- **Observed results as examples, not current passes:** a shared lock and `free -h` discipline let two to three packages run for hours without memory thrash; software-rendered gates timed out on unmodified code while GPU gates passed.
- **Generalized categories:** lock-file path, ports, tool install location, memory figures.
- **Limits:** the thresholds (concurrent packages, memory cap) were tuned to one machine; re-derive `<max-concurrent-packages>` and `<memory-cap>` for yours.
- **Later extension:** the user directed this skill be extended with the same multi-job workflow. Against that slice the existing reference scored 0.75, 0.75, 0.75, 0.75, 0.5 = 72.5%, below 75%. Extension is by that explicit direction. Added: a review is not a GPU lane, and a capture log can say idle after a zero exit. Observed example, not a current pass: one preview stayed listening after the locked command returned, then was gone on the next check.

## Long agent and CLI jobs
- Wrap heavy gates and renders in `flock <lock-file>` so they never overlap; check `free -h` and swap first.
- Background agents and CLI sessions belong to the session that started them. Record the worktree, session id and resume command in the handoff; after an interruption verify state on disk (commits, uncommitted files, gate result) before relaunching.
- On a usage-limit stop, note the reset time and either wait or swap to an available model (see the full-stack-app-creation multi-package reference).
