# SPDX-License-Identifier: GPL-3.0-or-later
"""Author masks with Blender's weight brushes on a persistent, UV-stable guide."""
import bpy
import numpy as np
from bpy.props import EnumProperty
from . import nodes_builder, operators, paint_masks, road_tools, performance


def guide_of(terrain):
    mod = operators.modifier(terrain)
    if mod is None:
        return None
    identifier = nodes_builder.input_ids(mod.node_group).get('Paint Guide')
    return getattr(mod.properties.inputs, identifier).value if identifier else None


def owner(context):
    guide = context.active_object
    if not guide or not guide.get('tsg_weight_guide'):
        return None
    return next((obj for obj in context.view_layer.objects if guide_of(obj) == guide), None)


def terrain_heights(context, terrain):
    """Evaluate only the generator at the current frame, before adaptive subdivision or scatter."""
    deps = context.evaluated_depsgraph_get()
    evaluated = terrain.evaluated_get(deps)
    original = operators.modifier(evaluated)
    mesh = bpy.data.meshes.new('TSG sampling base')
    probe = bpy.data.objects.new('TSG sampling surface', mesh)
    try:
        probe.matrix_world = evaluated.matrix_world.copy()
        mod = probe.modifiers.new('Sample terrain', 'NODES')
        mod.node_group = original.node_group.original
        ids = nodes_builder.input_ids(mod.node_group)
        for name, identifier in ids.items():
            value = getattr(original.properties.inputs, identifier).value
            if isinstance(value, bpy.types.ID):
                value = value.original
            if name in (performance.VIEW, performance.EDIT):
                value = 100
            elif name in ('Show Water', 'Adaptive Terrain Topology'):
                value = False
            elif name == 'Paint Guide':
                value = None
            getattr(mod.properties.inputs, identifier).value = value
        nx, ny = [int(operators.socket(mod, 'Vertices ' + a).value) for a in 'XY']
        size = [operators.socket(mod, 'Size ' + a).value for a in 'XY']
        context.scene.collection.objects.link(probe)
        deps = context.evaluated_depsgraph_get()
        data = probe.evaluated_get(deps).data
        height = data.attributes.get('tsg_height')
        if height is None or len(height.data) != nx * ny:
            raise ValueError('Could not read the regular terrain surface for painting')
        z = np.empty(nx * ny, dtype=np.float32)
        height.data.foreach_get('value', z)
        return z.reshape(nx, ny), size
    finally:
        bpy.data.objects.remove(probe, do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def guide_coordinates(z, size, nx, ny):
    u, v = np.meshgrid(np.linspace(0., 1., nx), np.linspace(0., 1., ny), indexing='ij')
    x, y = u * (z.shape[0] - 1), v * (z.shape[1] - 1)
    i, j = np.minimum(x.astype(int), z.shape[0]-2), np.minimum(y.astype(int), z.shape[1]-2)
    fx, fy = x-i, y-j
    low = z[i,j] * (1.-fy) + z[i,j+1] * fy
    high = z[i+1,j] * (1.-fy) + z[i+1,j+1] * fy
    coordinates = np.stack(((u-.5)*size[0], (v-.5)*size[1], low*(1.-fx)+high*fx), axis=-1)
    return coordinates.reshape(-1,3).astype('f'), np.stack((u, v), axis=-1).reshape(-1,2).astype('f')


def make_guide(context, terrain, z, size):
    resolution = terrain.tsg_landscape.paint_resolution
    nx, ny = [max(3, 1 + round((resolution-1)*s/max(size))) for s in size]
    coords, uv = guide_coordinates(z, size, nx, ny)
    ids = np.arange(nx*ny).reshape(nx,ny)
    faces = np.stack((ids[:-1,:-1], ids[1:,:-1], ids[1:,1:], ids[:-1,1:]), axis=-1).reshape(-1,4)
    mesh = bpy.data.meshes.new(terrain.name + ' • paint weights')
    guide = None
    try:
        mesh.from_pydata(coords.tolist(), [], faces.tolist())
        mesh.update()
        layout = mesh.uv_layers.new(name=paint_masks.UV_NAME)
        layout.uv.foreach_set('vector', uv[faces.ravel()].ravel())
        mesh['tsg_grid'] = (nx, ny)
        guide = bpy.data.objects.new(terrain.name + ' • Paint Guide', mesh)
        guide['tsg_weight_guide'] = True
        for key, _ in paint_masks.CHANNELS:
            guide.vertex_groups.new(name=key)
        context.collection.objects.link(guide)
        guide.hide_render = True
        guide.show_in_front = True
        return guide
    except Exception:
        if guide:
            bpy.data.objects.remove(guide, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
        raise


class TSG_OT_paint_weights(bpy.types.Operator):
    bl_idname = 'object.tsg_paint_weights'
    bl_label = 'Edit Painted Mask'
    bl_options = {'REGISTER', 'UNDO'}
    channel: EnumProperty(items=[(k, title, '') for k, title in paint_masks.CHANNELS])

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and operators.has_paint(context.active_object)

    def execute(self, context):
        terrain = context.active_object
        mod = operators.modifier(terrain)
        previous = guide_of(terrain)
        guide = None
        created = False
        try:
            z, size = terrain_heights(context, terrain)
            if previous is None:
                guide = make_guide(context, terrain, z, size)
                created = True
            else:
                if not previous.get('tsg_weight_guide') or previous.type != 'MESH':
                    raise ValueError('The assigned Paint Guide was not created by this terrain tool')
                nx, ny = previous.data.get('tsg_grid', (0,0))
                if len(previous.data.vertices) != nx*ny or not previous.data.uv_layers.get(paint_masks.UV_NAME):
                    raise ValueError('The paint guide topology or its UV map has been edited')
                guide = previous
                # A duplicated terrain initially references the same guide. Fork it on edit.
                if any(guide_of(obj) == previous for obj in bpy.data.objects if obj != terrain):
                    guide = previous.copy()
                    guide.data = previous.data.copy()
                    context.collection.objects.link(guide)
                    created = True
                coords, _ = guide_coordinates(z, size, nx, ny)
                guide.data.vertices.foreach_set('co', coords.ravel())
                guide.data.update()
            guide.matrix_world = terrain.matrix_world.copy()
            operators.set_input(mod, 'Paint Guide', guide)
            terrain.update_tag()
            if context.area and context.area.type == 'VIEW_3D' and context.space_data.local_view:
                guide.local_view_set(context.space_data, True)
            guide.hide_set(False)
            group = guide.vertex_groups.get(self.channel) or guide.vertex_groups.new(name=self.channel)
            guide.vertex_groups.active_index = group.index
            road_tools.activate(context, guide)
            if bpy.ops.object.mode_set(mode='WEIGHT_PAINT') != {'FINISHED'}:
                raise RuntimeError('Blender could not enter Weight Paint mode')
            return {'FINISHED'}
        except Exception as exc:
            if context.mode == 'PAINT_WEIGHT':
                bpy.ops.object.mode_set(mode='OBJECT')
            operators.set_input(mod, 'Paint Guide', previous)
            if guide:
                if created:
                    mesh = guide.data
                    bpy.data.objects.remove(guide, do_unlink=True)
                    if not mesh.users:
                        bpy.data.meshes.remove(mesh)
                else:
                    guide.hide_set(True)
            road_tools.activate(context, terrain)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TSG_OT_finish_paint(bpy.types.Operator):
    bl_idname = 'object.tsg_finish_paint'
    bl_label = 'Back to Terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return owner(context) is not None and context.mode in {'OBJECT', 'PAINT_WEIGHT'}

    def execute(self, context):
        terrain, guide = owner(context), context.active_object
        try:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            guide.hide_set(True)
            road_tools.activate(context, terrain)
            terrain.update_tag()
            return {'FINISHED'}
        except RuntimeError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


CLASSES = (TSG_OT_paint_weights, TSG_OT_finish_paint)
