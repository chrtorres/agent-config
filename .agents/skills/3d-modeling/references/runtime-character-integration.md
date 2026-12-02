# Integrating an authored character GLB into a game

- Replace a file-size cap with runtime budgets (draw calls, triangles, texture memory, frame time, load time); size alone does not hurt play. State the new ceiling and the owner's approval.
- Record `scale` and similar facts in a metadata file the tests read, not literals in assertions.
- Inventory shipped clips against the plan before wiring (which exist, which stay procedural).
- A node a check expects visible (e.g. a mask) must default to the expected state; keep alternates behind toggles.
- Cloth anchors and named pivots added in Blender need matching engine changes before they show; list them with values.
- Skinned meshes: never clone one as a stand-in prop (it has no usable skin weights and collapses); build probes as plain meshes with their own material.
- Judge a redesign by looking at a matched side-by-side render, and report separately what the face/folds still fail.
