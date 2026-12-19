# Spec format for make_duct_case.py

All lengths in metres unless `stl_scale` converts the STL vertices (ascii STL only). Paths are relative to the spec.

```json
{
 "stl_scale": 1.0,
 "surfaces": {
  "duct":  {"file": "geom/duct.stl", "regions": {"inlet": "patch", "outlet": "patch", "walls": "wall", "hubwall": "wall"}, "level": [1, 1]},
  "cone":  {"file": "geom/cone.stl", "level": [2, 2]},
  "vanes": {"file": "geom/vanes.stl", "level": [2, 2]}
 },
 "background": {"min": [-0.048, -0.048, -0.002], "max": [0.048, 0.048, 0.104], "cell": 0.002},
 "location_in_mesh": [0.000131, 0.000173, 0.0589],
 "fluid": {"nu": 1.5e-5, "rho": 1.2},
 "turbulence": {"intensity": 0.1, "mixing_length": 0.003},
 "inlet": {"patch": "inlet", "flow_m3s": 0.0055, "mode": "swirl", "axis_origin": [0, 0, 0], "axis": [0, 0, 1],
           "rpm": 3000, "fan_dp_Pa": 21.4, "swirl_scale": 1.0, "hub_r": 0.017, "outer_r": 0.044, "sign": 1},
 "outlet": {"patch": "outlet"},
 "porous": {"box_min": [-1, -1, 0.067], "box_max": [1, 1, 0.097], "dp_ref_Pa": 35, "q_ref_m3s": 0.00708,
            "area_m2": 0.0015158, "length_m": 0.030, "darcy_fraction": 0.15, "transverse": 10, "flow_axis": [0, 0, 1]},
 "planes": {"fanFace": {"point": [0, 0, 0.0005], "normal": [0, 0, 1]}, "shroudEntry": {"point": [0, 0, 0.0615], "normal": [0, 0, 1]}},
 "iterations": 600, "processors": 4
}
```

- `regions` names must match the `solid <name>` blocks inside that STL; they become patches of the given type.
  A surface without `regions` becomes one wall patch named after the surface.
- `inlet.mode`: `swirl` (keys above) or `uniform` (`area_m2`, `direction`). Positive `sign` = right-handed about `axis`.
- `porous` is optional; omit it for a free outlet. Its box selects cells by centre.
- Each plane gets monitors `pt_<name>` (area-average total and static pressure), `q_<name>` (flow) and raw samples
  under `postProcessing/meas`.
- `--set inlet.flow_m3s=0.004 --set porous.dp_ref_Pa=75` overrides values from the command line (JSON values).
