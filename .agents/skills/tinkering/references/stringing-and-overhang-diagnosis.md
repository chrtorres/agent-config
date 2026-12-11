# Stringing vs. overhang: diagnosis, travel settings and the SD hand-off

Use this when a print comes back with strings, hairs or a tangle. Also use it before any new print
pack goes onto the SD card.

## 1. Tell the two failures apart

| What the photo shows | Cause | Fix |
| --- | --- | --- |
| A tangle inside or under a feature that hangs over air (lip, roof, floating tab), with that feature missing or droopy | **overhang**: plastic was laid into air | change the **print pose** (3d-modeling `scripts/choose_print_pose.py` and `references/print-pose-and-part-styles.md`); retraction cannot fix this |
| Fine hairs spanning a gap between walls that otherwise printed fully | **travel strings**: a hot nozzle hopped over air | travel settings below, then re-check |

Check with numbers before you reprint:

```sh
<python> <3d-modeling>/scripts/choose_print_pose.py part.stl            # overhang in each pose
<python> scripts/check_stringing.py old.gcode new.gcode [--max-air-mm N] # air travel + retraction
```

`check_stringing.py` rebuilds each layer's printed area from its own extrusion moves. It then
measures how much of each travel passes over air and whether a retraction came first. It exits 1
on any unretracted crossing. Compare old and new files side by side; a single absolute number
means little on its own. The pose fix can **raise** air travel, because a channel standing on its
back wall hops its groove once per layer. That is fine when every hop is retracted. Laying a lip
into air is never fine.

Known limit: the tool fills the printed area from extrusion lines, so sparse infill gaps inside a
part can count as small amounts of "air". Compare relative numbers on the same part, and never
check a part against a fixed threshold you chose elsewhere.

## 2. Anti-string travel settings (slicer deltas)

Apply these on top of the **proven first-layer recipe**. Leave the first layer itself unchanged
(see [first-layer-adhesion-recipe.md](first-layer-adhesion-recipe.md)). They are deltas, so take
the absolute values from the printer's own proven profile.

| Setting (PrusaSlicer name) | Change | Why |
| --- | --- | --- |
| `avoid_crossing_perimeters` | on | the vendor demo routes travel inside the part; this habit was written down earlier but never switched on |
| `wipe` + `retract_before_wipe` | on, ~70 % | wipes the ooze onto the last wall before a hop |
| `retract_layer_change` | on | the return trip on a new layer crosses the same gap. The checker catches this |
| `retract_before_travel` | lower (≈1 mm) | retract even on short hops across narrow grooves |
| `retract_length` | about +1 mm over the current Bowden value, at a slightly lower speed | less ooze per hop. Watch for grinding |
| nozzle temperature | about 5 °C below the strength setting | less ooze, while staying above the adhesion recipe |
| part fan | a little higher than the strength setting | faster freeze of any thread |
| layer height on visible walls | the profile's fine height (e.g. 0.2 rather than 0.28) | smoother walls, at the cost of time |

Write these into a **named profile variant** (for example `<profile>_clean.ini`) and point the
slicing script at it, so the lesson lives in the toolpath and not only in notes. Raising
temperature for strength and lowering it for strings pull in opposite directions. Record which way
each part needs and flex-test the coupon.

## 3. Supports

Orient first, and add supports only where an overhang remains. Tree/organic supports exist only in
newer slicer builds; check `--help-fff` for the `support_material_style` values. Another installed
slicer may have them when the default one does not. Never put supports in sliding grooves or
mating faces.

## 4. SD card hand-off when the card mounts read-only

A card that was pulled without ejecting can mount **read-only**. Look in the kernel log for
`FAT-fs ... Volume was not properly unmounted` / `corrupted directory` / `set read-only`. Copies
then fail with "Read-only file system".

1. `findmnt -no OPTIONS <partition>` shows `ro`; `journalctl -k | grep FAT-fs` gives the reason.
2. The repair needs root and changes the card, so give the user these exact commands instead of
   running them for them:
   `udisksctl unmount -b <partition>` → `sudo fsck.fat -a <partition>` →
   `udisksctl mount -b <partition>`. (`sudo fsck.fat -n` reports without changing anything, for
   when they want to look first.)
3. Keep a copy of every file on the card in the project before the repair. Repair can drop
   entries.
4. Then copy the new files over the old ones **in the user's own folder layout**. Do not
   reorganize their folders. Run `sync`, `cmp` each file against its source, and finish with
   `udisksctl unmount`, so the next pull is clean.

## Provenance

This was captured on 2026-12-08 from a server-sled print pack: a guide coupon and a guide rail came
back full of strings. The cause was the pose (a cantilevered lip), with travel settings as a
secondary cause. The pack was re-sliced, and the user's card had mounted read-only before the copy.
The full comparison, resource disposition and validation are recorded in the 3d-modeling skill at
`references/print-pose-and-part-styles-provenance.md`. Tests: `tests/test_check_stringing.py`
(synthetic G-code: unretracted hops flagged, retracted hops pass, the bare return trip on a layer
change is caught, a wider gap scores more air, a single island scores none, CLI exit codes). Physical result (2026-12-09): the reprinted coupon and guide rail came out clean in the new poses with the anti-string variant — the retracted, wiped groove hop did not string.
