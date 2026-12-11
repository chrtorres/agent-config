"""Auto-rig a basic-human metarig with Rigify and retarget clips onto other skeletons. Offline, Blender only.

blender -b --factory-startup --python-exit-code 1 --python retarget_clips.py -- --mannequin COPY_OF_mannequin.blend
        --apply-pose apply_pose.py --out DIR [--recipe r.json] [--clip NAME=clip.json ...] [--no-render]

The armature (default "Mannequin") has Rigify basic-human names; its clips are mannequin-clip/1 JSON, as the
posable mannequin exports them. Two targets:
  rigify_deform  the DEF-* bones of the rig Rigify generates, copied into a plain deform-only armature
  game_rig       a skeleton with video-mocap names, other proportions and other bone rolls (from the recipe)
Retarget: D = W_pose W_rest^-1 is each source bone's world rotation change from rest; the target bone gets D W_rest
of its own, parents first, so rolls and proportions do not matter. Hips travel is scaled by the leg-length ratio.

Checks (report.json, exit 2 on failure) read the BAKED keys back on every frame. check_retarget.py repeats the
rotation and hips checks from the GLB and the clip JSON without Blender. It needs the rest pose in report.json.
"""
import argparse, importlib.util, json, math, os, sys
import bpy, bmesh, addon_utils
from mathutils import Matrix, Quaternion, Vector

DEFAULTS = {"armature": "Mannequin", "authored": ["walk", "wave", "squat"], "leg_scale": 0.9, "arm_scale": 1.1,
            "spine_scale": 0.95, "roll_span_deg": 40}
GAME = {"hips": "spine", "spine": "spine.001", "chest": "spine.002", "neck": "spine.004", "head": "spine.006"}
for s in "LR":
    for b in ("shoulder", "upper_arm", "forearm", "hand", "thigh", "shin", "foot", "toe"):
        GAME[f"{b}.{s}"] = f"{b}.{s}"
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))

a = argparse.ArgumentParser()
a.add_argument("--mannequin", required=True); a.add_argument("--apply-pose", required=True); a.add_argument("--out", required=True)
a.add_argument("--recipe"); a.add_argument("--clip", action="append", default=[]); a.add_argument("--no-render", action="store_true")
args = a.parse_args(sys.argv[sys.argv.index("--") + 1:])


def refuse(msg):
    print("REFUSED:", msg); sys.exit(2)


def update():
    bpy.context.view_layer.update()


def activate(ob, mode="OBJECT"):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode=mode)


def world_rot(arm, name, rest=False):
    m = arm.data.bones[name].matrix_local if rest else arm.pose.bones[name].matrix
    return (arm.matrix_world @ m).to_quaternion().normalized()


def angle_deg(q0, q1):
    """Angle between two rotations. q and -q are the same rotation, so the sign of w must not count."""
    d = q0.inverted() @ q1
    return math.degrees(2 * math.atan2(Vector((d.x, d.y, d.z)).length, abs(d.w)))


def parents_first(arm):
    return [b.name for b in sorted(arm.data.bones, key=lambda b: len(b.parent_recursive))]


def clear_pose(arm):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = Quaternion(); pb.location = Vector()
    update()


def set_world(arm, name, q_world, head_world=None):
    """Give a pose bone this world rotation (and head position); its parent must already be posed."""
    pb = arm.pose.bones[name]; inv = arm.matrix_world.inverted()
    head = inv @ head_world if head_world is not None else pb.head.copy()
    pb.matrix = Matrix.LocRotScale(head, inv.to_quaternion() @ q_world, Vector((1, 1, 1)))
    update()


recipe = dict(DEFAULTS)
if args.recipe:
    extra = json.load(open(args.recipe)); unknown = set(extra) - set(DEFAULTS)
    if unknown:
        refuse(f"unknown recipe key(s) {sorted(unknown)}")
    recipe.update(extra)
for k in ("leg_scale", "arm_scale", "spine_scale"):
    if not 0.3 <= recipe[k] <= 3:
        refuse(f"{k} must be 0.3 to 3, got {recipe[k]}")
os.makedirs(args.out, exist_ok=True)
spec = importlib.util.spec_from_file_location("apply_pose", args.apply_pose)
ap = importlib.util.module_from_spec(spec); spec.loader.exec_module(ap)
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.mannequin))
addon_utils.enable("rigify", default_set=True)
sc = bpy.context.scene
src = bpy.data.objects.get(recipe["armature"])
if src is None or src.type != "ARMATURE":
    refuse(f"no armature named {recipe['armature']!r}")
missing = [b for b in GAME.values() if b not in src.data.bones]
if missing:
    refuse(f"armature lacks {missing[:3]}; it needs Rigify basic-human names")
srcb = src.data.bones
report = {"checks": {}, "recipe": recipe}
src_meshes = [o for o in bpy.data.objects if o.type == "MESH"]


# ---------------- 1. auto-rig with Rigify ----------------
before = set(bpy.data.objects)
activate(src)
bpy.ops.pose.rigify_generate()
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o not in before)
report["rigify"] = {"object": rig.name, "bones": len(rig.data.bones)}
activate(rig, "EDIT")
ed = {b.name: (b.head.copy(), b.tail.copy(), b.roll) for b in rig.data.edit_bones if b.name.startswith("DEF-")}
bpy.ops.object.mode_set(mode="OBJECT")
report["rigify"]["deform_bones"] = len(ed); report["checks"]["rigify generated a rig with deform bones"] = len(ed) >= 20
dd = bpy.data.armatures.new("rigify_deform"); dob = bpy.data.objects.new("rigify_deform", dd); sc.collection.objects.link(dob)
dob.matrix_world = rig.matrix_world.copy(); dob.location.x += 2.0
activate(dob, "EDIT")
for n, (h, t, r) in ed.items():
    e = dd.edit_bones.new(n); e.head, e.tail, e.roll = h, t, r
def_bone = {}
for n in ed:
    base = n[4:]
    if base in srcb:
        def_bone[n] = base
    elif base.endswith(".001") and base[:-4] in srcb:
        def_bone[n] = base[:-4]          # second half of a split limb bone
for n in ed:                             # parent: first half of the same limb, else the source bone's ancestors' last half
    b = def_bone.get(n)
    if b and n != f"DEF-{b}":
        dd.edit_bones[n].parent = dd.edit_bones[f"DEF-{b}"]; continue
    p = srcb[b].parent if b else rig.data.bones[n].parent
    while p is not None:
        base = p.name[4:] if p.name.startswith("DEF-") else p.name
        hit = next((c for c in (f"DEF-{base}.001", f"DEF-{base}") if c in ed and c != n and def_bone.get(c) == base), None)
        if hit:
            dd.edit_bones[n].parent = dd.edit_bones[hit]; break
        p = p.parent
bpy.ops.object.mode_set(mode="OBJECT")
err = max(max((dd.bones[n].head_local - ed[n][0]).length, (dd.bones[n].tail_local - ed[n][1]).length) for n in ed)
report["rigify"]["deform_copy_rest_err_m"] = err
report["rigify"]["unmapped_deform_bones"] = sorted(set(ed) - set(def_bone))
report["checks"]["deform copy keeps the rest pose"] = err < 1e-5
report["checks"]["every posable mannequin bone drives the deform rig"] = set(GAME.values()) <= set(def_bone.values())
rig.hide_render = True; rig.hide_set(True)

# ---------------- 2. game-style skeleton, new proportions and rolls ----------------
def scale(g):
    base = g.split(".")[0]
    return recipe["leg_scale"] if base in ("thigh", "shin", "foot", "toe") else \
        recipe["arm_scale"] if base in ("upper_arm", "forearm", "hand") else \
        recipe["spine_scale"] if base in ("hips", "spine", "chest", "neck", "head") else 1.0
inverse = {v: k for k, v in GAME.items()}
def game_parent(g):
    s = srcb[GAME[g]].parent
    while s is not None and s.name not in inverse:
        s = s.parent
    return inverse[s.name] if s is not None else "root"
span = recipe["roll_span_deg"]
gd = bpy.data.armatures.new("game_rig"); gob = bpy.data.objects.new("game_rig", gd); sc.collection.objects.link(gob)
gob.matrix_world = src.matrix_world.copy(); gob.location.x += 4.0
activate(gob, "EDIT")
root = gd.edit_bones.new("root"); root.head, root.tail = Vector((0, 0, 0)), Vector((0, 0.2, 0))
placed = {}
for i, g in enumerate(sorted(GAME, key=lambda g: len(srcb[GAME[g]].parent_recursive))):
    sb, p = srcb[GAME[g]], game_parent(g)
    head = sb.head_local * Vector((1, 1, recipe["leg_scale"])) if p == "root" else \
        placed[p] + (sb.head_local - srcb[GAME[p]].head_local) * scale(p)
    e = gd.edit_bones.new(g); e.head = head; e.tail = head + (sb.tail_local - sb.head_local) * scale(g)
    e.align_roll(sb.z_axis); e.roll += math.radians((i * 37) % (2 * span + 1) - span)   # deliberately not the source's roll
    e.parent = gd.edit_bones[p]; placed[g] = head
bpy.ops.object.mode_set(mode="OBJECT")


def capsule_skin(arm, bones, name):
    """One skinned mesh, a cone per bone, so a target can be seen and the GLB has the skin game loaders expect."""
    bm = bmesh.new(); groups = []
    for n in bones:
        b = arm.data.bones[n]; big = 0.09 if n.split("-")[-1] in ("spine", "spine.001", "spine.002", "spine.003", "hips", "chest") else 0.045
        vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=big, radius2=big * 0.75, depth=b.length)["verts"]
        bmesh.ops.rotate(bm, verts=vs, cent=Vector(), matrix=Z.rotation_difference((b.tail_local - b.head_local).normalized()).to_matrix())
        bmesh.ops.translate(bm, verts=vs, vec=(b.head_local + b.tail_local) / 2)
        groups.append((n, vs))
    bm.verts.index_update(); ids = {n: [v.index for v in vs] for n, vs in groups}
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob); ob.parent = arm
    for n, idx in ids.items():
        ob.vertex_groups.new(name=n).add(idx, 1.0, "REPLACE")
    ob.modifiers.new("arm", "ARMATURE").object = arm
    return ob
body = capsule_skin(gob, list(GAME), "game_body"); capsule_skin(dob, list(def_bone), "deform_body")

# ---------------- 3. clip library ----------------
def walk(f):
    s = math.sin(2 * math.pi * (f - 1) / 24)
    return {"thigh.L": (X, -25 * s), "thigh.R": (X, 25 * s), "shin.L": (X, 8 + 45 * max(0, s) ** 2), "shin.R": (X, 8 + 45 * max(0, -s) ** 2),
            "upper_arm.L": (X, 20 * s), "upper_arm.R": (X, -20 * s), "spine.002": (Z, 6 * s)}
def wave(f):
    ph = 2 * math.pi * (f - 1) / 24
    return {"upper_arm.R": (Y, 50), "forearm.R": (Y, 60 + 25 * math.sin(2 * ph)), "spine.004": (Z, 10 * math.sin(ph))}
def squat(f):
    u = 0.5 - 0.5 * math.cos(2 * math.pi * (f - 1) / 24)
    return {"thigh.L": (X, -75 * u), "thigh.R": (X, -75 * u), "shin.L": (X, 110 * u), "shin.R": (X, 110 * u),
            "foot.L": (X, -35 * u), "foot.R": (X, -35 * u), "spine.001": (X, 25 * u), "upper_arm.L": (X, -60 * u), "upper_arm.R": (X, -60 * u)}
AUTHORS = {"walk": (walk, 2), "wave": (wave, 3), "squat": (squat, 3)}
FEET = ("foot.L", "foot.R", "toe.L", "toe.R")


def author(name):
    """World-axis rotations, keyed on the mannequin; the hips drop so that the lower ankle stays at its rest height."""
    fn, step = AUTHORS[name]; keys = []
    ap.reset(src); update()
    rest_z = min((src.matrix_world @ src.pose.bones[b].head).z for b in ("foot.L", "foot.R"))
    for f in range(1, 26, step):
        clear_pose(src); rots = fn(f)
        for bn in parents_first(src):
            if bn in rots:
                axis, deg = rots[bn]
                set_world(src, bn, Quaternion(axis, math.radians(deg)) @ world_rot(src, bn), src.matrix_world @ src.pose.bones[bn].head)
        for pb in src.pose.bones:
            pb.location = Vector()
        update()
        drop = min((src.matrix_world @ src.pose.bones[b].head).z for b in ("foot.L", "foot.R")) - rest_z
        loc = srcb["spine"].matrix_local.to_3x3().inverted() @ Vector((0, 0, -drop))
        keys.append({"frame": f, "root_location": list(loc), "bones": {pb.name: list(pb.rotation_quaternion) for pb in src.pose.bones}})
    return {"schema": "mannequin-clip/1", "name": name, "rig": {"source": "Rigify basic human metarig (Blender built-in)", "root": "spine"},
            "fps": 24, "frame_start": 1, "frame_end": 25, "interpolation": "LINEAR", "keys": keys}


clips = {}
for n in recipe["authored"]:
    if n not in AUTHORS:
        refuse(f"unknown authored clip {n!r}; know {sorted(AUTHORS)}")
    clips[n] = author(n)
for item in args.clip:
    n, _, path = item.partition("=")
    clips[n] = json.load(open(path))
if not clips:
    refuse("no clips")
for n, c in clips.items():
    if c.get("schema") != ap.CLIP_SCHEMA:
        refuse(f"clip {n}: expected {ap.CLIP_SCHEMA}, got {c.get('schema')!r}")
    if c["fps"] != next(iter(clips.values()))["fps"]:
        refuse(f"clip {n}: {c['fps']} fps; all clips in one library must share a rate")
os.makedirs(os.path.join(args.out, "clips"), exist_ok=True)
for n, c in clips.items():
    json.dump(c, open(os.path.join(args.out, "clips", f"{n}.clip.json"), "w"), indent=1)

# ---------------- 4. retarget, bake, read the bake back ----------------
def leg(arm, names):
    return sum(arm.data.bones[n].length for n in names)
leg_src = leg(src, ("thigh.L", "shin.L"))
TARGETS = {"rigify_deform": (dob, def_bone, "DEF-spine", leg(dob, [n for n, b in def_bone.items() if b in ("thigh.L", "shin.L")]) / leg_src),
           "game_rig": (gob, GAME, "hips", leg(gob, ("thigh.L", "shin.L")) / leg_src)}
report["leg_ratio"] = {t: v[3] for t, v in TARGETS.items()}
src_rest = {b: world_rot(src, b, rest=True) for b in srcb.keys()}
src_rest_hips = src.matrix_world @ srcb["spine"].head_local
def src_change(b):
    return world_rot(src, b) @ src_rest[b].inverted()
def src_travel():
    return (src.matrix_world @ src.pose.bones["spine"].head) - src_rest_hips

actions = {}; report["clips"] = {}
for cname, clip in clips.items():
    try:
        ap.apply_clip(src, clip)
    except ValueError as e:
        refuse(f"clip {cname}: {e}")
    actions[cname] = {"src": src.animation_data.action}; src.animation_data.action.name = f"src_{cname}"
    frames = range(int(clip["frame_start"]), int(clip["frame_end"]) + 1)
    for tname, (tob, tmap, thips, ratio) in TARGETS.items():
        tob.animation_data_create(); tob.animation_data.action = None; clear_pose(tob)
        seq = [b for b in parents_first(tob) if b in tmap]
        rest_t = {b: world_rot(tob, b, rest=True) for b in seq}; rest_hips = tob.matrix_world @ tob.data.bones[thips].head_local
        act = bpy.data.actions.new(f"{tname}_{cname}"); act.use_fake_user = True; prev = {}
        for f in frames:
            tob.animation_data.action = None; sc.frame_set(f); clear_pose(tob)
            for b in seq:
                set_world(tob, b, src_change(tmap[b]) @ rest_t[b], rest_hips + src_travel() * ratio if b == thips else None)
            tob.animation_data.action = act
            for b in seq:
                pb = tob.pose.bones[b]; q = pb.rotation_quaternion.copy()
                if b in prev and prev[b].dot(q) < 0:
                    q.negate()                                   # same rotation, continuous sign between keys
                pb.rotation_quaternion = prev[b] = q
                pb.keyframe_insert("rotation_quaternion", frame=f)
            tob.pose.bones[thips].keyframe_insert("location", frame=f)
        actions[cname][tname] = act
        clear_pose(tob); e_rot = e_hip = 0.0
        for f in frames:                                         # the baked action only
            sc.frame_set(f)
            for b in seq:
                e_rot = max(e_rot, angle_deg(src_change(tmap[b]), world_rot(tob, b) @ rest_t[b].inverted()))
            e_hip = max(e_hip, ((tob.matrix_world @ tob.pose.bones[thips].head) - rest_hips - src_travel() * ratio).length)
        report["clips"].setdefault(cname, {})[tname] = {"frames": len(frames), "max_rotation_err_deg": round(e_rot, 4), "max_hips_err_mm": round(e_hip * 1000, 4)}
        report["checks"][f"{cname}->{tname}: baked rotation change matches (0.05 deg)"] = e_rot < 0.05
        report["checks"][f"{cname}->{tname}: hips travel x leg ratio (0.1 mm)"] = e_hip < 1e-4

# rest rotations (armature space) so check_retarget.py can redo the source FK without Blender
report["map"] = GAME
report["source_rest"] = {b.name: {"parent": b.parent.name if b.parent else None, "wxyz": list(b.matrix_local.to_quaternion()),
                                  "head": list(b.head_local)} for b in srcb}

# ---------------- 5. game rig GLB: one animation per clip ----------------
gob.animation_data.action = None; dob.animation_data.action = None; clear_pose(gob)
for cname in clips:
    act = actions[cname]["game_rig"]
    tr = gob.animation_data.nla_tracks.new(); tr.name = cname; tr.strips.new(cname, int(act.frame_range[0]), act)
keep_x = gob.location.x; gob.location.x = 0; activate(gob); body.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(args.out, "game_rig_clips.glb"), use_selection=True, export_animations=True,
                          export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_optimize_animation_size=False)
gob.location.x = keep_x
for tr in list(gob.animation_data.nla_tracks):
    gob.animation_data.nla_tracks.remove(tr)

# ---------------- 6. pictures: mannequin | rigify deform rig | game rig ----------------
if not args.no_render:
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"; cam.data.ortho_scale = 6.6; cam.location = (3.6, -8, 1.9)
    cam.rotation_euler = (Vector((2, 0, 0.95)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.engine = "CYCLES"; sc.cycles.samples = 8; sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 960, 400; sc.render.film_transparent = False
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = 3; sun.rotation_euler = (0.8, 0.3, 0.4); sc.collection.objects.link(sun)
    bpy.ops.mesh.primitive_plane_add(size=14, location=(2, 0, 0))
    sc.world = sc.world or bpy.data.worlds.new("w"); sc.world.use_nodes = True
    if "Background" in sc.world.node_tree.nodes:
        sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    os.makedirs(os.path.join(args.out, "frames"), exist_ok=True)
    for cname, clip in clips.items():
        src.animation_data.action = actions[cname]["src"]; dob.animation_data.action = actions[cname]["rigify_deform"]; gob.animation_data.action = actions[cname]["game_rig"]
        lo, hi = int(clip["frame_start"]), int(clip["frame_end"])
        for k in range(4):
            sc.frame_set(round(lo + (hi - lo) * (k + 0.5) / 4)); sc.render.filepath = os.path.abspath(os.path.join(args.out, "frames", f"{cname}-{k}.png"))
            bpy.ops.render.render(write_still=True)

ok = all(report["checks"].values()); report["pass"] = ok
json.dump(report, open(os.path.join(args.out, "report.json"), "w"), indent=1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(args.out, "retarget_clips.blend")))
print("CHECKS", "all pass" if ok else [k for k, v in report["checks"].items() if not v])
sys.exit(0 if ok else 2)
