# Blockout, repeated surface features and baked relief

Use the render camera while blocking out the scene. Get the large silhouette, spacing, ground line and a human-scale reference readable. Keep a flat-shaded camera frame before adding bevels, sculpting, surface maps or animation. Once the large shapes read, build the detail on a copy, then compare the same camera before and after the lighting and material pass.

For moving assemblies, retain separately named modules at each pivot. When many instances share a repeated motif, author and test one element at its true size before placing and animating copies. Stagger the placements and start times as the composition requires. Verify clearance and framing at the beginning, middle and end of the real shot. A montage can establish this order of work while leaving individual tools, timings and material settings unspecified.

## Batch-edit a repeated rim

1. Apply object scale and check that the rim is an uninterrupted ring of side quads. In face selection mode, seed a sequence with adjacent faces and extend it with **Select Next Active** (default **Shift Ctrl Numpad Plus**). Use the menu or search where the keymap differs. Rotate the view and verify the selected ring before using it in an operation.
2. Run **Inset Faces** with **Individual** enabled. Use a thickness that leaves room between neighbouring insets.
3. Run **Extrude Individual Faces** so every cap moves along its own normal. Use **Individual Origins** when individually scaling selected caps. The pivot setting and extrusion mode are independent.
4. Inspect where the ring closes, check the inset and extrusion measurements, and check for loose vertices, open edges and overlapping corners. Inspect the exact runtime export if the piece is destined for an app. [Blender selection manual](https://docs.blender.org/manual/en/latest/modeling/meshes/selecting/introduction.html) · [Inset Faces](https://docs.blender.org/manual/en/latest/modeling/meshes/editing/face/inset_faces.html) · [Extrude Individual Faces](https://docs.blender.org/manual/en/latest/modeling/meshes/editing/face/extrude_individual_faces.html)

## Put relief on a printable surface

An image or normal map can do the job for browser-only appearance. For texture that can be felt on a physical print, use actual displaced geometry. Keep a smooth source and work on a revision. Mask fitting surfaces and protect rim bands, threads, seats, bores and mating faces. Decide physical tile size and relief height before increasing mesh density. Follow the [slicer displacement workflow](../../tinkering/references/slicer-texture-displacement.md) for bake and slice checks.

## Reproduce with synthetic models

The fixture uses BMesh to generate a rim with individually inset and extruded caps. Its second mode generates two hollow sleeves with the same bore, height and rim dimensions. One has actual brick-like relief on its outer band. Its geometry gives a control for checking the difference between smooth and textured surfaces.

```sh
blender -b --factory-startup --python-exit-code 1 --python <skill-dir>/scripts/create_surface_detail_fixture.py -- --kind rim --output <rim-folder>
blender -b --factory-startup --python-exit-code 1 --python <skill-dir>/scripts/create_surface_detail_fixture.py -- --kind relief --coupon-stls --output <relief-folder>
blender -b --factory-startup --python-exit-code 1 --python <skill-dir>/tests/check_surface_detail_fixture.py -- <rim-folder> <relief-folder>
```

Both produce an authored Blender scene, a GLB and review metadata. The optional STLs are the two synthetic sleeves in millimetres, for comparing toolpaths. Use [interactive review preparation](interactive-viewer.md) with either GLB. The fixture checks separated rim caps, winding and manifold edges after reimport, the protected rim and interior, and measured relief depth. It does not reproduce the reference footage's scene or assert physical printer performance. [Capture provenance](blender-learning-provenance.md)
