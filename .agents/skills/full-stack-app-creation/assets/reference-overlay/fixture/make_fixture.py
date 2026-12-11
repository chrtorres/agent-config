"""Synthetic reference-overlay fixture with known ground truth (Blender 4.5, headless).

blender -b --factory-startup --python-exit-code 1 --python make_fixture.py -- --out <dir>

Builds a toy figure from primitives. The "truth" figure is rendered from a fixed camera as the
reference photo, plus a hard-edged silhouette mask and the 2D pixel position of every landmark.
Candidate figures (deliberately wrong v1, nearly right v2, and the truth itself as an alignment
control) are exported as GLB with one empty per landmark named lm_<name>. For each candidate the
script also renders its own hard mask and projects its landmarks, so a host script can compute the
expected IoU and residuals independently of the browser.
"""
import json, math, os, sys
import bpy
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

W, H = 1200, 900
LANDMARKS = {  # name: (role, part, local point on that part in metres)
    "head_top": ("fit", "head", (0, 0, 1)),
    "nose": ("fit", "nose", (0, 0, 0)),
    "hand_l": ("fit", "arm_l", (0, 0, -1)),
    "hand_r": ("fit", "arm_r", (0, 0, -1)),
    "base_front": ("fit", "base", (0, -1, 1)),
    "shoulder_l": ("holdout", "arm_l", (0, 0, 1)),
    "shoulder_r": ("holdout", "arm_r", (0, 0, 1)),
    "base_left": ("holdout", "base", (-1, 0, 1)),
    "belly": ("holdout", "body", (0, -1, 0)),
}
TRUTH = dict(head_scale=1.0, body_height=1.0, arm_angle=25.0, head_offset_x=0.0)
VARIANTS = {
    "truth": TRUTH,
    "v1": dict(head_scale=1.18, body_height=1.10, arm_angle=38.0, head_offset_x=0.04),
    "v2": dict(head_scale=1.04, body_height=1.02, arm_angle=27.0, head_offset_x=0.0),
}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = 0.55
    m.diffuse_color = (*rgb, 1)
    return m


def prim(kind, name, loc, scale, rot=(0, 0, 0), material=None, **kw):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(location=loc, rotation=rot, **kw)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    if material:
        o.data.materials.append(material)
    bpy.ops.object.shade_smooth() if kind in ("uv_sphere", "cylinder") else None
    return o


def build(p):
    """Toy figure: base disc, body, head, nose, two arms. Returns {part: object}."""
    m_body, m_head, m_base = mat("body", (0.80, 0.30, 0.20)), mat("head", (0.95, 0.80, 0.60)), mat("base", (0.25, 0.30, 0.40))
    bh = 0.6 * p["body_height"]
    parts = {}
    parts["base"] = prim("cylinder", "base", (0, 0, 0.04), (0.35, 0.35, 0.04), material=m_base, vertices=64)
    parts["body"] = prim("cylinder", "body", (0, 0, 0.08 + bh / 2), (0.18, 0.15, bh / 2), material=m_body, vertices=48)
    r = 0.16 * p["head_scale"]
    hz = 0.08 + bh + r * 0.95
    parts["head"] = prim("uv_sphere", "head", (p["head_offset_x"], 0, hz), (r, r, r), material=m_head, segments=48, ring_count=24)
    parts["nose"] = prim("uv_sphere", "nose", (p["head_offset_x"], -r * 1.02, hz), (0.03, 0.03, 0.03), material=m_head, segments=16, ring_count=8)
    sz = 0.08 + bh * 0.9
    for side, s in (("l", -1), ("r", 1)):
        a = math.radians(p["arm_angle"]) * s
        L = 0.24
        # arm hangs from the shoulder, rotated outward about Y by the arm angle
        cx, cz = s * 0.20 + math.sin(a) * L, sz - math.cos(a) * L
        parts[f"arm_{side}"] = prim("cylinder", f"arm_{side}", (cx, 0, cz), (0.045, 0.045, L), rot=(0, a, 0), material=m_body, vertices=32)
    bpy.context.view_layer.update()
    return parts


def add_landmarks(parts):
    out = {}
    for name, (role, part, local) in LANDMARKS.items():
        o = parts[part]
        w = o.matrix_world @ Vector(local)
        e = bpy.data.objects.new(f"lm_{name}", None)
        e.location = w
        e.empty_display_size = 0.02
        bpy.context.scene.collection.objects.link(e)
        out[name] = w
    return out


def camera():
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.scene.collection.objects.link(cam)
    cam.data.lens = 50
    cam.data.sensor_width = 36
    cam.data.sensor_fit = "AUTO"
    cam.location = (1.15, -2.55, 1.05)
    target = Vector((0.0, 0.0, 0.55))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    bpy.context.view_layer.update()
    return cam


def scene_setup(mask):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sc.render.film_transparent = False
    sc.world = sc.world or bpy.data.worlds.new("w")
    if mask:
        sc.display.render_aa = "OFF"
        sh.light = "FLAT"
        sh.color_type = "SINGLE"
        sh.single_color = (1, 1, 1)
        sh.background_type = "WORLD"
        sc.world.color = (0, 0, 0)
        sh.show_shadows = sh.show_cavity = sh.show_object_outline = False
        sc.view_settings.view_transform = "Standard"
    else:
        sc.display.render_aa = "16"
        sh.light = "STUDIO"
        sh.color_type = "MATERIAL"
        sh.show_shadows = True
        sh.show_cavity = True
        sh.background_type = "WORLD"
        sc.world.color = (0.30, 0.33, 0.38)
        sc.view_settings.view_transform = "Standard"


def render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def project(cam, pts):
    sc = bpy.context.scene
    out = {}
    for k, w in pts.items():
        c = world_to_camera_view(sc, cam, w)
        out[k] = [round(c.x * W, 3), round((1 - c.y) * H, 3)]
    return out


def camera_gltf(cam):
    """Blender camera -> glTF/three.js frame (Z-up to Y-up: (x, y, z) -> (x, z, -y)). Both cameras look down
    their local -Z with +Y up, so only the world conversion is needed."""
    m = Matrix.Rotation(-math.pi / 2, 4, "X") @ cam.matrix_world
    loc, rot, _ = m.decompose()
    sw = cam.data.sensor_width  # AUTO fit uses the larger image dimension (width here)
    yfov = 2 * math.atan((sw / 2) * (H / W) / cam.data.lens)
    return {"position": [round(x, 6) for x in loc], "quaternion_xyzw": [round(x, 8) for x in (rot.x, rot.y, rot.z, rot.w)],
            "yfov_deg": round(math.degrees(yfov), 6), "near": 0.01, "far": 100.0}


def main():
    out = sys.argv[sys.argv.index("--") + 1:][1]
    os.makedirs(out, exist_ok=True)
    expected = {"image": [W, H], "candidates": {}}
    for label, p in VARIANTS.items():
        reset()
        parts = build(p)
        lms = add_landmarks(parts)
        cam = camera()
        if label == "truth":
            # reference photo: truth figure on a floor, studio light; then its hard mask without the floor
            bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
            floor = bpy.context.object
            floor.data.materials.append(mat("floor", (0.72, 0.70, 0.66)))
            scene_setup(mask=False)
            render(os.path.join(out, "reference.png"))
            bpy.data.objects.remove(floor)
            scene_setup(mask=True)
            render(os.path.join(out, "reference-mask.png"))
            ref2d = project(cam, lms)
            expected["camera"] = camera_gltf(cam)
            expected["reference_landmarks"] = ref2d
        scene_setup(mask=True)
        render(os.path.join(out, f"mask-{label}.png"))
        expected["candidates"][label] = {"params": p, "landmarks_px": project(cam, lms)}
        bpy.ops.object.select_all(action="DESELECT")
        for o in bpy.context.scene.objects:
            o.select_set(o.type in ("MESH", "EMPTY"))
        bpy.ops.export_scene.gltf(filepath=os.path.join(out, f"{label}.glb"), use_selection=True,
                                  export_cameras=False, export_lights=False)
    expected["roles"] = {k: v[0] for k, v in LANDMARKS.items()}
    # Expected scores, computed here (Blender's NumPy) so the browser result can be checked against an
    # independent path: IoU of hard masks, and pixel distance between projected and reference landmarks.
    import numpy as np

    def load_mask(name):
        img = bpy.data.images.load(os.path.join(out, name))
        a = np.array(img.pixels[:], dtype=np.float32).reshape(img.size[1], img.size[0], -1)[::-1]
        bpy.data.images.remove(img)
        return a[..., 0] > 0.5

    ref = load_mask("reference-mask.png")
    for label, c in expected["candidates"].items():
        m = load_mask(f"mask-{label}.png")
        c["silhouette_iou"] = round(float((m & ref).sum() / (m | ref).sum()), 5)
        c["residual_px"] = {k: round(math.dist(c["landmarks_px"][k], expected["reference_landmarks"][k]), 3)
                            for k in LANDMARKS}
    json.dump(expected, open(os.path.join(out, "fixture-truth.json"), "w"), indent=1)
    print("fixture written", out)


main()
