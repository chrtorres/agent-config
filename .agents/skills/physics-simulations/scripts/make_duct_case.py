"""Write an OpenFOAM (ESI v2312+) steady internal-flow case from a JSON spec: snappyHexMesh mesh, simpleFoam with
k-omega SST, optional DarcyForchheimer porous zone (a downstream load such as a heat sink), and plane monitors for
area-weighted total pressure, static pressure, flow rate and raw velocity samples.

Spec (JSON, geometry in metres unless "stl_scale" is given; see references/spec-format.md):
  surfaces   {name: {file, regions?: {region: "patch"|"wall"}, type?: "wall", level: [min, max]}}
  background {min: [x,y,z], max: [x,y,z], cell: <m>}
  location_in_mesh [x,y,z]   a point inside the fluid, not on a cell face
  fluid      {nu, rho}
  inlet      {patch, flow_m3s}      velocity is written later by set_inlet_velocity.py (uniform or swirl)
  outlet     {patch}                static pressure 0 (ambient)
  porous?    {box_min, box_max, dp_ref_Pa, q_ref_m3s, area_m2, length_m, darcy_fraction, transverse, flow_axis}
  planes     {name: {point, normal}}
  iterations, processors
Usage: python3 make_duct_case.py <spec.json> <case_dir> [--set key=value ...]   (key path with dots, value JSON)
"""
import os, sys, json, shutil, argparse

HDR = 'FoamFile { version 2.0; format ascii; class %s; object %s; }\n'


def porous_coeffs(p, nu, rho):
    """Darcy d [1/m2] and Forchheimer f [1/m] so that the zone drops dp_ref at q_ref with the given Darcy share."""
    v = p['q_ref_m3s'] / p['area_m2']; L = p['length_m']; mu = nu * rho; frac = p.get('darcy_fraction', 0.15)
    d = frac * p['dp_ref_Pa'] / L / (mu * v)
    f = (1 - frac) * p['dp_ref_Pa'] / L / (0.5 * rho * v * v)
    return d, f


def porous_dp(d, f, v, L, nu, rho):
    return (nu * rho * d * v + 0.5 * rho * f * v * v) * L


def scale_ascii_stl(src, dst, k):
    with open(src) as fi, open(dst, 'w') as fo:
        for line in fi:
            t = line.split()
            if t and t[0] == 'vertex':
                fo.write('   vertex %.9g %.9g %.9g\n' % tuple(float(x) * k for x in t[1:4]))
            else:
                fo.write(line)


def set_path(spec, key, val):
    cur = spec; parts = key.split('.')
    for p in parts[:-1]: cur = cur.setdefault(p, {})
    cur[parts[-1]] = val


def write_case(spec, case, spec_dir):
    if os.path.exists(case): shutil.rmtree(case)
    for d in ('0', 'constant/triSurface', 'system'): os.makedirs(os.path.join(case, d))
    def W(path, cls, obj, body): open(os.path.join(case, path), 'w').write(HDR % (cls, obj) + body)
    k = spec.get('stl_scale', 1.0)
    geo, ref, walls = [], [], []
    for name, s in spec['surfaces'].items():
        src = os.path.join(spec_dir, s['file']); dst = os.path.join(case, 'constant/triSurface', name + '.stl')
        scale_ascii_stl(src, dst, k) if k != 1.0 else shutil.copy(src, dst)
        lv = s.get('level', [1, 1])
        if 'regions' in s:
            geo.append('%s { type triSurfaceMesh; file "%s.stl"; regions { %s } }' % (
                name, name, ' '.join('%s { name %s; }' % (r, r) for r in s['regions'])))
            ref.append('%s { level (%d %d); regions { %s } }' % (name, lv[0], lv[1], ' '.join(
                '%s { level (%d %d); patchInfo { type %s; } }' % (r, lv[0], lv[1], t) for r, t in s['regions'].items())))
            walls += [r for r, t in s['regions'].items() if t == 'wall']
        else:
            geo.append('%s { type triSurfaceMesh; file "%s.stl"; }' % (name, name))
            ref.append('%s { level (%d %d); patchInfo { type wall; } }' % (name, lv[0], lv[1]))
            walls.append(name)
    b = spec['background']; c = b['cell']
    n = [max(4, round((hi - lo) / c)) for lo, hi in zip(b['min'], b['max'])]
    (x0, y0, z0), (x1, y1, z1) = b['min'], b['max']
    W('system/blockMeshDict', 'dictionary', 'blockMeshDict', f'''vertices ( ({x0} {y0} {z0}) ({x1} {y0} {z0}) ({x1} {y1} {z0}) ({x0} {y1} {z0})
 ({x0} {y0} {z1}) ({x1} {y0} {z1}) ({x1} {y1} {z1}) ({x0} {y1} {z1}) );
blocks ( hex (0 1 2 3 4 5 6 7) ({n[0]} {n[1]} {n[2]}) simpleGrading (1 1 1) );
boundary ( background {{ type patch; faces ( (0 3 2 1) (4 5 6 7) (0 1 5 4) (2 3 7 6) (1 2 6 5) (0 4 7 3) ); }} );
''')
    L = spec['location_in_mesh']
    W('system/snappyHexMeshDict', 'dictionary', 'snappyHexMeshDict', f'''castellatedMesh true; snap true; addLayers false;
geometry {{ {' '.join(geo)} }}
castellatedMeshControls {{ maxLocalCells 4000000; maxGlobalCells 8000000; minRefinementCells 0; nCellsBetweenLevels 3; maxLoadUnbalance 0.1;
  features (); refinementSurfaces {{ {' '.join(ref)} }} resolveFeatureAngle 30; refinementRegions {{ }}
  locationInMesh ({L[0]} {L[1]} {L[2]}); allowFreeStandingZoneFaces true; }}
snapControls {{ nSmoothPatch 3; tolerance 2.0; nSolveIter 50; nRelaxIter 5; nFeatureSnapIter 10; implicitFeatureSnap true;
  explicitFeatureSnap false; multiRegionFeatureSnap false; }}
addLayersControls {{ relativeSizes true; layers {{ }} expansionRatio 1.2; finalLayerThickness 0.4; minThickness 0.1; nGrow 0; featureAngle 60;
  nRelaxIter 3; nSmoothSurfaceNormals 1; nSmoothNormals 3; nSmoothThickness 10; maxFaceThicknessRatio 0.5; maxThicknessToMedialRatio 0.3;
  minMedialAxisAngle 90; nBufferCellsNoExtrude 0; nLayerIter 50; }}
meshQualityControls {{ maxNonOrtho 65; maxBoundarySkewness 20; maxInternalSkewness 4; maxConcave 80; minVol 1e-13; minTetQuality 1e-15;
  minArea -1; minTwist 0.02; minDeterminant 0.001; minFaceWeight 0.05; minVolRatio 0.01; minTriangleTwist -1; nSmoothScale 4;
  errorReduction 0.75; relaxed {{ maxNonOrtho 75; }} }}
mergeTolerance 1e-6;
''')
    fl = spec['fluid']; nu, rho = fl['nu'], fl['rho']
    W('constant/transportProperties', 'dictionary', 'transportProperties', f'transportModel Newtonian; nu {nu};\n')
    W('constant/turbulenceProperties', 'dictionary', 'turbulenceProperties',
      'simulationType RAS; RAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }\n')
    por = spec.get('porous'); meta = {}
    if por:
        d, f = porous_coeffs(por, nu, rho); t = por.get('transverse', 10.0); ax = por.get('flow_axis', [0, 0, 1])
        e2 = [1, 0, 0] if abs(ax[0]) < 0.9 else [0, 1, 0]
        W('system/topoSetDict', 'dictionary', 'topoSetDict', '''actions (
 { name porous; type cellSet; action new; source boxToCell; box (%g %g %g) (%g %g %g); }
 { name porous; type cellZoneSet; action new; source setToCellZone; set porous; } );
''' % (*por['box_min'], *por['box_max']))
        W('constant/fvOptions', 'dictionary', 'fvOptions', f'''load {{ type explicitPorositySource; explicitPorositySourceCoeffs {{ selectionMode cellZone; cellZone porous;
  type DarcyForchheimer; DarcyForchheimerCoeffs {{ d ({d:.6e} {d * t:.6e} {d * t:.6e}); f ({f:.6e} {f * t:.6e} {f * t:.6e});
  coordinateSystem {{ origin (0 0 0); rotation {{ type axes; e1 ({ax[0]} {ax[1]} {ax[2]}); e2 ({e2[0]} {e2[1]} {e2[2]}); }} }} }} }} }}
''')
        meta['porous_d'], meta['porous_f'] = d, f
    fos = [f''' inletP {{ type surfaceFieldValue; libs (fieldFunctionObjects); writeControl timeStep; writeInterval 10; log false;
   regionType patch; name {spec['inlet']['patch']}; operation areaAverage; fields (p); writeFields false; }}''',
           ''' pTot { type pressure; libs (fieldFunctionObjects); mode total; result total(p); rho rhoInf; rhoInf 1; pRef 0;
   executeControl timeStep; writeControl writeTime; }''']
    surf = []
    for nm, pl in spec['planes'].items():
        pt, nv = pl['point'], pl['normal']
        cut = f'type cuttingPlane; point ({pt[0]} {pt[1]} {pt[2]}); normal ({nv[0]} {nv[1]} {nv[2]}); interpolate false;'
        fos.append(f''' pt_{nm} {{ type surfaceFieldValue; libs (fieldFunctionObjects); writeControl writeTime; log true; regionType sampledSurface;
   name {nm}; sampledSurfaceDict {{ {cut} }} operation areaAverage; fields (total(p) p); writeFields false; }}''')
        fos.append(f''' q_{nm} {{ type surfaceFieldValue; libs (fieldFunctionObjects); writeControl writeTime; log true; regionType sampledSurface;
   name {nm}Q; sampledSurfaceDict {{ {cut} }} operation areaNormalIntegrate; fields (U); writeFields false; }}''')
        surf.append(f'{nm} {{ {cut} }}')
    fos.append(' meas { type surfaces; libs (sampling); writeControl writeTime; surfaceFormat raw; fields (U p total(p)); surfaces { %s } }' % ' '.join(surf))
    it = spec.get('iterations', 600)
    W('system/controlDict', 'dictionary', 'controlDict', f'''application simpleFoam; startFrom latestTime; startTime 0; stopAt endTime; endTime {it}; deltaT 1;
writeControl timeStep; writeInterval {it}; purgeWrite 1; writeFormat ascii; writePrecision 8; timeFormat general; runTimeModifiable true;
functions {{
{chr(10).join(fos)}
}}
''')
    W('system/fvSchemes', 'dictionary', 'fvSchemes', '''ddtSchemes { default steadyState; } gradSchemes { default cellLimited Gauss linear 1; }
divSchemes { default none; div(phi,U) bounded Gauss linearUpwindV grad(U); div(phi,k) bounded Gauss upwind; div(phi,omega) bounded Gauss upwind;
 div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear limited 0.5; } interpolationSchemes { default linear; } snGradSchemes { default limited 0.5; }
wallDist { method meshWave; }
''')
    W('system/fvSolution', 'dictionary', 'fvSolution', '''solvers { p { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.05; }
 "(U|k|omega)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-7; relTol 0.1; } }
SIMPLE { nNonOrthogonalCorrectors 1; consistent true; residualControl { p 1e-5; U 1e-6; "(k|omega)" 1e-6; } }
relaxationFactors { equations { U 0.7; ".*" 0.7; } fields { p 0.3; } }
''')
    W('system/decomposeParDict', 'dictionary', 'decomposeParDict', 'numberOfSubdomains %d; method scotch;\n' % spec.get('processors', 4))
    ip, op = spec['inlet']['patch'], spec['outlet']['patch']; wl = '|'.join(walls)
    W('0/p', 'volScalarField', 'p', f'''dimensions [0 2 -2 0 0 0 0]; internalField uniform 0;
boundaryField {{ {ip} {{ type zeroGradient; }} {op} {{ type fixedValue; value uniform 0; }} "({wl})" {{ type zeroGradient; }} }}
''')
    W('0/U', 'volVectorField', 'U', f'''dimensions [0 1 -1 0 0 0 0]; internalField uniform (0 0 0);
boundaryField {{ {ip} {{ type fixedValue; value uniform (0 0 0); }} {op} {{ type pressureInletOutletVelocity; value uniform (0 0 0); }} "({wl})" {{ type noSlip; }} }}
''')
    tk = spec.get('turbulence', {}); I = tk.get('intensity', 0.05); ml = tk.get('mixing_length', 0.003)
    W('0/k', 'volScalarField', 'k', f'''dimensions [0 2 -2 0 0 0 0]; internalField uniform 0.01;
boundaryField {{ {ip} {{ type turbulentIntensityKineticEnergyInlet; intensity {I}; value uniform 0.01; }}
 {op} {{ type inletOutlet; inletValue uniform 0.01; value uniform 0.01; }} "({wl})" {{ type kqRWallFunction; value uniform 0.01; }} }}
''')
    W('0/omega', 'volScalarField', 'omega', f'''dimensions [0 0 -1 0 0 0 0]; internalField uniform 100;
boundaryField {{ {ip} {{ type turbulentMixingLengthFrequencyInlet; mixingLength {ml}; value uniform 100; }}
 {op} {{ type inletOutlet; inletValue uniform 100; value uniform 100; }} "({wl})" {{ type omegaWallFunction; value uniform 100; }} }}
''')
    W('0/nut', 'volScalarField', 'nut', f'''dimensions [0 2 -1 0 0 0 0]; internalField uniform 0;
boundaryField {{ {ip} {{ type calculated; value uniform 0; }} {op} {{ type calculated; value uniform 0; }} "({wl})" {{ type nutkWallFunction; value uniform 0; }} }}
''')
    spec = dict(spec, _meta=meta)
    json.dump(spec, open(os.path.join(case, 'spec.json'), 'w'), indent=1)
    return meta


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('spec'); ap.add_argument('case'); ap.add_argument('--set', action='append', default=[])
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    for kv in a.set:
        key, val = kv.split('=', 1); set_path(spec, key, json.loads(val))
    print(json.dumps(write_case(spec, a.case, os.path.dirname(os.path.abspath(a.spec)))))
