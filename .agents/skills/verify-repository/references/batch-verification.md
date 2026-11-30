# Batch verification and reviewed-source handoff

Read this when reviewing a source list, agent/plugin collection, model prototype or rendering toolkit. Apply the checks relevant to the actual claim; do not turn every project into a service deployment or model benchmark.

## Inputs and provenance

- Parse one URL per line, trimming whitespace and optional trailing commas; ignore blank lines. Reject ambiguous entries rather than guessing a project. Resolve destination-name collisions before cloning. Preserve the original input and per-repository outcome so one failed download does not erase other evidence.
- Discover local instructions, intended platform and available runtimes. A related server document does not establish that the current workstation is that server. State the chosen environment when the user has not supplied a narrower target.
- Select exact revisions and retain source identity. Record clone URL, commit, checkout state and tracked-file hashes. Look up releases separately: latest release metadata is not proof that default-branch source equals that release. Record asset URLs/digests and whether any asset was actually selected/downloaded. No release binary means no binary checksum comparison, not a checksum pass.
- Read each repository's instructions before executing its code. An inspection of a marketplace covers the local catalog and inspected folders, not every remote source it references. Distinguish Git sources, subdirectory sources and host-command sources before checking pins.

## Isolated, comparable execution

Inspect test launchers, fixtures and subprocesses for real account access, notifications, updates, package installation, browser/session import and paid requests. An isolated venv is dependency separation, not an OS sandbox. Removing environment tokens does not prevent a CLI from reading credentials on disk. Keep live tests opt-in and use synthetic state or application-specific data-directory overrides where supported.

Discover a compatible interpreter by actually invoking it; a PATH shim may exist without selecting an installed runtime. Use per-project dependencies where requirements differ, and complete dependency preparation before starting dependent tests. Do not mutate an environment while its tests are running. Retain exact versions and dependency manifests.

When an upstream test fails, inspect the failure before judging the product:

| Observation | Meaning and next check |
|---|---|
| Launcher returns zero after disabling hooks below a runtime floor | A disabled feature is not a functional pass; retain the diagnostic and test a compatible isolated runtime. |
| Parent uses a newer interpreter but fake child uses an older `python` from PATH | Record child resolution and prepend the isolated runtime's bin directory for a separate rerun. |
| Source-only invocation takes a migration path because installation metadata is missing | Inspect that branch; a no-dependency editable install into the review environment may supply the documented prerequisite. Do not run a host migration to make the test pass. |
| Shallow checkout lacks a historical Git object used by a regression fixture | Identify and fetch that exact object into the scratch repository, inspect extraction paths, and keep evaluated HEAD fixed. |
| Rendering page fails on missing assets | Inspect its documented acquisition step and licenses, acquire required assets in scratch storage, then rerun the same case. Do not silently replace fonts or models. |
| Native validator emits many failures because its host executable is missing | The affected checks are blocked; valid JSON alone is only a structural pass. |
| Low-level attention tests pass an unsliced position table but the model slices it | Separate stale test/API expectations from real top-level behavior. Verify both with an independent representative input. |

Resolve declared dependency pins before testing. Prefer a separate dependency environment per repository unless a shared environment is demonstrably compatible, and complete dependency installation before starting dependent tests. Parallelize only independent acquisition/checks; concurrent installation and testing can turn setup races into apparent regressions.

Preserve original logs and corrected attempts under separate evidence names. State exactly which prerequisite changed and whether the tested source changed. Passing after a correction does not retroactively turn the initial run into a pass. Unexpected failure is a reason to investigate, not permission to alter the algorithm until the suite passes.

## Meaningful claim checks

- **Prompt skills:** packaging and helper tests do not establish design quality, cost reduction or fewer bugs. Reproducing those claims needs equivalent tasks, hosts/models, independent acceptance criteria and measured outcomes. Distinguish the author's benchmark from a local replication.
- **Agent memory/learning:** synthetic storage, full-text search and lifecycle tests do not prove capture, compression, semantic retrieval or context injection across sessions. Identify provider/data flows and automatic skill placement/ownership before a later integration trial. Preserve the user's central skill tree and discovery-link convention.
- **Internet adapters:** mocked API tests are not live connectivity. A public, unauthenticated read can establish one channel if authorized; it does not establish logged-in sites, quotas or all-platform coverage. Do not import browser sessions merely to complete an evaluation.
- **Research models:** random initialized models generating token IDs do not establish language quality, trained weights or equivalence to proprietary systems. Tiny forward/backward, finite-value, cache-versus-full and generation-shape probes distinguish implementation from marketing. Test numerical invariants at boundary parameter values: mathematically strict bounds can saturate to their endpoints in finite precision.
- **Rendering/media:** count actual styles separately from templates; verify output dimensions, distinct timestamps and actual content. A deliberately blank opening frame need not be an error. Check later frames and visually inspect a representative output. Record software versus hardware rendering. Stills do not establish a voiced/muxed film or throughput.
- **Game/modding tools:** synthetic engine signatures and asset round trips do not establish an installed game's behavior, Windows automation, paid generation or universal compatibility. Those require a separately scoped trial against a selected owned game/build.

## Results and subsequent downloads

Give each material claim an outcome and evidence scope. A project may have a passing storage subset, blocked native validation and untested full workflow. Keep a separate summary/selection decision and its reason; do not choose repositories by finding the word `pass` anywhere in a verdict or by counting utility tests. An explicit user choice governs which conditional results to include. Retain those conditions alongside the selected source.

A later request to download accepted repositories authorizes local source acquisition. Preserve the original review checkouts/logs, select the recorded commits, and use clean destination checkouts with their intended upstream remotes. Verify HEAD, clean tracked state and source hashes. If upstream advanced, fetching a newer HEAD does not extend the older test result to it. Existing destinations are user-owned: inspect them and preserve changes rather than replacing them.

Keep a download manifest with selected URL/revision, local path, reviewed scope, clone/fetch outcomes and excluded projects. Detached reviewed commits are appropriate for evidence-preserving downloads; describe that state. Do not copy review venvs, caches or generated assets into the clean source handoff. Downloading is distinct from registering plugins, enabling hooks, installing dependencies, logging in, modifying games or pushing upstream; follow the user's actual authorized scope for each.

## Portable command capture

After inspecting a command, use `scripts/run_check.py` for a bounded execution with separate stdout/stderr and a JSON result. It accepts an explicit cwd, timeout, new evidence directory, nonsecret environment overrides and expected fresh artifacts. Existing evidence directories/artifacts are rejected to prevent stale-output passes and overwritten attempts. It strips inherited variables except a small platform/runtime allowlist and records that effective environment. Do not put credentials in arguments or overrides: these values are retained verbatim. It is not a sandbox, service mock, secret scanner or semantic validator.

Missing executables are classified blocked; nonzero exits, timeouts and missing requested outputs fail. Output presence plus exit zero only establishes those checks. A human/claim-specific assertion must establish meaning. POSIX timeouts kill the process group; Windows cleanup only guarantees terminating the launched process, so use appropriate external containment for commands that spawn children there. Independently detached workers may also escape a POSIX group; do not use this helper alone for such launchers.
