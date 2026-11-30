"""Blender audit for non-neighbor triangle crossings on a fixed-topology mesh."""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


def current_mesh(obj):
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    coords = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", coords.ravel())
    triangles = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles.ravel())
    matrix = np.asarray(evaluated.matrix_world)
    return coords @ matrix[:3, :3].T + matrix[:3, 3], triangles


def inspect(spec):
    scene = bpy.context.scene
    obj = bpy.data.objects[spec["object"]]
    if spec.get("action"):
        rig = obj.find_armature()
        animation = rig.animation_data_create()
        action = bpy.data.actions[spec["action"]]
        animation.action = action
        if action.slots:
            animation.action_slot = (action.slots[spec["slot"]] if "slot" in spec else action.slots[0])
        for track in animation.nla_tracks:
            track.mute = True
    key = obj.data.shape_keys.key_blocks[spec["shape_key"]] if "shape_key" in spec else None
    def pose(frame, weight):
        integer = math.floor(frame)
        scene.frame_set(integer, subframe=frame-integer)
        if key is not None:
            key.value = weight
        return current_mesh(obj)

    weights = spec["weights"] if key is not None else [0.]
    frames = spec["frames"]
    if not frames or not weights:
        raise ValueError("Choose at least one frame and morph setting")
    rest, topology = pose(spec.get("selection_frame", frames[0]), spec.get("selection_weight", weights[0]))
    tri = topology
    if "bounds" in spec:
        lo, hi = np.array(spec["bounds"])
        centres = rest[tri].mean(axis=1)
        tri = tri[np.all((centres >= lo) & (centres <= hi), axis=1)]
    if not len(tri):
        raise ValueError("Selection contains no triangles")
    # Native shared indices define adjacency. Enable positional welding only
    # when duplicated vertices in this selection represent the same UV seam.
    ids = tri
    if spec.get("weld_seams", False):
        _, welded = np.unique(rest, axis=0, return_inverse=True)
        ids = welded.ravel()[tri]
    result = []
    for weight in weights:
        for frame in frames:
            coords, faces = pose(frame, weight)
            if not np.array_equal(faces, topology):
                raise ValueError("Topology changed during pose sweep")
            tree = BVHTree.FromPolygons(coords, tri, all_triangles=True)
            hits = sum(1 for a, b in tree.overlap(tree)
                       if a < b and not np.isin(ids[a], ids[b]).any())
            result.append(dict(frame=frame, weight=weight, crossing_pairs=hits))
    return {"triangles": len(tri), "samples": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    report = inspect(json.loads(args.recipe.read_text()))
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    if any(row["crossing_pairs"] for row in report["samples"]):
        raise ValueError("Nonadjacent surface triangles intersect in sampled poses")
