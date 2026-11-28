"""Blender side of recreate.py: build a shot from a recipe and render its frames.

  blender -b --factory-startup --python blender_scene.py -- RECIPE.json FRAMES_DIR SETTINGS.json

The scene is small on purpose: a physical sky (Nishita) with a matching sun,
a paved ground plane, optional box blocks, and a mannequin made of rounded
segments placed on the recipe's 33 body landmarks every frame (linear
keyframes, so motion blur follows the motion). The camera uses the recipe's
lens: Cycles' equidistant fisheye or an ordinary rectilinear lens, with the
same axes and focal convention as recreate.py's projection, so a rendered
point lands where recreate.project says it will. Fixed seed and sample count
make renders repeatable.
"""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--")+1:]
recipe = json.loads(Path(argv[0]).read_text())
out_dir = Path(argv[1])
settings = json.loads(Path(argv[2]).read_text()) if len(argv) > 2 else {}
out_dir.mkdir(parents=True, exist_ok=True)

frame, camera, performer, light = recipe["frame"], recipe["camera"], recipe["performer"], recipe["light"]
render_cfg = dict({"samples": 24, "seed": 7, "motion_blur": .5}, **(recipe.get("render") or {}))
scale = float(settings.get("scale") or 1.)
samples = int(settings.get("samples") or render_cfg["samples"])
motion = performer["motion"]
count = len(motion["root"])
if settings.get("frames"):
    count = min(count, int(settings["frames"]))
H = performer["height_m"]

# ------------------------------------------------------------------ scene and render settings
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
device = "CPU"
# Settings "device": "cpu" forces the CPU (for machines without a supported GPU). Re-rendering a recipe gives the
# same frames to within one level (of 255) on a few hundredths of a percent of pixels on either device: Cycles'
# denoiser and GPU arithmetic are not bit-reproducible, so exact byte equality is not promised.
for kind in (() if settings.get("device") == "cpu" else ("OPTIX", "CUDA")):
    try:
        prefs.compute_device_type = kind
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            device = "GPU"
            break
    except TypeError:
        continue
scene.cycles.device = device
# Keep scene data on the device between frames and denoise on the GPU when there is one.
scene.render.use_persistent_data = True
if device == "GPU" and prefs.compute_device_type == "OPTIX":
    scene.cycles.denoiser = "OPTIX"
scene.cycles.samples = samples
scene.cycles.seed = int(render_cfg["seed"])
scene.cycles.use_denoising = settings.get("denoise", True)
scene.cycles.max_bounces = 6
scene.render.resolution_x = max(16, int(round(frame["width"]*scale/2))*2)
scene.render.resolution_y = max(16, int(round(frame["height"]*scale/2))*2)
scene.render.resolution_percentage = 100
scene.render.fps = int(round(frame["fps"]))
scene.render.fps_base = scene.render.fps/frame["fps"]
scene.render.use_motion_blur = render_cfg["motion_blur"] > 0
scene.render.motion_blur_shutter = max(.01, float(render_cfg["motion_blur"]))
scene.render.image_settings.file_format = "PNG"
# Layer mode ("layer": "performer"): transparent film, and the ground only catches the performer's shadow,
# so the frames can be composited over real footage.
layer = settings.get("layer") == "performer"
scene.render.image_settings.color_mode = "RGBA" if layer else "RGB"
scene.render.film_transparent = layer
scene.render.filepath = str(out_dir/"f_")
scene.frame_start, scene.frame_end = 1, count
scene.view_settings.view_transform = render_cfg.get("view_transform", "AgX")

# ------------------------------------------------------------------ sky and sun
world = bpy.data.worlds.new("Sky")
scene.world = world
world.use_nodes = True
nodes, links = world.node_tree.nodes, world.node_tree.links
nodes.clear()
sky = nodes.new("ShaderNodeTexSky")
elevation, azimuth = math.radians(light["sun_elevation_deg"]), math.radians(light["sun_azimuth_deg"])
try:
    sky.sky_type = "NISHITA"
    sky.sun_elevation = elevation
    sky.sun_rotation = azimuth
    sky.air_density, sky.dust_density = 1., max(0., light.get("sky_turbidity", 2.2)-1.)
    sky.sun_disc = False
except (TypeError, AttributeError):
    sky.sky_type = "HOSEK_WILKIE"
    sky.sun_direction = (math.cos(elevation)*math.sin(azimuth), math.cos(elevation)*math.cos(azimuth), math.sin(elevation))
    sky.turbidity = light.get("sky_turbidity", 2.2)
background = nodes.new("ShaderNodeBackground")
background.inputs["Strength"].default_value = .35
output = nodes.new("ShaderNodeOutputWorld")
links.new(background.outputs["Background"], output.inputs["Surface"])
if light.get("sky_color"):
    # Measured sky: zenith takes the measured colour, the horizon a paler version of it.
    coords = nodes.new("ShaderNodeTexCoord")
    split = nodes.new("ShaderNodeSeparateXYZ")
    ramp = nodes.new("ShaderNodeValToRGB")
    compensation = settings.get("sky_compensation") or [1., 1., 1.]
    zenith = [c*k for c, k in zip(light["sky_color"], compensation)]
    pale = [(c*.45+.55*max(light["sky_color"]))*k for c, k in zip(light["sky_color"], compensation)]
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0., (*pale, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = .55, (*zenith, 1)
    links.new(coords.outputs["Generated"], split.inputs["Vector"])
    links.new(split.outputs["Z"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = 1.
else:
    links.new(sky.outputs["Color"], background.inputs["Color"])

sun_data = bpy.data.lights.new("Sun", "SUN")
sun_data.energy = light["sun_strength"]
sun_data.angle = math.radians(.53)
sun = bpy.data.objects.new("Sun", sun_data)
scene.collection.objects.link(sun)
# Point the lamp from the sun's direction (azimuth measured from +Y toward +X, as the sky texture does).
toward = -Vector((math.cos(elevation)*math.sin(azimuth), math.cos(elevation)*math.cos(azimuth), math.sin(elevation)))
sun.rotation_euler = toward.to_track_quat("-Z", "Y").to_euler()


def material(name, rgb, roughness=.6, subsurface=0.):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    if subsurface:
        bsdf.inputs["Subsurface Weight"].default_value = subsurface
        bsdf.inputs["Subsurface Radius"].default_value = (.9, .4, .25)
        bsdf.inputs["Subsurface Scale"].default_value = .01
    return mat


# ------------------------------------------------------------------ ground and blocks
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
ground = bpy.context.object
ground_mat = bpy.data.materials.new("Paving")
ground_mat.use_nodes = True
gn, gl = ground_mat.node_tree.nodes, ground_mat.node_tree.links
bsdf = gn["Principled BSDF"]
coords = gn.new("ShaderNodeTexCoord")
bricks = gn.new("ShaderNodeTexBrick")
slab = float(recipe["scene"].get("slab_m", .6))
bricks.inputs["Scale"].default_value = 1/slab
bricks.inputs["Brick Width"].default_value = 1.
bricks.inputs["Row Height"].default_value = 1.
bricks.inputs["Mortar Size"].default_value = .006/slab
bricks.offset = 0.
base = light["ground_color"]
bricks.inputs["Color1"].default_value = (*base, 1)
bricks.inputs["Color2"].default_value = (*(c*.93 for c in base), 1)
bricks.inputs["Mortar"].default_value = (*(c*.7 for c in base), 1)
noise = gn.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 40.
mix = gn.new("ShaderNodeMix")
mix.data_type = "RGBA"
mix.inputs["Factor"].default_value = .12
bump = gn.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = .15
gl.new(coords.outputs["Object"], bricks.inputs["Vector"])
gl.new(bricks.outputs["Color"], mix.inputs["A"])
gl.new(noise.outputs["Color"], mix.inputs["B"])
gl.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
gl.new(noise.outputs["Fac"], bump.inputs["Height"])
gl.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
bsdf.inputs["Roughness"].default_value = .8
ground.data.materials.append(ground_mat)
if layer:
    ground.is_shadow_catcher = True

for index, block in enumerate(recipe["scene"].get("blocks", [])):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(block["x"], block["y"], block["h"]/2))
    cube = bpy.context.object
    cube.scale = (block["w"], block["d"], block["h"])
    cube.data.materials.append(material(f"Block{index}", block.get("color", [.7, .7, .7]), .7))

# ------------------------------------------------------------------ mannequin
colors = performer["colors"]
mats = {name: material(name, rgb, .55 if name != "skin" else .45, .15 if name == "skin" else 0.)
        for name, rgb in colors.items()}


def capsule(name, radius, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=1, depth=2)
    body = bpy.context.object
    body.name = name
    bpy.ops.object.shade_smooth()
    body.data.materials.append(mat)
    body.rotation_mode = "QUATERNION"
    return body


def ball(name, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1)
    body = bpy.context.object
    body.name = name
    bpy.ops.object.shade_smooth()
    body.data.materials.append(mat)
    body.rotation_mode = "QUATERNION"
    return body


# (from, to, radius as a fraction of height, material)
LIMBS = [(11, 13, .042, "top"), (12, 14, .042, "top"), (13, 15, .033, "skin"), (14, 16, .033, "skin"),
         (23, 25, .07, "bottom"), (24, 26, .07, "bottom"), (25, 27, .05, "bottom"), (26, 28, .05, "bottom"),
         (29, 31, .04, "shoes"), (30, 32, .04, "shoes")]
JOINTS = [(11, .05, "top"), (12, .05, "top"), (13, .036, "skin"), (14, .036, "skin"), (15, .03, "skin"),
          (16, .03, "skin"), (25, .055, "bottom"), (26, .055, "bottom"), (27, .04, "bottom"), (28, .04, "bottom")]
limb_objects = [capsule(f"limb{i}", 1, mats[m]) for i, (_, _, _, m) in enumerate(LIMBS)]
joint_objects = [ball(f"joint{i}", mats[m]) for i, (_, _, m) in enumerate(JOINTS)]
torso = ball("torso", mats["top"])
pelvis = ball("pelvis", mats["bottom"])
head = ball("head", mats["skin"])
hair = ball("hair", mats["hair"])
hands = [ball("handL", mats["skin"]), ball("handR", mats["skin"])]


def frame_points(index):
    root = Vector(motion["root"][index])
    return [root+Vector(p) for p in motion["landmarks"][index]]


def segment_matrix(a, b, radius):
    axis = b-a
    length = max(axis.length, 1e-4)
    rotation = axis.normalized().to_track_quat("Z", "Y")
    return Matrix.LocRotScale((a+b)/2, rotation, Vector((radius, radius, length/2)))


def frame_matrix(origin, z_axis, x_hint, size):
    z = z_axis.normalized()
    x = (x_hint-z*x_hint.dot(z))
    x = x.normalized() if x.length > 1e-6 else z.orthogonal().normalized()
    y = z.cross(x)
    rotation = Matrix((x, y, z)).transposed().to_quaternion()
    return Matrix.LocRotScale(origin, rotation, Vector(size))


def place(obj, matrix, frame_number):
    location, rotation, size = matrix.decompose()
    obj.location, obj.rotation_quaternion, obj.scale = location, rotation, size
    obj.keyframe_insert("location", frame=frame_number)
    obj.keyframe_insert("rotation_quaternion", frame=frame_number)
    obj.keyframe_insert("scale", frame=frame_number)


for k in range(count):
    P = frame_points(k)
    n = k+1
    for obj, (a, b, r, _) in zip(limb_objects, LIMBS):
        place(obj, segment_matrix(P[a], P[b], r*H), n)
    for obj, (j, r, _) in zip(joint_objects, JOINTS):
        place(obj, Matrix.LocRotScale(P[j], None, Vector((r*H,)*3)), n)
    shoulders, hips = (P[11]+P[12])/2, (P[23]+P[24])/2
    across = P[11]-P[12]
    up = shoulders-hips
    chest = hips+up*.58
    place(torso, frame_matrix(chest, up, across, (across.length*.62, .075*H, up.length*.62)), n)
    hip_across = P[23]-P[24]
    place(pelvis, frame_matrix(hips+up*.04, up, hip_across, (hip_across.length*.85, .08*H, .085*H)), n)
    ears = (P[7]+P[8])/2
    face_up = ears-shoulders
    place(head, frame_matrix(ears, face_up, P[7]-P[8], (.058*H, .066*H, .074*H)), n)
    back = (ears-P[0]).normalized()
    place(hair, frame_matrix(ears+back*.012*H+face_up.normalized()*.012*H, face_up, P[7]-P[8],
                             (.061*H, .066*H, .072*H)), n)
    for obj, (wrist, index) in zip(hands, ((15, 19), (16, 20))):
        place(obj, frame_matrix((P[wrist]+P[index])/2, P[index]-P[wrist], P[0]-P[wrist], (.028*H, .016*H, .05*H)), n)

for obj in scene.objects:
    if obj.animation_data and obj.animation_data.action:
        action = obj.animation_data.action
        curves = getattr(action, "fcurves", None)
        if curves is None:   # layered actions (Blender 4.4+)
            curves = [c for action_layer in action.layers for strip in action_layer.strips
                      for bag in strip.channelbags for c in bag.fcurves]
        for curve in curves:
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"

# ------------------------------------------------------------------ camera
cam_data = bpy.data.cameras.new("Camera")
cam_data.sensor_fit = "HORIZONTAL"
cam_data.sensor_width = 36.
# Square pixels: the sensor has the frame's aspect.
cam_data.sensor_height = 36.*scene.render.resolution_y/scene.render.resolution_x
if camera["lens"] == "rectilinear":
    cam_data.type = "PERSP"
    cam_data.angle = math.radians(camera["fov_deg"])
else:
    # Equidistant fisheye written as a lens polynomial, theta = k1 * r (r in sensor mm), so the field of view
    # across the frame width is fov_deg while the image circle reaches past the corners, as an action camera's
    # frame does (Cycles' plain equidistant mode blacks out everything beyond fov/2).
    cam_data.type = "PANO"
    cam_data.panorama_type = "FISHEYE_LENS_POLYNOMIAL"
    cam_data.fisheye_polynomial_k0 = 0.
    cam_data.fisheye_polynomial_k1 = -math.radians(camera["fov_deg"])/2/(cam_data.sensor_width/2)
    cam_data.fisheye_polynomial_k2 = cam_data.fisheye_polynomial_k3 = cam_data.fisheye_polynomial_k4 = 0.
    cam_data.fisheye_fov = math.radians(359.)
cam_data.clip_start = .05
cam = bpy.data.objects.new("Camera", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
pitch, roll = math.radians(camera["pitch_deg"]), math.radians(camera.get("roll_deg", 0.))
forward = Vector((0, math.cos(pitch), math.sin(pitch)))
up = Vector((0, -math.sin(pitch), math.cos(pitch)))
right = Vector((1, 0, 0))
right, up = right*math.cos(roll)+up*math.sin(roll), up*math.cos(roll)-right*math.sin(roll)
# Blender cameras look down local -Z with local +Y up.
cam.matrix_world = Matrix.LocRotScale(Vector((0, 0, camera["height_m"])),
                                      Matrix((right, up, -forward)).transposed().to_quaternion(), None)
# A match-moved camera: per-frame world-to-camera rotation rows (right, down, forward) and camera centre.
track = camera.get("track")
if track:
    cam.rotation_mode = "QUATERNION"
    for k in range(count):
        pose = track[min(k, len(track)-1)]
        rows = [Vector(r) for r in pose["R"]]
        basis = Matrix((rows[0], -rows[1], -rows[2])).transposed()
        cam.matrix_world = Matrix.LocRotScale(Vector(pose["C"]), basis.to_quaternion(), None)
        cam.keyframe_insert("location", frame=k+1)
        cam.keyframe_insert("rotation_quaternion", frame=k+1)

import time
started = time.time()
bpy.ops.render.render(animation=True)
print("RENDER_SECONDS", round(time.time()-started, 1))
print(json.dumps({"rendered": count, "device": device, "size": [scene.render.resolution_x, scene.render.resolution_y]}))
