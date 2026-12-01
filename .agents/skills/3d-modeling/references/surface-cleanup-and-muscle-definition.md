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

Do not chase the last faint line by widening masks or lowering the crease threshold near the features. In the originating run, that flattened the eyes and brows. When one side is clean and the other is not, copy the clean side instead (section 2a).

## 2a. Copy a clean side, unfold seam rings, restore widths

Use this pass for leftovers that survive section 2 on one side only. Examples are a temple line where a shell edge sat, a diagonal crease along the edge of a stitched face patch, ripples on a rebuilt column, and notches where a rebuilt column meets the next patch. Run it as a separate stage after the main cleanup. Then you can cache the stage-1 mesh and iterate on this pass alone (see "Fast preview loop" below).

1. **Mirror from the clean side** (`mirror_offsets`). Each vertex on the damaged side moves along a heavily blurred normal to the outermost X-mirrored surface within `reach`. Three details make the difference between removing a ridge and adding a spike, which happened with a first attempt that used raw normals and plain closest-point snapping:
   - Use **blurred normals**. The ridge's own normals are tilted and steer the ray off course.
   - Keep the **offset blur light**, 1–2 rounds and fewer rings than the ridge is wide. A smooth offset added to a kinked surface leaves the kink.
   - Fill misses and **wrong-facing hits** from neighbours, weighted by validity, never with zero.

   Fade the weight to zero at the midline and exclude the eyes (a sphere of about 1.5–2.5 eye radii), the nose, the mouth and the ears. Report rays and hits; expect over 95 % hits.
2. **Fair what is left** on both sides: crease detection at a lower threshold (about 8–20°) with MLS projection and normal-only smoothing, limited to the head and neck and still excluding the features.
3. **Unfold sparse seam rings** (`unfold` with `limit` about 40°, `protect` = 1 outside the ring). A ring of long edges where a rebuilt column meets the next patch can hold slivers folded past 100°. They show as short notches, and normal-only smoothing cannot fix them. In the capture run the ring peaked at 112° and fell to 28°.
4. **Restore widths** (`restore_column_width`). Mirroring, relaxing and unfolding each narrow a column by a few millimetres. Measure the widths with `widest_sections` before the pass and scale back to them afterwards. Scan several y planes, because a neck leans forward, so one plane under-reads it. Clamp each pass (about 6 %), average the ratio over neighbouring heights so no step appears, and run several passes, because a blurred weight under-applies each one. Finish with a short normal-only smooth over the column.
5. **Count folds on the finished surface.** A fold count taken partway through the pipeline can be much higher than what ships. In the capture run it was 649 mid-pipeline and 29 on the finished surface. Report the final count for each shape key, plus edges over 100°.

## 2b. Reshape one feature on request

When the user asks for a feature change, such as "give a little more chin", use `feature_push_offsets`:
- Push along a fixed direction (a chin goes forward and slightly down).
- Ramp in from below and fade out before the next feature. For a chin, the push should be zero at the lower lip.
- Use a flat-topped falloff across x (`flatness=4`). A Gaussian (`flatness=2`) gives a pointed chin from the front. That happened in the capture run and was corrected.
- Gate the push to the front surface, so the throat stays put.

Measure the starting gap first. In the capture run, the chin sat 16 mm behind the lower lip and was pushed 6 mm forward and 2.5 mm down. Add the same offset to every shape key. Check the result from the front as well as in profile, and ask the user to judge the size.

## 2c. Reshape a soft form's profile: shelf, fold, cleft and midline keel

Use these when a rounded form (a calf, a shoulder or a chest) reads as "a ball stuck on", lacks a defined fold, or carries a narrow line down its midline. All four work on a surface seen along one axis (`facing=+1` for a back surface, `-1` for a front surface). As with every edit here, compute the offsets on each shape key's own coordinates.

1. **Measure the profile first.** Sample `view_heightfield` on an (x, z) grid and read each column's slope. The shelf is the steepest part between the form's peak and the surface above it. In the capture run it was 50–55° at 6–12 cm off the midline. Also measure the mesh's median edge length in the region: it sets the smallest geometric feature that will shade cleanly (13 mm in the capture run).
2. **Blend the top shelf** with `shelf_blend_offsets`. In each column, a cubic Hermite runs from the peak (slope 0) to `z_top` (with the slope measured there), and the surface is filled toward it by `strength`. It only fills, never cuts. Fade the outer columns so the sides keep their shape, then run a short normal-only smooth over the filled band. Strength 0.6 took the steepest slope from 53.5° to 47.6° and read as one curve in side clay. Ask the user before going further, because filling adds volume.
3. **Find the fold, then cut it.** `underside_end_heights` walks down each column from the peak and returns the height where the underside's steep slope flattens onto the surface below. Put the crease there. The first attempt in the capture run placed it 3–4 cm higher, partway up the underside, and it shaded as jagged wedges. `crease_line_offsets` cuts a crease along the normal with a rounded lip above it and leaves the surface below untouched. Keep its width at or above the edge length (12 mm on a 13 mm mesh). The crisp edge comes from a groove line along the same path, baked from the subdivided copy (section 3).
4. **Deepen a cleft** with `midline_channel_offsets`: a flat-bottomed push into the form, full over one height range and fading to zero at both ends. Extend the top end a little to lengthen it, and add a midline groove line for the crisp edge.
5. **Remove a midline keel** with `midline_keel_offsets` on a round form such as a forehead. It fits the curve just off the midline and lowers the narrow band onto it, with `lower_only=True`. A fit that could also raise points put a bump on a flatter crown. Run one pass only: a second fit reads the blended band back in and drifts.

Preview each step with the fast loop below at the shipped key, using the close-up shots: side, back close, three-quarter, and a low view under the fold. Report the slope before and after, the maximum fill, the cleft and crease depths, and the fold and edge counts. The synthetic check is `scripts/profile_reshape_demo.py` (11 checks).

## Fast preview loop

Split the cleanup into `stage1` (the accepted surface) and `refine` (the new fixes). Run stage 1 once and save the result as a `.blend`. After that, each preview loads the cache, runs only `refine`, prints the folds and column widths, and renders Workbench clay views (left, right, front, nape, neck-to-shoulder). That takes about 40 seconds, against about 2.5 minutes for the full cleanup. Run the full build only after the clay views pass. If the preview adds a subdivision modifier for smoother clay, set its `quality = 1` as well. At the default quality, even level 1 on a body mesh was killed by the memory watchdog under a 9 GB cap. With quality 1 the same preview peaked under 0.5 GB.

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
- Use the [studio graphics viewer](../assets/studio-graphics-viewer/) for the browser review. It offers a skin/clay switch, normal detail on and off, a light-angle slider, clips and a morph slider. Check it with [check_studio_viewer.mjs](../scripts/check_studio_viewer.mjs). To test the viewer itself, build the synthetic model with [create_studio_review_fixture.py](../scripts/create_studio_review_fixture.py) and pass [expect.fixture.json](../assets/studio-graphics-viewer/expect.fixture.json); all 38 checks should pass.
- Put a before-and-after sheet beside the previous version, and record the measured repair numbers in the build report: seams merged, open edges left, ridge sectors and maximum drop, column widths before and after, fold count and line count.
- List what is still visible as known limits. Do not call the version approved.

## Acceptance (synthetic demo)

`surface_cleanup_demo.py` must report every check true. Run it from an isolated copy:

```bash
python3 <skill-dir>/scripts/run_capped.py --memory 4G --wait --workdir <out> --log <out>/demo.log -- \
  blender -b --python-exit-code 1 --python <skill-dir>/scripts/surface_cleanup_demo.py -- <out>
```

Checks: all seams duplicated (none real); no open edges after the weld; the 12 mm cap ridge cut by at least 70 %; the collapsed neck centred within 3 mm and its half-width within 4 mm of the target; the groove about 1.8 mm deep at its centre and zero on the far side; a one-sided 3.5 mm head ridge cut by at least 70 % by mirroring, with at least 95 % of rays hitting; a relaxed (narrowed) column restored to within 1.5 mm of its width; a feature push at its full amount at the centre and zero behind it and below its ramp. The added checks went from 3.8 to 0.81 mm (ridge), from 77–79 back to 89.8–90.5 mm (column, target 90) and to exactly 6.0 mm (push). In the capture run, the ridge went from 12.0 to 3.3 mm and the neck from a −0.3/−5.3 cm lopsided slice to ±4.5 cm.
