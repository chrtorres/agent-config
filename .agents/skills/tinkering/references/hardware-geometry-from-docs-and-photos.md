# Hardware geometry from documents and photos

Use when a design needs the real position or size of something already built - a riser, an expansion card, a
connector, a cable exit - and asking the user to caliper every value is slow. Look it up first, measure from photos
second, and ask for one targeted measurement only for what neither can give.

## 1. Identify the exact part

Read part numbers off photos (silkscreen, labels; zoom and rotate the EXIF-upright image). Confirm against the board or
system manual's own list of compatible parts (for example, a motherboard manual names the riser for each slot).

## 2. Look it up, primary sources first

- **Board manuals**: the layout figure is drawn to scale. Find the board outline (it matches the stated board size),
  derive px/mm, then measure connector or slot rectangles as offsets from named board edges. Render the PDF page at
  200+ dpi and detect the dark outline/blobs programmatically; cross-check width/length ratio against the spec (in the
  captured task the outline matched 207 x 331 to within 0.3 %). Record "scaled from figure, +/- 1.5 mm".
- **Product briefs / datasheets**: board dimensions, connector placement (which edge), airflow and thermal limits.
- **Standards**: when a vendor publishes no drawing (common for risers), standard geometry fills gaps - e.g. PCIe CEM
  slot pitch 20.32 mm, card PCB 1.57 mm, back-side component limit 2.67 mm, dual-slot component side ~34.8 mm.
- Retail "dimensions" are often packaging sizes; never use them as part geometry.

## 3. Measure from photos

- **Plan positions**: scale by a known dimension in the same plane (e.g. a card's published length). Perspective in
  hand-held top-down photos can make in-plane scale vary by 2x across the frame; give +/- 10 mm unless the reference is
  beside the feature.
- **Heights**: ask for one photo with the phone lying LEVEL on the same surface as the objects, with one or two objects
  of known height standing on that surface (a part you made, a flash drive whose length you look up). Then
  `scripts/level_photo_heights.py` gives the camera height from each reference (they must agree to ~1 mm), and every
  height on a target whose scale is known or bounded. Rows close to the camera's height are insensitive to the
  target's distance, so they come out tight even when its scale is uncertain.
- Read rows with brightness profiles across a band of columns, not by eye.

## 4. Record confidence per value

Keep one table: value, source (manual figure / datasheet / standard / photo / user measurement), tolerance. State any
assumed datum (e.g. "board top taken from the build height, not visible in the photo"). Ask the user only for the value
that blocks the design, and say exactly how to take it.
