# Capture provenance, comparison and resource disposition

## Routing decision

The user explicitly requested a separate skill named `instructional-video`. Comparison used the incoming instructional workflow as denominator, before adding these resources. Weights: outcome 25, invocation/input 15, essential procedure 35, reproduction resources 15, acceptance 10. Factors are documented judgments, not a similarity metric.

| Candidate | Factors in weight order | Score | Evidence and missing support | Decision |
|---|---|---|---|---|
| 3d-modeling | .75, .75, .5, .5, .75 | 62.5% | Entry procedure, code-video reference, install-guide reference, generic synthetic encoder and browser smoke cover CAD/media delivery. No packaged instructional timeline, mechanical insertion audit, semantic caption handling, resumed annotation contract or general assembly-film adapter. | Related; below 75%. Create requested focused skill. |
| full-stack-app-creation | .25, .25, .25, .25, .5 | 27.5% | Video-delivery section calls the shared generic media workflow and checks served playback. Its user journey is building apps; it lacks assembly instruction and motion sequencing resources. | Keep existing callers unchanged. |
| tinkering | .25, .5, .25, .25, .25 | 28.75% | Project reorientation, hardware evidence and first-layer/install-guide pointers support input investigation. Main scope is device investigation; no narrated instructional film pipeline. | Keep its hardware scope unchanged. |

Relevant callers inspected: the app-creation video's shared-workflow reference and modeling's assembly PDF/video routing. The new bundle has no runtime import/link dependency on those sibling skills. Their entrypoints and resource trees were not modified. The workspace starter path was absent; skill-add's bundled starter was used and fully replaced.

## Historical feedback and response

These are sanitized historical requests and observed outcomes, not new authorizations or claims of user acceptance.

| Feedback / observation | Implementation response | Historical verification | Remaining limit |
|---|---|---|---|
| User could not visualize how paired pieces mount or which way screws enter. | Identify counts, color-code parts, animate distinct joints with sizes/directions, load nuts before hiding pockets, add close-ups and a section view. | Delivered film decoded and played in a native browser; sampled images inspected. | No subsequent user confirmation of comprehension or actual assembly fit. |
| User requested “one shot only” and an MP4. | Continuous eased camera, no intermediate approval pause for filming unchanged CAD, direct MP4 delivery. | Every frame's camera/state evaluated; actual delivered stream and copy checked. | Does not authorize changing printable geometry or operating hardware. |
| Existing written insertion instruction crossed a solid slot floor. | Audit the path, acknowledge the erratum, show the hardware alternative as a conditional dry-fit trial. | CAD dimensions established the access conflict; animation distinguished head seat and insertion direction. | Physical alternative remained unverified; no universal screw choice captured. |
| Interrupted rendering left a truncated PNG and resuming lost early projected labels. | Atomic PNG publication, integrity checks, source fingerprint, full timeline/label reevaluation on resume. | The original incomplete frame was regenerated; this bundle's contracts are exercised separately. | Structural/CRC checks complement rather than replace visual review. |
| Word-count caption chunking separated a negation from its action. | Preserve complete sentence instructions and reject overflow. | New tests assert the negated instruction remains intact. | Approximate timing still requires visual/audio review. |
| Browser seek check sampled before the new frame painted; rate string formatting changed across media versions. | Wait for painted-video callbacks and compare rational rates. | Historical generic media harness passed after compatibility fixes. | New bundle validation is recorded externally; historical passes are not borrowed. |

## Resource inventory and disposition

| Originating resource category | Purpose / dependencies | Disposition and destination | Sanitization / provenance / reproduction |
|---|---|---|---|
| Narration/timeline Python, timing JSON, spoken WAV | Shared integer-frame/sample clock; local speech C library | Generalized into pipeline.py and core.py; synthetic timeline in assets/example.json. WAV regenerated. | Removed original narration, assembly names, product identifiers and absolute runtime paths. Speech runtime/voice data externally required. |
| Blender render and geometry adapter, print STLs, source CAD, part report | Exact part orientation, staging, screw geometry, camera and labels | Generic manifest renderer bundled; original geometry intentionally remains caller input. Synthetic plate/screw/nut generator bundled. | Original meshes, board dimensions, device names and bespoke screw allocation excluded. No claim of exact originating-assembly reproduction without those caller inputs. |
| Frame-by-frame pose/axis checks and camera track | Correct axes, final placement, continuous camera | Generalized alignment checks and complete state track in renderer; camera checks in verifier. | Synthetic positions are explicitly unrelated to the prior assembly. Path feasibility remains an instructed audit. |
| Encoder, caption layouts, section diagram | H.264/AAC, readable instruction, local fonts | Generic encoder and sentence/callout logic bundled. Section-design procedure retained in reference; task-specific diagram excluded. | Font discovery/CLI replaces machine font paths. Real section measurements and technical annotations belong in the caller's task. |
| Resume/repair scripts, recovery logs | Recover one incomplete frame and preserve label evidence | Replaced by atomic frames, fingerprints, full state reevaluation and recovery range. Behavioral tests bundled. | Failed source-run logs are summarized as lessons, not copied. Fresh replay logs remain external. |
| Media decoder/browser verifier and synthetic smoke library | Frame/audio checks, media HTTP ranges, CDP | Generalized verifier and self-contained browser helpers bundled. | Adapted from authored shared-workflow helpers; no dependency on the original worktree. Runtime browser path and port discovered or supplied. |
| Source MP4, chapter screenshots/contact sheets, scene Blend, decoded samples, delivery manifest | Original deliverable and its evidence | Not copied. Equivalent synthetic MP4/Blend/screenshots/reports are regenerated in an external retained smoke directory. | Avoids user-specific objects, metadata, screenshots and logs. Source plus tested recipe replaces generated binaries. |
| Previous PDF, project handoff, purchase notes | Part identity, actual hardware and discovered erratum | Keep as caller prerequisites for that exact product; general audit procedure captured. | No receipts, personal data, account/provider identifiers or local paths enter the bundle. |
| Fonts, eSpeak data, Blender, browser, Python environments and media libraries | External execution stack | requirements/constraints and runtime acquisition/discovery contract bundled; installed trees deliberately excluded. | Respect upstream licenses; nothing copied from installed binaries, fonts or voice assets. No silent installs. |
| User request and acceptance history | Why the instructional sequence matters | Curated sanitized quotes/paraphrases in this file. | Historical results labeled; no implied new physical/deployment permission. |

The scripts, synthetic config, tests and references are authored for this capture, with browser helpers adapted from the previously authored generic video smoke workflow. They contain no copied third-party fonts, speech libraries, model weights or CAD. Installed dependency licensing remains with those distributions. Fresh machine-specific paths, command outputs, screenshots and exact run identities are retained outside the shared skill.

Generalized categories: usernames/home paths, project/product/part names, CAD dimensions, specific purchased fastener assignments, GPU/device identities, Python/browser/executable locations, font/library paths, service/unit names, fixed ports and output destinations. Standard media/codec names, language codes, loopback protocol addresses and explicitly synthetic fixture names are interoperability/example constants, not originating environment identifiers.

## Capture validation summary (historical; rerun for future changes)

The captured bundle passed 19 behavioral tests and a fresh isolated end-to-end synthetic replay using a generated/imported STL, four narrated stages and a 255-frame MP4. The replay checked every frame/timestamp, audio duration/non-silence, four painted browser seeks, media ranges and native play/pause. Chapter images and browser output were visually inspected. Five additional replay checks covered identical recovery of an interrupted frame, preserved early labels, rejection of changed rendering code, rejection of changed material input and rejection of a corrupted camera-state sample.

The first adaptation stalled with repeated initialization/termination of the process-wide speech engine; retaining one initialized engine removed the stall in the tested runtime. A subprocess regression test now exercises multiple spoken chapters with a deadline. An initial camera check incorrectly normalized orbit translation by orthographic scale; the revised check uses camera-to-target distance so an arbitrary orbit radius does not itself cause a false discontinuity. These observations concern this implementation/runtime, not all speech engines or camera systems. Failed attempts, corrections, exact commands, versions and fresh artifacts are retained in external capture evidence. They are not runtime prerequisites for the shared skill.
