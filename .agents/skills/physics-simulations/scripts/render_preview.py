"""Render flow previews for a finished case: speed maps on two sections through the flow axis plus an end-on swirl map
at one plane, with in-plane arrows, on fixed colour scales so several designs compare directly.

Step 1 (needs Docker): samples the latest time on extra cutting planes:
  python3 render_preview.py sample <case> --origin x y z --axis x y z [--planes name ...]
Step 2 (numpy + scipy + Pillow): python3 render_preview.py render <case> --out preview.png --title "..." [--vmax 8]
  [--swirl-plane name --swirl-centre x y z] [--note "line"] [--note "line"]
Step 3 (optional): python3 render_preview.py sheet out.png a.png b.png ...   (stacks previews vertically)
"""
import os, sys, glob, json, math, argparse, subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
VIRIDIS = [(68, 1, 84), (59, 82, 139), (33, 145, 140), (94, 201, 98), (253, 231, 37)]
DIVERGE = [(33, 102, 172), (146, 197, 222), (247, 247, 247), (244, 165, 130), (178, 24, 43)]


def lut(stops, t):
    t = np.clip(np.nan_to_num(t), 0, 1) * (len(stops) - 1); i = np.minimum(t.astype(int), len(stops) - 2); f = (t - i)[..., None]
    a = np.array(stops)[i]; b = np.array(stops)[i + 1]
    return (a + (b - a) * f).astype(np.uint8)


def sample(case, origin, axis, extra):
    ax = np.array(axis, float); ax /= np.linalg.norm(ax)
    e1 = np.cross(ax, [0, 0, 1] if abs(ax[2]) < 0.9 else [1, 0, 0]); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
    planes = {'secA': e2, 'secB': e1}
    surf = ' '.join('%s { type cuttingPlane; point (%g %g %g); normal (%g %g %g); interpolate false; }' % (n, *origin, *v) for n, v in planes.items())
    body = ('FoamFile { version 2.0; format ascii; class dictionary; object previewDict; }\n'
            'functions { preview { type surfaces; libs (sampling); surfaceFormat raw; fields (U p); surfaces { %s } } }\n' % surf)
    open(os.path.join(case, 'system', 'previewDict'), 'w').write(body)
    json.dump(dict(origin=list(origin), axis=ax.tolist(), e1=e1.tolist(), e2=e2.tolist()), open(os.path.join(case, 'preview.json'), 'w'))
    subprocess.run([os.path.join(HERE, 'foam.sh'), case, "postProcess -dict system/previewDict -latestTime -fields '(U p)' > log.preview 2>&1"], check=True)


def read_raw(path):
    a = np.loadtxt(path, comments='#'); return a[:, :3], a[:, 3:6]


def latest(case, fo, name, field='U'):
    fs = sorted(glob.glob(os.path.join(case, 'postProcessing', fo, '*', name, '%s_%s.raw' % (field, name))) +
                glob.glob(os.path.join(case, 'postProcessing', fo, '*', '%s_%s.raw' % (field, name))))
    return fs[-1] if fs else None


def raster(u, v, vals, res, extent=None, gap=None):
    from scipy.interpolate import griddata
    from scipy.spatial import cKDTree
    x0, x1, y0, y1 = extent or (u.min(), u.max(), v.min(), v.max())
    gx, gy = np.meshgrid(np.arange(x0, x1, res), np.arange(y1, y0, -res))
    img = griddata((u, v), vals, (gx, gy), method='linear')
    tree = cKDTree(np.c_[u, v]); spacing = tree.query(np.c_[u, v], k=2)[0][:, 1]      # local cell size around each sample
    d4, i4 = tree.query(np.c_[gx.ravel(), gy.ravel()], k=4); d = d4[:, 0]
    lim = gap if gap else np.maximum(0.8 * spacing[i4].max(axis=1), 1.5 * res)         # holes (walls, vanes, cone) stay empty
    mask = (d > lim).reshape(gx.shape) | np.isnan(img)
    return img, mask, (x0, x1, y0, y1), gx, gy


def arrow(d, x, y, du, dv, L, col):
    ex, ey = x + du * L, y + dv * L; n = math.hypot(ex - x, ey - y)
    if n < 1.5: d.ellipse([x - 1, y - 1, x + 1, y + 1], fill=col); return
    d.line([(x, y), (ex, ey)], fill=col, width=1)
    ux, uy = (ex - x) / n, (ey - y) / n; h = min(4.0, 0.4 * n)
    d.polygon([(ex, ey), (ex - h * ux + h * 0.5 * uy, ey - h * uy - h * 0.5 * ux), (ex - h * ux - h * 0.5 * uy, ey - h * uy + h * 0.5 * ux)], fill=col)


def panel(P, U, e_u, e_v, vmax, res, title, w_px=360, vclip=None):
    from PIL import Image, ImageDraw
    if vclip is not None: keep = P @ e_v <= vclip; P, U = P[keep], U[keep]
    u = P @ e_u; v = P @ e_v; uu = U @ e_u; vv = U @ e_v
    speed = np.linalg.norm(U, axis=1)
    img, mask, ext, gx, gy = raster(u, v, speed, res)
    rgb = lut(VIRIDIS, img / vmax); rgb[mask] = (245, 241, 232)
    im = Image.fromarray(rgb); s = w_px / im.width; im = im.resize((w_px, max(1, int(im.height * s))), Image.NEAREST)
    d = ImageDraw.Draw(im)
    step = max(1, int(round(5e-3 / res)))
    gu = raster(u, v, uu, res, ext)[0]; gv = raster(u, v, vv, res, ext)[0]
    for i in range(step // 2, gx.shape[0], step):
        for j in range(step // 2, gx.shape[1], step):
            if mask[i, j] or np.isnan(gu[i, j]): continue
            arrow(d, j * s, i * s, gu[i, j], -gv[i, j], step * s * 0.9 / max(vmax / 2, 1e-9), (255, 255, 255))
    return im, title


def swirl_panel(P, U, centre, axis, res, title, w_px=300, vt_max=4.0):
    from PIL import Image, ImageDraw
    ax = np.array(axis, float); ax /= np.linalg.norm(ax)
    e1 = np.cross(ax, [0, 0, 1] if abs(ax[2]) < 0.9 else [1, 0, 0]); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
    if abs(ax[2]) > 0.9: e1, e2 = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    D = P - np.array(centre); u = D @ e1; v = D @ e2
    R = D - np.outer(D @ ax, ax); r = np.linalg.norm(R, axis=1) + 1e-12; T = np.cross(ax, R) / r[:, None]
    vt = np.sum(U * T, axis=1)
    img, mask, ext, gx, gy = raster(u, v, vt, res)
    rgb = lut(DIVERGE, 0.5 + img / (2 * vt_max)); rgb[mask] = (245, 241, 232)
    im = Image.fromarray(rgb); s = w_px / im.width; im = im.resize((w_px, max(1, int(im.height * s))), Image.NEAREST)
    d = ImageDraw.Draw(im); uu = U @ e1; vv = U @ e2
    gu = raster(u, v, uu, res, ext)[0]; gv = raster(u, v, vv, res, ext)[0]; step = max(1, int(round(4e-3 / res)))
    for i in range(step // 2, gx.shape[0], step):
        for j in range(step // 2, gx.shape[1], step):
            if mask[i, j] or np.isnan(gu[i, j]): continue
            arrow(d, j * s, i * s, gu[i, j], -gv[i, j], step * s * 0.9 / vt_max, (20, 20, 20))
    return im, title


def colorbar(stops, w, h, lo, hi, label):
    from PIL import Image, ImageDraw
    t = np.linspace(0, 1, w)[None, :].repeat(h, 0); im = Image.new('RGB', (w + 120, h + 30), (255, 255, 255))
    im.paste(Image.fromarray(lut(stops, t)), (0, 0)); d = ImageDraw.Draw(im)
    d.text((0, h + 4), f'{lo:g}', fill=(40, 40, 40)); d.text((w - 20, h + 4), f'{hi:g}', fill=(40, 40, 40)); d.text((w + 8, 2), label, fill=(40, 40, 40))
    return im


def render(case, out, title, vmax, swirl_plane, swirl_centre, notes, res=2.5e-4, vclip=None):
    from PIL import Image, ImageDraw
    pj = json.load(open(os.path.join(case, 'preview.json'))); ax = np.array(pj['axis']); e1 = np.array(pj['e1']); e2 = np.array(pj['e2'])
    tiles = []
    for nm, e_u in (('secA', e1), ('secB', e2)):
        f = latest(case, 'preview', nm)
        if f: P, U = read_raw(f); tiles.append(panel(P, U, e_u, ax, vmax, res, 'section %s (flow up)' % ('1' if nm == 'secA' else '2'), vclip=vclip))
    if swirl_plane:
        f = latest(case, 'meas', swirl_plane)
        if f: P, U = read_raw(f); tiles.append(swirl_panel(P, U, swirl_centre, ax, res, 'end view at %s: swirl' % swirl_plane))
    H = max(t[0].height for t in tiles) + 110 + 22 * len(notes); W = sum(t[0].width for t in tiles) + 20 * (len(tiles) + 1)
    sheet = Image.new('RGB', (max(W, 900), H), (255, 255, 255)); d = ImageDraw.Draw(sheet)
    d.text((20, 10), title, fill=(20, 20, 20)); x = 20
    for im, tt in tiles:
        sheet.paste(im, (x, 40)); d.text((x, 26), tt, fill=(60, 60, 60)); x += im.width + 20
    y = 46 + max(t[0].height for t in tiles)
    sheet.paste(colorbar(VIRIDIS, 220, 12, 0, vmax, 'air speed m/s'), (20, y))
    sheet.paste(colorbar(DIVERGE, 220, 12, -4, 4, 'swirl speed m/s (+ = fan direction)'), (420, y))
    for i, n in enumerate(notes): d.text((20, y + 50 + 22 * i), n, fill=(20, 20, 20))
    sheet.save(out); return out


def stack(out, files):
    from PIL import Image
    ims = [Image.open(f) for f in files]; W = max(i.width for i in ims); H = sum(i.height for i in ims)
    s = Image.new('RGB', (W, H), (255, 255, 255)); y = 0
    for i in ims: s.paste(i, (0, y)); y += i.height
    s.save(out); return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    a1 = sp.add_parser('sample'); a1.add_argument('case'); a1.add_argument('--origin', nargs=3, type=float, default=[0, 0, 0]); a1.add_argument('--axis', nargs=3, type=float, default=[0, 0, 1])
    a2 = sp.add_parser('render'); a2.add_argument('case'); a2.add_argument('--out', required=True); a2.add_argument('--title', default='')
    a2.add_argument('--vmax', type=float, default=8.0); a2.add_argument('--swirl-plane'); a2.add_argument('--swirl-centre', nargs=3, type=float, default=[0, 0, 0])
    a2.add_argument('--note', action='append', default=[]); a2.add_argument('--clip', type=float, help='crop sections above this axial position (m)')
    a3 = sp.add_parser('sheet'); a3.add_argument('out'); a3.add_argument('files', nargs='+')
    a = ap.parse_args()
    if a.cmd == 'sample': sample(a.case, a.origin, a.axis, [])
    elif a.cmd == 'render': print(render(a.case, a.out, a.title, a.vmax, a.swirl_plane, a.swirl_centre, a.note, vclip=a.clip))
    else: print(stack(a.out, a.files))
