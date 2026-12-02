# Integrating an authored character GLB into a game

- Replace a file-size cap with runtime budgets (draw calls, triangles, texture memory, frame time, load time); size alone does not hurt play. State the new ceiling and the owner's approval.
- Record `scale` and similar facts in a metadata file the tests read, not literals in assertions.
- Treat metadata as the runtime contract and independently verify it against the approved requirement or measured asset. An assertion that only compares two values derived from the same metadata cannot establish the requested scale or fit.
- Inventory shipped clips against the plan before wiring (which exist, which stay procedural).
- A node a check expects visible (e.g. a mask) must default to the expected state; keep alternates behind toggles.
- Cloth anchors and named pivots added in Blender need matching engine changes before they show; list them with values.
- Skinned meshes: never clone one as a stand-in prop (it has no usable skin weights and collapses); build probes as plain meshes with their own material.
- Judge a redesign by looking at a matched side-by-side render, and report separately what the face/folds still fail.

## Prove the reported visual defect is fixed

- Convert owner feedback into an observable target and preserve the baseline image. For a detached hat or other worn attachment, compare the baseline and revised exact runtime asset from the same side view, with comparable camera, pose and lighting. Inspect the contact region for an air gap and unintended penetration. Zero transform drift can establish attachment stability but cannot prove the authored fit is correct.
- For lower-body combat or movement, frame the entire body, including head and feet, at character scale. Capture representative wind-up, contact and recovery poses; inspect hips, both legs, both feet and relevant cloth. A cropped torso view cannot establish lower-body motion. Record which frames were actually opened and their phase; use [animated figure review](animated-figure-review.md) for traveling motion.
- Keep numeric checks and the owner's visual acceptance separate. Preserve the matched stills, exact asset identity, pose code or clip and remaining defects in the version evidence.

## References during exploration and assets at delivery

Existing work may inform a concept before the project moves to its own authored model or motion. Record which inputs are exploratory references and which assets are allowed to ship. An original-deliverable requirement does not by itself prohibit using references during development; any stricter project instruction still applies.

Before handing off a project requiring original delivered assets, inventory the exported GLB's geometry, textures and clips plus related runtime files. Replace or remove concept assets that do not meet that requirement, retain provenance and rebuild evidence, and verify the exact exports used by the consumer. Do not treat a changed filename, missing licence label or visual difference alone as proof of original authorship. Projects permitting licensed assets keep their own sourcing rules. See the shared [concept and delivery procedure](../../full-stack-app-creation/references/multi-package-integration-gates.md#concept-references-and-delivered-assets).

## Approved extension record

This extends the existing integration workflow with matched-view attachment acceptance, full-body motion framing, independent checks of metadata, and the user's distinction between concept references and final authored assets. Project paths, model names, ports, budgets and package identifiers are generalized. The procedure does not assert a new model approval or legal determination.
