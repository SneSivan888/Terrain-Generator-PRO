# SPDX-License-Identifier: GPL-3.0-or-later
"""Geo-Scatter LowGround controls and non-destructive viewport weight preview."""
import bpy
from . import adaptive_topology as topo
from bpy.props import EnumProperty
from . import landscape_masks as masks, nodes_builder, custom_materials

EASING = ('LINEAR', 'SMOOTHSTEP', 'SMOOTHERSTEP')
EASE_ITEMS = [(x, y, '') for x, y in zip(EASING, ('Linear', 'Smooth', 'Smoother'))]
PROFILE = (('Height', 'lowground_height'), ('Fade', 'lowground_fade'),
           ('Slope', 'lowground_slope'), ('Slope Fade', 'lowground_slope_fade'))
NOISE = (('From', 'mask_min'), ('To', 'mask_max'), ('Falloff', 'falloff'),
         ('Invert', 'invert'), ('Variation', 'noise_amount'), ('Scale', 'noise_scale'),
         ('Detail', 'noise_detail'), ('Seed', 'noise_seed'))
_views = {}


def ready(mod):
    return bool(mod and masks.PREVIEW_ON in nodes_builder.input_ids(mod.node_group))


def set_profile(context, obj, mode):
    from .operators import modifier, set_input
    mod = modifier(obj)
    settings = obj.tsg_landscape
    if mode == 'FIT':
        limits = custom_materials.lowground_range(context, obj)
        if not limits:
            return False
        for key, value in zip(('Height', 'Fade'), limits):
            set_input(mod, 'Vegetation ' + key, value)
    else:
        for key, prop in PROFILE:
            set_input(mod, 'Vegetation ' + key, getattr(settings, prop))
        stack = settings.lowground_stack
        if mode == 'COPY' and stack.layers:
            layer = stack.layers[min(stack.active_index, len(stack.layers) - 1)]
            noise = layer.mask_mode == 'NOISE'
            set_input(mod, 'Vegetation Noise', noise)
            if noise:
                for key, prop in NOISE:
                    set_input(mod, 'Vegetation ' + key, getattr(layer, prop))
                set_input(mod, 'Vegetation Ease', EASING.index(layer.easing))
    obj.update_tag(refresh={'OBJECT', 'DATA'})
    return True


def initialize(context, obj):
    settings = obj.tsg_landscape
    use_existing = any(settings.is_property_set(k) for _, k in PROFILE[:2])
    if not use_existing:
        set_profile(context, obj, 'FIT')
    else:
        set_profile(context, obj, 'PROFILE')


def preview_name(mod):
    from .operators import socket
    if not ready(mod) or not socket(mod, masks.PREVIEW_ON).value:
        return ''
    mat = socket(mod, masks.PREVIEW_MAT).value
    return mat.get('tsg_weight_preview', '') if mat else ''


def weight_material(name):
    for mat in bpy.data.materials:
        if mat.get('tsg_weight_preview') == name and mat.node_tree:
            return mat
    mat = bpy.data.materials.new('TSG • Preview • ' + name)
    mat['tsg_weight_preview'] = name
    tree = mat.node_tree
    tree.nodes.clear()
    node = tree.nodes.new('ShaderNodeAttribute')
    node.attribute_name = name
    node.attribute_type = 'GEOMETRY'
    node.location = (-480, 0)
    emit = tree.nodes.new('ShaderNodeEmission')
    emit.location = (-220, 0)
    out = tree.nodes.new('ShaderNodeOutputMaterial')
    signal = node.outputs['Fac']
    if name == topo.LEVEL:
        node.location.x = -1050
        scale = tree.nodes.new('ShaderNodeMath')
        scale.operation = 'MULTIPLY'
        scale.inputs[1].default_value = 0.2
        scale.location = (-820, 0)
        tree.links.new(signal, scale.inputs[0])
        ramp = tree.nodes.new('ShaderNodeValToRGB')
        ramp.location = (-585, 0)
        ramp.color_ramp.interpolation = 'CONSTANT'
        stops = ramp.color_ramp.elements
        stops.remove(stops[1])
        stops[0].color = (0.008, 0.035, 0.16, 1)
        for pos, rgb in ((.1, (0,.7,1)), (.3, (.05,.85,.2)), (.5, (1,.68,.01)),
                         (.7, (1,.045,.01)), (.9, (.68,.02,.95))):
            stops.new(pos).color = (*rgb, 1)
        tree.links.new(scale.outputs[0], ramp.inputs[0])
        signal = ramp.outputs['Color']
    tree.links.new(signal, emit.inputs['Color'])
    tree.links.new(emit.outputs[0], out.inputs['Surface'])
    return mat


def stop_preview(obj):
    from .operators import modifier, set_input
    mod = modifier(obj)
    if not ready(mod):
        return
    set_input(mod, masks.PREVIEW_ON, False)
    set_input(mod, masks.PREVIEW_MAT, None)
    obj.update_tag(refresh={'OBJECT', 'DATA'})
    # Only restore shading if this operator changed it and the artist has
    # not switched modes in the meantime.
    previous = _views.pop(obj.session_uid, None)
    if previous:
        ptr, mode = previous
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D' and area.as_pointer() == ptr:
                    shading = area.spaces.active.shading
                    if shading.type == 'MATERIAL':
                        shading.type = mode


def toggle_preview(context, obj, name):
    """Share the viewport override between terrain, topology and vegetation."""
    from .operators import modifier, set_input
    mod = modifier(obj)
    if not name or preview_name(mod) == name:
        stop_preview(obj)
        return
    if obj.tsg_landscape.preview_mask:
        obj.tsg_landscape.preview_mask = False
    set_input(mod, masks.PREVIEW_MAT, weight_material(name))
    set_input(mod, masks.PREVIEW_ON, True)
    obj.update_tag(refresh={'OBJECT', 'DATA'})
    if not bpy.app.background and context.area and context.area.type == 'VIEW_3D':
        shading = context.space_data.shading
        if shading.type in {'SOLID','WIREFRAME'}:
            _views[obj.session_uid] = (context.area.as_pointer(), shading.type)
            shading.type = 'MATERIAL'


class TSG_OT_vegetation(bpy.types.Operator):
    bl_idname = 'object.tsg_vegetation'
    bl_label = 'Geo-Scatter • Vegetation'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[
        ('FIT', 'Fit to Terrain', 'Recalculate the boundary and transition from terrain heights'),
        ('COPY', 'Copy from LowGround', 'Copy height, slope and optional noise from the selected LowGround layer once'),
        ('GRASS', 'Grass', 'Show actual Grass weights in the viewport'),
        ('LOWGROUND', 'LowGround', 'Show actual LowGround weights in the viewport'),
        ('END', 'End Mask Preview', 'Restore Original Material'),
        ('TOPOLOGY', 'Preview Topology', 'Show Slope Subdivision'),
        ('DRY_GRASS', 'Grass • All Dry Land', 'Show all terrain outside water and roads')])

    @classmethod
    def description(cls, context, props):
        return {'TOPOLOGY': 'Show the number of subdivision passes on slopes', 'FIT': 'Recalculate heights for vegetation only', 'COPY': 'Copy height, slope and noise from the selected LowGround layer'}.get(
            props.action, 'Toggle weight preview in the viewport')

    @classmethod
    def poll(cls, context):
        from .operators import modifier
        return ready(modifier(context.active_object))

    def execute(self, context):
        obj = context.active_object
        if self.action in {'FIT', 'COPY'}:
            if not set_profile(context, obj, self.action):
                self.report({'WARNING'}, 'Terrain height is missing.')
                return {'CANCELLED'}
            return {'FINISHED'}
        names = {'GRASS': masks.GRASS, 'LOWGROUND': masks.LOWGROUND, 'DRY_GRASS': masks.DRY_GRASS,
                 'TOPOLOGY': topo.LEVEL, 'END': ''}
        toggle_preview(context, obj, names[self.action])
        return {'FINISHED'}


class TSG_OT_vegetation_easing(bpy.types.Operator):
    bl_idname = 'object.tsg_vegetation_easing'
    bl_label = 'Mask Transition'
    bl_options = {'REGISTER','UNDO'}
    ease: EnumProperty(items=EASE_ITEMS)

    def execute(self, context):
        from .operators import modifier, set_input
        obj = context.active_object
        mod = modifier(obj)
        if not ready(mod):
            return {'CANCELLED'}
        set_input(mod, 'Vegetation Ease', EASING.index(self.ease))
        obj.update_tag()
        return {'FINISHED'}


class TSG_OT_grass_easing(bpy.types.Operator):
    bl_idname = 'object.tsg_grass_easing'
    bl_label = 'Grass Noise Transition'
    bl_options = {'REGISTER', 'UNDO'}
    ease: EnumProperty(items=EASE_ITEMS)

    def execute(self, context):
        from .operators import modifier, set_input
        obj = context.active_object
        mod = modifier(obj)
        if not ready(mod) or 'Grass Ease' not in nodes_builder.input_ids(mod.node_group):
            return {'CANCELLED'}
        set_input(mod, 'Grass Ease', EASING.index(self.ease))
        obj.update_tag()
        return {'FINISHED'}


class TSG_OT_clean_vegetation_groups(bpy.types.Operator):
    bl_idname = 'object.tsg_clean_vegetation_groups'
    bl_label = 'Remove Legacy Vertex Groups'
    bl_description = 'Remove old empty generator groups. Original Geometry Nodes named attributes remain available'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from .operators import LEGACY_MASKS, modifier
        obj = context.active_object
        # The procedural base has no authored vertices. Never prune a user mesh.
        return bool(ready(modifier(obj)) and obj.mode == 'OBJECT' and not obj.data.vertices
                    and obj.data.users == 1 and any(g.name in LEGACY_MASKS and not g.lock_weight
                                                   for g in obj.vertex_groups))

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event,
            message='Systems using the old vertex groups may need to be reassigned.')

    def execute(self, context):
        from .operators import LEGACY_MASKS
        obj = context.active_object
        for group in reversed(list(obj.vertex_groups)):
            if group.name in LEGACY_MASKS and not group.lock_weight:
                obj.vertex_groups.remove(group)
        obj.update_tag(refresh={'OBJECT', 'DATA'})
        return {'FINISHED'}


CLASSES = (TSG_OT_vegetation, TSG_OT_vegetation_easing, TSG_OT_grass_easing, TSG_OT_clean_vegetation_groups)

