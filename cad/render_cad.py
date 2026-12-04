#!/usr/bin/env python3
"""Blender CAD render builder for DowelAlign.

Outputs are CAD renders only. They are not physical print evidence.
"""

import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CAD_DIR = os.path.join(ROOT, "cad")
DOCS_DIR = os.path.join(ROOT, "docs")


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights):
        for datablock in list(datablocks):
            if datablock.users == 0:
                datablocks.remove(datablock)


def material(name, color, roughness=0.45, metallic=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def assign_material(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def import_stl(filename, mat, name, location=(0, 0, 0)):
    before = set(bpy.context.scene.objects)
    bpy.ops.wm.stl_import(filepath=os.path.join(CAD_DIR, filename))
    imported = [obj for obj in bpy.context.scene.objects if obj not in before]
    if len(imported) != 1:
        raise RuntimeError("expected one imported object for " + filename)
    obj = imported[0]
    obj.name = name
    obj.location = location
    assign_material(obj, mat)
    return obj


def cube(name, location, dimensions, mat):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign_material(obj, mat)
    bevel = obj.modifiers.new("small edge radius", "BEVEL")
    bevel.width = 0.8
    bevel.segments = 2
    return obj


def accent_taper_faces(obj, mat):
    index = len(obj.data.materials)
    obj.data.materials.append(mat)
    count = 0
    for poly in obj.data.polygons:
        n = poly.normal
        if abs(n.x) < 0.2 and abs(abs(n.y) - 0.7071) < 0.04 and n.z > 0.65:
            poly.material_index = index
            count += 1
    if count < 8:
        raise RuntimeError("too few tapered faces accented in " + obj.name)


def cylinder(name, location, radius, depth, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=depth, location=location)
    obj = bpy.context.object
    obj.name = name
    assign_material(obj, mat)
    return obj


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_camera(location, target, lens=52.0, ortho=None):
    data = bpy.data.cameras.new("camera")
    camera = bpy.data.objects.new("camera", data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = location
    if ortho is None:
        data.type = "PERSP"
        data.lens = lens
    else:
        data.type = "ORTHO"
        data.ortho_scale = ortho
    data.clip_start = 0.1
    data.clip_end = 2000.0
    look_at(camera, target)
    bpy.context.scene.camera = camera
    return camera


def area_light(name, location, target, energy, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    look_at(obj, target)
    return obj


def configure_scene(width, height):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGB"
    scene.world.color = (0.025, 0.035, 0.05)
    scene.view_settings.look = "AgX - Medium High Contrast"


def render(filepath):
    bpy.context.scene.render.filepath = filepath
    bpy.ops.render.render(write_still=True)
    if not os.path.exists(filepath) or os.path.getsize(filepath) < 10000:
        raise RuntimeError("render missing or implausibly small " + filepath)
    print(filepath)


def build_hero():
    clear_scene()
    configure_scene(1400, 900)
    body_mat = material("body blue gray", (0.32, 0.58, 0.76), 0.48)
    bushing_mat = material("bushing teal", (0.08, 0.66, 0.58), 0.32)
    steel_mat = material("drill steel", (0.42, 0.46, 0.50), 0.25, 0.65)
    taper_mat = material("taper accent", (1.0, 0.48, 0.10), 0.42)

    body = import_stl("dowelalign_body.stl", body_mat, "positive stop body")
    accent_taper_faces(body, taper_mat)
    import_stl("dowelalign_bushing_8mm.stl", bushing_mat, "8 mm sliding follower", (0, 0, 24.0))
    cylinder("follower axis marker", (0, 0, 27), 1.2, 54, steel_mat)

    add_camera((84, -48, 136), (0, 0, 24), lens=58)
    area_light("key", (35, -42, 120), (0, 0, 14), 2300, 70, (1.0, 0.88, 0.74))
    area_light("fill", (-85, -25, 70), (0, 0, 16), 1500, 65, (0.62, 0.78, 1.0))
    area_light("rim", (35, 80, 95), (0, 0, 18), 1800, 55, (0.72, 0.9, 1.0))
    render(os.path.join(DOCS_DIR, "render_hero_cad.png"))


def build_plate():
    clear_scene()
    configure_scene(1400, 900)
    body_mat = material("body blue gray", (0.32, 0.58, 0.76), 0.48)
    bushing_mat = material("bushing teal", (0.08, 0.66, 0.58), 0.32)
    taper_mat = material("taper accent", (1.0, 0.48, 0.10), 0.42)
    plate_body = import_stl("dowelalign_body.stl", body_mat, "plate body", (65, 38, 0))
    accent_taper_faces(plate_body, taper_mat)
    import_stl("dowelalign_bushing_6mm.stl", bushing_mat, "plate bushing 6", (30, 88, 0))
    import_stl("dowelalign_bushing_8mm.stl", bushing_mat, "plate bushing 8", (60, 88, 0))
    import_stl("dowelalign_bushing_10mm.stl", bushing_mat, "plate bushing 10", (90, 88, 0))
    cube("print bed reference", (65, 61, -0.45), (140, 105, 0.8), material("bed", (0.20, 0.24, 0.30), 0.7))
    add_camera((72, 54, 184), (65, 61, 2), ortho=150)
    area_light("key", (15, 0, 125), (65, 60, 0), 2400, 80, (1.0, 0.88, 0.75))
    area_light("fill", (135, 112, 95), (65, 60, 0), 1650, 70, (0.65, 0.8, 1.0))
    render(os.path.join(DOCS_DIR, "render_plate_cad.png"))


def main():
    os.makedirs(DOCS_DIR, exist_ok=True)
    build_hero()
    build_plate()


if __name__ == "__main__":
    main()
