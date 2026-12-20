# SPDX-License-Identifier: GPL-3.0-or-later
"""Author a centreline using Blender's native curve Draw tool and edit handles."""
import bpy
from bpy.props import EnumProperty
from . import layer_materials, operators


def curve_owner(context):
    curve = context.active_object
    if not curve or curve.type != 'CURVE':
        return None
    def uses_curve(obj):
        mod = operators.modifier(obj)
        if not mod:
            return False
        ids = operators.nodes_builder.input_ids(mod.node_group)
        return curve in (obj.tsg_heightmap.guide, obj.tsg_heightmap.ridge_guide) or any(name in ids and operators.socket(mod, name).value == curve
                   for name in ('Road Curve', 'Outcrop Curve'))
    last = context.scene.tsg_road_edit_terrain
    if last and context.view_layer.objects.get(last.name) and uses_curve(last):
        return last
    return next((obj for obj in context.view_layer.objects if uses_curve(obj)), None)


def activate(context, obj: bpy.types.Object) -> None:
    for selected in context.selected_objects:
        selected.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj


def curve_tool_property():
    return EnumProperty(name='Tool', items=(
        ('DRAW', 'Draw', 'Trace a freehand Bézier spline on the visible surface'),
        ('PEN', 'Curve Pen', 'Place or edit curve points and drag their handles')), default='DRAW')


class _DrawCentreline:
    @classmethod
    def poll(cls, context):
        if cls.curve_input == 'Valley':
            return bool(context.mode == 'OBJECT' and operators.has_thermal(context.active_object)
                        and context.area and context.area.type == 'VIEW_3D')
        supported = operators.has_outcrop_curve if cls.curve_input == 'Outcrop Curve' else operators.has_roads
        return bool(context.mode == 'OBJECT' and supported(context.active_object)
                    and context.area and context.area.type == 'VIEW_3D')

    def execute(self, context):
        terrain = context.active_object
        mod = operators.modifier(terrain)
        is_rock = self.curve_input == 'Outcrop Curve'
        is_valley = self.curve_input == 'Valley'
        guide_key = 'ridge_guide' if terrain.tsg_heightmap.terrain_type == 'ALPINE' else 'guide'
        def assign_curve(value):
            if is_valley:
                setattr(terrain.tsg_heightmap, guide_key, value)
            else:
                operators.set_input(mod, self.curve_input, value)
        curve = getattr(terrain.tsg_heightmap, guide_key) if is_valley else operators.socket(mod, self.curve_input).value
        if curve and (curve.type != 'CURVE' or not curve.is_editable or not curve.data.is_editable
                      or not curve.visible_get(view_layer=context.view_layer) or curve.hide_select):
            self.report({'ERROR'}, 'Choose a visible, selectable, editable Curve as the centreline')
            return {'CANCELLED'}
        created = curve is None
        prepared = None
        try:
            if is_rock and not layer_materials.rotation_node(terrain.active_material, 'outcrop'):
                prepared = operators.prepare_outcrop_material(context, terrain)
            if created:
                data = bpy.data.curves.new(terrain.name + (' Alpine Ridge' if is_valley and guide_key == 'ridge_guide' else ' Valley' if is_valley else ' Rock Ridge' if is_rock else ' Road'), 'CURVE')
                data.dimensions = '3D'
                data.resolution_u = 16
                curve = bpy.data.objects.new(data.name, data)
                context.collection.objects.link(curve)
                if is_rock or is_valley:
                    curve.parent = terrain
                else:
                    curve.matrix_world = terrain.matrix_world.copy()
                assign_curve(curve)
                terrain.update_tag()
            activate(context, curve)
            bpy.ops.object.mode_set(mode='EDIT')
            region = next(r for r in context.area.regions if r.type == 'WINDOW')
            name = 'builtin.draw' if self.tool == 'DRAW' else 'builtin.pen'
            with context.temp_override(region=region):
                if bpy.ops.wm.tool_set_by_id(name=name, space_type='VIEW_3D') != {'FINISHED'}:
                    raise RuntimeError('Could not activate the curve tool')
            if self.tool == 'DRAW':
                paint = context.tool_settings.curve_paint_settings
                paint.curve_type = 'BEZIER'
                paint.depth_mode = 'SURFACE'
            if is_rock:
                if prepared:
                    operators.assign_outcrop_material(terrain, prepared[0], prepared[1])
                operators.set_input(mod, 'Outcrop Use Curve', True)
                operators.set_input(mod, 'Show Outcrop', True)
                terrain.update_tag(refresh={'OBJECT','DATA'})
            context.scene.tsg_road_edit_terrain = terrain
            message = 'Drag on the terrain to draw' if self.tool == 'DRAW' else 'Place curve points in top view'
            notices = prepared[2] if prepared else set()
            self.report({'WARNING'} if notices else {'INFO'}, '. '.join(sorted(notices) + [message + '. Use Back to Terrain when finished']))
            return {'FINISHED'}
        except Exception as exc:
            if context.mode == 'EDIT_CURVE':
                bpy.ops.object.mode_set(mode='OBJECT')
            activate(context, terrain)
            if created and curve:
                assign_curve(None)
                bpy.data.objects.remove(curve, do_unlink=True)
                if data.users == 0:
                    bpy.data.curves.remove(data)
            if prepared and not prepared[1].users:
                layer_materials.discard_composite(prepared[1])
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TSG_OT_draw_valley(_DrawCentreline, bpy.types.Operator):
    bl_idname = 'object.tsg_draw_valley'
    bl_label = 'Draw Valley'
    bl_options = {'REGISTER', 'UNDO'}
    curve_input = 'Valley'
    tool: curve_tool_property()


class TSG_OT_draw_road(_DrawCentreline, bpy.types.Operator):
    bl_idname = 'object.tsg_draw_road'
    bl_label = 'Draw Road'
    bl_description = 'Draw or edit the road centreline on this terrain'
    bl_options = {'REGISTER', 'UNDO'}
    curve_input = 'Road Curve'
    tool: curve_tool_property()


class TSG_OT_draw_outcrop(_DrawCentreline, bpy.types.Operator):
    bl_idname = 'object.tsg_draw_outcrop'
    bl_label = 'Draw Rock Ridge'
    bl_description = 'Draw the centreline of the rock formation on this terrain'
    bl_options = {'REGISTER', 'UNDO'}
    curve_input = 'Outcrop Curve'
    tool: curve_tool_property()


class TSG_OT_finish_road(bpy.types.Operator):
    bl_idname = 'object.tsg_finish_road'
    bl_label = 'Back to Terrain'
    bl_description = 'Finish editing this path and select its terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'EDIT_CURVE'} and curve_owner(context) is not None

    def execute(self, context):
        terrain = curve_owner(context)
        if context.mode == 'EDIT_CURVE':
            bpy.ops.object.mode_set(mode='OBJECT')
        if context.active_object in (terrain.tsg_heightmap.guide, terrain.tsg_heightmap.ridge_guide) and terrain.tsg_heightmap.terrain_type in {'VALLEY', 'ALPINE'}:
            from . import heightmaps
            heightmaps.refresh(terrain.tsg_heightmap, context)
        activate(context, terrain)
        context.scene.tsg_road_edit_terrain = None
        terrain.update_tag()
        return {'FINISHED'}


CLASSES = (TSG_OT_draw_valley, TSG_OT_draw_road, TSG_OT_draw_outcrop, TSG_OT_finish_road)
