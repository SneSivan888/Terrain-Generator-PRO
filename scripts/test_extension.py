"""Exercise the packaged add-on in an isolated Blender user directory."""
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import tomllib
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
        mesh = terrain.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        heights = [vertex.co.z for vertex in mesh.vertices]
        assert len(mesh.polygons) and max(heights) > min(heights), option.name
        print(f"{option.name} produced {len(mesh.polygons)} faces", flush=True)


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
        test_dunes(bpy, addon)
    finally:
        addon.unregister()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    with TemporaryDirectory() as temp:
        check(Path(sys.argv[1]), Path(temp))
