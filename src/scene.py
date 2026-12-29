import argparse
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeline", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--start-frame", type=int, default=1)
    parser.add_argument("--end-frame", type=int, default=1)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--samples", type=int, default=24)
    return parser.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_bsdf_input(bsdf, name, value):
    if name in bsdf.inputs:
        bsdf.inputs[name].default_value = value


# ------------------------------------------------------------------
# Material Prosedural (Texture + Normal/Bump + Weathering + AO)
# ------------------------------------------------------------------
def make_wood_material(name="Mat_Wood", dark=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.5, 10.0, 1.5)

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.inputs["Scale"].default_value = 6.0
    wave.inputs["Distortion"].default_value = 5.5
    wave.inputs["Detail"].default_value = 6.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    if dark:
        ramp.color_ramp.elements[0].color = (0.09, 0.05, 0.025, 1.0)
        ramp.color_ramp.elements[1].color = (0.24, 0.13, 0.06, 1.0)
    else:
        ramp.color_ramp.elements[0].color = (0.18, 0.10, 0.045, 1.0)
        ramp.color_ramp.elements[1].color = (0.39, 0.23, 0.11, 1.0)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = 0.6

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.55

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.02

    set_bsdf_input(bsdf, "Roughness", 0.36 if dark else 0.48)
    set_bsdf_input(bsdf, "Coat Weight", 0.22 if dark else 0.08)

    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix_ao.inputs[6])
    nt.links.new(ao.outputs["Color"], mix_ao.inputs[7])
    nt.links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_stone_moss_material():
    mat = bpy.data.materials.new("Mat_Stone_Moss")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 5.5

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7.0
    noise.inputs["Detail"].default_value = 8.0

    ramp_stone = nt.nodes.new("ShaderNodeValToRGB")
    ramp_stone.color_ramp.elements[0].position = 0.05
    ramp_stone.color_ramp.elements[0].color = (0.14, 0.16, 0.10, 1.0)
    ramp_stone.color_ramp.elements[1].position = 0.24
    ramp_stone.color_ramp.elements[1].color = (0.42, 0.40, 0.35, 1.0)

    ramp_moss = nt.nodes.new("ShaderNodeValToRGB")
    ramp_moss.color_ramp.elements[0].position = 0.48
    ramp_moss.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_moss.color_ramp.elements[1].position = 0.68
    ramp_moss.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mix_moss = nt.nodes.new("ShaderNodeMix")
    mix_moss.data_type = "RGBA"
    mix_moss.inputs[7].default_value = (0.15, 0.26, 0.09, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.05

    set_bsdf_input(bsdf, "Roughness", 0.78)

    nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], ramp_stone.inputs["Fac"])
    nt.links.new(noise.outputs["Fac"], ramp_moss.inputs["Fac"])
    nt.links.new(ramp_moss.outputs["Color"], mix_moss.inputs["Factor"])
    nt.links.new(ramp_stone.outputs["Color"], mix_moss.inputs[6])
    nt.links.new(mix_moss.outputs[2], bsdf.inputs["Base Color"])
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_tile_material():
    mat = bpy.data.materials.new("Mat_Terracotta")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    obj_info = nt.nodes.new("ShaderNodeObjectInfo")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 8.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.31, 0.11, 0.06, 1.0)
    ramp.color_ramp.elements[1].color = (0.58, 0.24, 0.11, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25

    set_bsdf_input(bsdf, "Roughness", 0.65)
    nt.links.new(obj_info.outputs["Random"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_simple_mat(name, color, rough=0.5, metal=0.0, trans=0.0, ior=1.45, emission=None, em_str=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    set_bsdf_input(bsdf, "Base Color", (*color, 1.0))
    set_bsdf_input(bsdf, "Roughness", rough)
    set_bsdf_input(bsdf, "Metallic", metal)
    set_bsdf_input(bsdf, "Transmission Weight", trans)
    set_bsdf_input(bsdf, "IOR", ior)
    if emission is not None:
        set_bsdf_input(bsdf, "Emission Color", (*emission, 1.0))
        set_bsdf_input(bsdf, "Emission Strength", em_str)
    return mat


def make_xray_body_mat():
    mat = bpy.data.materials.new("Mat_XRay_Shell")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.08, 0.22, 0.30, 1.0)
    ramp.color_ramp.elements[1].color = (0.25, 0.78, 0.96, 1.0)

    set_bsdf_input(bsdf, "Base Color", (0.72, 0.90, 0.98, 1.0))
    set_bsdf_input(bsdf, "Roughness", 0.22)
    set_bsdf_input(bsdf, "Transmission Weight", 0.88)
    set_bsdf_input(bsdf, "IOR", 1.15)
    set_bsdf_input(bsdf, "Emission Strength", 1.35)

    nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------
# Pembangun Environment & Aset Prosedural
# ------------------------------------------------------------------
def create_box(name, size, loc, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    obj.data.materials.append(mat)
    return obj


def build_roof_tiles(mat_tile):
    mesh = bpy.data.meshes.new("TileBase")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.24, 0.34, 0.045), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_tile)

    col = bpy.data.collections.new("RoofTiles")
    bpy.context.scene.collection.children.link(col)
    rng = random.Random(7)

    for row in range(10):
        y = -1.1 + row * 0.27
        z = 3.25 + row * 0.145
        for c in range(22):
            x = -2.9 + c * 0.27
            tile = bpy.data.objects.new(f"Tile_{row}_{c}", mesh)
            tile.location = (x, y, z + rng.uniform(-0.008, 0.008))
            tile.rotation_euler = (0.48 + rng.uniform(-0.03, 0.03), rng.uniform(-0.02, 0.02), 0.0)
            col.objects.link(tile)


def build_environment(mats):
    for i in range(12):
        y = -2.4 + i * 0.42
        create_box(f"Plank_{i}", (7.0, 0.39, 0.12), (0, y, -0.06), mats["wood"], bevel=0.012)

    create_box("StoneWall", (7.4, 0.55, 2.2), (0, 2.65, 1.05), mats["stone"], bevel=0.04)
    create_box("WallBack", (7.4, 0.35, 3.6), (0, 3.0, 1.8), mats["stone"])

    for px in (-2.7, 2.7):
        create_box(f"Pillar_{px}", (0.22, 0.22, 3.3), (px, -0.85, 1.65), mats["wood_dark"], bevel=0.02)

    build_roof_tiles(mats["tile"])

    bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 32, -0.45))
    ground = bpy.context.active_object
    ground.name = "Ground"
    ground.data.materials.append(mats["grass"])

    for idx, (mx, my, mz, sx, sy, sz) in enumerate([
        (-16, 42, 6, 18, 12, 13),
        (8, 48, 8, 22, 14, 16),
        (26, 38, 5, 14, 10, 11),
    ]):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0, location=(mx, my, mz))
        m = bpy.context.active_object
        m.name = f"Mountain_{idx}"
        m.scale = (sx, sy, sz)
        m.data.materials.append(mats["mountain"])

    leaf_mesh = bpy.data.meshes.new("BushLeaf")
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.14)
    bmesh.ops.scale(bm, vec=(1.3, 0.8, 0.55), verts=bm.verts)
    bm.to_mesh(leaf_mesh)
    bm.free()
    leaf_mesh.materials.append(mats["foliage"])

    fol_col = bpy.data.collections.new("FoliageInstanced")
    bpy.context.scene.collection.children.link(fol_col)
    rng = random.Random(21)
    for i in range(180):
        side = -1 if i % 2 == 0 else 1
        lx = side * rng.uniform(2.9, 5.2)
        ly = rng.uniform(-1.5, 4.0)
        lz = rng.uniform(0.05, 1.35)
        leaf = bpy.data.objects.new(f"Leaf_{i}", leaf_mesh)
        leaf.location = (lx, ly, lz)
        leaf.rotation_euler = (rng.uniform(0, 3.14), rng.uniform(0, 3.14), rng.uniform(0, 3.14))
        s = rng.uniform(0.7, 1.9)
        leaf.scale = (s, s, s)
        fol_col.objects.link(leaf)

    create_box("TableTop", (1.35, 0.78, 0.08), (0.35, 0.25, 0.76), mats["wood_dark"], bevel=0.015)
    for lx in (-0.22, 0.92):
        for ly in (-0.05, 0.55):
            create_box(f"TLeg_{lx}_{ly}", (0.07, 0.07, 0.72), (lx, ly, 0.36), mats["wood_dark"])

    create_box("ChairSeat", (0.56, 0.54, 0.06), (-0.42, 0.0, 0.45), mats["wood"], bevel=0.015)
    create_box("ChairBack", (0.56, 0.06, 0.58), (-0.42, 0.24, 0.76), mats["wood"], bevel=0.015)
    for cx in (-0.66, -0.18):
        for cy in (-0.22, 0.22):
            create_box(f"CLeg_{cx}_{cy}", (0.055, 0.055, 0.44), (cx, cy, 0.22), mats["wood"])

    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.052, depth=0.145, location=(0.22, 0.16, 0.875))
    glass = bpy.context.active_object
    glass.name = "Glass"
    glass.data.materials.append(mats["glass"])

    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.045, depth=0.095, location=(0.22, 0.16, 0.855))
    water = bpy.context.active_object
    water.name = "Water"
    water.data.materials.append(mats["water"])
    return glass, water


def build_character_and_organs(mats):
    root = bpy.data.objects.new("CharacterRoot", None)
    bpy.context.scene.collection.objects.link(root)

    def part_uv(name, loc, scale, mat, parent=root, rot=(0, 0, 0)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=1.0, location=loc)
        o = bpy.context.active_object
        o.name = name
        o.scale = scale
        o.rotation_euler = rot
        bpy.ops.object.shade_smooth()
        o.data.materials.append(mat)
        o.parent = parent
        return o

    def part_cyl(name, loc, radius, depth, mat, parent=root):
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=radius, depth=depth, location=loc)
        o = bpy.context.active_object
        o.name = name
        bpy.ops.object.shade_smooth()
        o.data.materials.append(mat)
        o.parent = parent
        return o

    torso_shirt = part_uv("TorsoShirt", (0, 0, 1.16), (0.21, 0.14, 0.29), mats["shirt"])
    torso_xray = part_uv("TorsoXRay", (0, 0, 1.16), (0.215, 0.145, 0.295), mats["xray"])

    head = part_uv("Head", (0, 0, 1.62), (0.145, 0.145, 0.175), mats["skin"])
    hair = part_uv("Hair", (0, 0.02, 1.69), (0.15, 0.15, 0.12), mats["hair"])
    arm_l = part_uv("ArmL", (-0.28, -0.02, 1.16), (0.062, 0.062, 0.25), mats["shirt"])
    arm_r = part_uv("ArmR", (0.28, -0.10, 1.24), (0.062, 0.062, 0.25), mats["shirt"])
    leg_l = part_uv("LegL", (-0.09, 0, 0.44), (0.075, 0.075, 0.39), mats["pants"])
    leg_r = part_uv("LegR", (0.09, 0, 0.44), (0.075, 0.075, 0.39), mats["pants"])

    # Sepasang organ (calm hijau-emas & warn merah-oranye) ditoggle via hide_render
    organ_calm_objs = [
        part_cyl("EsophagusCalm", (0.0, -0.01, 1.32), 0.022, 0.38, mats["organ_calm"]),
        part_uv("StomachCalm", (0.04, -0.02, 1.07), (0.095, 0.072, 0.105), mats["organ_calm"], rot=(0, 0.35, 0)),
        part_uv("SphincterCalm", (0.0, -0.01, 1.165), (0.036, 0.036, 0.022), mats["nerve_calm"]),
        part_uv("VagusNerveCalm", (-0.045, 0.01, 1.22), (0.014, 0.014, 0.20), mats["nerve_calm"]),
    ]
    organ_warn_objs = [
        part_cyl("EsophagusWarn", (0.0, -0.01, 1.32), 0.022, 0.38, mats["organ_warn"]),
        part_uv("StomachWarn", (0.04, -0.02, 1.07), (0.095, 0.072, 0.105), mats["organ_warn"], rot=(0, 0.35, 0)),
        part_uv("SphincterWarn", (0.0, -0.01, 1.165), (0.036, 0.036, 0.022), mats["nerve_warn"]),
        part_uv("VagusNerveWarn", (-0.045, 0.01, 1.22), (0.014, 0.014, 0.20), mats["nerve_warn"]),
    ]

    drops = [
        part_uv(f"WaterDrop_{i}", (0.0, -0.02, 1.45 - i * 0.025), (0.016, 0.016, 0.016), mats["drop_blue"])
        for i in range(18)
    ]
    bubbles = [
        part_uv(f"AirBubble_{i}", (0.03, -0.04, 1.06), (0.018, 0.018, 0.018), mats["bubble_warn"])
        for i in range(12)
    ]

    return {
        "root": root,
        "torso_shirt": torso_shirt,
        "torso_xray": torso_xray,
        "head": head,
        "hair": hair,
        "arm_l": arm_l,
        "arm_r": arm_r,
        "leg_l": leg_l,
        "leg_r": leg_r,
        "organ_calm": organ_calm_objs,
        "organ_warn": organ_warn_objs,
        "drops": drops,
        "bubbles": bubbles,
    }

def setup_world_and_compositor():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = True
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False

    if hasattr(scene.render, "compositor_device"):
        scene.render.compositor_device = "CPU"

    world = bpy.data.worlds.new("MorningWorld")
    scene.world = world
    if hasattr(world, "use_nodes"):
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")

    # Kompatibel Blender 4.x (NISHITA) dan 5.x (MULTIPLE_SCATTERING / SINGLE_SCATTERING)
    valid_sky = [i.identifier for i in sky.bl_rna.properties["sky_type"].enum_items]
    for candidate in ("MULTIPLE_SCATTERING", "SINGLE_SCATTERING", "NISHITA", "PREETHAM"):
        if candidate in valid_sky:
            sky.sky_type = candidate
            break

    sky.sun_disc = True
    sky.sun_elevation = math.radians(17.0)
    sky.sun_rotation = math.radians(52.0)
    if "air_density" in sky.bl_rna.properties:
        sky.air_density = 1.3
    if "dust_density" in sky.bl_rna.properties:
        sky.dust_density = 1.6
    bg.inputs["Strength"].default_value = 0.55
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.15

    # Atmospheric Fog (Mist Pass)
    vl = scene.view_layers[0]
    vl.use_pass_mist = True
    world.mist_settings.start = 10.0
    world.mist_settings.depth = 52.0
    world.mist_settings.falloff = "QUADRATIC"

    # Compositor kompatibel Blender 5.0+ (compositing_node_group) & fallback 4.x
    if hasattr(scene, "compositing_node_group"):
        cnt = bpy.data.node_groups.new("JedaCompositor", "CompositorNodeTree")
        scene.compositing_node_group = cnt
        cnt.interface.new_socket(
            name="Image", in_out="OUTPUT", socket_type="NodeSocketColor"
        )
        rl = cnt.nodes.new("CompositorNodeRLayers")
        mix_fog = cnt.nodes.new("ShaderNodeMix")
        mix_fog.data_type = "RGBA"
        mix_fog.blend_type = "MIX"
        mix_fog.inputs[7].default_value = (0.76, 0.83, 0.90, 1.0)

        glare = cnt.nodes.new("CompositorNodeGlare")
        if "Type" in glare.inputs:
            try:
                glare.inputs["Type"].default_value = "Fog Glow"
            except Exception:
                pass
        if "Threshold" in glare.inputs:
            glare.inputs["Threshold"].default_value = 1.15

        comp = cnt.nodes.new("NodeGroupOutput")
        cnt.links.new(rl.outputs["Mist"], mix_fog.inputs[0])
        cnt.links.new(rl.outputs["Image"], mix_fog.inputs[6])
        cnt.links.new(mix_fog.outputs[2], glare.inputs["Image"])
        cnt.links.new(glare.outputs["Image"], comp.inputs[0])
    else:
        scene.use_nodes = True
        cnt = scene.node_tree
        cnt.nodes.clear()
        rl = cnt.nodes.new("CompositorNodeRLayers")
        mix_fog = cnt.nodes.new("CompositorNodeMixRGB")
        mix_fog.blend_type = "MIX"
        mix_fog.inputs[2].default_value = (0.76, 0.83, 0.90, 1.0)
        glare = cnt.nodes.new("CompositorNodeGlare")
        glare.glare_type = "FOG_GLOW"
        glare.threshold = 1.15
        glare.size = 6
        comp = cnt.nodes.new("CompositorNodeComposite")
        cnt.links.new(rl.outputs["Mist"], mix_fog.inputs["Fac"])
        cnt.links.new(rl.outputs["Image"], mix_fog.inputs[1])
        cnt.links.new(mix_fog.outputs["Image"], glare.inputs["Image"])
        cnt.links.new(glare.outputs["Image"], comp.inputs["Image"])

def setup_camera_and_lights():
    bpy.ops.object.camera_add(location=(0.0, -4.4, 1.65), rotation=(math.radians(82), 0, 0))
    cam = bpy.context.active_object
    cam.name = "MainCam"
    cam.data.lens = 38.0
    bpy.context.scene.camera = cam

    bpy.ops.object.light_add(type="AREA", location=(-1.2, 1.6, 2.3))
    fill = bpy.context.active_object
    fill.data.energy = 85.0
    fill.data.color = (1.0, 0.86, 0.68)
    fill.data.size = 2.0
    return cam


def point_camera_at(cam, target_vec):
    direction = target_vec - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def animate_scene(timeline_data, rig, glass, water, cam):
    scenes = timeline_data["scenes"]
    total_frames = timeline_data["total_frames"]
    fps = timeline_data["fps"]
    bpy.context.scene.render.fps = fps
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = total_frames

    for f in range(1, total_frames + 1):
        active = scenes[-1]
        for s in scenes:
            if s["start_frame"] <= f <= s["end_frame"]:
                active = s
                break

        span = max(1, active["end_frame"] - active["start_frame"])
        u = (f - active["start_frame"]) / float(span)
        mode = active["mode"]
        t = f / float(fps)

        xray = mode in ("xray_rush", "xray_reflux", "xray_calm")
        calm = mode == "xray_calm"
        sitting = mode in ("xray_calm", "closing_wide")

        if sitting:
            rig["root"].location = (-0.42, 0.0, -0.32)
            rig["leg_l"].rotation_euler = (math.radians(78), 0, 0)
            rig["leg_r"].rotation_euler = (math.radians(78), 0, 0)
            rig["leg_l"].location = (-0.09, -0.22, 0.72)
            rig["leg_r"].location = (0.09, -0.22, 0.72)
        else:
            rig["root"].location = (-0.35, -0.20, 0.0)
            rig["leg_l"].rotation_euler = (0, 0, 0)
            rig["leg_r"].rotation_euler = (0, 0, 0)
            rig["leg_l"].location = (-0.09, 0.0, 0.44)
            rig["leg_r"].location = (0.09, 0.0, 0.44)

        rig["torso_shirt"].hide_render = xray
        rig["torso_xray"].hide_render = not xray
        rig["torso_shirt"].keyframe_insert("hide_render", frame=f)
        rig["torso_xray"].keyframe_insert("hide_render", frame=f)

        for o in rig["organ_calm"]:
            o.hide_render = not (xray and calm)
            o.keyframe_insert("hide_render", frame=f)
        for o in rig["organ_warn"]:
            o.hide_render = not (xray and not calm)
            o.keyframe_insert("hide_render", frame=f)

        if xray:
            speed = 0.55 if calm else 1.85
            for idx, d in enumerate(rig["drops"]):
                d.hide_render = False
                phase = ((t * speed) + idx * 0.09) % 1.0
                d.location = (0.02 * math.sin(phase * 6.0), -0.02, 1.49 - phase * 0.45)
                d.keyframe_insert("location", frame=f)
                d.keyframe_insert("hide_render", frame=f)

            show_bubbles = mode in ("xray_rush", "xray_reflux")
            for idx, b in enumerate(rig["bubbles"]):
                b.hide_render = not show_bubbles
                if show_bubbles:
                    jitter = 0.025 * math.sin(t * 7.0 + idx)
                    rise = ((t * 0.7) + idx * 0.12) % 1.0
                    b.location = (
                        0.03 + 0.055 * math.cos(idx * 1.4 + t * 2.0),
                        -0.035,
                        1.03 + rise * (0.28 if mode == "xray_reflux" else 0.14) + jitter,
                    )
                b.keyframe_insert("location", frame=f)
                b.keyframe_insert("hide_render", frame=f)
        else:
            for d in rig["drops"]:
                d.hide_render = True
                d.keyframe_insert("hide_render", frame=f)
            for b in rig["bubbles"]:
                b.hide_render = True
                b.keyframe_insert("hide_render", frame=f)

        if mode == "standing_drink":
            lift = 0.5 + 0.5 * math.sin(t * 4.5)
            rig["arm_r"].rotation_euler = (-0.9 * lift, 0, -0.35)
            glass.location = (0.22 - 0.30 * lift, 0.16 - 0.34 * lift, 0.875 + 0.56 * lift)
            water.location = (glass.location.x, glass.location.y, glass.location.z - 0.02)
        elif mode == "xray_calm":
            sip = 0.5 + 0.5 * math.sin(t * 1.4)
            rig["arm_r"].rotation_euler = (-0.55 * sip, 0, -0.25)
            glass.location = (0.22 - 0.25 * sip, 0.16 - 0.18 * sip, 0.875 + 0.26 * sip)
            water.location = (glass.location.x, glass.location.y, glass.location.z - 0.02)
        else:
            rig["arm_r"].rotation_euler = (-0.15, 0, -0.1)
            glass.location = (0.22, 0.16, 0.875)
            water.location = (0.22, 0.16, 0.855)

        if mode == "hook":
            cam.location = (-0.6 + 0.4 * u, -4.5 + 0.8 * u, 1.85 - 0.25 * u)
            target = Vector((-0.15, 0.0, 1.25))
        elif mode == "orbit_glass":
            ang = math.radians(-22 + 44 * u)
            cam.location = (0.22 + math.sin(ang) * 1.55, 0.16 - math.cos(ang) * 1.55, 1.15)
            target = Vector((0.18, 0.15, 0.88))
        elif xray:
            cam.location = (-0.42 + 0.22 * math.sin(u * math.pi), -1.75, 1.12 - (0.14 if sitting else -0.05))
            target = Vector((-0.38 if sitting else -0.35, -0.05, 0.90 if sitting else 1.20))
        else:
            cam.location = (0.35 * u, -3.4 - 1.6 * u, 1.35 + 0.55 * u)
            target = Vector((-0.10, 0.15, 1.12))

        point_camera_at(cam, target)

        rig["root"].keyframe_insert("location", frame=f)
        rig["leg_l"].keyframe_insert("location", frame=f)
        rig["leg_l"].keyframe_insert("rotation_euler", frame=f)
        rig["leg_r"].keyframe_insert("location", frame=f)
        rig["leg_r"].keyframe_insert("rotation_euler", frame=f)
        rig["arm_r"].keyframe_insert("rotation_euler", frame=f)
        glass.keyframe_insert("location", frame=f)
        water.keyframe_insert("location", frame=f)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)


def main():
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    timeline_data = json.loads(Path(args.timeline).read_text(encoding="utf-8"))

    clear_scene()
    setup_world_and_compositor()

    mats = {
        "wood": make_wood_material("Mat_Wood", dark=False),
        "wood_dark": make_wood_material("Mat_Wood_Dark", dark=True),
        "stone": make_stone_moss_material(),
        "tile": make_tile_material(),
        "grass": make_simple_mat("Mat_Grass", (0.14, 0.24, 0.08), rough=0.88),
        "foliage": make_simple_mat("Mat_Foliage", (0.16, 0.34, 0.10), rough=0.62),
        "mountain": make_simple_mat("Mat_Mountain", (0.18, 0.24, 0.21), rough=0.95),
        "glass": make_simple_mat("Mat_Glass", (0.94, 0.98, 1.0), rough=0.03, trans=0.98, ior=1.50),
        "water": make_simple_mat("Mat_Water", (0.72, 0.92, 1.0), rough=0.02, trans=0.95, ior=1.33),
        "skin": make_simple_mat("Mat_Skin", (0.76, 0.56, 0.42), rough=0.58),
        "hair": make_simple_mat("Mat_Hair", (0.05, 0.04, 0.035), rough=0.68),
        "shirt": make_simple_mat("Mat_Shirt", (0.12, 0.30, 0.52), rough=0.72),
        "pants": make_simple_mat("Mat_Pants", (0.14, 0.15, 0.17), rough=0.80),
        "xray": make_xray_body_mat(),
        "organ_warn": make_simple_mat("Mat_Organ_Warn", (0.85, 0.28, 0.12), rough=0.35, emission=(0.95, 0.32, 0.08), em_str=1.6),
        "organ_calm": make_simple_mat("Mat_Organ_Calm", (0.18, 0.72, 0.52), rough=0.32, emission=(0.22, 0.85, 0.58), em_str=1.4),
        "nerve_warn": make_simple_mat("Mat_Nerve_Warn", (1.0, 0.22, 0.18), rough=0.25, emission=(1.0, 0.25, 0.18), em_str=2.8),
        "nerve_calm": make_simple_mat("Mat_Nerve_Calm", (0.95, 0.82, 0.28), rough=0.25, emission=(1.0, 0.85, 0.32), em_str=2.6),
        "drop_blue": make_simple_mat("Mat_Drop", (0.35, 0.82, 1.0), rough=0.1, trans=0.6, emission=(0.3, 0.8, 1.0), em_str=1.8),
        "bubble_warn": make_simple_mat("Mat_Bubble", (1.0, 0.68, 0.22), rough=0.2, emission=(1.0, 0.65, 0.18), em_str=2.2),
    }

    glass, water = build_environment(mats)
    rig = build_character_and_organs(mats)
    cam = setup_camera_and_lights()
    animate_scene(timeline_data, rig, glass, water, cam)

    scene = bpy.context.scene
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.cycles.samples = args.samples
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(out_dir / "frame_")
    scene.frame_start = max(1, args.start_frame)
    scene.frame_end = min(timeline_data["total_frames"], args.end_frame)

    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
