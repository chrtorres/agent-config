# Surface cleanup, column rebuild and hard muscle lines

Use this procedure when a character or other organic mesh needs to look clean under directional light: smooth surfaces, no cracks or shells, symmetric forms, and crisp definition lines (for example "clean, smooth lines, hard lines on muscle definition"). It extends a versioned revision. It does not replace the review gate: the result stays unapproved until the user has looked at it.

The operators are in [scripts/surface_ops.py](../scripts/surface_ops.py) and run inside Blender. [scripts/surface_cleanup_demo.py](../scripts/surface_cleanup_demo.py) builds a synthetic figure with every defect below, repairs it and checks the result. For memory, GPU and long-running build rules see [blender-gpu-and-memory.md](blender-gpu-and-memory.md). The capture record is [surface-cleanup-provenance.md](surface-cleanup-provenance.md).

## 1. Look before you change anything

A graphics pass (studio lights, physical skin) exposes defects that flat lighting hid. Find them before smoothing:

1. Render Workbench clay views of each region (head, neck, torso, limbs) with [render_clay_views.py](../scripts/render_clay_views.py). Cavity shading exaggerates ridges and cracks, and each render takes seconds. Label views by the model's side: `left` means the model's +x side.
2. Measure widths with rays, never with vertex slices: [measure_sections.py](../scripts/measure_sections.py) or `surface_ops.section_extents`. A sparse or collapsed side may have no vertex near a given height. A vertex slice then reports the wrong width or misses that the column is off-centre. Compare left against −right; a centred form gives left ≈ −right.
3. Count open edges and check whether each boundary vertex has a partner (`surface_ops.boundary_gap_report`). If every boundary vertex is paired, the open edges are duplicated seams. Unpaired vertices are real holes or rims and must stay open.
4. Check that each mask covers what its name says. Print mask weights on a few vertices known to be in the defect. In the originating run, an "ears" mask covered the whole temple, which silently blocked the cap fix on one side for two builds.

## 2. Repair in this order

Compute each offset once from the Basis and add the same offset to every shape key, so morphs keep working. Apply operators inside one loop over the keys. Never reuse a loop variable's name for a precomputed offset. In the originating run, a later mask named `neck` overwrote the neck offset after the first key, so the rebuild reached the Basis but not the displayed morph, and the change was invisible in renders.

1. **Weld duplicated seams** (`weld_seams`) before any smoothing. Smoothing moves each copy of a duplicated edge on its own and opens dark cracks.
2. **Lower a raised shell** (`cap_step_offsets`), for example the cap left after removing hair. Around a centre inside the dome, read each azimuth sector's outer radius against elevation. A jump much larger than that sector's typical change is the shell edge, and everything above it is lowered by the jump. Read the ridge from the whole outline (`weight`), but apply the drop only to scalp and forehead (`apply`). Set `max_step` so ears and brows, which are larger jumps, are ignored. Limit `el_range` to the band where the edge sits, which keeps the nose out of the read.
3. **Rebuild a collapsed column** (`column_oval_offsets`) when one side of a neck, wrist or similar form has fallen in. Each height slice is placed on a centred ellipse of the chosen half-width at the measured depth. Fade the weight into the shoulders and jaw over 2–4 cm, and exclude the chin and face in front. Then even out the stretched side: a few rounds of `relax` followed by re-applying the offsets. A reasonable adult neck is about 9–11 cm wide; record the width you chose.
4. **Symmetrise and smooth.** Use normal-only Taubin smoothing (`smooth_normal`), which removes bumps without shrinking limbs. Pull each side halfway toward the other along the normal. Keep tight features (eyes, lips, fingers, nipples) out of every mask.
5. **Remove narrow creases and folds**: find them by dihedral angle (`crease_degrees`), fair them harder, then relax any edge folded past 100°.

Do not chase the last faint line by widening masks. In the originating run, lowering the angle threshold around the cap zone flattened the eyes and brows, and mirroring one temple onto the other produced a spike. Both were backed out, and the residual line was reported as a known limit.

## 3. Cut hard muscle lines

`groove_offsets` cuts a narrow V with a slight rise on each side. The rise is what makes a line read as a hard edge between two muscle groups, not a soft dent. Define each line once for one side and mirror it:

- *view lines*: (x, z) points snapped onto the skin by a ray from the front or back (linea alba, ab rows, spine, shoulder blade);
- *limb lines*: (t, angle) points along a bone segment from its start joint to its end joint. The angle runs around the limb axis, with 0 at the front and 90 at the outer side.

Pass guide points through `smooth_polyline` (Catmull-Rom), snap them back onto the surface and `densify` them. Taper the ends so lines start and stop cleanly. **Lines in one region must not cross**: check each pair along its length. Crossed thigh lines read as scratches. Run the sartorius from the outer hip to the inner knee, and start the quad and teardrop lines on either side of it.

Use the lines twice:

- **crisp** on a level-2 subdivided copy, baked to a normal map with `use_selected_to_active` (cage extrusion about 4 mm, max ray distance about 12 mm). Set the subdivision modifier's `quality = 1`; see the memory guide.
- **wide and shallow** in the runtime mesh (about 2.2× the width, 0.6× the depth), so the silhouette carries the line at a distance.

Mask the lines off the face, hands and feet. Fine parts there do not bake cleanly.

## 4. Review and hand off

- Render clay close-ups of each region from the runtime normal map, so the lines shown are the ones that ship. Inspect them before reporting.
- Use the [studio graphics viewer](../assets/studio-graphics-viewer/) for the browser review. It offers a skin/clay switch, normal detail on and off, a light-angle slider, clips and a morph slider. Check it with [check_studio_viewer.mjs](../scripts/check_studio_viewer.mjs).
- Put a before-and-after sheet beside the previous version, and record the measured repair numbers in the build report: seams merged, open edges left, ridge sectors and maximum drop, column widths before and after, fold count and line count.
- List what is still visible as known limits. Do not call the version approved.

## Acceptance (synthetic demo)

`surface_cleanup_demo.py` must report every check true. Run it from an isolated copy:

```bash
python3 <skill-dir>/scripts/run_capped.py --memory 4G --wait --workdir <out> --log <out>/demo.log -- \
  blender -b --python-exit-code 1 --python <skill-dir>/scripts/surface_cleanup_demo.py -- <out>
```

Checks: all seams duplicated (none real); no open edges after the weld; the 12 mm cap ridge cut by at least 70 %; the collapsed neck centred within 3 mm and its half-width within 4 mm of the target; the groove about 1.8 mm deep at its centre and zero on the far side. In the capture run, the ridge went from 12.0 to 3.3 mm and the neck from a −0.3/−5.3 cm lopsided slice to ±4.5 cm.
