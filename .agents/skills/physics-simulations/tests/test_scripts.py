"""Behavioural tests for the case-building and analysis helpers (no Docker or OpenFOAM needed).
Run: python3 -m unittest discover -s tests -v   (from the skill directory)
"""
import os, sys, json, math, shutil, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import make_duct_case as mdc
import set_inlet_velocity as siv
import analyse_case as an

TRI = '''solid %s
 facet normal 0 0 1
  outer loop
   vertex 0 0 0
   vertex 10 0 0
   vertex 0 10 0
  endloop
 endfacet
endsolid %s
'''


def spec(tmp):
    open(os.path.join(tmp, 'duct.stl'), 'w').write(''.join(TRI % (r, r) for r in ('inlet', 'outlet', 'walls')))
    open(os.path.join(tmp, 'plug.stl'), 'w').write(TRI % ('plug', 'plug'))
    return dict(stl_scale=0.001,
                surfaces=dict(duct=dict(file='duct.stl', regions=dict(inlet='patch', outlet='patch', walls='wall'), level=[1, 1]),
                              plug=dict(file='plug.stl', level=[2, 2])),
                background=dict(min=[-0.05, -0.05, -0.01], max=[0.05, 0.05, 0.1], cell=0.002),
                location_in_mesh=[0.000131, 0.000173, 0.05], fluid=dict(nu=1.5e-5, rho=1.2),
                inlet=dict(patch='inlet', flow_m3s=0.005, mode='swirl', axis=[0, 0, 1], rpm=3000, fan_dp_Pa=20.0, hub_r=0.017, outer_r=0.044, sign=1),
                outlet=dict(patch='outlet'),
                porous=dict(box_min=[-1, -1, 0.07], box_max=[1, 1, 0.09], dp_ref_Pa=35.0, q_ref_m3s=0.00708, area_m2=0.0015, length_m=0.02,
                            darcy_fraction=0.15, transverse=10),
                planes=dict(a=dict(point=[0, 0, 0.0005], normal=[0, 0, 1]), b=dict(point=[0, 0, 0.06], normal=[0, 0, 1])),
                iterations=50, processors=2)


class CaseBuilder(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.mkdtemp()
    def tearDown(self): shutil.rmtree(self.tmp)

    def test_porous_coefficients_reproduce_target_drop(self):
        p = spec(self.tmp)['porous']; d, f = mdc.porous_coeffs(p, 1.5e-5, 1.2)
        dp = mdc.porous_dp(d, f, p['q_ref_m3s'] / p['area_m2'], p['length_m'], 1.5e-5, 1.2)
        self.assertAlmostEqual(dp, 35.0, places=6)
        self.assertAlmostEqual((1.5e-5 * 1.2 * d * p['q_ref_m3s'] / p['area_m2']) * p['length_m'], 0.15 * 35.0, places=6)

    def test_case_files_patches_scaling_and_monitors(self):
        s = spec(self.tmp); json.dump(s, open(os.path.join(self.tmp, 's.json'), 'w'))
        case = os.path.join(self.tmp, 'case')
        meta = mdc.write_case(s, case, self.tmp)
        for f in ('system/blockMeshDict', 'system/snappyHexMeshDict', 'system/topoSetDict', 'constant/fvOptions', '0/U', '0/p', 'spec.json'):
            self.assertTrue(os.path.exists(os.path.join(case, f)), f)
        stl = open(os.path.join(case, 'constant/triSurface/duct.stl')).read()
        self.assertIn('vertex 0.01 0 0', stl)                      # mm -> m
        sn = open(os.path.join(case, 'system/snappyHexMeshDict')).read()
        self.assertIn('walls { level (1 1); patchInfo { type wall; } }', sn); self.assertIn('plug { level (2 2); patchInfo { type wall; } }', sn)
        cd = open(os.path.join(case, 'system/controlDict')).read()
        for m in ('pt_a', 'pt_b', 'q_b', 'inletP', 'writeFormat ascii'): self.assertIn(m, cd)
        u = open(os.path.join(case, '0/U')).read(); self.assertIn('"(walls|plug)" { type noSlip; }', u)
        self.assertGreater(meta['porous_d'], 0); self.assertIn('numberOfSubdomains 2', open(os.path.join(case, 'system/decomposeParDict')).read())

    def test_set_path_override(self):
        s = spec(self.tmp); mdc.set_path(s, 'inlet.flow_m3s', 0.004); mdc.set_path(s, 'new.key', 1)
        self.assertEqual(s['inlet']['flow_m3s'], 0.004); self.assertEqual(s['new']['key'], 1)


class Inlet(unittest.TestCase):
    def test_swirl_flux_direction_and_magnitude(self):
        s = spec('.')['inlet']
        n_r, n_t = 40, 120; ro, rh = s['outer_r'], s['hub_r']; cs, areas = [], []
        for i in range(n_r):
            r0 = rh + (ro - rh) * i / n_r; r1 = rh + (ro - rh) * (i + 1) / n_r; rm = (r0 + r1) / 2
            for j in range(n_t):
                th = 2 * math.pi * (j + 0.5) / n_t; cs.append((rm * math.cos(th), rm * math.sin(th), 0.0))
                areas.append(math.pi * (r1 * r1 - r0 * r0) / n_t)
        vecs, info = siv.velocities(cs, s, 1.2)
        self.assertAlmostEqual(sum(v[2] * a for v, a in zip(vecs, areas)), s['flow_m3s'], places=9)
        x, y, _ = cs[0]; v = vecs[0]
        self.assertGreater(-y * v[0] + x * v[1], 0)                 # sign +1 = counter-clockwise about +z
        r = math.hypot(x, y); vt = (-y * v[0] + x * v[1]) / r
        self.assertAlmostEqual(vt, 20.0 / (1.2 * 3000 * 2 * math.pi / 60 * r), places=9)
        rev, _ = siv.velocities(cs, dict(s, sign=-1), 1.2)
        self.assertAlmostEqual(-y * rev[0][0] + x * rev[0][1], -(-y * v[0] + x * v[1]), places=12)

    def test_read_and_write_patch_list(self):
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, '0'))
            C = 'boundaryField { walls { type calculated; value nonuniform List<vector> 1 ((9 9 9)); }\n inlet { type calculated; value nonuniform List<vector> \n2\n(\n(0.02 0 0)\n(0 0.03 0)\n)\n; } }'
            self.assertEqual(siv.read_patch_vectors(C, 'inlet'), [(0.02, 0.0, 0.0), (0.0, 0.03, 0.0)])
            open(os.path.join(tmp, '0', 'U'), 'w').write('boundaryField { inlet { type fixedValue; value uniform (0 0 0); } outlet { type x; } }')
            siv.write_U(tmp, 'inlet', [(1, 2, 3), (4, 5, 6)])
            u = open(os.path.join(tmp, '0', 'U')).read()
            self.assertIn('nonuniform List<vector> 2', u); self.assertIn('(4.000000e+00 5.000000e+00 6.000000e+00)', u); self.assertIn('outlet { type x; }', u)
        finally:
            shutil.rmtree(tmp)


class Analysis(unittest.TestCase):
    def test_operating_point_matches_closed_form(self):
        pmax, qmax, c = 30.6, 0.0183, 2.5e5
        q, p = an.operating_point(c, [[0.0, pmax], [qmax, 0.0]])
        exact = (-pmax / qmax + math.sqrt((pmax / qmax) ** 2 + 4 * c * pmax)) / (2 * c)
        self.assertAlmostEqual(q, exact, places=8); self.assertAlmostEqual(p, c * exact * exact, places=5)

    def test_analyse_synthetic_case(self):
        tmp = tempfile.mkdtemp()
        try:
            def dat(name, cols, vals):
                d = os.path.join(tmp, 'postProcessing', name, '0'); os.makedirs(d)
                open(os.path.join(d, 'surfaceFieldValue.dat'), 'w').write('# Time ' + ' '.join(cols) + '\n0 ' + ' '.join(map(str, vals)) + '\n')
            dat('pt_a', ['areaAverage(total(p))', 'areaAverage(p)'], [30.0, 28.0]); dat('q_a', ['areaNormalIntegrate(U)'], [0.005])
            dat('pt_b', ['areaAverage(total(p))', 'areaAverage(p)'], [25.0, 15.0]); dat('q_b', ['areaNormalIntegrate(U)'], [0.005])
            dat('inletP', ['areaAverage(p)'], [27.0])
            d = os.path.join(tmp, 'postProcessing', 'meas', '600', 'b'); os.makedirs(d)
            with open(os.path.join(d, 'U_b.raw'), 'w') as f:      # solid swirl of 45 deg: v_t = v_a at every point
                f.write('# x y z U_x U_y U_z\n')
                for x, y in ((0.01, 0), (0, 0.01), (-0.01, 0), (0, -0.01)):
                    r = math.hypot(x, y); f.write('%g %g 0.06 %g %g 2\n' % (x, y, -y / r * 2, x / r * 2))
            open(os.path.join(tmp, 'spec.json'), 'w').write(json.dumps(dict(fluid=dict(rho=1.2))))
            open(os.path.join(tmp, 'log.checkMesh'), 'w').write('    cells:            1234\nMesh OK.\n')
            open(os.path.join(tmp, 'log.simpleFoam'), 'w').write('Time = 1\nTime = 2\nSIMPLE solution converged in 2 iterations\n')
            r = an.analyse(tmp, 'a', 'b', 'b', (0, 0, 0), (0, 0, 1), [[0, 30.6], [0.0183, 0]])
            self.assertAlmostEqual(r['dpt_Pa'], 6.0, places=9); self.assertAlmostEqual(r['swirl_deg'], 45.0, places=6)
            self.assertAlmostEqual(r['uniformity'], 1.0, places=9); self.assertEqual(r['cells'], 1234); self.assertTrue(r['converged'])
            self.assertAlmostEqual(r['system_c'], 27.0 * 1.2 / 0.005 ** 2, places=3)
        finally:
            shutil.rmtree(tmp)


if __name__ == '__main__':
    unittest.main()
