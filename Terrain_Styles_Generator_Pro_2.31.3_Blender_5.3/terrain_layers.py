# SPDX-License-Identifier: GPL-3.0-or-later
"""Editable terrain layers. Only changes to the list rewire the generator."""
from math import radians
from uuid import uuid4
import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       IntProperty, PointerProperty, StringProperty)
from . import operators, relief_nodes as core, vegetation, extent

KEY = 'tsg_relief_uid'
SCATTER_KEY = 'tsg_relief_scatter'
SCATTER_PREFIX = 'GeoScatter_Layer_'
MODE_KEYS = tuple(dict.fromkeys(key for keys in core.MODES.values() for key in keys))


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
    # The interface keeps the same geometry and control socket identifiers
    # across variants, including groups saved by 2.32.1 and 2.32.2.
    template = core.build(layer, node.node_tree)
    if node.node_tree != template:
        node.node_tree = template
        for port in list(node.inputs)[1:]:
            port.hide = True
    node.label = layer.name
    node.inputs['Enabled'].default_value = _enabled(stack, layer)
    for key in core.INPUTS:
        value = getattr(layer, key)
        if key in core.ENUMS:
            value = next(i for i, item in enumerate(core.ENUMS[key]) if item[0] == value)
        node.inputs[key].default_value = value
    for key in core.STACK_INPUTS:
        node.inputs[key].default_value = getattr(stack, key)
    if layer.source in core.MODES and layer.use_warp:
        for axis in ('x', 'y'):
            sub = getattr(layer, 'warp_' + axis)
            for key in core.SUB_INPUTS:
                node.inputs[axis + '_' + key].default_value = getattr(sub, key)
    node.inputs['Mask Attribute'].default_value = core.MASK_PREFIX + layer.uid


def _update(layer, context):
    obj = layer.id_data
    if not obj or not obj.is_editable or not operators.modifier(obj):
        return
    if isinstance(layer, TSG_PG_subnoise):
        layer = next((item for item in obj.tsg_relief.layers
                      if item.warp_x == layer or item.warp_y == layer), None)
    if not layer or not layer.uid:
        return
    tree = _private_tree(obj)
    node = tree.nodes.get(core.MASK_PREFIX + layer.uid)
    if not node or node.get(KEY) != layer.uid:
        node = next((n for n in tree.nodes if n.get(KEY) == layer.uid), None)
    if node:
        from . import preview
        preview.touch(obj)
        _write(node, layer, obj.tsg_relief)
        if not _enabled(obj.tsg_relief, layer):
            _stop_if_previewed(obj, layer)
        obj.update_tag()


def _float(name, default, low, high, **kw):
    return FloatProperty(name=name, default=default, min=low, max=high,
                         options=set(), update=_update, **kw)


def _toggle(name, default=False):
    return BoolProperty(name=name, default=default, options=set(), update=_update)


def _mode(name, items, default=None):
    return EnumProperty(name=name, items=[(key, label, '') for key, label in items],
                        default=default or items[0][0], options=set(), update=_update)


DIMENSIONS = [('1D', '1D'), ('2D', '2D'), ('3D', '3D'), ('4D', '4D')]


class _TextureSettings:
    scale_x: _float('Scale X', 1., .0001, 1000., soft_max=5.)
    scale_y: _float('Scale Y', 1., .0001, 1000., soft_max=5.)
    roughness: _float('Roughness', .5, 0., 1.)
    fractal: _mode('Fractal', [('FBM', 'fBM'), ('MULTIFRACTAL', 'Multifractal'),
                               ('RIDGED_MULTIFRACTAL', 'Ridged Multifractal'),
                               ('HYBRID_MULTIFRACTAL', 'Hybrid Multifractal'),
                               ('HETERO_TERRAIN', 'Hetero Terrain')])
    normalize: _toggle('Normalize', True)
    lacunarity: _float('Lacunarity', 2., .01, 10.)
    distortion: _float('Distortion', 0., -100., 100., soft_min=-5., soft_max=5.)
    fractal_offset: _float('Offset', 1., -10., 10.)
    gain: _float('Gain', 1., 0., 10.)
    depth: IntProperty(name='Depth', default=2, min=0, max=10, options=set(), update=_update)
    magic_distortion: _float('Distortion', 1., -100., 100., soft_min=-5., soft_max=5.)
    feature: _mode('Feature', [('F1', 'F1'), ('F2', 'F2'), ('SMOOTH_F1', 'Smooth F1'),
                               ('DISTANCE_TO_EDGE', 'Distance to Edge'), ('N_SPHERE_RADIUS', 'N-Sphere Radius')])
    metric: _mode('Distance', [('EUCLIDEAN', 'Euclidean'), ('MANHATTAN', 'Manhattan'),
                               ('CHEBYCHEV', 'Chebychev'), ('MINKOWSKI', 'Minkowski')])
    randomness: _float('Randomness', 1., 0., 1.)
    smoothness: _float('Smoothness', .5, 0., 1.)
    exponent: _float('Exponent', 2., .1, 32.)
    wave_type: _mode('Pattern', [('BANDS', 'Bands'), ('RINGS', 'Rings')])
    direction: _mode('Direction', [('X', 'X'), ('Y', 'Y'), ('DIAGONAL', 'Diagonal')])
    profile: _mode('Profile', [('SIN', 'Sine'), ('SAW', 'Saw'), ('TRI', 'Triangle')])
    detail_scale: _float('Detail Scale', 1., .001, 1000., soft_max=10.)
    phase: _float('Phase Offset', 0., -1000., 1000., subtype='ANGLE')
    rotation: _float('Rotation', 0., radians(-360), radians(360), subtype='ANGLE')
    offset_x: _float('Offset X', 0., -100000., 100000., unit='LENGTH')
    offset_y: _float('Offset Y', 0., -100000., 100000., unit='LENGTH')


class TSG_PG_subnoise(_TextureSettings, bpy.types.PropertyGroup):
    source: EnumProperty(name='Type', items=[v for v in core.SOURCES if v[0] in core.MODES],
                         options=set(), update=_update)
    dimensions: _mode('Dimensions', DIMENSIONS, '2D')
    scale: _float('Scale', 1., .001, 1000., soft_max=10.)
    detail: _float('Detail', 15., 0., 15.)
    seed: IntProperty(name='Seed', default=0, min=0, max=100000, options=set(), update=_update)


class TSG_PG_relief_layer(_TextureSettings, bpy.types.PropertyGroup):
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
    dimensions: _mode('Dimensions', DIMENSIONS, '4D')
    seed: IntProperty(name='Seed', default=1, min=0, max=100000, options=set(), update=_update)
    use_warp: _toggle('Domain Warping')
    warp_x: PointerProperty(type=TSG_PG_subnoise)
    warp_y: PointerProperty(type=TSG_PG_subnoise)
    warp_size: _float('Warp Size', 10., .001, 1000., soft_max=25.,
                      description='Domain size in multiples of the shorter terrain side')
    main_scale: _float('Main Scale', 5., .001, 1000., soft_max=20.)
    height_mode: _mode('Height Mode', [('CLASSIC', 'Classic'), ('SCALED', 'Scaled')])
    height_multiplier: _float('Height Multiplier', 5., -1000., 1000., soft_min=-10., soft_max=10.)
    height_offset: _float('Midlevel', 0., -100000., 100000., unit='LENGTH',
                          description='Vertical offset after applying the height multipliers')
    mix_factor: _float('Mix Factor', 1., 0., 1., subtype='FACTOR')
    rounding: _float('Smoothness', .5, .00001, 100000., unit='LENGTH')
    remap: _toggle('Remap Values')
    from_min: _float('From Min', -1., -100000., 100000., unit='LENGTH')
    from_max: _float('From Max', 1., -100000., 100000., unit='LENGTH')
    to_min: _float('To Min', 0., -100000., 100000., unit='LENGTH')
    to_max: _float('To Max', 1., -100000., 100000., unit='LENGTH')
    curve: _toggle('Curve')
    power: _float('Power', 1.5, .1, 4.)
    curve_range: _float('Reference Height', 5., .001, 100000., unit='LENGTH')
    terrace: _toggle('Terracing')
    step_height: _float('Step Height', .5, .0001, 100000., unit='LENGTH')
    step_softness: _float('Softness', .25, .0001, 1., subtype='FACTOR')
    blur: _toggle('Blur')
    iterations: IntProperty(name='Iterations', default=3, min=1, max=100, options=set(), update=_update)
    flatten: _toggle('Flatten Area')
    flat_level: _float('Level', 0., -100000., 100000., unit='LENGTH')
    flat_x: _float('Center X', 0., -100000., 100000., unit='LENGTH')
    flat_y: _float('Center Y', 0., -100000., 100000., unit='LENGTH')
    flat_radius: _float('Radius', 3., 0., 100000., unit='LENGTH')
    flat_fade: _float('Fade', 2., .0001, 100000., unit='LENGTH')
    inflate: _toggle('Inflate / Deflate')
    distance: _float('Distance', .1, -1000., 1000., unit='LENGTH')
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


def _update_height(stack, context):
    for layer in stack.layers:
        if layer.source in core.MODES and layer.height_mode == 'SCALED':
            _update(layer, context)


class TSG_PG_relief_stack(bpy.types.PropertyGroup):
    tab: EnumProperty(items=[('LAYER', 'Layer', ''), ('BLEND', 'Blending', ''),
                             ('MODS', 'Modifiers', '')], options=set())
    auto_height: BoolProperty(name='Auto Height', default=True, options=set(), update=_update_height,
                              description='Set the global height to 20% of the shorter terrain side')
    global_height: FloatProperty(name='Global Height', default=200., min=0., max=100000.,
                                 unit='LENGTH', options=set(), update=_update_height)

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


def _wire(obj, tree, endpoints):
    stack = obj.tsg_relief
    incoming, target, ctrl, existing = endpoints
    for index, layer in enumerate(stack.layers):
        node = existing.pop(layer.uid, None)
        if not node:
            node = tree.nodes.new('GeometryNodeGroup')
            node[KEY] = layer.uid
            node.name = core.MASK_PREFIX + layer.uid
            node.width = 205
        _write(node, layer, stack)
        for key in core.CONTROLS:
            if not node.inputs[key].is_linked:
                anchor = tree.nodes.get(extent.ANCHOR + key[-1]) if key.startswith('Size ') else None
                tree.links.new(anchor.outputs[0] if anchor else ctrl.outputs[key], node.inputs[key])
        node.location = (index * 270 - 1100, 7700)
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


def _append(stack, name, copy_from=None, **values):
    item = stack.layers.add()
    item.name = name
    for key, value in values.items():
        setattr(item, key, value)
    if copy_from is not None:
        for source, target in ((copy_from.warp_x, item.warp_x), (copy_from.warp_y, item.warp_y)):
            for key in ('source', *core.SUB_INPUTS, *MODE_KEYS):
                setattr(target, key, getattr(source, key))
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
        ('WARP', 'Warped Noise', 'Use two textures as coordinates for a third, with scaled height'),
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
        if action not in {'ADD', 'WARP', 'EXAMPLE'} and not 0 <= index < count:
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
            if action == 'REMOVE':
                _remove_scatter_mask(obj, tree, layers[index])
        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if action == 'EXAMPLE':
            _example(obj)
        elif action in {'ADD', 'WARP', 'COPY'}:
            if action == 'COPY':
                source = layers[index]
                _append(stack, source.name + ' • copy', enabled=source.enabled, copy_from=source,
                        use_warp=source.use_warp, height_mode=source.height_mode,
                        **{k: getattr(source, k) for k in (*core.INPUTS, *MODE_KEYS)})
            elif action == 'WARP':
                _append(stack, 'Warped Noise ' + str(count + 1), source='NOISE', seed=count * 13,
                        dimensions='2D', detail=5., use_warp=True, height_mode='SCALED')
            else:
                title = next(title for key, title, _ in core.SOURCES if key == self.source)
                defaults = dict(source=self.source, seed=1 + count * 13, dimensions='2D')
                if self.source == 'NOISE':
                    defaults.update(detail=5.)
                elif self.source == 'VORONOI':
                    defaults.update(detail=0.)
                elif self.source == 'FLAT':
                    span = min(operators.socket(operators.modifier(obj), k).value for k in ('Size X', 'Size Y'))
                    defaults.update(blend='REPLACE', use_radius=True, radius=span * .12, edge=span * .08)
                _append(stack, title + ' ' + str(count + 1), **defaults)
            stack.tab = 'LAYER'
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
        _wire(obj, tree, endpoints)
        return {'FINISHED'}


ICONS = {'NOISE': 'MOD_NOISE', 'RIDGES': 'RNDCURVE', 'WAVES': 'MOD_WAVE',
         'FLAT': 'MESH_PLANE', 'IMAGE': 'IMAGE_DATA',
         'MAGIC': 'SHADERFX', 'VORONOI': 'TEXTURE', 'WAVE': 'MOD_OCEAN'}


def _button(layout, action, icon, text='', **kw):
    op = layout.operator('object.tsg_relief', text=text, icon=icon, **kw)
    op.action = action
    return op


class TSG_MT_relief_add(bpy.types.Menu):
    bl_label = 'Add terrain layer'
    bl_idname = 'TSG_MT_relief_add'

    def draw(self, context):
        _button(self.layout, 'WARP', 'MOD_DISPLACE', 'Warped Noise')
        self.layout.separator()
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


def _texture_controls(col, layer, warped=False):
    source = layer.source
    if source in {'NOISE', 'VORONOI'}:
        col.prop(layer, 'dimensions')
    if source == 'NOISE':
        col.prop(layer, 'fractal')
        if layer.fractal == 'FBM':
            col.prop(layer, 'normalize')
    elif source == 'VORONOI':
        col.prop(layer, 'feature')
        metric = layer.dimensions != '1D' and layer.feature in {'F1', 'F2', 'SMOOTH_F1'}
        if metric:
            col.prop(layer, 'metric')
            if layer.metric == 'MINKOWSKI':
                col.prop(layer, 'exponent')
        if layer.feature != 'N_SPHERE_RADIUS':
            col.prop(layer, 'normalize')
        if layer.feature == 'SMOOTH_F1':
            col.prop(layer, 'smoothness')
    elif source == 'WAVE':
        col.prop(layer, 'wave_type')
        if layer.wave_type == 'BANDS':
            col.prop(layer, 'direction')
        col.prop(layer, 'profile')
        col.prop(layer, 'phase')
    col.prop(layer, 'main_scale' if warped else 'scale')
    col.prop(layer, 'seed')
    if source == 'MAGIC':
        col.prop(layer, 'depth')
        col.prop(layer, 'magic_distortion')
        return
    if source == 'WAVE':
        col.prop(layer, 'distortion')
        if not layer.distortion:
            return
        col.prop(layer, 'detail_scale')
    if source == 'VORONOI':
        col.prop(layer, 'randomness')
        if layer.feature == 'N_SPHERE_RADIUS':
            return
    col.prop(layer, 'detail')
    col.prop(layer, 'roughness')
    if source in {'NOISE', 'VORONOI'}:
        col.prop(layer, 'lacunarity')
    if source == 'NOISE':
        if layer.fractal in {'RIDGED_MULTIFRACTAL', 'HYBRID_MULTIFRACTAL', 'HETERO_TERRAIN'}:
            col.prop(layer, 'fractal_offset')
        if layer.fractal in {'RIDGED_MULTIFRACTAL', 'HYBRID_MULTIFRACTAL'}:
            col.prop(layer, 'gain')
        col.prop(layer, 'distortion')


def _transform(col, settings):
    for key in ('offset_x', 'offset_y', 'rotation', 'scale_x', 'scale_y'):
        col.prop(settings, key)


def _draw_layer(body, layer, stack, mod):
    col = body.column(align=True)
    col.prop(layer, 'source')
    procedural = layer.source in core.MODES
    if procedural:
        col.prop(layer, 'height_mode')
    if procedural and layer.height_mode == 'SCALED':
        col.prop(layer, 'height_multiplier')
        col.prop(layer, 'height_offset')
        box = body.box().column(align=True)
        if stack.auto_height:
            span = extent.span(mod)
            box.prop(stack, 'auto_height', text=f'Auto Height  •  {span * .2:g} m')
        else:
            box.prop(stack, 'auto_height')
            box.prop(stack, 'global_height')
    else:
        label = 'Height Multiplier' if procedural else 'Level' if layer.source == 'FLAT' else 'Height'
        col.prop(layer, 'height', text=label)
        if procedural:
            col.prop(layer, 'midlevel')
        col.prop(layer, 'bias')
    if layer.source == 'FLAT':
        return
    if layer.source == 'IMAGE':
        _draw_image(body, layer, 'elevation')
        body.prop(layer, 'midlevel')
        body.prop(layer, 'flip_y')
    else:
        warped = procedural and layer.use_warp
        if procedural:
            body.prop(layer, 'use_warp')
        if warped:
            body.prop(layer, 'warp_size')
            body.label(text='Main Texture', icon=ICONS[layer.source])
        _texture_controls(body.column(align=True), layer, warped)
    head, transform = body.panel('tsg_relief_transform', default_closed=True)
    head.label(text='Transform', icon='ORIENTATION_LOCAL')
    if transform:
        _transform(transform.column(align=True), layer)
    if procedural and layer.use_warp:
        for axis, title, sub in [('x', 'SubNoise 1 • X', layer.warp_x), ('y', 'SubNoise 2 • Y', layer.warp_y)]:
            head, panel = body.panel('tsg_subnoise_' + axis, default_closed=True)
            head.label(text=title, icon=ICONS[sub.source])
            if panel:
                col = panel.column(align=True)
                col.prop(sub, 'source')
                _texture_controls(col, sub)
                _transform(panel.column(align=True), sub)


def _modifiers(body, layer):
    for toggle, props in (
        ('remap', ('from_min', 'from_max', 'to_min', 'to_max')),
        ('curve', ('power', 'curve_range')),
        ('terrace', ('step_height', 'step_softness')),
        ('blur', ('iterations',)),
        ('flatten', ('flat_level', 'flat_x', 'flat_y', 'flat_radius', 'flat_fade')),
        ('inflate', ('distance',)),
    ):
        body.prop(layer, toggle)
        if getattr(layer, toggle):
            col = body.box().column(align=True)
            if toggle == 'remap' and layer.from_min == layer.from_max:
                col.label(text='Choose two different input heights.', icon='ERROR')
            for key in props:
                col.prop(layer, key)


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
    body.prop(stack, 'tab', expand=True)
    body.prop(layer, 'opacity', slider=True)
    if stack.tab == 'LAYER':
        _draw_layer(body, layer, stack, mod)
    elif stack.tab == 'BLEND':
        col = body.column(align=True)
        col.prop(layer, 'blend')
        col.prop(layer, 'mix_factor', slider=True)
        if layer.blend in {'SMOOTH_MIN', 'SMOOTH_MAX'}:
            col.prop(layer, 'rounding')
    else:
        _modifiers(body, layer)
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
    if stack.tab == 'BLEND':
        head, masks = body.panel('tsg_relief_masks', default_closed=False)
        head.label(text='Layer Masks', icon='MOD_MASK')
        if masks:
            _mask_controls(masks, layer, obj)
    else:
        body.prop_enum(stack, 'tab', 'BLEND', text='Blending & Layer Masks', icon='MOD_MASK')


CLASSES = (TSG_PG_subnoise, TSG_PG_relief_layer, TSG_PG_relief_stack, TSG_OT_relief, TSG_MT_relief_add, TSG_UL_relief)
