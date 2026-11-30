# Capture provenance and resource inventory

User feedback (paraphrase): keep the skill bundles uniform and retain meaningful runnable resources, tests, assets, references and reproduction evidence. Response: extend the explicitly selected skill; preserve existing resources, add synthetic objects and behavioral checks, document limits, and index the complete tree. Current machine-specific commands and outcomes are retained externally, not represented here as historical passes.

## Comparison before extension

Dimension order: outcome (25), inputs (15), procedure (35), resources (15), validation (10). Incoming work is resource completion of the named existing workflow, not creation of another workflow. Explicit user target direction governs this extension.

| Candidate | Factors | Score | Evidence and decision |
|---|---|---|---|
| verify-repository | 1, 1, 1, 0.5, 0.5 | 87.5% | Existing SKILL.md covers the same outcome, inputs and decisions; existing resources cover only part of reproduction and acceptance. Extend compatible target. |
| token-usage | 0, 0, 0.25, 0, 0 | 8.75% | Entrypoint describes a different outcome and input contract; only evidence interpretation overlaps. Preserve separately. |

## Resource disposition

| Resource | Disposition and provenance |
|---|---|
| scripts/ | Bundled authored Python helpers; Python 3.9+ standard library only; no installed dependency tree required. |
| tests/ | Bundled behavioral tests, using temporary directories and synthetic input. Run with unittest discovery. |
| assets/ | Bundled authored report template and explicitly synthetic serialized JSON object; no private user data. |
| references/ | Bundled domain/contract guidance and this resource/provenance inventory; generated SHA-256 bundle index checks identity. |
| Generated sample artifacts | Regenerate with the reproduction command below; fresh outputs belong outside the shared skill. |
| Private session logs, host identifiers, actual review logs | Excluded from portable bundle; user supplies session/repository inputs. Paths, IDs, timestamps, versions and repository identities generalized. |
| Vendor binaries, models, downloaded archives | Not required for bundled synthetic reproduction; real repository validation requires separately acquired, identified, licensed target artifacts. No binary functionality is claimed by fixture checks. |
| Compiled objects and dependency caches | Not needed by these standard-library helpers; JSON fixtures are the reusable data objects. No arbitrary binary or empty directory added for appearance. |

Existing resources were authored in the prior workflow and retained; additions are authored for this capture. Third-party code and assets are not redistributed. No new license grant is implied. Semantic review and privacy checks complement indexing. See reproduction.md for commands and limits.

## 2026-11-17 extension decision

Incoming workflow: verify a GPU kernel-module/firmware unlock repository against a user's GPU, without changing host configuration.

| Candidate | Outcome (25) | Inputs (15) | Procedure (35) | Resources (15) | Validation (10) | Total | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| verify-repository | 1 | 1 | 0.75 | 0.75 | 1 | 87.5% | Extend |

Evidence: the existing skill already requires exact revision capture, claim translation, isolated checkout, setup-side-effect inspection, artifact provenance, GPU environment discovery, separate compatibility/performance judgments, retained evidence, and pass/fail/blocked/not-tested outcomes. The incoming work adds the device-identity-versus-allowlist distinction, architecture-specific firmware/payload comparison, and pre-driver/initramfs safety boundaries. The shared skill already contained the needed source/build workflow and evidence template, so no new executable script, fixture, binary, or model asset was necessary.

Compatibility: compatible. The extension preserves verification-only authorization and does not authorize module loading, boot changes, initramfs regeneration, package installation, or firmware acquisition.

Feedback and response: the user's “2070 super ... don't trust it yet” request was generalized into a rule to trust live device identity and exact device IDs over labels, then compare those IDs with tested hardware and every implementation/payload layer. Observed result: the inspected host identified as RTX 2070/TU106 while the repository documented TU102 testing; the source built successfully but runtime execution was correctly left not tested.

Generalized values: usernames, absolute paths, repository names, PCI addresses, device UUIDs, timestamps, driver versions, kernel versions, and other host-specific identifiers remain task evidence only. No secrets, caches, Git metadata, downloaded firmware, or generated module objects were added to the skill.

## Batch verification extension

User direction (paraphrase): download the sources with passing review ratings and update the existing verification skill with relevant procedures. The explicit named target governs this compatible extension. Download authorization is recorded separately from installation/activation; conditional passing scopes accompany the selected revisions.

Factors follow the established outcome/input/procedure/resource/validation weights. These are coverage judgments against the pre-update skills, not measured text similarity.

| Inspected candidate | Factors | Score | Evidence and decision |
|---|---|---:|---|
| verify-repository | 1, 1, 0.75, 0.5, 1 | 83.75% | Same review deliverable, repository inputs, exact-revision/claim/test/evidence procedure and outcome classifications; existing artifact checker/tests only partially support bounded command capture and no batch-specific prerequisite guidance. Extend. |
| git-github-workflow | 0.25, 0.75, 0.25, 0, 0.25 | 28.75% | Source acquisition/revision/clean-state handoff overlaps, but it does not supply claim probes, benchmark interpretation or executable review fixtures. Keep Git authorization and publishing rules there. |
| smoke-test | 0.25, 0.25, 0.25, 0.25, 0.5 | 27.5% | Isolated synthetic artifacts and observable checks overlap; its actual procedure/resources target interactive 3D viewers, not heterogeneous repository verification. Preserve separately. |

Compatibility: existing verification-only callers and GPU guidance are preserved. Source handoff is conditional on a later explicit request, and does not grant tool activation, paid inference, account access or remote writes. Existing discovery links point to the canonical directory.

| Resource | Disposition, provenance and dependency closure |
|---|---|
| Command launchers and execution manifests | Generalized into authored `scripts/run_check.py`: Python 3.9+ standard library, explicit cwd/argv/evidence/timeout/environment/artifact inputs; separate logs and serializable result. No task-local imports or fixed runtime paths. |
| Meaningful runner checks | Authored `tests/test_run_check.py` uses temporary directories and synthetic Python children for stream capture, nonzero/missing-output/timeout outcomes, missing executables, environment isolation, retained attempts and stale-artifact rejection. Existing evidence-checker tests retained. |
| Batch decision and prerequisite lessons | Bundled in `references/batch-verification.md`; supported by observed runtime-floor, child PATH, metadata, shallow-history, missing-font, validator and numerical-boundary failures. Historical lessons are not new live passes. |
| Report and reproduction formats | Existing review template and reproduction instructions extended. JSON runtime results are generated from synthetic commands; no redundant static data object required. |
| Repository/model/browser-specific probes | Deliberately external task evidence; their behavior depends on separately supplied source revisions and runtime versions. Generic probe criteria captured, no claim of exact external reproduction by the synthetic fixture. |
| Third-party code, Git databases, weights, fonts, media, dependency trees and binaries | Excluded from shared bundle. Not needed for generic reproduction. Real evaluations acquire/identify licensed target inputs in scratch storage; do not redistribute project trees or caches into the skill. |
| Original source list, verdicts, downloaded checkouts, screenshots, hashes and logs | Retained as task-local evidence; no repository/account/host identifiers copied into the portable additions. The download manifest connects selected revisions to limited passing scopes. |

Feedback → response → verification: request to retain passing sources → clean downloads pinned to reviewed commits with conditional scopes → Git identity/clean-state and recorded tracked-file hashes checked in task evidence; source acquisition is distinct from end-to-end suitability. Request to capture procedures → compatible skill extension plus executable bounded runner → isolated unittest and fresh CLI fixture evidence; live host/service/game workflows remain separate prerequisites.

Generalized categories: repository/project/account names, URLs, commit IDs, paths, host/device/browser identities, runtime selection paths, output names and environment-specific settings. Only clearly synthetic fixture values remain literal. Scripts record future run-specific values in external evidence. No new third-party assets or dependency caches are bundled.
