# Example results (historical, from the captured task - not a current pass)

Worked example: a 92 mm, 5-blade axial fan (3000 rpm; published 38.83 CFM free air, 3.12 mmH2O max static) feeding a
57.4 x 33 mm socket through a printed adapter; downstream heat sink modelled as a porous zone. Fan curve = straight line
between the published end points; swirl = Euler free vortex (scale 1); load given as Pa at 15 CFM. OpenFOAM v2512 in
Docker Desktop (4 CPUs), background cell 2 mm, refinement level 2 on cone and vanes.

| Case | Load | Cells | Adapter total-pressure drop (Pa) | Exit swirl (deg) | Uniformity | Fan operating point (CFM) |
|---|---|---|---|---|---|---|
| Plain funnel | 35 Pa | 114 k | 6.77 | 30.9 | 0.88 | 8.0 |
| Cone + 4 flat vanes | 35 Pa | 248 k | 4.03 | -1.6 | 0.89 | 9.5 |
| Cone + 6 cambered vanes | 35 Pa | 305 k | 3.18 | 5.0 | 0.90 | 9.8 |
| Offset funnel + 7 cambered vanes | 35 Pa | 374 k | 6.48 | 4.7 | 0.89 | 9.1 |
| 6 cambered vanes, swirl reversed | 35 Pa | 305 k | 5.01 | 8.6 | 0.87 | 9.4 |
| Plain funnel / 6 cambered | 10 Pa | | 7.30 / 3.54 | 24.4 / 3.6 | | 10.9 / 13.3 |
| Plain funnel / 6 cambered | 75 Pa | | 6.43 / 3.15 | 37.1 / 6.9 | | 6.0 / 7.35 |
| Plain funnel / 6 cambered, half swirl | 35 Pa | | 2.22 / 1.80 | 21.5 / 3.2 | | 9.2 / 9.75 |
| Grid check, 6 cambered | 35 Pa | 180 k / 305 k / 488 k | 3.15 / 3.18 / 3.24 | 4.7 / 5.0 / 4.8 | | 9.80 / 9.82 / 9.79 |

Observations worth carrying to similar jobs:

- The stator's benefit shrinks when the fan's own struts remove more swirl (half-swirl rows): always report a swirl
  sensitivity next to the headline result.
- Offsetting the outlet from the fan axis created large separation zones that cancelled most of the stator's gain;
  sections in the preview show it at once.
- A reversed-swirl run shows the cost of a mirrored print (about 1.8 Pa and 4 % flow here).
- Reproduction check of this skill's scripts against the original task pipeline: the 6-vane case at 35 Pa gave
  identical results (3.18 Pa, 5.0 deg, 0.901, 9.82 CFM, 304 879 cells).

## Unseen-case results (2026-12-13, fresh session with only this skill)

- Turbulent pipe (20 mm x 500 mm, 10 m/s, Re ~ 13 300): area-weighted total-pressure drop over 250-450 mm = 15.7 / 15.5 /
  16.5 Pa on 77 k / 153 k / 306 k cells, residual-converged; 6-12 % below Blasius (17.6 Pa). Expect wall-function
  meshes to under-predict wall friction by up to ~10 %, and run a grid check: the spread here was ~7 %.
- Solid-temperature question (bracket near a 250 W heat sink): correctly declined as out of scope; no case built.
