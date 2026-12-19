"""Pencil-shaded oblique view of a height map (numpy + OpenCV). Returns an RGBA image for Sheet.image().
Only the top surface is known: undercuts and the underside are not shown."""
import cv2, numpy as np
def render(h, body, red, dark, x0, y1, res, size, scale, yaw, el, centre):
    """h: heights in mm (0 outside the part); body/red/dark: 0-1 masks; same grid: x0 left, y1 top, res px/mm.
    size = working px (returned at half size), scale = working px per mm, yaw/el = view angles in degrees, centre = point in the middle of the view."""
    top = float(h.max())+.5
    W, H = size; yaw, el = np.radians(yaw), np.radians(el)
    right = np.array([np.cos(yaw), np.sin(yaw), 0]); fwd = np.array([-np.sin(yaw), np.cos(yaw), 0])     # fwd = away from the viewer
    d = fwd*np.cos(el)-np.array([0, 0, np.sin(el)]); up = fwd*np.sin(el)+np.array([0, 0, np.cos(el)])
    sx, sy = np.meshgrid((np.arange(W)-W/2)/scale, (H/2-np.arange(H))/scale)
    P0 = np.array(centre)+sx[..., None]*right+sy[..., None]*up; P0 = P0+((top-P0[..., 2])/d[2])[..., None]*d
    def look(m, p):
        return cv2.remap(m, ((p[..., 0]-x0)*res).astype(np.float32), ((y1-p[..., 1])*res).astype(np.float32), cv2.INTER_LINEAR, borderValue=0)
    hf = (h*body).astype(np.float32); dt = .1/np.sin(el); t = np.full((H, W), np.nan); live = np.ones((H, W), bool)
    for i in range(int(top/.1)+2):
        p = P0+d*(i*dt); hit = live & (p[..., 2] <= look(hf, p)) & (look(hf, p) > .05); t[hit] = i*dt; live &= ~hit
    solid = ~np.isnan(t); lo, hi = np.where(solid, t-dt, 0), np.where(solid, t, 0)
    for _ in range(6):
        m = (lo+hi)/2; p = P0+d*m[..., None]; inn = p[..., 2] <= look(hf, p); hi = np.where(inn, m, hi); lo = np.where(inn, lo, m)
    p = P0+d*hi[..., None]; q = np.dstack([cv2.GaussianBlur(p[..., i].astype(np.float32), (0, 0), 1.3) for i in range(3)])
    n = np.cross(np.gradient(q, axis=1), -np.gradient(q, axis=0)); n /= np.linalg.norm(n, axis=2, keepdims=True)+1e-9
    L = np.array([-.45, .35, .82]); L /= np.linalg.norm(L); tone = np.clip(1.02-(n@L), 0, 1)*.95
    tone = np.where(solid, tone, 0); eng = (look(dark.astype(np.float32), p) > .5) & solid; rd = (look(red.astype(np.float32), p) > .5) & solid
    tone = np.where(eng, np.maximum(tone, .72), tone)
    g = P0+d*((P0[..., 2])/np.sin(el))[..., None]                                    # ground plane: soft cast shadow
    sh = sum(look(body.astype(np.float32), g-np.array([.55, -.43, 0])*k) for k in (2, 5, 8, 11))/4; tone = np.where(solid, tone, sh*.42)
    rng = np.random.default_rng(3); nz = cv2.GaussianBlur(rng.normal(size=(H, W)).astype(np.float32), (0, 0), 14); nz /= nz.std(); fine = cv2.GaussianBlur(rng.normal(size=(H, W)).astype(np.float32), (0, 0), 1.1); fine /= fine.std()
    u, v = np.meshgrid(np.arange(W), np.arange(H)); a = np.zeros((H, W), np.float32)
    for ang, per, thr in ((-35, 11, .10), (38, 11, .34), (-70, 9, .52), (8, 8, .68)):
        r = np.radians(ang); c = (u*np.sin(r)+v*np.cos(r)+nz*1.6)/per; band = np.abs(c-np.floor(c)-.5)*per
        w = np.clip((tone-thr)*6, 0, 2.3); a = np.maximum(a, np.clip(w-band+.5, 0, 1)*(w > .05)*np.clip(.5+tone*.45+fine*.12, 0, 1))
    def jump(m, th): return (cv2.morphologyEx(m.astype(np.float32), cv2.MORPH_GRADIENT, np.ones((3, 3))) > th)
    line = jump(solid, .5) | (jump(hi, .9) & solid) | jump(eng | rd, .5); line = cv2.GaussianBlur(line.astype(np.float32), (0, 0), .8)
    nn = np.dstack([cv2.GaussianBlur(n[..., i].astype(np.float32), (0, 0), 1) for i in range(3)]); crease = np.sqrt(sum(cv2.Sobel(nn[..., i], cv2.CV_32F, 1, 0)**2+cv2.Sobel(nn[..., i], cv2.CV_32F, 0, 1)**2 for i in range(3)))
    a = np.maximum(a, np.clip(line*1.1+fine*.08*line, 0, .95)); a = np.maximum(a, np.where(solid, np.clip((crease-.7)*.55, 0, .55), 0))
    col = np.where(rd[..., None], (43, 50, 179), (50, 47, 47)).astype(np.uint8)
    return cv2.resize(np.dstack([col, (a*255).astype(np.uint8)]), (W//2, H//2), interpolation=cv2.INTER_AREA)
