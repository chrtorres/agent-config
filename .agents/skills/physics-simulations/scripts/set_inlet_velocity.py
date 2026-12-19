"""Write the inlet velocity list into <case>/0/U from the inlet face centres in <case>/0/C
(make them with: postProcess -func writeCellCentres -time 0; the case must write ascii).

Modes (spec "inlet"):
  uniform : U = flow_m3s / inlet area along -face normal is not known here, so give "direction" [x,y,z] (unit).
  swirl   : axial U_a = flow_m3s / annulus area; tangential v_t(r) = sign * swirl_scale * fan_dp_Pa / (rho * omega * r)
            (Euler fan work, free vortex; r clipped at hub_r). Positive sign = right-handed about "axis".
            Keys: axis_origin, axis, rpm, fan_dp_Pa, swirl_scale (1 = ideal rotor work), hub_r, outer_r, sign.
Usage: python3 set_inlet_velocity.py <case> [--flow Q_m3s] [--fan-dp Pa]
"""
import os, re, sys, json, math, argparse


def read_patch_vectors(text, patch):
    blk = text[text.index(patch):]
    blk = blk[blk.index('value'):]
    m = re.search(r'nonuniform\s+List<vector>\s*(\d+)\s*\(', blk)
    n = int(m.group(1))
    nums = re.findall(r'\(\s*([-\deE.+]+)\s+([-\deE.+]+)\s+([-\deE.+]+)\s*\)', blk[m.end() - 1:])[:n]
    return [tuple(map(float, t)) for t in nums]


def velocities(cs, inlet, rho, flow=None, fan_dp=None):
    q = flow if flow is not None else inlet['flow_m3s']
    mode = inlet.get('mode', 'uniform')
    if mode == 'uniform':
        area = inlet['area_m2']; d = inlet.get('direction', [0, 0, 1]); v = q / area
        return [tuple(v * x for x in d) for _ in cs], {'v_axial': v}
    o = inlet.get('axis_origin', [0, 0, 0]); ax = inlet.get('axis', [0, 0, 1])
    na = math.sqrt(sum(x * x for x in ax)); ax = [x / na for x in ax]
    ro, rh = inlet['outer_r'], inlet['hub_r']
    va = q / (math.pi * (ro * ro - rh * rh))
    dp = fan_dp if fan_dp is not None else inlet['fan_dp_Pa']
    om = inlet['rpm'] * 2 * math.pi / 60; k = inlet.get('swirl_scale', 1.0) * inlet.get('sign', 1)
    out, angs = [], []
    for c in cs:
        d = [c[i] - o[i] for i in range(3)]
        along = sum(d[i] * ax[i] for i in range(3)); rv = [d[i] - along * ax[i] for i in range(3)]
        r = math.sqrt(sum(x * x for x in rv))
        t = [ax[1] * rv[2] - ax[2] * rv[1], ax[2] * rv[0] - ax[0] * rv[2], ax[0] * rv[1] - ax[1] * rv[0]]
        tn = math.sqrt(sum(x * x for x in t)) or 1.0
        vt = k * dp / (rho * om * max(r, rh))
        out.append(tuple(va * ax[i] + vt * t[i] / tn for i in range(3)))
        angs.append(math.degrees(math.atan2(abs(vt), va)))
    return out, {'v_axial': va, 'swirl_deg_min': min(angs), 'swirl_deg_max': max(angs)}


def write_U(case, patch, vecs):
    p = os.path.join(case, '0', 'U'); U = open(p).read()
    lst = 'nonuniform List<vector> %d (\n%s\n)' % (len(vecs), '\n'.join('(%.6e %.6e %.6e)' % v for v in vecs))
    U2, n = re.subn(r'(%s\s*\{\s*type fixedValue;\s*value )[^;]*;' % re.escape(patch), lambda m: m.group(1) + lst + ';', U, count=1)
    if not n: raise SystemExit('inlet patch %s with fixedValue not found in 0/U' % patch)
    open(p, 'w').write(U2)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('case'); ap.add_argument('--flow', type=float); ap.add_argument('--fan-dp', type=float)
    a = ap.parse_args()
    spec = json.load(open(os.path.join(a.case, 'spec.json'))); inlet = spec['inlet']
    cs = read_patch_vectors(open(os.path.join(a.case, '0', 'C')).read(), inlet['patch'])
    vecs, info = velocities(cs, inlet, spec['fluid']['rho'], a.flow, a.fan_dp)
    write_U(a.case, inlet['patch'], vecs)
    info.update(faces=len(cs), flow_m3s=a.flow or inlet['flow_m3s'])
    json.dump(info, open(os.path.join(a.case, 'inlet.json'), 'w'), indent=1); print(json.dumps(info))
