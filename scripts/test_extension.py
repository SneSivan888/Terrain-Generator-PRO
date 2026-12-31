"""Exercise the packaged add-on in an isolated Blender user directory."""
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import tomllib
from unittest.mock import patch
from zipfile import ZipFile


# The grid and visible controls for each built-in terrain style, in panel order.
STYLE_DEFAULTS = {
    "MOUNTAINS": (40, 240, 15.49, 0, 1, .021, 5, .52, 2, 1.5, .65, .19, .35, 0, 1, .24, .2),
    "HILLS": (40, 240, 6.5, 0, 1, .05, 2.57, .86, 1.52, .08, 0, 0, .35, 0, 1, .08, .2),
    "ISLANDS": (40, 240, 12.95, 0, 1, .03, 5.9, .63, 1.73, 0, .4, 1, .64, 0, 0, .18, .98),
    "MESAS": (40, 240, 7.31, 0, 1, .035, 3, .52, 1.91, 18.34, .25, 0, .29, .23, .49, 2, 1),
    "ALPINE_SCREE": (90, 540, 37.22, -7.19, 3.15, .008, 15, .45, 2.08, 11.33, 1, .18, .35, 0, 1, 2, 0),
    "OCHRE_BADLANDS": (60, 62, 18.38, 4.13, 34, .008, 13.52, .58, 1.73, 0, 1, .08, .35, .57, .65, .24, .2),
    "BASALT_COAST": (90, 540, 31.11, 0, 18.66, .01, 4.3, 1, 2.08, 1.5, .71, .87, .8, 0, .84, .24, .2),
}


def check_style_defaults(addon, terrain):
    preset = terrain["tsg_preset"]
    mod = addon.operators.modifier(terrain)
    size, count, *values = STYLE_DEFAULTS[preset]
    shape = terrain.tsg_extent
    assert shape.extend and shape.auto_vertices
    assert (shape.size_x, shape.size_y, shape.vertices_x, shape.vertices_y) == (size, size, count, count)
    assert addon.extent.span(mod) == size
    keys = ("Height", "Offset", "Seed", "Scale", "Detail", "Roughness", "Lacunarity", "Warp",
            "Ridges", "Island", "Coast Irregularity", "Terraces", "Terrace Step", "Erosion Detail", "Smooth")
    expected = dict(zip(keys, values, strict=True))
    expected.update({"Wind Direction": 0., "Clamp Min": -12., "Clamp Max": 15.})
    for key, value in expected.items():
        actual = addon.operators.socket(mod, key).value
        assert abs(actual - value) < 2e-6, (preset, key, actual, value)


def test_terrain(bpy, addon):
    if bpy.app.version[:2] != (5, 3):
        raise RuntimeError(f"Unexpected Blender version {bpy.app.version}")
    assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    terrain = bpy.context.active_object
    modifier = addon.operators.modifier(terrain)
    assert modifier.node_group["tsg_generator"]
    assert terrain["tsg_preset"] == "MOUNTAINS"
    check_style_defaults(addon, terrain)
    print("Generate Terrain defaults passed", flush=True)
    shape = terrain.tsg_extent
    shape.extend = shape.auto_vertices = False
    shape.size_x, shape.size_y = 32., 56.
    ops = addon.operators
    options = bpy.ops.object.tsg_preset.get_rna_type().properties["choice"].enum_items
    assert set(options.keys()) == set(STYLE_DEFAULTS) | {"DUNE_FIELD"}
    for option in options:
        # Keep transient erosion evaluations small while switching presets.
        ops.set_input(modifier, addon.performance.VIEW, 20)
        assert bpy.ops.object.tsg_preset(choice=option.identifier) == {"FINISHED"}
        assert terrain["tsg_preset"] == option.identifier
        if option.identifier in STYLE_DEFAULTS:
            check_style_defaults(addon, terrain)
        shape.vertices_x = shape.vertices_y = 48
        ops.set_input(modifier, addon.performance.VIEW, 100)
        # Find a water level that intersects land even for high, dry presets.
        ops.set_input(modifier, "Show Water", False)
        terrain.update_tag()
        mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        heights = [vertex.co.z for vertex in mesh.vertices]
        assert len(mesh.polygons) and max(heights) > min(heights), option.name
        if option.identifier == "ISLANDS":
            ops.set_input(modifier, "Terraces", 1.)
            terrain.update_tag()
            mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            assert heights == [vertex.co.z for vertex in mesh.vertices]
            ops.set_input(modifier, "Terraces", 0.)
        assert not ops.socket(modifier, "Enable Wet Shoreline").value
        ops.set_input(modifier, "Water Level", (min(heights) + max(heights)) / 2)
        ops.set_input(modifier, "Show Water", True)
        ops.set_input(modifier, "Enable Wet Shoreline", True)
        check_wet_bank(bpy, terrain)
        ops.set_input(modifier, "Enable Wet Shoreline", False)
        print(f"{option.name} produced terrain and a wet shoreline", flush=True)


def check_wet_bank(bpy, terrain):
    terrain.update_tag()
    mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    distances = [v.vector.x for v in mesh.attributes["tsg_wet_profile"].data]
    assert min(distances) < 0 < max(distances)
    assert any(v.vector.y > 0 and v.vector.z > 0 for v in mesh.attributes["tsg_wet_response"].data)
    shader = next(n for n in terrain.active_material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for port in ("Base Color", "Roughness"):
        assert shader.inputs[port].links[0].from_node.get("tsg_wet_shoreline_shader")


def test_shore_upgrade(bpy, addon):
    """Reproduce a water-enabled version 23 graph saved without Dune Field."""
    ops = addon.operators
    builder = ops.nodes_builder
    omitted = {s[0] for s in ops.dune_field.SOCKETS + ops.wet_shoreline.SOCKETS}
    legacy = [s for s in builder.SOCKETS if s[0] not in omitted]
    from terrain_styles_53 import template
    with (patch.object(template, "create", builder.create_group),
          patch.object(builder, "SOCKETS", legacy),
          patch.object(ops.dune_field, "select_shape", lambda tree, inputs, shape: shape),
          patch.object(ops.wet_shoreline, "attach", return_value=None)):
        assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    terrain = bpy.context.active_object
    mod = ops.modifier(terrain)
    old = mod.node_group
    old["tsg_version"] = 23
    assert "Use Dune Field" not in builder.input_ids(old)
    assert bpy.ops.object.tsg_preset(choice="ISLANDS") == {"FINISHED"}
    for axis in "XY":
        ops.set_input(mod, "Vertices " + axis, 48)
    ops.set_input(mod, "Water Level", .27)
    original = terrain.active_material = bpy.data.materials.new("Legacy island surface")
    ops.set_input(mod, "Material", original)

    def coordinates():
        terrain.update_tag()
        mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        return [v.co[:] for v in mesh.vertices]

    before = coordinates()
    assert bpy.ops.object.tsg_upgrade() == {"FINISHED"}
    assert terrain["tsg_preset"] == "ISLANDS"
    assert not ops.socket(mod, "Use Dune Field").value
    assert ops.socket(mod, "Show Water").value
    assert abs(ops.socket(mod, "Water Level").value - .27) < 1e-6
    assert terrain.active_material == original
    assert bpy.ops.object.tsg_prepare_shore() == {"FINISHED"}
    assert terrain.active_material != original
    ops.set_input(mod, "Enable Wet Shoreline", True)
    check_wet_bank(bpy, terrain)
    assert coordinates() == before
    print("Legacy islands upgraded without changing water, preset or geometry", flush=True)


def test_wet_shoreline(bpy, addon):
    """Use a real preset, including its material and optional water geometry."""
    ops = addon.operators
    terrain = bpy.context.active_object
    mod = ops.modifier(terrain)
    assert bpy.ops.object.tsg_preset(choice="ISLANDS") == {"FINISHED"}
    assert not ops.socket(mod, "Enable Wet Shoreline").value
    shader = next(n for n in terrain.active_material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for port in ("Base Color", "Roughness"):
        assert shader.inputs[port].links[0].from_node.get("tsg_wet_shoreline_shader")

    def evaluate(**changes):
        for name, value in changes.items():
            ops.set_input(mod, name.replace("_", " "), value)
        terrain.update_tag()
        return terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data

    def distances(mesh):
        return [v.vector.x for v in mesh.attributes["tsg_wet_profile"].data]

    def response(mesh):
        return [v.vector.y for v in mesh.attributes["tsg_wet_response"].data]

    dry = evaluate()
    vertices = [tuple(v.co) for v in dry.vertices]
    assert "tsg_wet_profile" not in dry.attributes
    wet = evaluate(Enable_Wet_Shoreline=True, Wet_Width=1.)
    assert vertices == [tuple(v.co) for v in wet.vertices]
    assert max(response(wet)) > 0.
    original = distances(wet)
    assert min(original) < 0. < max(original)
    wider = distances(evaluate(Wet_Width=2.))
    assert all(abs(a - 2 * b) < 1e-5 for a, b in zip(original, wider))
    assert wider != distances(evaluate(Water_Level=.35))
    cropped = evaluate(Water_Scale_X=.5)
    limit = ops.socket(mod, "Size X").value / 4
    assert all(w == 0 for v, w in zip(cropped.vertices, response(cropped)) if abs(v.co.x) > limit + .001)
    assert max(response(evaluate(Wetness=0.))) == 0.
    assert max(response(evaluate(Wetness=1., Water_Level=-100.))) == 0.
    assert max(response(evaluate(Water_Level=100.))) == 0.
    assert "tsg_wet_profile" not in evaluate(Show_Water=False).attributes
    # Applying custom layers should wet the private copy and leave the artist's
    # source material and its linked color texture intact.
    source = bpy.data.materials.new("Shore test sand")
    nodes = source.node_tree.nodes
    dry_shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    noise = nodes.new("ShaderNodeTexNoise")
    source.node_tree.links.new(noise.outputs["Color"], dry_shader.inputs["Base Color"])
    layer = terrain.tsg_landscape.beach_stack.layers.add()
    layer.uid = "shore-test"
    layer.material = source
    assert bpy.ops.object.tsg_apply_layers() == {"FINISHED"}
    assert dry_shader.inputs["Base Color"].links[0].from_node == noise
    private = next(n.node_tree for n in terrain.active_material.node_tree.nodes
                   if n.get("layer_uid") == layer.uid and n.get("tsg_custom_role") == "source_shader")
    wet_shader = next(n for n in private.nodes if n.type == "BSDF_PRINCIPLED")
    tint = wet_shader.inputs["Base Color"].links[0].from_node
    assert tint.get("tsg_wet_shoreline_shader")
    assert tint.inputs["Base Color"].links[0].from_node.type == "TEX_NOISE"
    print("Wet Shoreline controls, water footprint, dry fallback and material layers passed", flush=True)


def restore_dune_grid(ops, mod):
    """Compare layers and dunes at the same scale as the original test field."""
    for axis in "XY":
        ops.set_input(mod, "Size " + axis, 200.)
        ops.set_input(mod, "Vertices " + axis, 64)
    mod.id_data.update_tag()


def test_dunes(bpy, addon):
    ops = addon.operators
    assert bpy.ops.mesh.tsg_generate(dunes=True) == {"FINISHED"}
    field = bpy.context.active_object
    mod = ops.modifier(field)
    assert field["tsg_preset"] == "DUNE_FIELD"
    assert ops.socket(mod, "Use Dune Field").value
    for axis in "XY":
        assert ops.socket(mod, "Size " + axis).value == 200.
        assert ops.socket(mod, "Vertices " + axis).value == 512
        ops.set_input(mod, "Vertices " + axis, 64)

    def heights():
        field.update_tag()
        mesh = field.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        assert len(mesh.vertices) == 64 * 64
        assert "tsg_height" in mesh.attributes and "UVMap" in mesh.uv_layers
        return [v.co.z for v in mesh.vertices]

    base = heights()
    ops.set_input(mod, "Dune Field Ripples", 3.)
    rippled = heights()
    assert rippled != base
    ops.set_input(mod, "Wind Direction", .7)
    assert heights() != rippled
    assert bpy.ops.object.tsg_preset(choice="HILLS") == {"FINISHED"}
    assert not ops.socket(mod, "Use Dune Field").value
    restore_dune_grid(ops, mod)
    assert bpy.ops.object.tsg_preset(choice="DUNE_FIELD") == {"FINISHED"}
    assert heights() == base
    print("Dune Field controls, terrain attributes and preset switching passed", flush=True)


def test_layer_textures(bpy, addon):
    """Check actual elevations and independently editable texture modes."""
    terrain = bpy.context.active_object
    stack = terrain.tsg_relief
    tree = addon.operators.modifier(terrain).node_group

    def apply(action, **kw):
        assert bpy.ops.object.tsg_relief(action=action, **kw) == {"FINISHED"}

    def heights():
        mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        values = [v.co.z for v in mesh.vertices]
        assert len(values) == 64 * 64
        return values

    base = heights()
    results = set()
    for source, mode, value in (("NOISE", "fractal", "RIDGED_MULTIFRACTAL"),
                                ("MAGIC", "depth", 5),
                                ("VORONOI", "feature", "DISTANCE_TO_EDGE"),
                                ("WAVE", "wave_type", "RINGS")):
        apply("ADD", source=source)
        layer = stack.layers[0]
        layer.blend = "REPLACE"
        initial = heights()
        assert initial != base and max(initial) > min(initial), source
        results.add(tuple(initial))
        layer.seed += 1
        seeded = heights()
        assert seeded != initial, source
        setattr(layer, mode, value)
        changed = heights()
        assert changed != seeded, source
        layer.midlevel = .25
        assert all(abs(a - b - .5) < 1e-5 for a, b in zip(heights(), changed)), source
        apply("REMOVE")
    assert len(results) == 4 and heights() == base

    apply("ADD", source="NOISE")
    layer = stack.layers[0]
    assert layer.dimensions == "2D" and layer.fractal == "FBM" and layer.normalize
    layer.dimensions = "3D"
    layer.lacunarity = 2.7
    layer.distortion = .3
    original = heights()
    apply("COPY")
    apply("SOLO", index=1)
    assert heights() == original
    stack.layers[1].source = "VORONOI"
    assert heights() != original
    apply("SOLO", index=0)
    assert heights() == original
    for node in tree.nodes:
        if node.get("tsg_relief_uid"):
            assert all(node.inputs[key].is_linked for key in ("Geometry", "Size X", "Size Y",
                                                              "Paint Guide", "Use Painted Masks"))
    apply("REMOVE")
    apply("REMOVE")
    assert heights() == base
    print("Noise, Magic, Voronoi, Wave, midlevel and independent copies passed", flush=True)


def test_warped_layer(bpy, addon):
    """Check domain mapping, the two height systems and live layer masks."""
    from math import isfinite
    obj = bpy.context.active_object
    mod = addon.operators.modifier(obj)
    stack = obj.tsg_relief

    def apply(action, **kw):
        assert bpy.ops.object.tsg_relief(action=action, **kw) == {"FINISHED"}

    def mesh():
        return obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data

    def heights():
        values = [v.co.z for v in mesh().vertices]
        assert len(values) == 64 * 64 and all(map(isfinite, values))
        return values

    base = heights()
    apply("WARP")
    layer = stack.layers[0]
    assert layer.use_warp and layer.height_mode == "SCALED"
    layer.blend = "REPLACE"
    original = heights()
    assert original != base and max(original) > min(original)
    layer.warp_y.seed = 1
    seeded = heights()
    assert seeded != original
    layer.height_offset = .25
    assert all(abs(a - b - .25) < 1e-5 for a, b in zip(heights(), seeded))
    layer.height_offset = 0.
    span = min(addon.operators.socket(mod, k).value for k in ("Size X", "Size Y"))
    stack.global_height = span * .1
    stack.auto_height = False
    assert all(abs(a - b * .5) < 1e-5 for a, b in zip(heights(), seeded))
    stack.auto_height = True
    layer.warp_x.source = "VORONOI"
    layer.warp_x.feature = "SMOOTH_F1"
    layer.warp_y.source = "MAGIC"
    layer.warp_y.depth = 4
    layer.warp_x.scale_y = 1.3
    layer.warp_y.rotation = .8
    changed = heights()
    assert changed != seeded
    apply("COPY")
    apply("SOLO", index=1)
    assert heights() == changed
    stack.layers[1].warp_y.source = "WAVE"
    assert heights() != changed
    apply("REMOVE")
    assert heights() == changed
    layer = stack.layers[0]
    layer.use_radius = True
    layer.radius = 30.
    layer.mix_factor = .5
    apply("SCATTER")
    assert heights()[0] == base[0]
    weights = [x.value for x in mesh().attributes[layer.scatter_group].data]
    assert min(weights) == 0. and max(weights) == .5
    layer.warp_y.seed = 19
    assert weights == [x.value for x in mesh().attributes[layer.scatter_group].data]
    layer.use_warp = False
    layer.height_mode = "CLASSIC"
    assert heights() != base
    apply("REMOVE")
    assert heights() == base
    print("Domain warping, scaled height, independent copies and live masks passed", flush=True)


def test_terrain_layers(bpy, addon):
    """Keep the original Dune Field editable underneath the relief stack."""
    ops = addon.operators
    terrain = bpy.context.active_object
    mod = ops.modifier(terrain)
    material = terrain.active_material
    stack = terrain.tsg_relief
    sockets = ops.nodes_builder.input_ids(mod.node_group)

    def apply(action, **args):
        assert bpy.ops.object.tsg_relief(action=action, **args) == {"FINISHED"}

    def heights():
        mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        return [v.co.z for v in mesh.vertices]

    base = heights()
    apply("ADD", source="FLAT")
    layer = stack.layers[0]
    layer.use_radius = False
    layer.height = 2.
    layer.opacity = .5
    for mode, target in (("ADD", lambda z: z + 2), ("SUBTRACT", lambda z: z - 2),
                         ("REPLACE", lambda z: 2), ("MAX", lambda z: max(z, 2)),
                         ("MIN", lambda z: min(z, 2))):
        layer.blend = mode
        assert all(abs(actual - (z + target(z)) / 2) < 1e-5
                   for actual, z in zip(heights(), base)), mode
    layer.blend = "ADD"
    layer.use_radius = True
    layer.radius = 30.
    masked = heights()
    assert masked[0] == base[0] and masked != base
    layer.invert = True
    assert all(abs(a + b - 2*z - 1) < 1e-5 for a, b, z in zip(masked, heights(), base))
    layer.paint = "Stone Density"
    assert heights() == base  # Inverting a missing guide must not affect the whole field.
    layer.paint = "NONE"
    layer.invert = False
    apply("PREVIEW")
    assert addon.vegetation.preview_name(mod) == "tsg_relief_" + layer.uid
    assert terrain.active_material == material
    apply("PREVIEW")
    apply("COPY")
    assert stack.layers[0].uid != stack.layers[1].uid
    stack.layers[1].blend = "REPLACE"
    both = heights()
    apply("UP")
    assert heights() != both
    apply("SOLO", index=1)
    assert heights() == masked
    apply("SOLO", index=1)
    apply("REMOVE")
    apply("REMOVE")
    assert heights() == base and terrain.active_material == material
    assert ops.nodes_builder.input_ids(mod.node_group) == sockets
    apply("EXAMPLE")
    assert len(stack.layers) == 3 and heights() != base
    assert bpy.ops.object.tsg_preset(choice="ISLANDS") == {"FINISHED"}
    assert len(stack.layers) == 3
    check_style_defaults(addon, terrain)
    # The example plateau and ridges were authored for a 200 m field.
    restore_dune_grid(ops, mod)
    ops.set_input(mod, "Enable Wet Shoreline", True)
    check_wet_bank(bpy, terrain)
    print("Terrain layer blends, masks, order, solo, restoration and wet shoreline passed", flush=True)


def test_layer_scatter(bpy, addon):
    """Export a live layer mask on the example stack with water still enabled."""
    obj = bpy.context.active_object
    mod = addon.operators.modifier(obj)
    stack = obj.tsg_relief
    tree = mod.node_group

    def apply(action, **kw):
        assert bpy.ops.object.tsg_relief(action=action, **kw) == {"FINISHED"}

    def compare(layer):
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        preview = mesh.attributes.get("tsg_relief_" + layer.uid)
        expected = [v.value for v in preview.data] if preview else [0.] * len(mesh.vertices)
        attr = mesh.attributes[layer.scatter_group]
        assert attr.domain == "POINT" and attr.data_type == "FLOAT"
        weights = [v.value for v in attr.data]
        assert all(0. <= w <= 1. for w in weights)
        assert all(abs(w - v) < 1e-6 for w, v in zip(weights, expected))
        return weights

    layer = stack.layers[2]
    layer.name = "Plateau 3"
    layer.use_noise = True
    layer.noise_scale = .03
    apply("PREVIEW", index=2)
    apply("SCATTER", index=2)
    name = layer.scatter_group
    assert name == "GeoScatter_Layer_Plateau_3" and obj.vertex_groups.active.name == name
    assert addon.vegetation.preview_name(mod) == "tsg_relief_" + layer.uid
    before = len(tree.nodes), len(obj.vertex_groups)
    apply("SCATTER")
    assert before == (len(tree.nodes), len(obj.vertex_groups))
    apply("PREVIEW")
    full = compare(layer)
    assert min(full) == 0 and max(full) > 0
    layer.opacity = .5
    assert all(abs(w - .5 * f) < 1e-6 for w, f in zip(compare(layer), full))
    layer.name = "Renamed"
    layer.invert = True
    assert layer.scatter_group == name and compare(layer) != full
    layer.enabled = False
    assert not any(compare(layer))
    layer.enabled = True
    apply("COPY")
    assert not stack.layers[3].scatter_group
    stack.layers[3].name = "Plateau 3"
    apply("SCATTER", index=3)
    second = stack.layers[3].scatter_group
    assert second != name and second in obj.vertex_groups
    apply("UP")
    assert stack.layers[2].scatter_group == second
    apply("SOLO", index=2)
    assert not any(compare(stack.layers[3]))
    apply("SOLO", index=2)
    apply("UNLINK", index=3)
    assert name not in obj.vertex_groups and second in obj.vertex_groups
    weights = compare(stack.layers[2])
    assert max(weights) > 0
    copy = addon.mesh_detail.convert(bpy.context, obj, "MESH", 0, False)
    group = copy.vertex_groups[second]
    assert len(weights) == len(copy.data.vertices)
    for vertex, value in zip(copy.data.vertices, weights):
        stored = next((g.weight for g in vertex.groups if g.group == group.index), 0.)
        assert abs(stored - value) <= 1 / 2048 + 1e-6
    bpy.context.view_layer.objects.active = obj
    apply("REMOVE", index=2)
    assert second not in obj.vertex_groups
    assert not any(n.get("tsg_relief_scatter") for n in tree.nodes)
    assert all(key in obj.vertex_groups for key in addon.operators.MASK_NAMES)
    print("Live Geo-Scatter layer masks, duplicates, mesh weights and cleanup passed", flush=True)


def test_material_scatter(bpy, addon):
    """Match the selected material preview on land and keep water at zero."""
    import numpy as np
    from terrain_styles_53 import custom_materials as cm, material_scatter

    assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    obj = bpy.context.object
    ops = addon.operators
    mod = ops.modifier(obj)
    state = obj.tsg_landscape
    obj.tsg_extent.vertices_x = obj.tsg_extent.vertices_y = 48
    ops.set_input(mod, ops.adaptive_topology.ON, False)
    for name, value in (("Show Water", True), ("Water Level", 2.45), ("Lowland Ceiling", 4.),
                        ("Rock Slope Start", .1), ("Rock Slope Fade", .12)):
        ops.set_input(mod, name, value)
    state.fill_ground = False
    state.lowground_height = 3.
    state.lowground_fade = 1.
    source = bpy.data.materials.new("Granite")
    reserved = obj.vertex_groups.new(name="GeoScatter_Mat_Rock_Granite").name

    def apply(zone, action, **kw):
        assert bpy.ops.object.tsg_custom_layer(zone=zone, action=action, **kw) == {"FINISHED"}

    def weights(name):
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        attr = mesh.attributes[name]
        assert attr.domain == "POINT" and attr.data_type == "FLOAT"
        values = np.array([v.value for v in attr.data])
        assert len(values) == 48 * 48 + 4 and not values[:4].any()
        return values

    names = {}
    for zone in (*cm.ZONES, "global"):
        apply(zone, "ADD")
        layer = cm.stack_for(state, zone).layers[0]
        layer.material = source
        layer.mask_mode = "FULL"
        layer.strength = .6
        apply(zone, "SCATTER")
        name = names[zone] = layer.scatter_group
        assert obj.vertex_groups.active.name == name and name != reserved
        values = weights(name)
        assert 0. < max(values) <= .600001 and min(values) >= 0.
        if zone == "global":
            np.testing.assert_allclose(values[4:], .6)
        elif zone != "lowground":
            np.testing.assert_allclose(values, .6 * weights(cm.ZONE_MASK[zone]), atol=1e-6)
    assert len(set(names.values())) == 6
    assert bpy.ops.object.tsg_apply_layers() == {"FINISHED"}
    state.lowground_height = -50.
    assert not weights(names["lowground"]).any()
    state.fill_ground = True
    np.testing.assert_allclose(weights(names["low"])[4:], .6)

    rock = state.rock_stack
    name = names["rock"]
    region = weights(cm.ZONE_MASK["rock"])
    apply("rock", "PREVIEW")
    count = len(obj.vertex_groups), len(mod.node_group.nodes)
    apply("rock", "SCATTER")
    assert state.preview_mask and count == (len(obj.vertex_groups), len(mod.node_group.nodes))
    apply("rock", "PREVIEW")
    rock.layers[0].combine = "MULTIPLY"
    rock.layers[0].terrain_mask = cm.ZONE_MASK["rock"]
    np.testing.assert_allclose(weights(name), .6 * region, atol=1e-6)
    rock.layers[0].enabled = False
    assert not weights(name).any()
    rock.layers[0].enabled = True
    state.fill_rock = True
    np.testing.assert_allclose(weights(name), region, atol=1e-6)
    state.fill_rock = False
    apply("rock", "COPY")
    assert not rock.layers[1].scatter_group
    apply("rock", "SCATTER", index=1)
    other = rock.layers[1].scatter_group
    assert other != name
    apply("rock", "SOLO")
    assert not weights(name).any()
    np.testing.assert_allclose(weights(other), region, atol=1e-6)
    apply("rock", "SOLO")
    apply("rock", "UP")
    assert rock.layers[0].scatter_group == other
    apply("rock", "UNLINK")
    assert other not in obj.vertex_groups and len(rock.layers) == 2
    apply("rock", "REMOVE")

    layer = state.layers[0]
    name = names["global"]
    layer.strength = 1.
    layer.easing = "LINEAR"
    layer.mask_min, layer.mask_max = 0., 5.
    layer.noise_amount = layer.falloff = 0.
    layer.mask_mode = "HEIGHT"
    np.testing.assert_allclose(weights(name), np.clip(weights("tsg_height") / 5., 0., 1.), atol=1e-6)
    layer.mask_mode = "ATTRIBUTE"
    layer.mask_max = 1.
    layer.mask_name = cm.ZONE_MASK["high"]
    np.testing.assert_allclose(weights(name), weights(names["high"]) / .6, atol=1e-6)
    layer.invert = True
    np.testing.assert_allclose(weights(name)[4:], 1. - weights(layer.mask_name)[4:], atol=1e-6)
    apply("global", "DEFAULT_MASK")
    original = weights(name)
    layer.noise_seed += 1
    current = weights(name)
    assert not np.array_equal(original, current)
    assert bpy.ops.object.tsg_apply_layers() == {"FINISHED"}
    copy = addon.mesh_detail.convert(bpy.context, obj, "MESH", 0, False)
    group = copy.vertex_groups[name]
    stored = [next((g.weight for g in v.groups if g.group == group.index), 0.) for v in copy.data.vertices]
    np.testing.assert_allclose(stored, current, atol=1 / 2048 + 1e-6)
    bpy.context.view_layer.objects.active = obj
    for zone, name in names.items():
        apply(zone, "REMOVE")
        assert name not in obj.vertex_groups
    assert reserved in obj.vertex_groups
    assert not any(node.get(material_scatter.KEY) for node in mod.node_group.nodes)
    print("Custom material masks, region controls, Solo, copies, mesh weights and cleanup passed", flush=True)


def test_extend_terrain(bpy, addon):
    """The Shape controls extend the field on a fixed, centered lattice."""
    assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    obj = bpy.context.active_object
    ops = addon.operators
    mod = ops.modifier(obj)
    shape = obj.tsg_extent
    ops.set_input(mod, ops.adaptive_topology.ON, False)
    shape.vertices_x, shape.vertices_y = 40, 41
    assert shape.extend and shape.auto_vertices

    def snapshot():
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        nx, ny = shape.vertices_x, shape.vertices_y
        points = [tuple(v.co) for v in mesh.vertices]
        water = ops.socket(mod, "Show Water").value
        assert len(points) == nx * ny + (4 if water else 0)
        if water:
            assert max(v[0] for v in points[:4]) == shape.size_x / 2
            assert max(v[1] for v in points[:4]) == shape.size_y / 2
        land = points[-nx * ny:]
        assert all(abs(land[-1][i] - side / 2) < 1e-4 for i, side in enumerate((shape.size_x, shape.size_y)))
        return [land[x * ny:(x + 1) * ny] for x in range(nx)]

    def check_center(original, extended, margin=0):
        dx = (len(extended) - len(original)) // 2
        dy = (len(extended[0]) - len(original[0])) // 2
        for x in range(margin, len(original) - margin):
            for y in range(margin, len(original[0]) - margin):
                assert original[x][y] == extended[x + dx][y + dy], (x, y)
        assert len({p[2] for p in extended[0]}) > 1

    assert bpy.ops.object.tsg_preset(choice="DUNE_FIELD") == {"FINISHED"}
    sx, sy = shape.size_x, shape.size_y
    base = snapshot()
    shape.size_x = sx * 1.53
    assert (shape.vertices_x, shape.vertices_y) == (62, 41)
    check_center(base, snapshot())
    shape.size_x = sx
    assert snapshot() == base

    # A layer added after expansion must still use the original pattern size.
    shape.size_x = sx * 2
    shape.size_y = sy * 2
    assert bpy.ops.object.tsg_relief(action="WARP") == {"FINISHED"}
    obj.tsg_relief.layers[0].blend = "REPLACE"
    obj.tsg_relief.layers[0].warp_y.seed = 1
    expanded = snapshot()
    shape.size_x, shape.size_y = sx, sy
    check_center(snapshot(), expanded)
    assert bpy.ops.object.tsg_relief(action="REMOVE") == {"FINISHED"}
    shape.size_x, shape.size_y = 80., 70.
    assert bpy.ops.object.tsg_preset(choice="ISLANDS") == {"FINISHED"}
    check_style_defaults(addon, obj)
    shape.size_x = sx * 1.5
    assert (shape.vertices_x, shape.vertices_y) == (360, 240)
    shape.size_x = sx
    shape.vertices_x, shape.vertices_y = 40, 41
    original = snapshot()
    shape.size_x, shape.size_y = sx * 1.5, sy * 1.5
    # Smoothing and normals gain new neighbors at the old boundary.
    enlarged = snapshot()
    for x in range(6, 34):
        for y in range(6, 35):
            assert original[x][y] == enlarged[x + 10][y + 10]
    shape.auto_vertices = False
    count = shape.vertices_x
    shape.size_x = sx
    assert shape.vertices_x == count
    shape.extend = False
    assert addon.extent.span(mod) == min(shape.size_x, shape.size_y)
    assert addon.extent._grid(10000., .1, 0) == (ops.dune_field.MAX_RESOLUTION, 0., True)
    print("Centered extension, new layers, odd/even spacing, islands and water passed", flush=True)


def test_performance(bpy, addon):
    """The preview is temporary. Real render depsgraphs and exports ignore it."""
    from terrain_styles_53 import preview, performance, template
    ops = addon.operators
    with patch.object(template, "build", side_effect=AssertionError("Template missing or stale")):
        assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    obj = bpy.context.object
    mod = ops.modifier(obj)
    assert preview.supported(mod)
    assert mod.node_group.users == 1
    shape = obj.tsg_extent
    shape.vertices_x, shape.vertices_y = 64, 48
    ops.set_input(mod, ops.adaptive_topology.ON, False)
    ops.set_input(mod, performance.VIEW, 50)
    ops.set_input(mod, performance.RENDER, 150)

    def vertices():
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        return [v.co[:] for v in mesh.vertices]

    baseline = vertices()
    initial_height = ops.socket(mod, "Height").value
    assert len(baseline) == 32 * 24
    assert (shape.vertices_x, shape.vertices_y) == (64, 48)
    preview.reset()
    with (patch.object(preview, "_interactive", return_value=True),
          patch.object(preview, "monotonic", return_value=10.) as clock):
        obj.update_tag()
        assert vertices() == baseline
        ops.set_input(mod, "Height", 6.)
        obj.update_tag()
        assert len(vertices()) == 16 * 12
        clock.return_value = 10.4
        ops.set_input(mod, "Height", initial_height)
        obj.update_tag()
        assert len(vertices()) == 16 * 12
        clock.return_value = 10.6
        assert preview._restore() > 0
        clock.return_value = 11.
        assert preview._restore() is None
        assert vertices() == baseline
        obj.tsg_performance.auto = False
        ops.set_input(mod, "Seed", 2.)
        obj.update_tag()
        assert len(vertices()) == 32 * 24
        obj.tsg_performance.auto = True
        preview.touch(obj)
        assert len(vertices()) == 16 * 12

    received = []

    class TestEngine(bpy.types.RenderEngine):
        bl_idname = "TSG_TEST_RESOLUTION"
        bl_label = "Test render grid"

        def render(self, depsgraph):
            received.append((depsgraph.mode, len(obj.evaluated_get(depsgraph).data.vertices)))
            self.end_result(self.begin_result(0, 0, 4, 4))

    render = bpy.context.scene.render
    old = render.engine, render.resolution_x, render.resolution_y, render.resolution_percentage
    bpy.utils.register_class(TestEngine)
    try:
        render.engine = TestEngine.bl_idname
        render.resolution_x = render.resolution_y = 4
        render.resolution_percentage = 100
        assert bpy.ops.render.render() == {"FINISHED"}
        assert received == [("RENDER", 96 * 72)], received
    finally:
        render.engine, render.resolution_x, render.resolution_y, render.resolution_percentage = old
        bpy.utils.unregister_class(TestEngine)
    assert bpy.ops.object.tsg_bake_copy() == {"FINISHED"}
    assert len(bpy.context.object.data.vertices) == 96 * 72
    assert len(vertices()) == 32 * 24
    assert ops.socket(mod, performance.VIEW).value == 50
    assert ops.socket(mod, performance.EDIT).value == 100
    print("Template, timed preview, independent render and mesh output passed", flush=True)


def test_dry_grass(bpy, addon):
    """The all-land mask depends only on the flooded area and actual road."""
    from terrain_styles_53 import landscape_masks as masks
    ops = addon.operators
    assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    obj = bpy.context.object
    mod = ops.modifier(obj)
    name = masks.DRY_GRASS
    assert name in obj.vertex_groups
    assert name in {item[0] for item in masks.MASK_ITEMS}
    obj.tsg_landscape.asset_mask = name

    def evaluate(**changes):
        for key, value in changes.items():
            ops.set_input(mod, key.replace("_", " "), value)
        obj.update_tag()
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        attr = mesh.attributes[name]
        assert attr.domain == "POINT" and attr.data_type == "FLOAT"
        weights = [v.value for v in attr.data]
        assert set(weights) <= {0., 1.}
        return mesh, weights

    mesh, weights = evaluate(Vertices_X=65, Vertices_Y=65, Adaptive_Terrain_Topology=False,
                             Show_Water=False, Grass_Density=0., Grass_Noise=True,
                             Road_Includes_Rock_Slopes=True, Show_Outcrop=True)
    assert all(weights) and not any(v.value for v in mesh.attributes[masks.GRASS].data)
    assert bpy.ops.object.tsg_vegetation(action="DRY_GRASS") == {"FINISHED"}
    assert addon.vegetation.preview_name(mod) == name
    assert bpy.ops.object.tsg_vegetation(action="DRY_GRASS") == {"FINISHED"}
    assert not addon.vegetation.preview_name(mod)

    # A small high water plane floods only its footprint. The plane itself
    # must stay clear even after lowering it beneath the entire landscape.
    mesh, weights = evaluate(Show_Water=True, Water_Level=100., Water_Scale_X=.4, Water_Scale_Y=.4)
    for vertex, weight in zip(mesh.vertices, weights):
        radius = max(abs(vertex.co.x), abs(vertex.co.y))
        if radius <= 8.:
            assert not weight
        if radius > 10.:
            assert weight
    assert not any(evaluate(Water_Scale_X=1., Water_Scale_Y=1.)[1])
    mesh, weights = evaluate(Water_Level=-100.)
    assert sum(weights) == 65 * 65 and len(weights) == 65 * 65 + 4

    curve = bpy.data.curves.new("Dry grass path", "CURVE")
    curve.dimensions = "3D"
    line = curve.splines.new("POLY")
    line.points.add(1)
    line.points[0].co, line.points[1].co = (0., -25., 0., 1.), (0., 25., 0., 1.)
    road = bpy.data.objects.new("Grass test road", curve)
    bpy.context.collection.objects.link(road)
    road.location = obj.location
    mesh, weights = evaluate(Road_Curve=road, Road_Width=3., Road_Feather=.5)
    for vertex, weight in zip(mesh.vertices, weights):
        if abs(vertex.co.x) < 2.:
            assert not weight
        if abs(vertex.co.x) > 3. and vertex.co.z > -100.:
            assert weight
    assert sum(evaluate(Road_Scatter_Margin=2.)[1]) < sum(weights)
    road.location.x += 8.
    mesh, moved = evaluate(Road_Scatter_Margin=0.)
    assert moved != weights
    assert all(w for v, w in zip(mesh.vertices, moved) if abs(v.co.x) < 2.)
    mesh, mixed = evaluate(Water_Level=0., Adaptive_Terrain_Topology=True)
    assert any(mixed) and not all(mixed)
    for vertex, weight in zip(mesh.vertices, mixed):
        if vertex.co.z <= 0. or abs(vertex.co.x - 8.) < 2.:
            assert not weight
    copy = addon.mesh_detail.convert(bpy.context, obj, "MESH", 0, False)
    group = copy.vertex_groups[name]
    assert len(copy.data.vertices) == len(mixed)
    assert [next((g.weight for g in v.groups if g.group == group.index), 0.)
            for v in copy.data.vertices] == mixed
    print("All Dry Land grass, wet and road exclusions, preview and mesh weights passed", flush=True)

    # At zero the old binary mask stays exact. Wider bands should be
    # monotone and cannot add density on a road or flooded face.
    def faded(**changes):
        for key, value in changes.items():
            ops.set_input(mod, key.replace("_", " "), value)
        obj.update_tag()
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        return {key: [v.value for v in mesh.attributes[key].data] for key in
                (name, "tsg_layer_shore", masks.TRANSITION, masks.GRASS, masks.LOWGROUND)}

    original = faded(Show_Water=True, Water_Level=3., Beach_Width=6., Beach_Rise=4.,
                     Show_Outcrop=False, Adaptive_Terrain_Topology=False)
    shore = faded(Dry_Grass_Water_Fade=5.)
    roadside = faded(Dry_Grass_Water_Fade=0., Dry_Grass_Road_Fade=4.)
    both = faded(Dry_Grass_Water_Fade=5.)
    for values in (shore, roadside, both):
        assert any(0. < w < 1. for w in values[name])
        assert all(0. <= w <= old for w, old in zip(values[name], original[name]))
        for key in values.keys() - {name}:
            assert values[key] == original[key]
    assert both[name] == list(map(min, shore[name], roadside[name]))
    assert shore[name] != roadside[name]
    assert sum(faded(Dry_Grass_Water_Fade=10.)[name]) < sum(both[name])
    assert sum(faded(Dry_Grass_Water_Fade=5., Dry_Grass_Road_Fade=8.)[name]) < sum(both[name])

    # The beach edge changes only above the waterline and leaves the
    # independent Geo-Scatter shore profile and dry grass untouched.
    medium = faded(Dry_Grass_Road_Fade=4., Beach_Terrain_Blend=.5)
    sharp = faded(Beach_Terrain_Blend=0.)
    shore_key = "tsg_layer_shore"
    for key in both.keys() - {shore_key}:
        assert sharp[key] == medium[key] == both[key]
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert sum(both[shore_key]) < sum(medium[shore_key]) < sum(sharp[shore_key])
    for v, soft, mid, hard in zip(mesh.vertices, both[shore_key], medium[shore_key], sharp[shore_key]):
        if v.co.z < 3.:
            assert hard == mid == soft
        else:
            assert hard in (0., 1.) and soft <= mid + 1e-6 and mid <= hard + 1e-6
    assert faded(Beach_Terrain_Blend=1.) == both

    # Exclusion uses the material beach, including its partially blended
    # edge, without changing the other scatter masks or the beach itself.
    assert not ops.socket(mod, masks.EXCLUDE_BEACH).value
    assert not ops.socket(mod, masks.FOLLOW_BEACH_BLEND).value
    strict = faded(Dry_Grass_Exclude_Beach=True)
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert 0 < sum(strict[name]) < sum(both[name])
    for face in mesh.polygons:
        if any(both[shore_key][i] > 0. for i in face.vertices):
            assert all(strict[name][i] == 0. for i in face.vertices)
    blended = faded(Dry_Grass_Follow_Terrain_Blend=True)
    assert sum(strict[name]) < sum(blended[name]) < sum(both[name])
    for key in both.keys() - {name}:
        assert strict[key] == blended[key] == both[key]
    for base, grass, sand in zip(both[name], blended[name], both[shore_key]):
        assert abs(grass - base * (1. - sand)) < 1e-6
    hard = faded(Beach_Terrain_Blend=0.)
    assert all(w == 0. if sand else w == old for old, w, sand in
               zip(sharp[name], hard[name], sharp[shore_key]))
    assert faded(Beach_Terrain_Blend=1., Dry_Grass_Exclude_Beach=False) == both
    narrow = faded(Dry_Grass_Exclude_Beach=True, Dry_Grass_Follow_Terrain_Blend=False, Beach_Width=1.)
    assert sum(narrow[name]) > sum(strict[name])
    dry = faded(Show_Water=False)
    assert dry == faded(Dry_Grass_Exclude_Beach=False)
    assert all(faded(Dry_Grass_Exclude_Beach=True, Road_Curve=None)[name])
    print("Beach exclusion, blended grass edge and dry fallback passed", flush=True)
    print("Independent water and road fades and landward beach blend passed", flush=True)


def test_terrain_presets(bpy, addon):
    from terrain_styles_53 import terrain_presets as library, performance
    ops = addon.operators
    assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    obj = bpy.context.object
    mod = ops.modifier(obj)
    obj.tsg_extent.vertices_x = obj.tsg_extent.vertices_y = 48
    obj.tsg_extent.size_x = 60.
    ops.set_input(mod, "Show Water", True)
    ops.set_input(mod, "Enable Wet Shoreline", True)
    ops.set_input(mod, performance.VIEW, 75)
    ops.set_input(mod, performance.RENDER, 125)
    assert bpy.ops.object.tsg_relief(action="WARP") == {"FINISHED"}
    obj.tsg_relief.layers[0].warp_y.seed = 7
    assert bpy.ops.object.tsg_relief(action="SCATTER") == {"FINISHED"}
    group = obj.tsg_relief.layers[0].scatter_group
    curve = bpy.data.objects.new("Test road", bpy.data.curves.new("Guide", "CURVE"))
    bpy.context.collection.objects.link(curve)
    curve.location.x = 2.
    ops.set_input(mod, "Road Curve", curve)
    obj.update_tag()

    def coords(terrain):
        return [v.co[:] for v in terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices]

    original = coords(obj)
    name = "Rocky coast"
    preset = bpy.ops.object.tsg_terrain_preset
    assert preset(action="SAVE", title=name) == {"FINISHED"}
    assert name in library.names()
    path = library.file_for(name)
    try:
        library.save(obj, path)
        raise AssertionError("Overwrote an existing terrain without permission")
    except ValueError:
        pass
    bpy.context.view_layer.objects.active = None
    bpy.context.scene.cursor.location = (15, 2, 0)
    assert preset(action="LOAD") == {"FINISHED"}
    copy = bpy.context.object
    mod2 = ops.modifier(copy)
    assert copy != obj and mod2.node_group != mod.node_group
    assert copy.location[:] == (15., 2., 0.)
    assert ops.socket(mod2, "Road Curve").value != curve
    assert ops.socket(mod2, "Road Curve").value.location.x == 17.
    assert copy.tsg_relief.layers[0].warp_y.seed == 7
    assert group in copy.vertex_groups
    assert ops.socket(mod2, "Enable Wet Shoreline").value
    assert ops.socket(mod2, performance.RENDER).value == 125
    assert ops.socket(mod2, performance.VIEW).value == 75
    assert coords(copy) == original
    copy.tsg_relief.layers[0].warp_y.seed = 1
    assert coords(copy) != original and coords(obj) == original
    assert preset(action="REPLACE") == {"FINISHED"}
    assert preset(action="ARCHIVE") == {"FINISHED"}
    assert name not in library.names()
    print("Terrain preset round trip, independent guides, layers, masks and archive passed", flush=True)

    # A packed material image and a generated raster must never be embedded
    # in the small preset, even through indirect Blender data-block links.
    import numpy as np
    from terrain_styles_53 import heightmaps
    with TemporaryDirectory() as folder:
        texture = Path(folder) / "packed.png"
        texture.write_bytes(heightmaps.encode_png(np.random.default_rng(42).random((512, 512))))
        image = bpy.data.images.load(str(texture))
        image.pack()
        node = copy.active_material.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
    copy.tsg_heightmap.resolution = "256"
    copy.tsg_heightmap.seed = 83
    heightmaps.generate(copy, True)
    ops.set_input(mod2, "Heightmap Relief", 4.)
    copy.tsg_performance.edit_percent = 36
    layer = copy.tsg_relief.layers[0]
    layer.warp_x.roughness = .81
    layer.use_radius = True
    layer.name = "Coast • detail"
    assert preset(action="SAVE", title=name, contents="FULL") == {"FINISHED"}
    full_size = path.stat().st_size
    with bpy.data.libraries.load(str(path)) as (source, _):
        assert image.name in source.images
    assert preset(action="REPLACE", contents="GENERATOR") == {"FINISHED"}
    assert preset(action="REPLACE") == {"FINISHED"}
    assert path.stat().st_size < full_size / 2
    with bpy.data.libraries.load(str(path)) as (source, _):
        assert not (source.images or source.materials or source.objects or source.node_groups)
    assert node.image == image and image.packed_file
    before = coords(copy)
    assert preset(action="LOAD") == {"FINISHED"}
    fresh = bpy.context.object
    fresh_mod = ops.modifier(fresh)
    assert fresh != copy and fresh.active_material != copy.active_material
    assert ops.socket(fresh_mod, "Road Curve").value is None
    assert ops.socket(fresh_mod, "Heightmap Image").value != ops.socket(mod2, "Heightmap Image").value
    assert fresh.tsg_heightmap.seed == 83 and fresh.tsg_performance.edit_percent == 36
    assert ops.socket(fresh_mod, "Enable Wet Shoreline").value
    restored = fresh.tsg_relief.layers[0]
    assert restored.uid != layer.uid and restored.name == layer.name and not restored.scatter_group
    assert restored.warp_x.roughness == layer.warp_x.roughness and restored.use_radius
    assert coords(fresh) == before
    for terrain in (fresh, copy):
        terrain.tsg_extent.size_x = 74.
    assert coords(fresh) == coords(copy)
    assert preset(action="ARCHIVE") == {"FINISHED"}
    print("Generator-only preset, packed image exclusion and procedural rebuild passed", flush=True)


def test_extended_heightmap(bpy, addon):
    """The base image covers the whole landscape even when the noise stays anchored."""
    import numpy as np
    from terrain_styles_53 import performance

    assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    obj = bpy.context.object
    ops = addon.operators
    mod = ops.modifier(obj)
    shape = obj.tsg_extent
    ops.set_input(mod, ops.adaptive_topology.ON, False)
    shape.vertices_x, shape.vertices_y = 33, 25
    shape.size_x = shape.size_y = 200.
    obj.tsg_heightmap.resolution = "256"
    obj.tsg_heightmap.erosion_depth = .3

    def read():
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        xyz = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", xyz)
        flow = np.empty(len(mesh.vertices), np.float32)
        mesh.attributes["tsg_flow"].data.foreach_get("value", flow)
        return xyz.reshape(-1, 3), flow

    noise, _ = read()
    assert bpy.ops.object.tsg_generate_heightmap() == {"FINISHED"}
    for size_y, percent in ((200., 100), (120., 50)):
        shape.size_y = size_y
        ops.set_input(mod, performance.VIEW, percent)
        obj.update_tag()
        assert addon.extent.span(mod) == 40.
        xyz, runoff = read()
        # Check both axes independently against the packed images at actual
        # vertex positions. Raster pixel centers are half a texel from the edge.
        def sample(key):
            image = ops.socket(mod, key).value
            w, h = image.size
            data = np.empty(w * h * 4, np.float32)
            image.pixels.foreach_get(data)
            red = data.reshape(h, w, 4)[:, :, 0]
            x = np.clip((xyz[:, 0] / shape.size_x + .5) * w - .5, 0, w - 1)
            y = np.clip((xyz[:, 1] / shape.size_y + .5) * h - .5, 0, h - 1)
            i, j = x.astype(int), y.astype(int)
            a, b = np.minimum(i + 1, w - 1), np.minimum(j + 1, h - 1)
            u, v = x - i, y - j
            return ((1 - v) * ((1 - u) * red[j, i] + u * red[j, a])
                    + v * ((1 - u) * red[b, i] + u * red[b, a]))

        elevation = sample("Heightmap Image") - ops.socket(mod, "Heightmap Midlevel").value
        elevation *= ops.socket(mod, "Heightmap Relief").value
        np.testing.assert_allclose(xyz[:, 2], elevation, atol=2e-5)
        np.testing.assert_allclose(runoff, sample("Runoff Image"), atol=2e-5)
        assert np.ptp(xyz[(xyz[:, 0] > 30) & (xyz[:, 1] > 30), 2]) > .1
    shape.size_y = 200.
    ops.set_input(mod, performance.VIEW, 100)
    ops.set_input(mod, "Heightmap Strength", 0.)
    obj.update_tag()
    np.testing.assert_array_equal(read()[0], noise)
    # Reproduce 2.33.0 wiring and repair only the selected object.
    ops.set_input(mod, "Heightmap Strength", 1.)
    obj.update_tag()
    correct, _ = read()
    image = ops.socket(mod, "Heightmap Image").value
    tree = mod.node_group
    for axis in "XY":
        anchor = tree.nodes[addon.extent.ANCHOR + axis]
        span = next(node for node in tree.nodes if node.label == axis + " span")
        tree.links.new(anchor.outputs[0], span.inputs[1])
    other = obj.copy()
    bpy.context.collection.objects.link(other)
    assert bpy.ops.object.tsg_fit_heightmap() == {"FINISHED"}
    assert not bpy.ops.object.tsg_fit_heightmap.poll()
    assert ops.modifier(other).node_group == tree
    assert addon.extent.needs_raster_fit(tree)
    assert ops.socket(mod, "Heightmap Image").value == image
    np.testing.assert_array_equal(read()[0], correct)
    print("Extended heightmaps, runoff, preview, noise and legacy repair passed", flush=True)


def check(archive, directory):
    os.environ["BLENDER_USER_DATAFILES"] = str(directory / "datafiles")
    with ZipFile(archive) as package:
        manifest = tomllib.loads(package.read("blender_manifest.toml").decode())
        assert archive.name == f"Terrain_Styles_{manifest['version']}_EN.zip"
        assert manifest["id"] == "terrain_styles_53"
        package.extractall(directory / manifest["id"])
    sys.path.insert(0, str(directory))
    import bpy
    import terrain_styles_53 as addon

    addon.register()
    try:
        test_terrain(bpy, addon)
        test_wet_shoreline(bpy, addon)
        test_dunes(bpy, addon)
        test_layer_textures(bpy, addon)
        test_warped_layer(bpy, addon)
        test_terrain_layers(bpy, addon)
        test_layer_scatter(bpy, addon)
        test_material_scatter(bpy, addon)
        test_shore_upgrade(bpy, addon)
        test_extend_terrain(bpy, addon)
        test_performance(bpy, addon)
        test_terrain_presets(bpy, addon)
        test_extended_heightmap(bpy, addon)
        test_dry_grass(bpy, addon)
    finally:
        addon.unregister()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    with TemporaryDirectory() as temp:
        check(Path(sys.argv[1]), Path(temp))
