# SPDX-License-Identifier: GPL-3.0-or-later
"""Editable terrain layers. Only changes to the list rewire the generator."""
from math import radians
from uuid import uuid4
import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       IntProperty, PointerProperty, StringProperty)
from . import operators, relief_nodes as core, vegetation

KEY = 'tsg_relief_uid'
SCATTER_KEY = 'tsg_relief_scatter'
SCATTER_PREFIX = 'GeoScatter_Layer_'


def _private_tree(obj):
    mod = operators.modifier(obj)
    if not mod:
        raise ValueError('Select a terrain generator.')
    tree = mod.node_group
    # Shift+D shares the modifier tree until the first independent edit.
    if tree.users > 1 or tree.library:
        mod.node_group = tree.copy()
    return mod.node_group


def _enabled(stack, layer):
    return layer.uid == stack.solo if stack.solo else layer.enabled


def _write(node, layer, stack):
    node.label = layer.name
    node.inputs['Enabled'].default_value = _enabled(stack, layer)
    for key in core.INPUTS:
        value = getattr(layer, key)
        if key in core.ENUMS:
            value = next(i for i, item in enumerate(core.ENUMS[key]) if item[0] == value)
        node.inputs[key].default_value = value
    node.inputs['Mask Attribute'].default_value = core.MASK_PREFIX + layer.uid


def _update(layer, context):
    obj = layer.id_data
    if not layer.uid or not obj or not obj.is_editable or not operators.modifier(obj):
        return
    tree = _private_tree(obj)
    node = tree.nodes.get(core.MASK_PREFIX + layer.uid)
    if not node or node.get(KEY) != layer.uid:
        node = next((n for n in tree.nodes if n.get(KEY) == layer.uid), None)
    if node:
        _write(node, layer, obj.tsg_relief)
        if not _enabled(obj.tsg_relief, layer):
            _stop_if_previewed(obj, layer)
        obj.update_tag()


def _float(name, default, low, high, **kw):
    return FloatProperty(name=name, default=default, min=low, max=high,
                         options=set(), update=_update, **kw)


def _toggle(name, default=False):
    return BoolProperty(name=name, default=default, options=set(), update=_update)


class TSG_PG_relief_layer(bpy.types.PropertyGroup):
    uid: StringProperty(options={'HIDDEN'})
    scatter_group: StringProperty(options={'HIDDEN'})
    name: StringProperty(name='Name', default='Layer', options=set(), update=_update)
    enabled: _toggle('Enabled', True)
    source: EnumProperty(name='Source', items=core.SOURCES, options=set(), update=_update)
    blend: EnumProperty(name='Blend', items=core.BLENDS, options=set(), update=_update)
    opacity: _float('Opacity', 1., 0., 1., subtype='FACTOR')
    height: _float('Height', 1., -100000., 100000., unit='LENGTH')
    bias: _float('Bias', 0., -100000., 100000., unit='LENGTH')
    scale: _float('Scale', .15, .00001, 1000., soft_max=1., precision=4)
    detail: _float('Detail', 4., 0., 15.)
    roughness: _float('Roughness', .5, 0., 1.)
    seed: IntProperty(name='Seed', default=1, min=0, max=100000, options=set(), update=_update)
    rotation: _float('Rotation', 0., radians(-360), radians(360), subtype='ANGLE')
    offset_x: _float('Offset X', 0., -100000., 100000., unit='LENGTH')
    offset_y: _float('Offset Y', 0., -100000., 100000., unit='LENGTH')
    elevation: PointerProperty(name='Heightmap', type=bpy.types.Image, update=_update)
    midlevel: _float('Midlevel', .5, 0., 1.)
    flip_y: _toggle('Flip Y')
    use_height: _toggle('Height mask')
    low: _float('Min height', 0., -100000., 100000., unit='LENGTH')
    high: _float('Max height', 5., -100000., 100000., unit='LENGTH')
    height_fade: _float('Fade', 1., .0001, 100000., unit='LENGTH')
    use_slope: _toggle('Slope mask')
    min_slope: _float('Min slope', radians(20), 0., radians(90), subtype='ANGLE')
    max_slope: _float('Max slope', radians(90), 0., radians(90), subtype='ANGLE')
    slope_fade: _float('Fade', radians(6), radians(.01), radians(90), subtype='ANGLE')
    use_radius: _toggle('Radial mask')
    center_x: _float('Center X', 0., -100000., 100000., unit='LENGTH')
    center_y: _float('Center Y', 0., -100000., 100000., unit='LENGTH')
    radius: _float('Radius', 3., 0., 100000., unit='LENGTH')
    edge: _float('Fade', 2., .0001, 100000., unit='LENGTH')
    use_noise: _toggle('Noise mask')
    noise_scale: _float('Scale', .12, .00001, 1000., soft_max=1., precision=4)
    noise_seed: IntProperty(name='Mask seed', default=12, min=0, max=100000, options=set(), update=_update)
    threshold: _float('Threshold', .5, 0., 1.)
    noise_fade: _float('Fade', .12, .0001, 1.)
    use_image: _toggle('Image mask')
    mask_image: PointerProperty(name='Mask', type=bpy.types.Image, update=_update)
    paint: EnumProperty(name='Paint channel', items=core.PAINT, options=set(), update=_update)
    invert: _toggle('Invert mask')


class TSG_PG_relief_stack(bpy.types.PropertyGroup):
    layers: CollectionProperty(type=TSG_PG_relief_layer)
    active: IntProperty(default=0, min=0, options=set())
    solo: StringProperty(options={'HIDDEN'})


def _endpoints(tree):
    # In 2.31 the runoff store receives the raster result. Follow only nodes
    # owned by this stack, preserving any custom nodes before it.
    end = next((n for n in tree.nodes if n.bl_idname == 'GeometryNodeStoreNamedAttribute'
                and n.inputs['Name'].default_value == 'tsg_flow'), None)
    controls = next((n for n in tree.nodes if n.type == 'GROUP_INPUT'
                     and all(n.outputs.get(k) for k in core.CONTROLS)), None)
    if not end or not controls:
        raise ValueError('Missing terrain layer input. Check the generator graph or use Upgrade Terrain.')
    target = end.inputs['Geometry']
    port, existing = target, {}
    while port.is_linked:
        src = port.links[0].from_socket
        node = src.node
        key = node.get(KEY)
        if not key:
            if any(n.get(KEY) and n.get(KEY) not in existing for n in tree.nodes):
                raise ValueError('Restore the original terrain layer links before changing the stack.')
            return src, target, controls, existing
        if key in existing or len(src.links) != 1:
            break
        existing[key] = node
        port = node.inputs['Geometry']
    raise ValueError('A terrain layer connection is broken or branched.')


def _wire(obj, tree, endpoints, template):
    stack = obj.tsg_relief
    incoming, target, ctrl, existing = endpoints
    for index, layer in enumerate(stack.layers):
        node = existing.pop(layer.uid, None)
        if not node:
            node = tree.nodes.new('GeometryNodeGroup')
            node.node_tree = template
            node[KEY] = layer.uid
            node.name = core.MASK_PREFIX + layer.uid
            node.width = 205
            for key in core.CONTROLS:
                tree.links.new(ctrl.outputs[key], node.inputs[key])
            for port in list(node.inputs)[1:]:
                port.hide = True
        node.location = (index * 270 - 1100, 7700)
        _write(node, layer, stack)
        tree.links.new(incoming, node.inputs['Geometry'])
        incoming = node.outputs['Geometry']
    tree.links.new(incoming, target)
    for node in existing.values():
        tree.nodes.remove(node)
    obj.update_tag()


def _scatter_store(tree, layer):
    return next((n for n in tree.nodes if n.get(SCATTER_KEY) == layer.uid
                 and n.bl_idname == 'GeometryNodeStoreNamedAttribute'), None)


def _scatter_mask(obj, tree, layer):
    """Expose the evaluated preview field under a stable, artist-facing name."""
    store = _scatter_store(tree, layer)
    output = next((n for n in tree.nodes if n.type == 'GROUP_OUTPUT' and n.is_active_output), None)
    if not output or not output.inputs[0].is_linked:
        raise ValueError('The terrain output is disconnected.')
    group = obj.vertex_groups.get(layer.scatter_group) if layer.scatter_group else None
    if not group:
        # Blender assigns .001 etc. for duplicates, including user-owned groups.
        title = '_'.join(layer.name.split()) or 'Layer'
        name = layer.scatter_group or SCATTER_PREFIX + title
        # Blender stores the vertex-group list on the mesh, including on an
        # empty procedural base. Keep linked duplicates independent.
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        group = obj.vertex_groups.new(name=name)
        layer.scatter_group = group.name
    if not store:
        # Copy the final field after refinement and the water join. A bypassed
        # layer has no preview attribute, so Named Attribute returns zero.
        source = output.inputs[0].links[0].from_socket
        read = tree.nodes.new('GeometryNodeInputNamedAttribute')
        read.data_type = 'FLOAT'
        read.inputs['Name'].default_value = core.MASK_PREFIX + layer.uid
        read[SCATTER_KEY] = layer.uid
        store = tree.nodes.new('GeometryNodeStoreNamedAttribute')
        store.data_type, store.domain = 'FLOAT', 'POINT'
        store[SCATTER_KEY] = layer.uid
        store.location = (source.node.location.x + 260, source.node.location.y)
        # Smootherstep can overshoot zero by a few floating-point units.
        clamp = tree.nodes.new('ShaderNodeClamp')
        clamp[SCATTER_KEY] = layer.uid
        clamp.location = (store.location.x, store.location.y - 340)
        read.location = (store.location.x, store.location.y - 560)
        tree.links.new(read.outputs['Attribute'], clamp.inputs['Value'])
        tree.links.new(clamp.outputs['Result'], store.inputs['Value'])
        tree.links.new(source, store.inputs['Geometry'])
        tree.links.new(store.outputs['Geometry'], output.inputs[0])
        output.location.x = max(output.location.x, store.location.x + 260)
    store.label = group.name
    store.inputs['Name'].default_value = group.name
    obj.vertex_groups.active_index = group.index
    obj.update_tag()
    return group.name


def _remove_scatter_mask(obj, tree, layer):
    name = layer.scatter_group
    if not name:
        return
    store = _scatter_store(tree, layer)
    if store:
        incoming = store.inputs['Geometry']
        if not incoming.is_linked and store.outputs['Geometry'].is_linked:
            raise ValueError('Reconnect the Geo-Scatter mask input before removing it.')
        value = store.inputs['Value']
        clamp = value.links[0].from_node if value.is_linked else None
        for link in list(store.outputs['Geometry'].links):
            tree.links.new(incoming.links[0].from_socket, link.to_socket)
        tree.nodes.remove(store)
        if clamp and clamp.get(SCATTER_KEY) == layer.uid and not clamp.outputs[0].is_linked:
            source = clamp.inputs[0]
            read = source.links[0].from_node if source.is_linked else None
            tree.nodes.remove(clamp)
            if read and read.get(SCATTER_KEY) == layer.uid and not any(p.is_linked for p in read.outputs):
                tree.nodes.remove(read)
    # Never discard painted weights from an artist-authored source mesh.
    if name.startswith(SCATTER_PREFIX) and name in obj.vertex_groups and not obj.data.vertices:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.vertex_groups.remove(obj.vertex_groups[name])
    layer.scatter_group = ''
    obj.update_tag()


def _stop_if_previewed(obj, layer):
    if vegetation.preview_name(operators.modifier(obj)) == core.MASK_PREFIX + layer.uid:
        vegetation.stop_preview(obj)


def _append(stack, name, **values):
    item = stack.layers.add()
    item.name = name
    for key, value in values.items():
        setattr(item, key, value)
    item.uid = uuid4().hex[:12]
    return item


def _example(obj):
    stack, mod = obj.tsg_relief, operators.modifier(obj)
    span = min(operators.socket(mod, k).value for k in ('Size X', 'Size Y'))
    _append(stack, '01 • Ridges', source='RIDGES', seed=17, height=span * .095,
            scale=3.1 / span, detail=4., use_noise=True, noise_scale=2.3 / span)
    _append(stack, '02 • Rock detail', source='NOISE', seed=52, scale=12. / span,
            height=span * .028, detail=3., use_slope=True)
    _append(stack, '03 • Plateau', source='FLAT', blend='REPLACE', height=span * .075,
            use_radius=True, center_x=-span * .12, radius=span * .115, edge=span * .12)
    stack.active = 2


class TSG_OT_relief(bpy.types.Operator):
    bl_idname = 'object.tsg_relief'
    bl_label = 'Terrain Layers'
    bl_options = {'UNDO'}
    action: EnumProperty(items=[
        ('ADD', 'Add layer', 'Insert after the selected terrain layer'),
        ('COPY', 'Duplicate', 'Copy this layer and all its mask settings'),
        ('REMOVE', 'Remove', 'Remove the selected terrain layer'),
        ('UP', 'Move up', 'Apply this layer earlier'), ('DOWN', 'Move down', 'Apply this layer later'),
        ('SOLO', 'Solo', 'Show only this layer on top of the base terrain'),
        ('PREVIEW', 'Preview mask', 'Show the combined mask including layer opacity'),
        ('SCATTER', 'Geo-Scatter Mask', 'Create or select a live vertex group using the layer preview weights'),
        ('UNLINK', 'Remove Geo-Scatter Mask', 'Remove this layer’s live mask without removing the layer'),
        ('EXAMPLE', 'Example', 'Add mountain ridges, rocky slopes and a flat plateau'),
    ])
    source: EnumProperty(items=core.SOURCES, name='Source', options={'SKIP_SAVE'})
    index: IntProperty(default=-1, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        return props.bl_rna.properties['action'].enum_items[props.action].description

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = operators.modifier(obj)
        return bool(mod and mod.node_group.get('tsg_version', 0) >= 22
                    and obj.mode == 'OBJECT' and obj.is_editable)

    def execute(self, context):
        obj = context.active_object
        stack = obj.tsg_relief
        layers = stack.layers
        count = len(layers)
        index = self.index if self.index >= 0 else min(stack.active, count - 1)
        action = self.action
        if action == 'EXAMPLE' and count:
            return {'CANCELLED'}
        if action not in {'ADD', 'EXAMPLE'} and not 0 <= index < count:
            return {'CANCELLED'}
        if action == 'PREVIEW':
            layer = layers[index]
            if not _enabled(stack, layer):
                self.report({'WARNING'}, 'Enable this layer or end Solo first.')
                return {'CANCELLED'}
            vegetation.toggle_preview(context, obj, core.MASK_PREFIX + layer.uid)
            return {'FINISHED'}
        try:
            tree = _private_tree(obj)
            endpoints = _endpoints(tree)
            if action == 'SCATTER':
                name = _scatter_mask(obj, tree, layers[index])
                stack.active = index
                self.report({'INFO'}, 'Geo-Scatter mask: ' + name)
                return {'FINISHED'}
            if action == 'UNLINK':
                _remove_scatter_mask(obj, tree, layers[index])
                return {'FINISHED'}
            template = core.build()
            if action == 'REMOVE':
                _remove_scatter_mask(obj, tree, layers[index])
        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if action == 'EXAMPLE':
            _example(obj)
        elif action in {'ADD', 'COPY'}:
            if action == 'COPY':
                source = layers[index]
                _append(stack, source.name + ' • copy', enabled=source.enabled,
                        **{k: getattr(source, k) for k in core.INPUTS})
            else:
                title = next(title for key, title, _ in core.SOURCES if key == self.source)
                defaults = dict(source=self.source, seed=1 + count * 13)
                if self.source == 'FLAT':
                    span = min(operators.socket(operators.modifier(obj), k).value for k in ('Size X', 'Size Y'))
                    defaults.update(blend='REPLACE', use_radius=True, radius=span * .12, edge=span * .08)
                _append(stack, title + ' ' + str(count + 1), **defaults)
            stack.active = index + 1
            layers.move(count, stack.active)
            stack.solo = ''
        elif action == 'REMOVE':
            _stop_if_previewed(obj, layers[index])
            if layers[index].uid == stack.solo:
                stack.solo = ''
            layers.remove(index)
            stack.active = max(0, min(index, count - 2))
        elif action in {'UP', 'DOWN'}:
            dest = index + (-1 if action == 'UP' else 1)
            if not 0 <= dest < count:
                return {'CANCELLED'}
            layers.move(index, dest)
            stack.active = dest
        elif action == 'SOLO':
            stack.solo = '' if stack.solo == layers[index].uid else layers[index].uid
            stack.active = index
            for layer in layers:
                if not _enabled(stack, layer):
                    _stop_if_previewed(obj, layer)
        _wire(obj, tree, endpoints, template)
        return {'FINISHED'}


ICONS = {'NOISE': 'MOD_NOISE', 'RIDGES': 'RNDCURVE', 'WAVES': 'MOD_WAVE',
         'FLAT': 'MESH_PLANE', 'IMAGE': 'IMAGE_DATA'}


def _button(layout, action, icon, text='', **kw):
    op = layout.operator('object.tsg_relief', text=text, icon=icon, **kw)
    op.action = action
    return op


class TSG_MT_relief_add(bpy.types.Menu):
    bl_label = 'Add terrain layer'
    bl_idname = 'TSG_MT_relief_add'

    def draw(self, context):
        for key, title, _ in core.SOURCES:
            _button(self.layout, 'ADD', ICONS[key], title).source = key


class TSG_UL_relief(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, 'enabled', text='', emboss=False,
                 icon='HIDE_OFF' if item.enabled else 'HIDE_ON')
        solo = data.solo == item.uid
        _button(row, 'SOLO', 'SOLO_ON' if solo else 'SOLO_OFF',
                emboss=False, depress=solo).index = index
        name = row.row(align=True)
        name.active = _enabled(data, item)
        name.prop(item, 'name', text='', emboss=False, icon=ICONS[item.source])
        name.label(text=f'{item.opacity:.0%}')
        _button(row, 'SCATTER', 'GROUP_VERTEX', depress=bool(item.scatter_group)).index = index


def _draw_image(layout, layer, key):
    layout.template_ID(layer, key, open='image.open')
    image = getattr(layer, key)
    if not image:
        layout.label(text='Choose an image to activate this layer.', icon='INFO')
    elif image.colorspace_settings.name != 'Non-Color':
        layout.prop(image.colorspace_settings, 'name', text='Color Space')
        layout.label(text='Use Non-Color for heights and masks.', icon='INFO')


def _mask_controls(layout, layer, obj):
    for key, controls in (
        ('height', ('low', 'high', 'height_fade')),
        ('slope', ('min_slope', 'max_slope', 'slope_fade')),
        ('radius', ('center_x', 'center_y', 'radius', 'edge')),
        ('noise', ('noise_scale', 'threshold', 'noise_fade', 'noise_seed')),
        ('image', ()),
    ):
        layout.prop(layer, 'use_' + key)
        if not getattr(layer, 'use_' + key):
            continue
        box = layout.box().column(align=True)
        if key == 'image':
            _draw_image(box, layer, 'mask_image')
            continue
        if key in {'height', 'slope'} and getattr(layer, controls[0]) > getattr(layer, controls[1]):
            box.label(text='The lower limit exceeds the upper limit.', icon='ERROR')
        for prop in controls:
            box.prop(layer, prop)
    layout.prop(layer, 'paint')
    if layer.paint != 'NONE':
        mod = operators.modifier(obj)
        if not operators.socket(mod, 'Paint Guide').value:
            layout.label(text='Create a guide in Paint & Scatter first.', icon='INFO')
        elif not operators.socket(mod, 'Use Painted Masks').value:
            layout.prop(operators.socket(mod, 'Use Painted Masks'), 'value', text='Use Painted Masks')
    layout.prop(layer, 'invert')


def draw(layout, obj, mod, preview):
    stack = obj.tsg_relief
    count = len(stack.layers)
    header, body = layout.panel('tsg_terrain_layers', default_closed=False)
    header.label(text='Terrain Layers' + (f'  ({count})' if count else ''), icon='MOD_DISPLACE')
    if not body:
        return
    if mod.node_group.get('tsg_version', 0) < 22:
        body.operator('object.tsg_upgrade', text='Upgrade Terrain', icon='FILE_REFRESH')
        return
    body.enabled = obj.mode == 'OBJECT' and obj.is_editable
    row = body.row(align=True)
    row.menu('TSG_MT_relief_add', text='Add Layer', icon='ADD')
    if not count:
        _button(row, 'EXAMPLE', 'PRESET', 'Example • 3 Layers')
        return
    _button(row, 'COPY', 'DUPLICATE')
    _button(row, 'REMOVE', 'REMOVE')
    index = min(stack.active, count - 1)
    layer = stack.layers[index]
    row = body.row()
    row.template_list('TSG_UL_relief', '', stack, 'layers', stack, 'active',
                      rows=min(max(2, count), 5), sort_lock=True)
    col = row.column(align=True)
    for action, icon, can_move in [('UP', 'TRIA_UP', index > 0), ('DOWN', 'TRIA_DOWN', index + 1 < count)]:
        r = col.row()
        r.enabled = can_move
        _button(r, action, icon)
    if stack.solo:
        solo_index = next((i for i, x in enumerate(stack.layers) if x.uid == stack.solo), -1)
        if solo_index >= 0:
            _button(body, 'SOLO', 'SOLO_ON', 'End Solo • ' + stack.layers[solo_index].name,
                    depress=True).index = solo_index
    col = body.column(align=True)
    col.prop(layer, 'source')
    col.prop(layer, 'blend')
    col.prop(layer, 'opacity', slider=True)
    col.prop(layer, 'height', text='Level' if layer.source == 'FLAT' else 'Height')
    col.prop(layer, 'bias')
    if layer.source == 'IMAGE':
        _draw_image(body, layer, 'elevation')
        body.prop(layer, 'midlevel')
        body.prop(layer, 'flip_y')
    elif layer.source != 'FLAT':
        for k in ('scale', 'detail', 'roughness', 'seed'):
            col.prop(layer, k)
    if layer.source != 'FLAT':
        head, transform = body.panel('tsg_relief_transform', default_closed=True)
        head.label(text='Transform', icon='ORIENTATION_LOCAL')
        if transform:
            for k in ('offset_x', 'offset_y', 'rotation'):
                transform.prop(layer, k)
    body.separator()
    active = preview == core.MASK_PREFIX + layer.uid
    row = body.row()
    row.enabled = active or _enabled(stack, layer)
    _button(row, 'PREVIEW', 'HIDE_OFF', 'End Mask Preview' if active else 'Preview Mask', depress=active)
    row = body.row(align=True)
    name = layer.scatter_group
    label = name if name and obj.vertex_groups.get(name) else 'Create Geo-Scatter Mask'
    _button(row, 'SCATTER', 'GROUP_VERTEX', label, depress=bool(name))
    if name:
        _button(row, 'UNLINK', 'X')
    head, masks = body.panel('tsg_relief_masks', default_closed=False)
    head.label(text='Layer Masks', icon='MOD_MASK')
    if masks:
        _mask_controls(masks, layer, obj)


CLASSES = (TSG_PG_relief_layer, TSG_PG_relief_stack, TSG_OT_relief, TSG_MT_relief_add, TSG_UL_relief)
