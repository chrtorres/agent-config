"""Results for one finished case: area-weighted total and static pressure per plane, flow, swirl and uniformity at a
plane, total-pressure drop between two planes, and the fan operating point (system curve x fan curve).
Pressures in Pa (kinematic OpenFOAM values x rho). Usage:
  python3 analyse_case.py <case> --from <planeA> --to <planeB> [--swirl-plane B] [--centre x y z] [--axis x y z]
                          [--fan-curve curve.json]   (curve.json: [[Q_m3s, static_Pa], ...] ascending Q)
"""
import os, re, glob, json, math, argparse


def last_values(path):
    hdr = None; rows = []
    for l in open(path):
        if l.startswith('# Time'): hdr = l.split()[1:]
        elif l.strip() and not l.startswith('#'): rows.append(l.split())
    return dict(zip(hdr, map(float, rows[-1])))


def fo(case, name):
    return last_values(sorted(glob.glob(os.path.join(case, 'postProcessing', name, '*', 'surfaceFieldValue.dat')))[-1])


def plane(case, name, rho):
    v = fo(case, 'pt_' + name); q = fo(case, 'q_' + name)
    return dict(pt=v['areaAverage(total(p))'] * rho, ps=v['areaAverage(p)'] * rho, Q=abs([x for k, x in q.items() if k != 'Time'][0]))


def swirl_uniformity(case, name, centre, axis):
    f = sorted(glob.glob(os.path.join(case, 'postProcessing', 'meas', '*', name, 'U_%s.raw' % name)) +
               glob.glob(os.path.join(case, 'postProcessing', 'meas', '*', 'U_%s.raw' % name)))[-1]
    n = math.sqrt(sum(a * a for a in axis)); ax = [a / n for a in axis]
    tv = vz2 = 0.0; vas = []
    for l in open(f):
        if l.startswith('#') or not l.strip(): continue
        x = list(map(float, l.split()[:6])); p, u = x[:3], x[3:]
        d = [p[i] - centre[i] for i in range(3)]; al = sum(d[i] * ax[i] for i in range(3)); rv = [d[i] - al * ax[i] for i in range(3)]
        r = math.sqrt(sum(a * a for a in rv)) or 1e-12
        t = [ax[1] * rv[2] - ax[2] * rv[1], ax[2] * rv[0] - ax[0] * rv[2], ax[0] * rv[1] - ax[1] * rv[0]]
        vt = sum(u[i] * t[i] for i in range(3)) / r; va = sum(u[i] * ax[i] for i in range(3))
        tv += vt * va; vz2 += va * va; vas.append(va)
    m = sum(vas) / len(vas)
    return math.degrees(math.atan2(tv, vz2)), 1 - sum(abs(v - m) for v in vas) / (2 * len(vas) * abs(m))


def operating_point(c, curve):
    """Q where c*Q^2 meets the piecewise-linear fan static curve (bisection)."""
    def fan(q):
        for (q0, p0), (q1, p1) in zip(curve[:-1], curve[1:]):
            if q0 <= q <= q1: return p0 + (p1 - p0) * (q - q0) / (q1 - q0)
        return curve[-1][1] if q > curve[-1][0] else curve[0][1]
    lo, hi = 0.0, curve[-1][0]
    for _ in range(100):
        mid = (lo + hi) / 2
        if c * mid * mid > fan(mid): hi = mid
        else: lo = mid
    return (lo + hi) / 2, fan((lo + hi) / 2)


def analyse(case, a_from, a_to, swirl_plane=None, centre=(0, 0, 0), axis=(0, 0, 1), curve=None):
    spec = json.load(open(os.path.join(case, 'spec.json'))); rho = spec['fluid']['rho']
    A, B = plane(case, a_from, rho), plane(case, a_to, rho)
    r = dict(planes={a_from: A, a_to: B}, dpt_Pa=A['pt'] - B['pt'], Q_m3s=B['Q'])
    if swirl_plane:
        s, g = swirl_uniformity(case, swirl_plane, centre, axis); r.update(swirl_deg=s, uniformity=g)
    ps_in = fo(case, 'inletP')['areaAverage(p)'] * rho; r['ps_inlet_Pa'] = ps_in
    if curve:
        c = ps_in / B['Q'] ** 2; q, p = operating_point(c, curve); r.update(system_c=c, q_op_m3s=q, p_op_Pa=p, op_shift=q / B['Q'] - 1)
    t = open(os.path.join(case, 'log.checkMesh')).read(); r['cells'] = int(re.search(r'cells:\s+(\d+)', t).group(1))
    t = open(os.path.join(case, 'log.simpleFoam')).read(); it = re.findall(r'^Time = (\d+)', t, re.M)
    r['iterations'] = int(it[-1]) if it else 0; r['converged'] = 'SIMPLE solution converged' in t
    return r


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('case'); ap.add_argument('--from', dest='a_from', required=True); ap.add_argument('--to', required=True)
    ap.add_argument('--swirl-plane'); ap.add_argument('--centre', nargs=3, type=float, default=[0, 0, 0]); ap.add_argument('--axis', nargs=3, type=float, default=[0, 0, 1])
    ap.add_argument('--fan-curve'); a = ap.parse_args()
    curve = json.load(open(a.fan_curve)) if a.fan_curve else None
    print(json.dumps(analyse(a.case, a.a_from, a.to, a.swirl_plane, a.centre, a.axis, curve), indent=1))
