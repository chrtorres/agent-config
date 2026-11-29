"""Read a humanoid skeleton from a GLB and run forward kinematics in NumPy.

Expects Blender-metarig-style joint names (root, hips, spine, chest, neck, head,
shoulder/upper_arm/forearm/hand, thigh/shin/foot/toe with .L/.R) and one skinned mesh.

Joint frames follow glTF: each bone points along its local +Y. The model faces
+Z with its left side on +X, and the rig is scaled by its ancestor nodes.
"""
import json
import struct

import numpy as np

CORE = ["root", "hips", "spine", "chest", "neck", "head",
        "shoulder.L", "upper_arm.L", "forearm.L", "hand.L",
        "shoulder.R", "upper_arm.R", "forearm.R", "hand.R",
        "thigh.L", "shin.L", "foot.L", "toe.L", "thigh.R", "shin.R", "foot.R", "toe.R"]
COMPONENTS = {5126: ("<f4", 4), 5125: ("<u4", 4), 5123: ("<u2", 2), 5121: ("<u1", 1)}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def q_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def mat_q(m):
    """Rotation matrix to unit quaternion (x, y, z, w)."""
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1) * 2
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [s / 4, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s]
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 1] + m[1, 0]) / s, s / 4, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s]
    else:
        s = np.sqrt(1 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, s / 4, (m[1, 0] - m[0, 1]) / s]
    q = np.array(q)
    return q / np.linalg.norm(q)


def read_glb(path):
    raw = open(path, "rb").read()
    length = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20 + length])
    bin_start = 20 + length + 8
    return raw, doc, raw[bin_start:]


def accessor(doc, blob, index):
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    dtype, size = COMPONENTS[a["componentType"]]
    width = WIDTH[a["type"]]
    stride = view.get("byteStride", size * width)
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    rows = np.ndarray((a["count"], width), dtype=dtype, buffer=blob, offset=start, strides=(stride, np.dtype(dtype).itemsize))
    return np.array(rows, dtype=np.float64 if dtype == "<f4" else np.int64)


class Rig:
    def __init__(self, glb):
        _, doc, blob = read_glb(glb)
        self.doc, self.blob = doc, blob
        nodes = doc["nodes"]
        self.parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        self.index = {n.get("name"): i for i, n in enumerate(nodes)}
        self.nodes = nodes

        def local(i):
            n = nodes[i]
            m = np.eye(4)
            m[:3, :3] = q_mat(n.get("rotation", [0, 0, 0, 1])) * np.array(n.get("scale", [1, 1, 1]))
            m[:3, 3] = n.get("translation", [0, 0, 0])
            return m
        self.rest_local = {name: local(self.index[name]) for name in CORE}
        self.rest_q = {name: np.array(nodes[self.index[name]].get("rotation", [0, 0, 0, 1]), float) for name in CORE}
        root = self.index["root"]
        above, i = np.eye(4), root
        while i in self.parent:
            i = self.parent[i]
            above = local(i) @ above
        self.above = above                     # world matrix of root's parent
        self.parent_name = {name: nodes[self.parent[self.index[name]]]["name"] for name in CORE}
        self.rest_world = self.fk({}, None)
        self.scale = np.linalg.norm(above[:3, 0])
        skin = doc["skins"][0]
        self.skin_joints = [nodes[j]["name"] for j in skin["joints"]]
        self.skin_node = next((i for i, n in enumerate(nodes) if "skin" in n and "mesh" in n), None)

    def fk(self, rotations, hips_world):
        """World 4x4 per core joint. rotations: name -> quaternion; hips_world: hips position or None for rest."""
        world = {}
        for name in CORE:
            m = self.rest_local[name].copy()
            if name in rotations:
                s = np.linalg.norm(m[:3, :3], axis=0)
                m[:3, :3] = q_mat(rotations[name]) * s
            parent = self.above if name == "root" else world[self.parent_name[name]]
            if name == "hips" and hips_world is not None:
                m[:3, 3] = (np.linalg.inv(parent) @ np.append(hips_world, 1))[:3]
            world[name] = parent @ m
        return world

    def hips_local(self, hips_world):
        parent = self.above @ self.rest_local["root"]
        return (np.linalg.inv(parent) @ np.append(hips_world, 1))[:3]

    def sole_sets(self, per_foot=48):
        """Boot vertices near the floor in bind pose, per foot, as (bone, point in bone frame)."""
        world, joints, weights = self._skin_world()
        out = {}
        for side in "LR":
            pts = []
            for bone in (f"foot.{side}", f"toe.{side}"):
                j = self.skin_joints.index(bone)
                main = joints[np.arange(len(joints)), np.argmax(weights, 1)] == j
                cand = world[main]
                cand = cand[cand[:, 1] < .03]
                inv = np.linalg.inv(self.rest_world[bone])
                for p in cand:
                    pts.append((bone, (inv @ np.append(p, 1))[:3], p))
            pts.sort(key=lambda e: e[2][2])
            idx = np.linspace(0, len(pts) - 1, min(per_foot, len(pts))).astype(int)
            out[side] = [(pts[i][0], pts[i][1]) for i in idx]
        return out

    def _skin_world(self):
        prim = self.doc["meshes"][self.nodes[self.skin_node]["mesh"]]["primitives"]
        pos, joints, weights = [], [], []
        for p in prim:
            at = p["attributes"]
            pos.append(accessor(self.doc, self.blob, at["POSITION"]))
            joints.append(accessor(self.doc, self.blob, at["JOINTS_0"]))
            weights.append(accessor(self.doc, self.blob, at["WEIGHTS_0"]))
        pos, joints, weights = np.vstack(pos), np.vstack(joints), np.vstack(weights)
        chain, i = [], self.skin_node
        while True:
            chain.append(i)
            if i not in self.parent:
                break
            i = self.parent[i]
        mesh_world = np.eye(4)
        for i in reversed(chain):
            n = self.nodes[i]
            m = np.eye(4)
            m[:3, :3] = q_mat(n.get("rotation", [0, 0, 0, 1])) * np.array(n.get("scale", [1, 1, 1]))
            m[:3, 3] = n.get("translation", [0, 0, 0])
            mesh_world = mesh_world @ m
        world = (mesh_world @ np.c_[pos, np.ones(len(pos))].T).T[:, :3]
        return world, joints, weights

    def sole_points(self):
        """Heel and toe-tip points of each boot from the skinned mesh, in their bone's local frame."""
        prim = self.doc["meshes"][self.nodes[self.skin_node]["mesh"]]["primitives"]
        pos, joints, weights = [], [], []
        for p in prim:
            at = p["attributes"]
            pos.append(accessor(self.doc, self.blob, at["POSITION"]))
            joints.append(accessor(self.doc, self.blob, at["JOINTS_0"]))
            weights.append(accessor(self.doc, self.blob, at["WEIGHTS_0"]))
        pos, joints, weights = np.vstack(pos), np.vstack(joints), np.vstack(weights)
        skin_node = self.skin_node
        mesh_world = np.eye(4)
        i = skin_node
        chain = []
        while True:
            chain.append(i)
            if i not in self.parent:
                break
            i = self.parent[i]
        for i in reversed(chain):
            n = self.nodes[i]
            m = np.eye(4)
            m[:3, :3] = q_mat(n.get("rotation", [0, 0, 0, 1])) * np.array(n.get("scale", [1, 1, 1]))
            m[:3, 3] = n.get("translation", [0, 0, 0])
            mesh_world = mesh_world @ m
        world = (mesh_world @ np.c_[pos, np.ones(len(pos))].T).T[:, :3]
        out = {}
        for side in "LR":
            for bone, pick in (("foot", "heel"), ("toe", "tip")):
                j = self.skin_joints.index(f"{bone}.{side}")
                main = joints[np.arange(len(joints)), np.argmax(weights, 1)] == j
                pts = world[main]
                low = pts[pts[:, 1] < pts[:, 1].min() + .006]
                point = low[np.argmin(low[:, 2])] if pick == "heel" else low[np.argmax(low[:, 2])]
                inv = np.linalg.inv(self.rest_world[f"{bone}.{side}"])
                out[f"{pick}.{side}"] = (bone + "." + side, (inv @ np.append(point, 1))[:3])
        return out
