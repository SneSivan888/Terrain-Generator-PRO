# SPDX-License-Identifier: GPL-3.0-or-later
"""Native instances on an independent object, driven by the same density masks as Geo-Scatter."""
from math import tau
import bpy
from bpy.props import EnumProperty
from . import operators, road_tools, paint_masks


def scatter_modifier(obj):
    if not obj:
        return None
    return next((m for m in obj.modifiers if m.type == 'NODES' and m.node_group
                 and m.node_group.get('tsg_asset_scatter') == 1), None)


def graph():
    tree = next((t for t in bpy.data.node_groups if t.get('tsg_asset_scatter') == 1), None)
    if tree:
        return tree
    tree = bpy.data.node_groups.new('TSG • Masked Asset Scatter', 'GeometryNodeTree')
    try:
        tree.is_modifier = True
        tree.interface.new_socket(name='Instances', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        for name, kind, default, bounds in (
            ('Terrain','Object',None,None), ('Asset','Object',None,None), ('Mask','String',paint_masks.STONES,None),
            ('Density','Float',.5,(0.,10000.)), ('Size Min','Float',.8,(.001,1000.)),
            ('Size Max','Float',1.2,(.001,1000.)), ('Seed','Int',1,(0,100000)),
            ('Follow Slope','Bool',True,None)):
            s = tree.interface.new_socket(name=name, in_out='INPUT', socket_type='NodeSocket'+kind)
            if default is not None:
                s.default_value = default
            if bounds:
                s.min_value, s.max_value = bounds

        def node(kind, label, x, y):
            n = tree.nodes.new(kind)
            n.label, n.location = label, (x, y)
            return n

        link = tree.links.new
        inputs = node('NodeGroupInput', 'Scatter settings', -900, 120).outputs
        terrain = node('GeometryNodeObjectInfo', 'Terrain in local coordinates', -650, 350)
        link(inputs['Terrain'], terrain.inputs['Object'])
        attr = node('GeometryNodeInputNamedAttribute', 'Selected density mask', -650, 60)
        attr.data_type = 'FLOAT'
        link(inputs['Mask'], attr.inputs['Name'])
        density = node('ShaderNodeMath', 'Points per square metre', -400, 110)
        density.operation = 'MULTIPLY'
        link(attr.outputs['Attribute'], density.inputs[0])
        link(inputs['Density'], density.inputs[1])
        dist = node('GeometryNodeDistributePointsOnFaces', 'Masked points', -150, 350)
        link(terrain.outputs['Geometry'], dist.inputs['Mesh'])
        link(density.outputs[0], dist.inputs['Density'])
        link(inputs['Seed'], dist.inputs['Seed'])
        asset = node('GeometryNodeObjectInfo', 'Asset at its origin', -650, -200)
        link(inputs['Asset'], asset.inputs['Object'])
        shape = node('GeometryNodeTransform', 'Keep source scale and rotation', -350, -170)
        for name in ('Geometry', 'Scale', 'Rotation'):
            link(asset.outputs[name], shape.inputs[name])
        follow = node('GeometryNodeSwitch', 'Upright or aligned to normal', 120, 260)
        follow.input_type = 'ROTATION'
        link(inputs['Follow Slope'], follow.inputs['Switch'])
        link(dist.outputs['Rotation'], follow.inputs['True'])
        yaw = node('FunctionNodeRandomValue', 'Random heading', -120, -500)
        yaw.data_type = 'FLOAT'
        yaw.inputs['Max'].default_value = tau
        link(inputs['Seed'], yaw.inputs['Seed'])
        axis = node('FunctionNodeAxisAngleToRotation', 'Spin about local Z', 110, -100)
        axis.inputs['Axis'].default_value = (0.,0.,1.)
        link(yaw.outputs['Value'], axis.inputs['Angle'])
        turn = node('FunctionNodeRotateRotation', 'Rotate in tangent plane', 340, 160)
        turn.rotation_space = 'LOCAL'
        link(follow.outputs[0], turn.inputs['Rotation'])
        link(axis.outputs[0], turn.inputs['Rotate By'])
        scale = node('FunctionNodeRandomValue', 'Instance scale', 110, -380)
        scale.data_type = 'FLOAT'
        for op, port in (('MINIMUM','Min'),('MAXIMUM','Max')):
            bound = node('ShaderNodeMath', port + 'imum size', -350, -650 if port == 'Min' else -840)
            bound.operation = op
            link(inputs['Size Min'], bound.inputs[0])
            link(inputs['Size Max'], bound.inputs[1])
            link(bound.outputs[0], scale.inputs[port])
        seed = node('FunctionNodeIntegerMath', 'Independent size seed', -350, -450)
        seed.operation = 'ADD'
        link(inputs['Seed'], seed.inputs[0])
        seed.inputs[1].default_value = 1
        link(seed.outputs[0], scale.inputs['Seed'])
        instances = node('GeometryNodeInstanceOnPoints', 'Asset instances', 570, 330)
        for port, source in (('Points',dist.outputs['Points']),('Instance',shape.outputs[0]),
                             ('Rotation',turn.outputs[0]),('Scale',scale.outputs['Value'])):
            link(source, instances.inputs[port])
        link(instances.outputs[0], node('NodeGroupOutput', 'Output', 790, 330).inputs[0])
        tree['tsg_asset_scatter'] = 1
        return tree
    except Exception:
        bpy.data.node_groups.remove(tree)
        raise


class TSG_OT_scatter_asset(bpy.types.Operator):
    bl_idname = 'object.tsg_scatter_asset'
    bl_label = 'Add Asset Scatter'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return context.mode == 'OBJECT' and operators.has_paint(obj) and obj.tsg_landscape.scatter_asset is not None

    def execute(self, context):
        terrain = context.active_object
        settings = terrain.tsg_landscape
        asset = settings.scatter_asset
        layer = mesh = None
        try:
            if not asset or asset.type != 'MESH' or asset == terrain or operators.modifier(asset) or scatter_modifier(asset):
                raise ValueError('Choose a source mesh for this layer')
            tree = graph()
            mesh = bpy.data.meshes.new('TSG scatter carrier')
            layer = bpy.data.objects.new(terrain.name + ' • ' + asset.name, mesh)
            context.collection.objects.link(layer)
            layer.parent = terrain
            mod = layer.modifiers.new('Asset Scatter', 'NODES')
            mod.node_group = tree
            for k, value in (('Terrain',terrain),('Asset',asset),('Mask',settings.asset_mask)):
                operators.set_input(mod, k, value)
            if context.area and context.area.type == 'VIEW_3D' and context.space_data.local_view:
                layer.local_view_set(context.space_data, True)
            road_tools.activate(context, layer)
            return {'FINISHED'}
        except Exception as exc:
            if layer:
                bpy.data.objects.remove(layer, do_unlink=True)
            if mesh and not mesh.users:
                bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TSG_OT_scatter_mask(bpy.types.Operator):
    bl_idname = 'object.tsg_scatter_mask'
    bl_label = 'Set Scatter Mask'
    bl_options = {'REGISTER', 'UNDO'}
    mask: EnumProperty(items=operators.landscape_masks.MASK_ITEMS)

    @classmethod
    def poll(cls, context):
        return scatter_modifier(context.active_object) is not None

    def execute(self, context):
        operators.set_input(scatter_modifier(context.active_object), 'Mask', self.mask)
        context.active_object.update_tag()
        return {'FINISHED'}


class TSG_OT_scatter_terrain(bpy.types.Operator):
    bl_idname = 'object.tsg_scatter_terrain'
    bl_label = 'Back to Terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        mod = scatter_modifier(context.active_object)
        return bool(mod and operators.socket(mod, 'Terrain').value)

    def execute(self, context):
        terrain = operators.socket(scatter_modifier(context.active_object),'Terrain').value
        if not terrain.visible_get(view_layer=context.view_layer):
            self.report({'WARNING'}, 'The terrain is hidden in this view layer')
            return {'CANCELLED'}
        road_tools.activate(context, terrain)
        return {'FINISHED'}


CLASSES = (TSG_OT_scatter_asset, TSG_OT_scatter_mask, TSG_OT_scatter_terrain)
