"""Build closed STL surfaces for the adapter CFD (fluid side): duct (inlet / hubwall / walls / outlet), cone, vanes.

Axes: z = flow direction, z = 0 is the fan's outlet face (the flange's bed face). x = the nozzle's long side (57),
y = its narrow side (33). Inner (air-side) dimensions: bore 88 for the 4 mm flange, loft to the nozzle inside 53 x 28.6
(nozzle 57.0 x 32.6 outside, 2 walls), nozzle 18 long, then a 40 mm straight extension so the outlet condition sits
downstream of the measuring plane (the nozzle exit = where air enters the white shroud).
Designs come from designs.json (A/B/C) plus REF = plain funnel. Example dimensions: a 92 mm fan (bore 88, hub 34) into a
57.4 x 33 socket. STLs are written in METRES (snappyHexMesh works in the mesh units).
Run: python3 make_geometry.py [out_dir] -> <out_dir>/<design>/{duct,cone,vanes}.stl + info.json
"""
import os, sys, json, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
SV = json.load(open(os.path.join(HERE, 'designs.json')))
BORE_R, FT, NOZ_IN, NOZ_H, EXT, HUB_R = 44.0, 4.0, (53.0, 28.6), 18.0, 40.0, 17.0   # hub 34 (measured on the example fan)
VANE_T, VANE_Z0, VANE_END = 1.6, 8.0, 8.0
NA = 160
DES = {'REF': dict(L=40, off=0, vanes=0, camber=0.0, cone_h=0)}
for v in SV['versions']:
    DES[v['n']] = dict(L=v['L'], off=v['offset'] if 'offset' in v else v['off'], vanes=v['vanes'], camber=v['camber'], cone_h=v['cone_h'])

def rect_pt(phi, a, b):
    c, s = math.cos(phi), math.sin(phi)
    k = min(a / abs(c) if abs(c) > 1e-9 else 1e9, b / abs(s) if abs(s) > 1e-9 else 1e9)
    return k * c, k * s

def ring(z, t, off):
    a, b = NOZ_IN[0] / 2, NOZ_IN[1] / 2
    pts = []
    for i in range(NA):
        phi = 2 * math.pi * i / NA
        cx, cy = BORE_R * math.cos(phi), BORE_R * math.sin(phi)
        rx, ry = rect_pt(phi, a, b); ry -= off
        pts.append(((1 - t) * cx + t * rx, (1 - t) * cy + t * ry, z))
    return pts

def write_stl(path, solids):
    with open(path, 'w') as f:
        for name, tris in solids.items():
            f.write(f'solid {name}\n')
            for a, b, c in tris:
                n = np.cross(np.subtract(b, a), np.subtract(c, a)); l = np.linalg.norm(n); n = n / l if l else n
                f.write(f' facet normal {n[0]:.6e} {n[1]:.6e} {n[2]:.6e}\n  outer loop\n')
                for p in (a, b, c): f.write(f'   vertex {p[0] * 1e-3:.9f} {p[1] * 1e-3:.9f} {p[2] * 1e-3:.9f}\n')   # STL in metres
                f.write('  endloop\n endfacet\n')
            f.write(f'endsolid {name}\n')

def duct(d):
    L, off = d['L'], d['off']
    zs = [(0.0, 0.0), (FT, 0.0)] + [(FT + L * k / 20, k / 20) for k in range(1, 21)] + [(FT + L + NOZ_H, 1.0), (FT + L + NOZ_H + EXT, 1.0)]
    rings = [ring(z, t * t * (3 - 2 * t) if False else t, off) for z, t in zs]
    walls = []
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for i in range(NA):
            j = (i + 1) % NA
            walls += [(r0[i], r0[j], r1[j]), (r0[i], r1[j], r1[i])]   # normals point inward (into the fluid) - snappy does not care
    # inlet cap: annulus r >= HUB_R = inlet, disk r < HUB_R = hubwall (the P9 hub face)
    inner = [(HUB_R * math.cos(2 * math.pi * i / NA), HUB_R * math.sin(2 * math.pi * i / NA), 0.0) for i in range(NA)]
    inlet, hub = [], []
    for i in range(NA):
        j = (i + 1) % NA
        inlet += [(rings[0][i], inner[i], inner[j]), (rings[0][i], inner[j], rings[0][j])]
        hub.append(((0.0, 0.0, 0.0), inner[j], inner[i]))
    top = rings[-1]; zc = top[0][2]; cxy = (0.0, -off, zc)
    outlet = [(cxy, top[i], top[(i + 1) % NA]) for i in range(NA)]
    return dict(inlet=inlet, hubwall=hub, walls=walls, outlet=outlet)

def cone(d):
    h = d['cone_h']
    if h <= 0: return None
    base = [((HUB_R + 0.05) * math.cos(2 * math.pi * i / NA), (HUB_R + 0.05) * math.sin(2 * math.pi * i / NA), -1.0) for i in range(NA)]
    tip = (0.0, 0.0, h * (1 + 1.0 / h) - 1.0)
    tris = []
    for i in range(NA):
        j = (i + 1) % NA
        tris += [(base[i], base[j], tip), ((0.0, 0.0, -1.0), base[j], base[i])]
    return {'cone': tris}

def vanes(d):
    n = d['vanes']
    if n == 0: return None
    z0, z1 = VANE_Z0, FT + d['L'] - VANE_END
    nz, nr = 24, 16
    zz = np.linspace(z0, z1, nz); h = z1 - z0
    b0 = math.radians(d['camber'])
    # tangential displacement s(z) with blade angle beta falling linearly from b0 (entry, meets the swirl) to 0 (exit)
    beta = b0 * (1 - (zz - z0) / h)
    s = np.concatenate([[0.0], np.cumsum(np.tan((beta[1:] + beta[:-1]) / 2) * np.diff(zz))])
    s = s - s[-1]                                   # exit edge at theta0 (axial), entry edge leans into the swirl
    rr = np.linspace(HUB_R * 0.5, BORE_R + 8, nr)
    out = []
    for k in range(n):
        th0 = 2 * math.pi * k / n + 0.3
        def P(ir, iz, side):
            r = rr[ir]; th = th0 + s[iz] / r
            t = np.array([-math.sin(th), math.cos(th), 0.0])
            p = np.array([r * math.cos(th), r * math.sin(th), zz[iz]]) + side * VANE_T / 2 * t
            return tuple(p)
        tris = []
        for side in (-1, 1):
            for ir in range(nr - 1):
                for iz in range(nz - 1):
                    a, b, c, e = P(ir, iz, side), P(ir + 1, iz, side), P(ir + 1, iz + 1, side), P(ir, iz + 1, side)
                    tris += [(a, b, c), (a, c, e)] if side > 0 else [(a, c, b), (a, e, c)]
        for iz in range(nz - 1):            # inner and outer radial edges
            for ir in (0, nr - 1):
                a, b, c, e = P(ir, iz, -1), P(ir, iz, 1), P(ir, iz + 1, 1), P(ir, iz + 1, -1)
                tris += [(a, b, c), (a, c, e)]
        for ir in range(nr - 1):            # bottom and top edges
            for iz in (0, nz - 1):
                a, b, c, e = P(ir, iz, -1), P(ir + 1, iz, -1), P(ir + 1, iz, 1), P(ir, iz, 1)
                tris += [(a, b, c), (a, c, e)]
        out += tris
    return {'vanes': out}

if __name__ == '__main__':
    for name, d in DES.items():
        od = os.path.join(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'geom'), name); os.makedirs(od, exist_ok=True)
        write_stl(os.path.join(od, 'duct.stl'), duct(d))
        c = cone(d); v = vanes(d)
        if c: write_stl(os.path.join(od, 'cone.stl'), c)
        if v: write_stl(os.path.join(od, 'vanes.stl'), v)
        info = dict(d, z_meas=FT + d['L'] + NOZ_H, z_top=FT + d['L'] + NOZ_H + EXT, off=d['off'])
        json.dump(info, open(os.path.join(od, 'info.json'), 'w'), indent=1)
        print(name, info)
