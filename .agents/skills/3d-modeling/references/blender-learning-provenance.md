# Blender learning capture

The user supplied three short clips and asked to extend the three existing skills. The capture uses only reusable methods, with original synthetic models and no copied media.

| Clip | Observed | Retained |
| --- | --- | --- |
| Blender montage, about 20 s | 0–4 s base, bevel and sculpting before a taller module. 4–9 s shows rigged details, placement, character and a flat-shaded composition. 9–18 s shows the lit shot in motion. | Compare blockout, detail and light in a fixed camera. Work an animated repeated module before populating a scene. The fast edits give the order of operations. |
| Slicer relief demo, about 19 s | Select object, choose a texture, target part of the sleeve, adjust size, optionally import a map, and bake. The finished clip shows a patterned cylinder. | Protected surface mask, physical displacement settings, matched control and geometry/toolpath verification. Maker instructions were checked against the slicer project's feature documentation. |
| Clip with a terminal-themed filename, about 18 s | 4–8 s selects the rim; 8–13 s insets and exposes individual quad caps, then shows Individual Origins; 14–18 s extrudes radial teeth. | Check the visible operation before classifying by filename. Batch-select the topology, inset each face, then extrude along its own normal. Cross-check exact controls against Blender's documented commands. |

## Compare and route

Factors use the outcome, scope, procedure, resources and validation order from [skill-add](../../skill-add/references/skill-comparison.md). The denominator is the applicable workflow for each intended skill.

| Destination | Existing coverage | Factors | Score | Decision |
| --- | --- | --- | --- | --- |
| 3d-modeling | Parametric modeling, mesh validation, studio and versioned interactive review. The batch edit and masked relief procedures and fixtures are new. | 1, 1, .75, .50, .75 | 81.25% | Extend because it owns the geometry and baked artifact. |
| full-stack-app-creation | Browser journeys, source-linked versioned GLBs, same-view comparisons, rendered control tests. The repeatable detail inputs and exact geometry-versus-material comparison are new. | 1, .75, .75, .75, .75 | 81.25% | Extend the browser review path with a cross-link and app behavior contract. |
| tinkering | Printer-side checks, material profiling and test coupons. The selective slicer bake and pre-bake/baked mesh comparison are new. | .75, .75, .50, .50, .75 | 62.50% | Extend by explicit user direction, keeping the existing printer authorization scope. |

## Resource disposition

- Bundled the parameterized BMesh generator, synthetic relief generator and reimport checks in 3d-modeling. Both dependent skills reuse these resources by relative link.
- Regenerate Blender scenes, GLBs, review metadata and the two synthetic STLs from the source. Review with the existing versioned browser package.
- Blender with glTF and STL support is a prerequisite. Running the slicer steps requires a build that offers the geometry-baking feature. Physical results depend on the selected printer, profile, material and a separately authorized test.
- Original MP4s, stills, transcripts, logos, reference art, external model weights and machine-specific evidence stay outside the shared skills. Shared instructions generalize workspace paths, tool-discovery locations, printer/material settings and review ports.
- Verification checks are scoped to generated geometry and browser delivery. The clip's own bake and print are observations from the source media.
