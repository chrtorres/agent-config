"""Build synthetic batch-extrusion and masked-relief studies in Blender."""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy


def finish(bm, name):
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if any(not edge.is_manifold for edge in bm.edges):
        raise ValueError(f"{name} has open or non-manifold edges")
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def rim(teeth, inset, depth):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=teeth,
                         radius1=.028, radius2=.028, depth=.010)
    bm.normal_update()
    wall = [face for face in bm.faces if abs(face.normal.z) < .1]
    if len(wall) != teeth:
        raise ValueError("Expected one quad for each side of the rim")
    # The input faces are retained as the inset caps. Extrude each from its own normal.
    bmesh.ops.inset_individual(bm, faces=wall, thickness=inset, use_even_offset=True)
    result = bmesh.ops.extrude_discrete_faces(bm, faces=wall)["faces"]
    for face in result:
        face.normal_update()
        for vertex in face.verts:
            vertex.co += depth * face.normal
    return finish(bm, "Repeated rim details")


def sleeve(name, height, base_radius, wall, relief, x):
    bm = bmesh.new()
    samples = 192
    rows = 57
    outer, inner = [], []
    for row in range(rows):
        z = height * row / (rows - 1)
        band = min(1, max(0, (min(z, height - z) - .003) / .0015))
        y = z / .004
        brick_row = int(y)
        across = math.sin(math.pi * (y % 1)) ** .65
        outer_row, inner_row = [], []
        for col in range(samples):
            theta = math.tau * col / samples
            strip = abs(math.sin(math.pi * (16 * col / samples + .5 * (brick_row % 2)))) ** .60
            outside = base_radius + relief * band * across * strip
            inside = base_radius - wall
            for verts, radius in ((outer_row, outside), (inner_row, inside)):
                verts.append(bm.verts.new((radius * math.cos(theta), radius * math.sin(theta), z)))
        outer.append(outer_row)
        inner.append(inner_row)
    for i in range(samples):
        j = (i + 1) % samples
        for row in range(rows - 1):
            bm.faces.new((outer[row][i], outer[row][j], outer[row + 1][j], outer[row + 1][i]))
            bm.faces.new((inner[row][j], inner[row][i], inner[row + 1][i], inner[row + 1][j]))
        bm.faces.new((inner[0][i], inner[0][j], outer[0][j], outer[0][i]))
        bm.faces.new((outer[-1][i], outer[-1][j], inner[-1][j], inner[-1][i]))
    obj = finish(bm, name)
    obj.location.x = x
    return obj


def paint(obj, name, rgba):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = rgba
    mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = .71
    obj.data.materials.append(mat)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--kind", choices=("rim", "relief"), required=True)
    parser.add_argument("--teeth", default=24, type=int)
    parser.add_argument("--inset-mm", default=1.3, type=float)
    parser.add_argument("--depth-mm", default=2.4, type=float)
    parser.add_argument("--relief-mm", default=.65, type=float)
    parser.add_argument("--coupon-stls", action="store_true", help="Export both synthetic sleeves in millimetres for slicing practice")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if not 8 <= args.teeth <= 48 or not 0 < args.inset_mm < .1 + 83 / args.teeth:
        parser.error("Use 8–48 rim faces and an inset that fits inside a rim face")
    if not 0 < args.depth_mm < 12 or not 0 < args.relief_mm < 2:
        parser.error("Choose a positive depth within the fixture's dimensions")
    if args.coupon_stls and args.kind != "relief":
        parser.error("--coupon-stls applies to the relief fixture")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    if args.kind == "rim":
        obj = rim(args.teeth, args.inset_mm / 1000, args.depth_mm / 1000)
        paint(obj, "Satin", (.49, .22, .09, 1))
        facts = {"Rim faces": str(args.teeth), "Inset": f"{args.inset_mm:g} mm",
                 "Extrusion": f"{args.depth_mm:g} mm per face normal"}
    else:
        plain = sleeve("Smooth control", .028, .016, .0024, 0, -.022)
        raised = sleeve("Masked relief", .028, .016, .0024, args.relief_mm / 1000, .022)
        for obj in (plain, raised):
            paint(obj, "Stone grey", (.32, .36, .42, 1))
        facts = {"Nominal height": "28 mm", "Plain wall": "2.4 mm",
                 "Relief depth": f"{args.relief_mm:g} mm", "Protected top and bottom": "3 mm rim bands"}
        if args.coupon_stls:
            bpy.ops.object.select_all(action="DESELECT")
            for obj, filename in ((plain, "synthetic-control.stl"), (raised, "synthetic-relief.stl")):
                obj.select_set(True)
                offset = obj.location.x
                obj.location.x = 0
                bpy.context.view_layer.update()
                bpy.ops.wm.stl_export(filepath=str(out / filename), global_scale=1000,
                                      export_selected_objects=True)
                obj.location.x = offset
                obj.select_set(False)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "surface.blend"))
    bpy.ops.export_scene.gltf(filepath=str(out / "surface.glb"), export_format="GLB", export_yup=True)
    (out / "metadata.json").write_text(json.dumps({
        "title": "Repeated rim detail" if args.kind == "rim" else "Smooth and textured samples",
        "status": "Synthetic practice model", "facts": facts, "parts": [],
        "note": "Orbit and inspect the silhouette, rims and surface detail.", "prompt": ""
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
