"""Make a PrusaSlicer project (3MF) that forces supports onto chosen places, for example branch supports along a curved lower edge
that the slicer's automatic detection skips.
  support_3mf.py part.stl out.3mf x0,x1,y0,y1,z0,z1 [more boxes]        boxes in the STL's own coordinates, inside the part's bounds
Only downward-facing surfaces inside the boxes get support. Keep the boxes off faces and holes that must stay clean.
PrusaSlicer re-centres every extra volume on its own bounding box, which shifts a small marker; two 0.02 mm specks in opposite corners
give the marker the part's bounding box, so it stays where you put it."""
import sys
import zipfile
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from compare_model import read_stl

CUBE = ((0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7))


def build(tri, boxes):
    V, idx, T = [], {}, []
    for t in tri.round(5).tolist():
        ids = []
        for p in map(tuple, t):
            if p not in idx:
                idx[p] = len(V); V.append(p)
            ids.append(idx[p])
        if len(set(ids)) == 3: T.append(tuple(ids))
    vols = [(0, len(T)-1, "ModelPart")]
    lo, hi, e = [min(v[i] for v in V) for i in range(3)], [max(v[i] for v in V) for i in range(3)], .02
    for b in boxes:
        if any(b[2*i] < lo[i]-1e-6 or b[2*i+1] > hi[i]+1e-6 or b[2*i] >= b[2*i+1] for i in range(3)):
            raise ValueError(f"box {b} must be min,max pairs inside the part: x {lo[0]:g}..{hi[0]:g}, y {lo[1]:g}..{hi[1]:g}, z {lo[2]:g}..{hi[2]:g}")
    if boxes:
        s = len(T)
        specks = [tuple(c for i in range(3) for c in (lo[i], lo[i]+e)), tuple(c for i in range(3) for c in (hi[i]-e, hi[i]))]
        for x0, x1, y0, y1, z0, z1 in list(boxes)+specks:
            n = len(V)
            V += [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            T += [tuple(n+i for i in t) for t in CUBE]
        vols.append((s, len(T)-1, "SupportEnforcer"))
    return V, T, vols


def write(path, V, T, vols):
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
             'xmlns:slic3rpe="http://schemas.slic3r.org/3mf/2017/06">\n<metadata name="slic3rpe:Version3mf">1</metadata>\n<resources><object id="1" type="model"><mesh><vertices>'
             + "".join('<vertex x="%g" y="%g" z="%g"/>' % tuple(v) for v in V)+"</vertices><triangles>"
             + "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % t for t in T)+'</triangles></mesh></object></resources>\n<build><item objectid="1" printable="1"/></build></model>')
    vol = "".join(f'<volume firstid="{a}" lastid="{b}"><metadata type="volume" key="name" value="{t}"/><metadata type="volume" key="volume_type" value="{t}"/>'
                  '<metadata type="volume" key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/></volume>' for a, b, t in vols)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)
        z.writestr("Metadata/Slic3r_PE_model.config", f'<?xml version="1.0" encoding="UTF-8"?>\n<config><object id="1" instances_count="1"><metadata type="object" key="name" value="part"/>{vol}</object></config>')


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    try:
        write(sys.argv[2], *build(read_stl(sys.argv[1]), [tuple(map(float, a.split(","))) for a in sys.argv[3:]]))
    except ValueError as err:
        raise SystemExit(str(err))
    print(f"{sys.argv[2]}: {len(sys.argv)-3} support box(es)")
