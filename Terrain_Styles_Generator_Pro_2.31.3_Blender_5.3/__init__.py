# SPDX-License-Identifier: GPL-3.0-or-later
"""Terrain Styles Generator – a self-contained Blender extension."""
import bpy
from bpy.app.handlers import persistent
from bpy.props import PointerProperty
from . import operators, ui, layer_materials, road_tools, paint_tools, asset_scatter, heightmaps

from . import custom_materials, vegetation, material_presets, mesh_presets, terrain_layers, extent, preview, terrain_presets

CLASSES = ((custom_materials.TSG_Custom_MaterialLayer, custom_materials.TSG_PG_zone_stack,
            layer_materials.TSG_PG_landscape,
            custom_materials.TSG_OT_custom_layer, custom_materials.TSG_UL_custom_material_layers) + mesh_presets.CLASSES + operators.CLASSES + road_tools.CLASSES +
           paint_tools.CLASSES + asset_scatter.CLASSES + heightmaps.CLASSES + vegetation.CLASSES +
           terrain_layers.CLASSES + (extent.TSG_PG_extent, preview.TSG_PG_performance, preview.TSG_OT_enable_performance) + terrain_presets.CLASSES + ui.CLASSES + material_presets.CLASSES)
_syncing = False

@persistent
def sync_surface_materials(scene, depsgraph=None):
    """Mirror normal Material Properties changes to the GN material input."""
    global _syncing
    if _syncing: return
    _syncing=True
    try:
        for obj in scene.objects:
            try: operators.synchronize_surface_slot(obj)
            except (ReferenceError,AttributeError,KeyError,TypeError,RuntimeError,ValueError) as exc:
                print('Terrain Styles material sync warning:',obj.name,exc)
    finally: _syncing=False

def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    material_presets.register_properties()
    bpy.types.Object.tsg_performance = PointerProperty(type=preview.TSG_PG_performance)
    bpy.types.Object.tsg_extent = PointerProperty(type=extent.TSG_PG_extent)
    bpy.types.Object.tsg_relief = PointerProperty(type=terrain_layers.TSG_PG_relief_stack)
    bpy.types.Object.tsg_mesh_style = PointerProperty(type=mesh_presets.MeshStyle)
    bpy.types.Object.tsg_heightmap = PointerProperty(type=heightmaps.TSG_PG_heightmap)
    bpy.types.Object.tsg_landscape = PointerProperty(type=layer_materials.TSG_PG_landscape)
    bpy.types.Scene.tsg_road_edit_terrain = PointerProperty(type=bpy.types.Object, options={'SKIP_SAVE'})
    bpy.types.WindowManager.tsg_terrain_preset = bpy.props.StringProperty(options={'SKIP_SAVE'})
    preview.register()
    bpy.types.VIEW3D_MT_mesh_add.append(ui.menu_func)
    if sync_surface_materials not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(sync_surface_materials)

def unregister() -> None:
    material_presets.unregister_properties()
    preview.unregister()
    del bpy.types.WindowManager.tsg_terrain_preset
    del bpy.types.Object.tsg_performance
    del bpy.types.Object.tsg_extent
    del bpy.types.Object.tsg_relief
    del bpy.types.Object.tsg_mesh_style
    vegetation._views.clear()
    custom_materials.cancel_refresh()
    if sync_surface_materials in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(sync_surface_materials)
    bpy.types.VIEW3D_MT_mesh_add.remove(ui.menu_func)
    del bpy.types.Object.tsg_heightmap
    del bpy.types.Object.tsg_landscape
    del bpy.types.Scene.tsg_road_edit_terrain
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
