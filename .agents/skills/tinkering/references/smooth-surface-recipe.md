# Smooth-surface recipe and adaptive layer height

Use this for any part with curved or gently sloped visible surfaces (figures, emblems, domes, rounded
props). It sits on top of the proven first layer ([first-layer-adhesion-recipe.md](first-layer-adhesion-recipe.md)):
the first layer and raft stay as they are, and only the layers above them change.

## What a known-smooth vendor sample does
Read from a vendor demo file that printed smooth on a base Ender-3-class printer, with
`scripts/vendor_gcode_profile.py` and a per-move analysis of its outer walls:
- **0.1 mm layers** on the whole part.
- **Outer wall printed last** (inside-out), at about half speed: median 25 mm/s, against 37 for inner walls and 50 for infill.
- **Dense outline mesh**: outer-wall moves have a median length of 0.43 mm and a median turn of 5° (p90 14°).
  A coarse mesh prints visible facets no matter what the layer height is.
- Retract 10 mm with a 0.3 mm Z-lift only when a travel crosses an outline; no coast, no wipe.
- Fan 100 % from layer 2; 15 s minimum layer time; 3 perimeters with 30 % outline overlap; stock acceleration (no M204/M205).

## Applying it with less print time: adaptive layers
A fixed 0.1 mm doubles the time of a 0.2 mm slice. Only the curved and sloped bands need it, so vary the height per band:
1. Export the print mesh fine enough to match the sample's outline mesh (segments of about 0.5 mm on visible curves).
2. Build a project file with a per-band height profile. The slicer CLI has no adaptive switch; the profile lives in a .3mf:
   ```
   python3 scripts/adaptive_layers.py profile part.stl --first <first_layer_height>    # preview: layers, share fine
   python3 scripts/adaptive_layers.py make-3mf part.stl part.3mf --slicer <prusa-slicer> --load <profile.ini> --center X,Y --first <first_layer_height>
   <prusa-slicer> --export-gcode --load <profile.ini> [--layer-gcode "G92 E0"] part.3mf -o part.gcode
   python3 scripts/adaptive_layers.py check part.gcode                                  # heights actually sliced
   ```
   Defaults: `--min 0.1` (the sample), `--max 0.2` (the proven running layer), `--cusp 0.05` (allowed step on a slope;
   about 45° and flatter gets 0.1), `--ramp 0.04` (heights blend over a few layers instead of jumping).
3. **Check the profile was used.** The slicer silently drops the whole profile if it does not end exactly at the object's
   top, and then slices at the fixed height. `check` must show heights between min and max, not only the fixed value.
4. **Check nothing else changed.** Diff the `; key = value` settings block of the adaptive G-code against a fixed-height
   slice of the same STL with the same profile: it must be identical. Then run `check_print_window.py`,
   `check_stringing.py`, and quote the new time (adaptive costs time on curved parts; the dome test went from 1 h 36 to 1 h 58).
5. For the outer-wall speed, wall order and fan above, put the changes in a named profile variant (for example `<profile>_smooth.ini`)
   and keep the proven profile untouched.

## When not to use it
Boxy, flat or hidden parts (brackets, tiles, calibration squares) gain nothing: their walls are vertical and their
tops horizontal, so the profile stays at the max height everywhere. Fit-critical holes and slots are unaffected by layer height,
but confirm any press fit on a coupon before trusting it on a variable-layer slice.
