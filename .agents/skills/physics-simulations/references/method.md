# Method, decisions and observed failures

## Physics choices

- **Solver**: steady incompressible RANS, `simpleFoam`, **k-omega SST** with wall functions. SST handles separation off
  cone tips and vane roots in contracting/diffusing ducts better than standard k-epsilon (user requirement in the
  captured task; also standard practice).
- **Inlet = the fan's outlet face.** Axial velocity uniform over the annulus (bore minus hub), hub disk = wall.
  Tangential velocity from Euler's fan equation as a free vortex: `v_t(r) = s * dp / (rho * omega * r)`, r clipped at
  the hub, `s` = swirl scale (1 = ideal rotor work; lower when the fan's own outlet struts remove some swirl). The swirl
  angle at low flow and high back-pressure is large (50-75 degrees in the example), so vane entry angles tuned for free
  air are wrong under load. Run a reduced-swirl case to bracket it.
- **Spin direction**: state it from a named side ("counter-clockwise looking at the strut/outlet side"). In the
  simulation, set the swirl sign relative to the vane camber; for the physical part, mirror the vanes to match the
  arrow. Run one case with the swirl reversed to show what a mirrored print costs.
- **Downstream load = DarcyForchheimer porous zone** in a straight extension past the measuring plane. Calibrate d and
  f so the zone drops `dp_ref` at `q_ref` (default 15 % viscous / 85 % inertial for dense fins); transverse resistance
  10x the axial. When no impedance curve is published (common for passive GPU heat sinks), use 2-3 load levels and
  report results per level.
- **Fan curve**: piecewise-linear static curve. With only the two published end points, a straight line between them
  is the neutral assumption (it matched the user's stated operating band in the captured task); say it is an estimate.
- **Metric**: area-weighted total pressure (`surfaceFieldValue areaAverage` of the `pressure` function object's
  `total(p)`) on cutting planes just after the fan and just before the exit; drop = difference. Also flow (area-normal
  integral of U), static pressure at the inlet patch, swirl angle `atan(sum(v_t v_a) / sum(v_a^2))` and uniformity
  index `1 - sum|v_a - mean| / (2 n mean)` from raw plane samples.

## Operating point: system curve, not a coupled fan inlet

The coupled `fanPressure` (p) + `pressureDirectedInletVelocity` (U) inlet diverged in the captured task: flow through
the inlet reversed within ~20 iterations and k blew up. The robust method used instead:

1. Solve with a fixed-flow swirl inlet at a guessed flow (seed the guess with the load + a loss allowance).
2. Read the area-averaged static pressure at the inlet patch: the static pressure the fan must make. Fit `c = p / Q^2`.
3. Intersect `c Q^2` with the fan's static curve; if the flow moved more than 3 %, re-solve there (swirl recomputed).
   Two passes were enough to land within ~5 %; report the residual shift.

## Meshing lessons

- **STL units**: snappyHexMesh works in mesh units. STLs written in mm against a metre background mesh produced only one
  patch and no fluid region. Write STLs in metres (or use `stl_scale` in the spec).
- `locationInMesh` must be inside the fluid and off cell faces (use odd offsets like 0.000131).
- Internal bodies (cone, vanes) are separate closed solids; let them overrun the duct wall and the inlet plane slightly
  so snapping cuts cleanly. Refine them 2 levels above the background so a 1.6 mm vane gets 3+ cells across.
- Output `writeFormat ascii` so helper scripts can parse fields (`0/C`, raw samples).
- In the captured task: background 2 mm, surface levels 1 (duct) / 2 (cone, vanes) gave ~110-300 k cells and
  ~0.6-0.9 s per iteration on 4 container CPUs; 400-600 iterations converged.

## Previews

`render_preview.py` samples two sections through the flow axis and reuses the exit-plane samples: speed maps with
in-plane arrows and an end-on swirl map, masked where the mesh has walls, on fixed scales across designs. Show them to
the user with the results table before asking for a decision.
