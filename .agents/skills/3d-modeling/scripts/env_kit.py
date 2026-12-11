"""Environment toolkit in Blender: every part rebuilt from a recipe and measured.

  terrain   a 40 x 40 m deterministic terrain: rolling noise + one steep hill + a hollow (for puddles)
  scatter   Geometry Nodes: Distribute Points on Faces (Poisson disk, minimum distance), kept only where the
            slope is under a limit and a noise density mask is on; instances get random Z rotation and scale
  drop      rigid-body props dropped onto the terrain, simulated, then the settled transforms applied
  blend     material blend by height and a noise mask (rock low, grass mid, snow-rock high) in one shader
  weather   snow by how much each face looks up (Geometry Nodes extrude by n.z), wetness/puddles where the
            ground is lower than its surroundings (roughness down, darker) as a stored attribute
  splines   a fence (posts every N m along a curve, rails swept along it), a wall (rectangle profile swept),
            and a cable hanging between two posts with an exact sag (catenary)
Every part writes measured checks; `all` builds one review scene with everything.

usage: blender -b --factory-startup --python-exit-code 1 --python env_kit.py -- --recipe r.json --out DIR [--no-render]
Exit 0 = every check passed, 2 = bad recipe or a check failed.
"""
import argparse, json, math, os, random, sys, time
import bpy, bmesh
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

DEFAULTS = {"seed": 3, "size": 40.0, "res": 160, "parts": ["scatter", "drop", "blend", "weather", "splines"],
            "scatter": {"min_distance": 1.2, "density": 2.0, "max_slope_deg": 25.0, "mask_threshold": 0.0,
                        "scale": [0.7, 1.4]},
            "drop": {"count": 24, "height": 3.0, "frames": 200},
            "blend": {"rock_below": 0.4, "snow_above": 4.5, "mask_scale": 0.15},
            "weather": {"snow_depth": 0.15, "snow_min_up": 0.85, "puddle_depth": 0.08},
            "splines": {"post_spacing": 2.0, "cable_span": 12.0, "cable_sag": 0.8, "wall_height": 1.2, "wall_width": 0.4}}


def fail(msg):
    print("FAIL:", msg); sys.exit(2)


def load():
    a = argparse.ArgumentParser(); a.add_argument("--recipe"); a.add_argument("--out", required=True)
    a.add_argument("--no-render", action="store_true")
    ns = a.parse_args(sys.argv[sys.argv.index("--") + 1:])
    r = json.loads(json.dumps(DEFAULTS))
    if ns.recipe:
        for k, v in json.load(open(ns.recipe)).items():
            if isinstance(v, dict):
                r[k].update(v)
            else:
                r[k] = v
    s = r["scatter"]
    if s["min_distance"] <= 0 or s["density"] <= 0 or not (0 < s["max_slope_deg"] < 90):
        fail("scatter needs min_distance > 0, density > 0 and 0 < max_slope_deg < 90")
    if r["splines"]["cable_sag"] <= 0 or r["splines"]["post_spacing"] <= 0:
        fail("cable_sag and post_spacing must be > 0")
    if not 0 < r["weather"]["snow_min_up"] < 1:
        fail("snow_min_up is a cosine between 0 and 1")
    return ns, r


def height(r, x, y):
    """Deterministic terrain height (m): noise + a steep hill at (8, 6) + a hollow at (-9, -8)."""
    random.seed(r["seed"])
    off = Vector((random.uniform(0, 100), random.uniform(0, 100), 0))
    h = 1.2 * noise.noise(Vector((x * 0.08, y * 0.08, 0)) + off) + 0.4 * noise.noise(Vector((x * 0.25, y * 0.25, 0)) + off)
    h += 6.0 * math.exp(-((x - 8) ** 2 + (y - 6) ** 2) / 18.0)
    h -= 0.6 * math.exp(-((x + 9) ** 2 + (y + 8) ** 2) / 6.0)
    return h


def terrain(r):
    n, S = r["res"], r["size"]
    bm = bmesh.new()
    vs = [[bm.verts.new((-S / 2 + S * i / n, -S / 2 + S * j / n, 0)) for j in range(n + 1)] for i in range(n + 1)]
    for row in vs:
        for v in row:
            v.co.z = height(r, v.co.x, v.co.y)
    for i in range(n):
        for j in range(n):
            bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    me = bpy.data.meshes.new("terrain"); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("terrain", me); bpy.context.scene.collection.objects.link(ob)
    return ob


def node(tree, kind, loc=(0, 0), **inputs):
    n = tree.nodes.new(kind); n.location = loc
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def rock_proto(name, seed, size=0.5):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=size)
    rnd = random.Random(seed)
    for v in bm.verts:
        v.co *= 1 + 0.25 * noise.noise(v.co * 3 + Vector((seed, 0, 0)))
        v.co.z *= 0.6
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


# ---------------- scatter ----------------
def scatter(r, ter):
    s = r["scatter"]
    proto = rock_proto("scatter_rock", 1, 0.35); proto.hide_render = True; proto.hide_viewport = True
    proto.location = (0, 0, -50)
    host = ter.copy(); host.data = ter.data; host.name = "scatter"; bpy.context.scene.collection.objects.link(host)
    mod = host.modifiers.new("scatter", "NODES")
    tree = bpy.data.node_groups.new("scatter", "GeometryNodeTree"); mod.node_group = tree
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gin = node(tree, "NodeGroupInput", (-1200, 0)); gout = node(tree, "NodeGroupOutput", (800, 0))
    # selection = flat enough AND noise mask on
    nrm = node(tree, "GeometryNodeInputNormal", (-1200, -300))
    sep = node(tree, "ShaderNodeSeparateXYZ", (-1000, -300)); tree.links.new(nrm.outputs[0], sep.inputs[0])
    flat = node(tree, "FunctionNodeCompare", (-800, -300)); flat.data_type = "FLOAT"; flat.operation = "GREATER_EQUAL"
    tree.links.new(sep.outputs["Z"], flat.inputs[0]); flat.inputs[1].default_value = math.cos(math.radians(s["max_slope_deg"]))
    tex = node(tree, "ShaderNodeTexNoise", (-1000, -600)); tex.inputs["Scale"].default_value = 0.08
    tex.noise_dimensions = "2D"
    pos = node(tree, "GeometryNodeInputPosition", (-1200, -600)); tree.links.new(pos.outputs[0], tex.inputs["Vector"])
    msk = node(tree, "FunctionNodeCompare", (-800, -600)); msk.data_type = "FLOAT"; msk.operation = "GREATER_THAN"
    tree.links.new(tex.outputs["Fac"], msk.inputs[0]); msk.inputs[1].default_value = 0.5 + s["mask_threshold"]
    both = node(tree, "FunctionNodeBooleanMath", (-600, -400)); both.operation = "AND"
    tree.links.new(flat.outputs[0], both.inputs[0]); tree.links.new(msk.outputs[0], both.inputs[1])
    dist = node(tree, "GeometryNodeDistributePointsOnFaces", (-400, 0)); dist.distribute_method = "POISSON"
    dist.inputs["Distance Min"].default_value = s["min_distance"]; dist.inputs["Density Max"].default_value = s["density"]
    dist.inputs["Seed"].default_value = r["seed"]
    tree.links.new(gin.outputs[0], dist.inputs["Mesh"]); tree.links.new(both.outputs[0], dist.inputs["Selection"])
    # random rotation about Z and random uniform scale
    rz = node(tree, "FunctionNodeRandomValue", (-200, -300)); rz.data_type = "FLOAT"
    rz.inputs["Min"].default_value = 0.0; rz.inputs["Max"].default_value = 2 * math.pi; rz.inputs["Seed"].default_value = r["seed"] + 1
    comb = node(tree, "ShaderNodeCombineXYZ", (0, -300)); tree.links.new(rz.outputs["Value"], comb.inputs["Z"])
    rs = node(tree, "FunctionNodeRandomValue", (-200, -500)); rs.data_type = "FLOAT"
    rs.inputs["Min"].default_value, rs.inputs["Max"].default_value = s["scale"]; rs.inputs["Seed"].default_value = r["seed"] + 2
    obj = node(tree, "GeometryNodeObjectInfo", (-200, 300)); obj.inputs["Object"].default_value = proto
    obj.transform_space = "ORIGINAL"
    inst = node(tree, "GeometryNodeInstanceOnPoints", (200, 0))
    tree.links.new(dist.outputs["Points"], inst.inputs["Points"]); tree.links.new(obj.outputs["Geometry"], inst.inputs["Instance"])
    tree.links.new(comb.outputs[0], inst.inputs["Rotation"]); tree.links.new(rs.outputs["Value"], inst.inputs["Scale"])
    # keep each instance's anchor point (the Poisson point) through Realize, so spacing is measured on the points
    # themselves: island centroids drift with the rock's off-centre shape, rotation and scale (measured 1.196 < 1.2)
    store = node(tree, "GeometryNodeStoreNamedAttribute", (350, 0)); store.data_type = "FLOAT_VECTOR"; store.domain = "INSTANCE"
    store.inputs["Name"].default_value = "anchor"
    ipos = node(tree, "GeometryNodeInputPosition", (200, -200))
    tree.links.new(inst.outputs[0], store.inputs["Geometry"]); tree.links.new(ipos.outputs[0], store.inputs["Value"])
    real = node(tree, "GeometryNodeRealizeInstances", (500, 0))
    tree.links.new(store.outputs[0], real.inputs[0]); tree.links.new(real.outputs[0], gout.inputs[0])
    # measure: rebuild the instance centres from the realised mesh islands
    dg = bpy.context.evaluated_depsgraph_get(); ev = host.evaluated_get(dg); me = ev.to_mesh()
    anchors = [tuple(round(c, 6) for c in a.vector) for a in me.attributes["anchor"].data]
    bm = bmesh.new(); bm.from_mesh(me); ev.to_mesh_clear()
    islands, seen = [], set()
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, isl = [v], []
        seen.add(v.index)
        while stack:
            w = stack.pop(); isl.append(w.co.copy())
            for e in w.link_edges:
                o = e.other_vert(w)
                if o.index not in seen:
                    seen.add(o.index); stack.append(o)
        islands.append(isl)
    bm.free()
    base = len(proto.data.vertices)
    centres = [Vector(a) for a in sorted(set(anchors))]  # one anchor per instance
    bottoms = [min(i, key=lambda p: p.z) for i in islands]
    # spacing between instance anchor points (proto is centred, so the island centre ~ the point + 0)
    kd = KDTree(len(centres))
    for k, c in enumerate(centres):
        kd.insert(c, k)
    kd.balance()
    nn = [kd.find_n(c, 2)[1][2] for c in centres] if len(centres) > 1 else [float("inf")]
    # slope under each instance: terrain normal from finite differences at the centre
    def slope(p):
        e = 0.05; dx = (height(r, p.x + e, p.y) - height(r, p.x - e, p.y)) / (2 * e); dy = (height(r, p.x, p.y + e) - height(r, p.x, p.y - e)) / (2 * e)
        return math.degrees(math.atan(math.hypot(dx, dy)))
    slopes = [slope(c) for c in centres]
    sizes = [max(p.x for p in i) - min(p.x for p in i) for i in islands]
    # the terrain is faceted: a face's slope can be a little under the analytic slope at the point
    rep = {"instances": len(islands), "verts_per_instance": base, "min_spacing_m": round(min(nn), 4),
           "max_slope_under_instance_deg": round(max(slopes), 3) if slopes else None,
           "size_range_m": [round(min(sizes), 3), round(max(sizes), 3)] if sizes else None}
    c = {"some_instances": len(islands) >= 20,
         "every_island_is_one_rock": all(len(i) == base for i in islands) and len(centres) == len(islands),
         "spacing_at_least_min_distance": min(nn) >= s["min_distance"] * 0.999,
         "only_on_gentle_slopes": max(slopes) <= s["max_slope_deg"] + 3.0 if slopes else False,
         # the hill's flanks 2-4 m from its centre slope 41-50 deg; its rounded top is flat and may hold rocks
         "steep_hill_flanks_bare": s["max_slope_deg"] >= 38 or not any(2 < math.hypot(p.x - 8, p.y - 6) < 4 for p in centres)}
    return rep, c


# ---------------- rigid-body drop ----------------
def drop(r, ter):
    d = r["drop"]; sc = bpy.context.scene
    bpy.context.view_layer.objects.active = ter; ter.select_set(True)
    bpy.ops.rigidbody.world_add() if sc.rigidbody_world is None else None
    sc.rigidbody_world.point_cache.frame_end = d["frames"]
    # more substeps/iterations: at the defaults (10/10) props were still creeping after 160 frames and two pairs
    # ended up interpenetrating (measured)
    sc.rigidbody_world.substeps_per_frame = 20; sc.rigidbody_world.solver_iterations = 30
    bpy.ops.rigidbody.object_add(); ter.rigid_body.type = "PASSIVE"; ter.rigid_body.collision_shape = "MESH"
    # explicit small margins (measured): with Blender's defaults the props rested 4 cm above the ground, and two
    # convex-hull props rolled 0.4-0.7 m into each other; margin 0.005 on both fixed both
    ter.rigid_body.use_margin = True; ter.rigid_body.collision_margin = 0.005
    rnd = random.Random(r["seed"] + 10); props = []
    for k in range(d["count"]):
        p = rock_proto(f"drop_{k:02d}", 100 + k, rnd.uniform(0.25, 0.5))
        # jittered grid cells 2 m apart on gentle ground, dropped from 1.5-3 m: a tall stack fell up to 30 m and
        # props tunnelled into each other at impact (measured: two pairs 0.5-0.7 m deep)
        cx, cy = -14 + 2.0 * (k % 6), -14 + 2.0 * (k // 6)
        x, y = cx + rnd.uniform(-0.4, 0.4), cy + rnd.uniform(-0.4, 0.4)
        p.location = (x, y, height(r, x, y) + rnd.uniform(1.5, d["height"]))
        p.rotation_euler = (rnd.uniform(0, 3), rnd.uniform(0, 3), rnd.uniform(0, 3))
        bpy.ops.object.select_all(action="DESELECT"); p.select_set(True); bpy.context.view_layer.objects.active = p
        bpy.ops.rigidbody.object_add(); p.rigid_body.collision_shape = "CONVEX_HULL"; p.rigid_body.friction = 0.8
        p.rigid_body.use_margin = True; p.rigid_body.collision_margin = 0.005
        p.rigid_body.linear_damping = p.rigid_body.angular_damping = 0.4
        props.append(p)
    sc.frame_start, sc.frame_end = 1, d["frames"]
    t0 = time.perf_counter()
    for f in range(1, d["frames"] + 1):
        sc.frame_set(f)
    sim_s = time.perf_counter() - t0
    last = [p.matrix_world.translation.copy() for p in props]
    sc.frame_set(d["frames"] - 5); before = [p.matrix_world.translation.copy() for p in props]
    sc.frame_set(d["frames"])
    speed = max((a - b).length / (5 / sc.render.fps) for a, b in zip(last, before))
    # apply the settled transforms, then remove the simulation (the props become ordinary objects)
    bpy.ops.object.select_all(action="DESELECT")
    for p in props:
        p.select_set(True)
    bpy.context.view_layer.objects.active = props[0]
    bpy.ops.object.visual_transform_apply()
    for p in props:
        bpy.context.view_layer.objects.active = p; bpy.ops.object.select_all(action="DESELECT"); p.select_set(True)
        bpy.ops.rigidbody.object_remove()
    bpy.context.view_layer.objects.active = ter; bpy.ops.object.select_all(action="DESELECT"); ter.select_set(True)
    bpy.ops.rigidbody.object_remove(); bpy.ops.rigidbody.world_remove()
    sc.frame_set(1)
    # checks on the applied (static) result
    def bmw(o):
        bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world); return bm
    tt = BVHTree.FromBMesh(bmw(ter)); trees = [BVHTree.FromBMesh(bmw(p)) for p in props]
    pairs = sum(1 for i in range(len(trees)) for j in range(i + 1, len(trees)) if trees[i].overlap(trees[j]))
    below, gaps = 0, []
    for p in props:
        vs = [p.matrix_world @ v.co for v in p.data.vertices]
        g = min(v.z - height(r, v.x, v.y) for v in vs); gaps.append(g)
        if g < -0.06:
            below += 1
    still = sum(1 for a, p in zip(last, props) if (p.matrix_world.translation - a).length < 1e-4)
    rep = {"props": len(props), "sim_s": round(sim_s, 2), "max_speed_end_m_s": round(speed, 4), "prop_prop_overlaps": pairs,
           "lowest_point_vs_ground_m": [round(min(gaps), 4), round(max(gaps), 4)], "kept_settled_pose": still}
    c = {"settled": speed < 0.05, "resting_on_ground": max(gaps) < 0.03, "not_sunk_into_ground": below == 0,
         "no_props_inside_each_other": pairs == 0, "applied_pose_equals_simulated": still == len(props)}
    return rep, c


# ---------------- material blend ----------------
def blend(r, ter):
    b = r["blend"]
    mat = bpy.data.materials.new("ground_blend"); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (900, 0)); bsdf = node(nt, "ShaderNodeBsdfPrincipled", (600, 0))
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    geo = node(nt, "ShaderNodeNewGeometry", (-900, 0)); sep = node(nt, "ShaderNodeSeparateXYZ", (-700, 0))
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nz = node(nt, "ShaderNodeTexNoise", (-700, -300)); nz.inputs["Scale"].default_value = b["mask_scale"]
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    # t_low: 0 below rock_below, 1 above (+-0.3 m soft band shifted by the noise mask); t_high likewise for snow
    def band(edge, loc):
        add = node(nt, "ShaderNodeMath", (loc[0] - 200, loc[1])); add.operation = "SUBTRACT"
        nt.links.new(sep.outputs["Z"], add.inputs[0]); add.inputs[1].default_value = edge
        mk = node(nt, "ShaderNodeMath", (loc[0] - 200, loc[1] - 150)); mk.operation = "MULTIPLY_ADD"
        nt.links.new(nz.outputs["Fac"], mk.inputs[0]); mk.inputs[1].default_value = 1.0; mk.inputs[2].default_value = -0.5
        sh = node(nt, "ShaderNodeMath", (loc[0] - 100, loc[1])); sh.operation = "ADD"
        nt.links.new(add.outputs[0], sh.inputs[0]); nt.links.new(mk.outputs[0], sh.inputs[1])
        mr = node(nt, "ShaderNodeMapRange", loc); mr.inputs["From Min"].default_value = -0.3; mr.inputs["From Max"].default_value = 0.3
        mr.clamp = True; nt.links.new(sh.outputs[0], mr.inputs["Value"]); return mr
    lo = band(b["rock_below"], (-200, 200)); hi = band(b["snow_above"], (-200, -200))
    rock, grass, snow = (0.32, 0.30, 0.28, 1), (0.18, 0.36, 0.12, 1), (0.92, 0.93, 0.95, 1)
    m1 = node(nt, "ShaderNodeMix", (200, 100)); m1.data_type = "RGBA"
    m1.inputs[6].default_value = rock; m1.inputs[7].default_value = grass; nt.links.new(lo.outputs[0], m1.inputs[0])
    m2 = node(nt, "ShaderNodeMix", (400, 0)); m2.data_type = "RGBA"
    nt.links.new(m1.outputs[2], m2.inputs[6]); m2.inputs[7].default_value = snow; nt.links.new(hi.outputs[0], m2.inputs[0])
    nt.links.new(m2.outputs[2], bsdf.inputs["Base Color"])
    ter.data.materials.append(mat)
    # verify by rendering the base colour from above (Cycles, flat emission view) and sampling known heights
    return mat


def check_blend(r, ter, mat, out):
    b = r["blend"]; sc = bpy.context.scene
    nt = mat.node_tree; bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    em = node(nt, "ShaderNodeEmission", (600, -300)); outn = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    src = bsdf.inputs["Base Color"].links[0].from_socket
    nt.links.new(src, em.inputs[0]); nt.links.new(em.outputs[0], outn.inputs[0])
    hidden = [o for o in bpy.data.objects if o != ter and o.type == "MESH" and not o.hide_render]
    for o in hidden:
        o.hide_render = True
    sc.render.engine = "CYCLES"; sc.cycles.samples = 1; sc.cycles.use_denoising = False; sc.cycles.device = "CPU"
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x = sc.render.resolution_y = 200; sc.render.film_transparent = False
    cam = bpy.data.objects.new("topcam", bpy.data.cameras.new("topcam")); sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"; cam.data.ortho_scale = r["size"]; cam.location = (0, 0, 60); cam.rotation_euler = (0, 0, 0)
    old = sc.camera; sc.camera = cam
    path = os.path.join(out, "blend_top.png"); sc.render.filepath = path; bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path); W, H = img.size; px = list(img.pixels)
    def at(x, y):
        i = int((x / r["size"] + 0.5) * (W - 1)); j = int((y / r["size"] + 0.5) * (H - 1))
        k = (j * W + i) * 4; return px[k:k + 3]
    rnd = random.Random(5); ok = bad = 0; samples = []
    lin = lambda c: [((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c]
    for _ in range(3000):
        x, y = rnd.uniform(-19, 19), rnd.uniform(-19, 19); z = height(r, x, y)
        # outside the soft bands (+-0.3 m plus the +-0.5 m noise shift) the answer is unambiguous
        want = "rock" if z < b["rock_below"] - 0.85 else "snow" if z > b["snow_above"] + 0.85 else \
               "grass" if b["rock_below"] + 0.85 < z < b["snow_above"] - 0.85 else None
        if want is None:
            continue
        col = lin(at(x, y))
        got = min({"rock": (0.32, 0.30, 0.28), "grass": (0.18, 0.36, 0.12), "snow": (0.92, 0.93, 0.95)}.items(),
                  key=lambda kv: sum((p - q) ** 2 for p, q in zip(col, kv[1])))[0]
        samples.append(want); ok += got == want; bad += got != want
    for o in hidden:
        o.hide_render = False
    nt.links.new(bsdf.outputs[0], outn.inputs[0]); nt.nodes.remove(em); sc.camera = old
    bpy.data.objects.remove(cam)
    counts = {k: samples.count(k) for k in ("rock", "grass", "snow")}
    rep = {"samples_checked": ok + bad, "per_class": counts, "correct": ok}
    c = {"colour_matches_height_band": bad == 0 and all(counts[k] > 0 for k in counts)}
    return rep, c


# ---------------- weather ----------------
def weather(r, ter):
    w = r["weather"]
    snow = ter.copy(); snow.data = ter.data.copy(); snow.name = "snow"; bpy.context.scene.collection.objects.link(snow)
    snow.modifiers.clear(); snow.data.materials.clear()
    bm = bmesh.new(); bm.from_mesh(snow.data)
    keep = [f for f in bm.faces if f.normal.z >= w["snow_min_up"]]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < w["snow_min_up"]], context="FACES")
    # depth scales with how much the face looks up: full depth when flat, 0 at the threshold
    used_nz = {}
    for v in bm.verts:
        nz = sum(f.normal.z for f in v.link_faces) / max(1, len(v.link_faces))
        used_nz[(round(v.co.x, 4), round(v.co.y, 4))] = nz
        v.co.z += w["snow_depth"] * max(0.0, (nz - w["snow_min_up"]) / (1 - w["snow_min_up"])) + 0.002
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.0) if False else None
    bm.to_mesh(snow.data); bm.free()
    sm = bpy.data.materials.new("snow"); sm.diffuse_color = (0.95, 0.96, 0.98, 1); snow.data.materials.append(sm)
    # wetness: a stored per-vertex attribute (0..1) where the ground sits below the average of a 3 m ring around it
    me = ter.data; att = me.attributes.new("wetness", "FLOAT", "POINT")
    wet = []
    for v in me.vertices:
        ring = sum(height(r, v.co.x + 3 * math.cos(t), v.co.y + 3 * math.sin(t)) for t in [k * math.pi / 4 for k in range(8)]) / 8
        dep = ring - v.co.z
        wet.append(max(0.0, min(1.0, dep / w["puddle_depth"] - 1.0)))
    att.data.foreach_set("value", wet)
    # checks
    flat_depths, steep_snow, depth_err, facet_err = [], 0, 0.0, 0.0
    sbm = bmesh.new(); sbm.from_mesh(snow.data); sbm.normal_update()
    for v in sbm.verts:
        ground = height(r, v.co.x, v.co.y)
        dz = v.co.z - ground
        e = 0.05; gx = (height(r, v.co.x + e, v.co.y) - height(r, v.co.x - e, v.co.y)) / (2 * e)
        gy = (height(r, v.co.x, v.co.y + e) - height(r, v.co.x, v.co.y - e)) / (2 * e)
        up = 1 / math.sqrt(1 + gx * gx + gy * gy)
        if up > 0.99:
            flat_depths.append(dz)
        # depth follows the rule depth = D * (up - t) / (1 - t); faceting makes face normals differ a little
        want = w["snow_depth"] * max(0.0, (up - w["snow_min_up"]) / (1 - w["snow_min_up"])) + 0.002
        depth_err = max(depth_err, abs(dz - want))
        nz_used = used_nz.get((round(v.co.x, 4), round(v.co.y, 4)))
        if nz_used is not None:
            facet_err = max(facet_err, abs(nz_used - up))
        if up < w["snow_min_up"] - 0.05:
            steep_snow += 1
    sbm.free()
    hill_up = 1 / math.sqrt(1 + 0)  # placeholder for readability
    wet_hollow = max(wet[i] for i, v in enumerate(me.vertices) if math.hypot(v.co.x + 9, v.co.y + 8) < 1.0)
    wet_hilltop = max(wet[i] for i, v in enumerate(me.vertices) if math.hypot(v.co.x - 8, v.co.y - 6) < 1.0)
    rep = {"snow_faces": len(snow.data.polygons), "flat_snow_depth_m": [round(min(flat_depths), 4), round(max(flat_depths), 4)] if flat_depths else None,
           "snow_verts_on_steep_ground": steep_snow, "snow_depth_rule_max_err_m": round(depth_err, 4), "facet_normal_err_nz": round(facet_err, 4), "wet_in_hollow": round(wet_hollow, 3), "wet_on_hilltop": round(wet_hilltop, 3),
           "wet_vertices": sum(1 for x in wet if x > 0)}
    c = {"snow_only_on_upward_faces": steep_snow == 0,
         # tolerance from the measured faceting: the mesh's vertex normals differ from the true slope by
         # facet_err in n.z, and the rule magnifies that by D / (1 - t)
         "snow_depth_follows_up_rule": depth_err <= w["snow_depth"] * (0.05 + facet_err / (1 - w["snow_min_up"])) + 0.005,
         "hollow_is_wet": wet_hollow > 0.5, "hilltop_is_dry": wet_hilltop == 0.0}
    return rep, c


# ---------------- splines ----------------
def splines(r, ter):
    s = r["splines"]
    # fence along a gentle curve on the ground
    pts = [Vector((-16 + 2 * k, -16 + 4 * math.sin(k * 0.35), 0)) for k in range(14)]
    for p in pts:
        p.z = height(r, p.x, p.y)
    # resample by arc length -> post positions every post_spacing m (measured on the 3D curve)
    dense = []
    for a, b in zip(pts, pts[1:]):
        for t in range(20):
            dense.append(a.lerp(b, t / 20))
    dense.append(pts[-1])
    posts, acc, last = [dense[0]], 0.0, dense[0]
    for p in dense[1:]:
        acc += (p - last).length; last = p
        if acc >= s["post_spacing"] - 1e-9:
            posts.append(p.copy()); acc = 0.0
    bm = bmesh.new()
    for p in posts:
        g = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        for v in g:
            v.co = Vector((p.x + v.co.x * 0.12, p.y + v.co.y * 0.12, p.z + 0.6 + v.co.z * 1.2))
    me = bpy.data.meshes.new("fence_posts"); bm.to_mesh(me); bm.free()
    fence = bpy.data.objects.new("fence_posts", me); bpy.context.scene.collection.objects.link(fence)
    rails = []
    for hgt in (0.5, 1.0):
        cu = bpy.data.curves.new(f"rail_{hgt}", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.03; cu.use_fill_caps = True
        sp = cu.splines.new("POLY"); sp.points.add(len(posts) - 1)
        for q, p in zip(sp.points, posts):
            q.co = (p.x, p.y, p.z + hgt, 1)
        o = bpy.data.objects.new(f"rail_{hgt}", cu); bpy.context.scene.collection.objects.link(o); rails.append(o)
    # wall: a rectangle profile swept along a second curve
    prof = bpy.data.curves.new("wall_profile", "CURVE"); sp = prof.splines.new("POLY"); sp.points.add(3)
    hw, hh = s["wall_width"] / 2, s["wall_height"]
    for q, c in zip(sp.points, [(-hw, 0), (hw, 0), (hw, hh), (-hw, hh)]):
        q.co = (c[0], c[1], 0, 1)
    sp.use_cyclic_u = True
    profo = bpy.data.objects.new("wall_profile", prof); bpy.context.scene.collection.objects.link(profo); profo.hide_render = True
    wc = bpy.data.curves.new("wall", "CURVE"); wc.dimensions = "3D"; wc.bevel_mode = "OBJECT"; wc.bevel_object = profo
    wc.use_fill_caps = True; sp = wc.splines.new("POLY"); wpts = [Vector((4 + 2 * k, -16, 0)) for k in range(7)]
    sp.points.add(len(wpts) - 1)
    for q, p in zip(sp.points, wpts):
        q.co = (p.x, p.y, height(r, p.x, p.y) - 0.1, 1)
    wall = bpy.data.objects.new("wall", wc); bpy.context.scene.collection.objects.link(wall)
    # cable: catenary between two pole tops with an exact sag; solve a in  a*(cosh(L/2a)-1) = sag
    L, sag = s["cable_span"], s["cable_sag"]
    lo_, hi_ = 1e-3, 1e6
    for _ in range(200):
        m = (lo_ + hi_) / 2
        if m * (math.cosh(L / (2 * m)) - 1) > sag:
            lo_ = m
        else:
            hi_ = m
    A = (lo_ + hi_) / 2
    x0, y0 = -6.0, 12.0; top = max(height(r, x0, y0), height(r, x0 + L, y0)) + 5.0
    cpts = []
    for k in range(61):
        t = -L / 2 + L * k / 60
        cpts.append(Vector((x0 + L / 2 + t, y0, top - sag + A * (math.cosh(t / A) - 1))))
    cc = bpy.data.curves.new("cable", "CURVE"); cc.dimensions = "3D"; cc.bevel_depth = 0.015; cc.use_fill_caps = True
    sp = cc.splines.new("POLY"); sp.points.add(len(cpts) - 1)
    for q, p in zip(sp.points, cpts):
        q.co = (*p, 1)
    cable = bpy.data.objects.new("cable", cc); bpy.context.scene.collection.objects.link(cable)
    pb = bmesh.new()
    for x in (x0, x0 + L):
        g = bmesh.ops.create_cylinder if False else None
        cyl = bmesh.ops.create_cone(pb, cap_ends=True, segments=12, radius1=0.12, radius2=0.1, depth=top - height(r, x, y0))
        bmesh.ops.translate(pb, verts=cyl["verts"], vec=(x, y0, (top + height(r, x, y0)) / 2))
    pme = bpy.data.meshes.new("cable_poles"); pb.to_mesh(pme); pb.free()
    poles = bpy.data.objects.new("cable_poles", pme); bpy.context.scene.collection.objects.link(poles)
    # measure
    spacing = [(b - a).length for a, b in zip(posts, posts[1:])]
    lowest = min(p.z for p in cpts); measured_sag = top - lowest
    clen = sum((b - a).length for a, b in zip(cpts, cpts[1:])); exact = 2 * A * math.sinh(L / (2 * A))
    dg = bpy.context.evaluated_depsgraph_get(); wme = wall.evaluated_get(dg).to_mesh()
    wz = [v.co.z for v in wme.vertices]; wy = [v.co.y for v in wme.vertices]
    wall_w = max(wy) - min(wy); wall.evaluated_get(dg).to_mesh_clear()
    rep = {"posts": len(posts), "post_spacing_m": [round(min(spacing), 4), round(max(spacing), 4)],
           "cable_sag_m": round(measured_sag, 4), "cable_length_m": round(clen, 4), "cable_length_exact_m": round(exact, 4),
           "wall_thickness_m": round(wall_w, 4)}
    c = {"posts_evenly_spaced": max(spacing) - min(spacing) < 0.2 and abs(min(spacing) - s["post_spacing"]) < 0.2,
         "cable_sag_exact": abs(measured_sag - sag) < 1e-3, "cable_length_matches_catenary": abs(clen - exact) / exact < 1e-3,
         "wall_thickness_matches": abs(wall_w - s["wall_width"]) < 1e-3}
    return rep, c


def render(path, r):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "STUDIO"; sc.display.shading.show_cavity = True
    sc.display.shading.color_type = "MATERIAL"
    for o in bpy.data.objects:
        if o.type in ("MESH", "CURVE") and not o.data.materials:
            m = bpy.data.materials.new(o.name + "_m")
            m.diffuse_color = (0.45, 0.4, 0.35, 1) if o.name.startswith(("scatter", "drop")) else (0.5, 0.35, 0.2, 1) if o.name.startswith(("fence", "rail", "cable_poles")) else (0.6, 0.6, 0.62, 1)
            o.data.materials.append(m)
    gm = bpy.data.materials.get("ground_blend")
    if gm:
        gm.diffuse_color = (0.25, 0.4, 0.18, 1)
    sc.render.resolution_x, sc.render.resolution_y = 1200, 800
    sc.world = sc.world or bpy.data.worlds.new("w"); sc.world.color = (0.75, 0.82, 0.9)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    d = Vector((-0.6, -1.0, 0.75)).normalized(); cam.location = Vector((0, 0, 1)) + d * 48
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = 32; cam.data.clip_end = 500
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)


def main():
    ns, r = load(); os.makedirs(ns.out, exist_ok=True)
    json.dump(r, open(os.path.join(ns.out, "recipe.json"), "w"), indent=1)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ter = terrain(r); rep = {"recipe": r}; checks = {}
    order = [p for p in ("drop", "scatter", "blend", "weather", "splines") if p in r["parts"]]  # drop first: it removes its sim
    for part in order:
        t0 = time.perf_counter()
        if part == "blend":
            mat = blend(r, ter); rp, c = check_blend(r, ter, mat, ns.out)
        else:
            rp, c = {"scatter": scatter, "drop": drop, "weather": weather, "splines": splines}[part](r, ter)
        rp["seconds"] = round(time.perf_counter() - t0, 2)
        rep[part] = rp; checks.update({f"{part}.{k}": v for k, v in c.items()})
        print(part, json.dumps(rp), c)
    checks["PASS"] = all(checks.values()); rep["checks"] = checks
    json.dump(rep, open(os.path.join(ns.out, "report.json"), "w"), indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ns.out, "environment.blend"))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=os.path.join(ns.out, "environment.glb"), use_selection=True, export_apply=True)
    if not ns.no_render:
        render(os.path.join(ns.out, "preview.png"), r)
    print("CHECKS", checks)
    if not checks["PASS"]:
        fail("environment checks failed")


main()
