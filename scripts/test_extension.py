"""Exercise the packaged add-on in an isolated Blender user directory."""
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import tomllib
from unittest.mock import patch
from zipfile import ZipFile


def test_terrain(bpy, addon):
    if bpy.app.version[:2] != (5, 3):
        raise RuntimeError(f"Unexpected Blender version {bpy.app.version}")
    assert bpy.ops.mesh.tsg_generate() == {"FINISHED"}
    terrain = bpy.context.active_object
    modifier = addon.operators.modifier(terrain)
    assert modifier.node_group["tsg_generator"]
    for axis in "XY":
        addon.operators.set_input(modifier, "Vertices " + axis, 48)

    options = bpy.ops.object.tsg_preset.get_rna_type().properties["choice"].enum_items
    assert "DUNE_FIELD" in options
    for option in options:
        assert bpy.ops.object.tsg_preset(choice=option.identifier) == {"FINISHED"}
        assert terrain["tsg_preset"] == option.identifier
        # Find a water level that intersects land even for high, dry presets.
        ops = addon.operators
        ops.set_input(modifier, "Show Water", False)
        terrain.update_tag()
        mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        heights = [vertex.co.z for vertex in mesh.vertices]
        assert len(mesh.polygons) and max(heights) > min(heights), option.name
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
    with (patch.object(builder, "SOCKETS", legacy),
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
    assert bpy.ops.object.tsg_preset(choice="DUNE_FIELD") == {"FINISHED"}
    assert heights() == base
    print("Dune Field controls, terrain attributes and preset switching passed", flush=True)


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
        test_terrain_layers(bpy, addon)
        test_layer_scatter(bpy, addon)
        test_shore_upgrade(bpy, addon)
    finally:
        addon.unregister()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    with TemporaryDirectory() as temp:
        check(Path(sys.argv[1]), Path(temp))
