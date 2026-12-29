# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-destructive user material layers, expressed entirely as native shaders.

Source graphs are snapshots: Apply Materials imports edited sources again.
Linked Geo-Scatter masks use the same controls on the generated terrain.
"""

import math
import json
from uuid import uuid4

import bpy
from . import landscape_masks as masks, layer_mapping, triplanar

LOWGROUND = 'tsg_lowground_profile'
TERRAIN_MASKS = [
    (masks.SHADER[masks.LOW], 'Lowlands', ''),
    (masks.SHADER[masks.HIGH], 'Highlands', ''),
    (masks.SHADER[masks.ROCK], 'Rock', ''),
    (masks.SHADER[masks.TRANSITION], 'Beach', ''),
    (masks.SHADER[masks.BED], 'Underwater bed', ''),
    (masks.ROAD_SHADER, 'Road', ''),
    ('tsg_layer_runoff', 'Runoff', ''),
    (masks.process.SCREE_SHADER, 'Scree', ''),
    (masks.paint_masks.OVERLAY, 'Painted Surface', ''),
    (LOWGROUND, 'LowGround', 'Low, gently sloping terrain'),
]
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty,
                       FloatProperty, IntProperty, PointerProperty, StringProperty)


_SCALE_INPUT = '__TSG_Custom_TextureScale'
_OWNED = 'tsg_custom_layer_owned'
_ANGLE = '__TSG_Custom_Angle'
_RELIEF_INPUTS = (
    (_ANGLE, 'NodeSocketFloat', 0.),
    ('__TSG_Use_Source_Height', 'NodeSocketFloat', 0.),
    ('__TSG_Bump_To_Offset', 'NodeSocketFloat', 0.),
    ('__TSG_Bump_Midlevel', 'NodeSocketFloat', .5),
    ('__TSG_Custom_ReliefHeight', 'NodeSocketFloat', 0.0),
    ('__TSG_Custom_BumpStrength', 'NodeSocketFloat', 0.0),
    ('__TSG_Custom_BumpDistance', 'NodeSocketFloat', 0.1),
)


def _tag(node, role, index=-1):
    node['tsg_custom_role'] = role
    node['tsg_custom_layer_index'] = index
    return node


def _node(tree, kind, role, index=-1, label=''):
    node = tree.nodes.new(kind)
    _tag(node, role, index)
    if label:
        node.label = label
    return node


def _copy_properties(source, target, exclude=()):
    """Copy writable scalar/ID RNA, avoiding context operators and localization."""
    excluded = {'rna_type', 'type', 'parent', 'node_tree', *exclude}
    for prop in source.bl_rna.properties:
        key = prop.identifier
        if key in excluded or prop.is_readonly or prop.type == 'COLLECTION':
            continue
        value = getattr(source, key)
        if prop.type == 'POINTER' and value is not None and not isinstance(value, bpy.types.ID):
            continue
        try:
            if getattr(prop, 'is_array', False):
                value = tuple(value)
            setattr(target, key, value)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            # Display-only and version-specific RNA need not round-trip. Socket
            # topology and links are checked explicitly below.
            continue


def _copy_ramp(source, target):
    target.color_mode = source.color_mode
    target.interpolation = source.interpolation
    target.hue_interpolation = source.hue_interpolation
    while len(target.elements) > 2:
        target.elements.remove(target.elements[-1])
    for index, element in enumerate(source.elements):
        other = target.elements[index] if index < 2 else target.elements.new(element.position)
        other.position = element.position
        other.color = tuple(element.color)


def _copy_curve(source, target):
    target.initialize()
    _copy_properties(source, target)
    for a, b in zip(source.curves, target.curves):
        while len(b.points) > 2:
            b.points.remove(b.points[-2])
        for i, point in enumerate(a.points):
            other = b.points[i] if i < 2 else b.points.new(*point.location)
            other.location = point.location
            other.handle_type = point.handle_type
    target.update()


def _socket(source, destination, socket):
    """Resolve by identifier first, then index for regular material nodes."""
    index = list(source).index(socket)
    identifiers = [s for s in destination if s.identifier == socket.identifier]
    if len(identifiers) == 1:
        return identifiers[0]
    if index < len(destination):
        return destination[index]
    raise ValueError('Unsupported dynamic sockets in the source material.')


def _set_default(source, target):
    if not hasattr(source, 'default_value') or not hasattr(target, 'default_value'):
        return
    value = source.default_value
    try:
        target.default_value = tuple(value) if hasattr(value, '__len__') and not isinstance(value, str) else value
    except (TypeError, ValueError, AttributeError):
        pass


def _clone_tree(source, index, created, cache, stack, root=False, dimensions=None):
    if source.as_pointer() in stack:
        raise ValueError('The source material contains a recursive node group.')
    if source.animation_data and (source.animation_data.drivers or source.animation_data.action):
        raise ValueError('An animated shader cannot be imported safely. Use a static copy of the material.')
    if not root and source.as_pointer() in cache:
        return cache[source.as_pointer()]
    tree = bpy.data.node_groups.new('TSG Custom Layer %d · %s' % (index + 1, source.name), 'ShaderNodeTree')
    tree[_OWNED] = True
    tree['tsg_custom_layer_index'] = index
    created.append(tree)
    if not root:
        cache[source.as_pointer()] = tree
        # Copying the interface preserves original socket identifiers/order and
        # custom panels through Blender's own ID copy implementation.
        bpy.data.node_groups.remove(tree)
        created.pop()
        tree = source.copy()
        tree.use_fake_user = False
        tree.use_extra_user = False
        tree.name = 'TSG Custom Layer %d · %s' % (index + 1, source.name)
        tree[_OWNED] = True
        tree['tsg_custom_layer_index'] = index
        cache[source.as_pointer()] = tree
        created.append(tree)
        tree.nodes.clear()
    else:
        tree.interface.new_socket(name='Surface', in_out='OUTPUT', socket_type='NodeSocketShader')
        tree.interface.new_socket(name='Volume', in_out='OUTPUT', socket_type='NodeSocketShader')
        tree.interface.new_socket(name='Displacement', in_out='OUTPUT', socket_type='NodeSocketVector')
    if any(item.name == _SCALE_INPUT for item in tree.interface.items_tree):
        raise ValueError('The source material already contains an internal Terrain Styles input.')
    scale_socket = tree.interface.new_socket(name=_SCALE_INPUT, in_out='INPUT', socket_type='NodeSocketVector')
    scale_socket.default_value = (1, 1, 1)
    scale_socket.hide_value = True
    for name, kind, value in _RELIEF_INPUTS:
        if any(item.name == name for item in tree.interface.items_tree):
            raise ValueError('The source material already contains an internal Terrain Styles relief input.')
        socket = tree.interface.new_socket(name=name, in_out='INPUT', socket_type=kind)
        socket.default_value = value
        socket.hide_value = True
    node_map = {}
    local_stack = {*stack, source.as_pointer()}
    for source_node in source.nodes:
        if root and source_node.type == 'OUTPUT_MATERIAL':
            continue
        if source_node.type == 'SCRIPT':
            raise ValueError('Material layers do not support OSL Script nodes.')
        target = tree.nodes.new(source_node.bl_idname)
        _copy_properties(source_node, target)
        for key in source_node.keys():
            if key not in {'tsg_custom_edge_fade'}:
                try:
                    target[key] = source_node[key]
                except (TypeError, ValueError):
                    pass
        if source_node.type == 'GROUP' and source_node.node_tree:
            # Shoreline noise is in terrain meters, independent of layer tiling.
            if source_node.get('tsg_wet_shoreline_shader'):
                target.node_tree = source_node.node_tree
            else:
                target.node_tree = _clone_tree(source_node.node_tree, index, created, cache, local_stack, dimensions=dimensions)
        for name in ('texture_mapping', 'color_mapping', 'image_user'):
            if hasattr(source_node, name) and hasattr(target, name):
                _copy_properties(getattr(source_node, name), getattr(target, name))
        if hasattr(source_node, 'color_mapping') and hasattr(source_node.color_mapping, 'color_ramp'):
            _copy_ramp(source_node.color_mapping.color_ramp, target.color_mapping.color_ramp)
        if hasattr(source_node, 'color_ramp'):
            _copy_ramp(source_node.color_ramp, target.color_ramp)
        if hasattr(source_node, 'mapping') and isinstance(source_node.mapping, bpy.types.CurveMapping):
            _copy_curve(source_node.mapping, target.mapping)
        for src, dst in ((source_node.inputs, target.inputs), (source_node.outputs, target.outputs)):
            for socket in src:
                _set_default(socket, _socket(src, dst, socket))
        node_map[source_node] = target
    for src, dst in node_map.items():
        if src.parent in node_map:
            dst.parent = node_map[src.parent]
            dst.location = src.location
    for link in source.links:
        if link.from_node in node_map and link.to_node in node_map:
            a, b = node_map[link.from_node], node_map[link.to_node]
            tree.links.new(_socket(link.from_node.outputs, a.outputs, link.from_socket),
                           _socket(link.to_node.inputs, b.inputs, link.to_socket))
    input_node = next((node for node in tree.nodes if node.type == 'GROUP_INPUT'), None)
    if input_node is None:
        input_node = tree.nodes.new('NodeGroupInput')
        input_node.location = (-1200, 0)
    scale_output = next(socket for socket in input_node.outputs if socket.identifier == scale_socket.identifier)
    bump_height = input_node.outputs['__TSG_Custom_ReliefHeight']
    if root:
        engine = 'CYCLES' if bpy.context.scene.render.engine == 'CYCLES' else 'EEVEE'
        output = source.get_output_node(engine)
        if not output:
            raise ValueError('The material has no active Material Output for the current renderer.')
        kind, signal = source_height(source, output)
        if kind == 'CUSTOM':
            tree['tsg_dynamic_offset'] = True
        if kind == 'DISPLACEMENT':
            disp = output.inputs['Displacement'].links[0].from_node
            while disp.type == 'REROUTE':
                disp = disp.inputs[0].links[0].from_node
            if disp.inputs['Scale'].is_linked or disp.inputs['Midlevel'].is_linked:
                tree['tsg_dynamic_offset'] = True
            elif signal:
                # The nominal 0..1 height range is independent of projection.
                # A constant, untextured offset has no height variation.
                tree['tsg_height_span'] = abs(disp.inputs['Scale'].default_value)
        if signal:
            tree['tsg_height_kind'] = kind
            height = _socket(signal.node.outputs, node_map[signal.node].outputs, signal)
            if kind == 'DISPLACEMENT':
                choose = _node(tree, 'ShaderNodeMix', 'source_bump_height', index)
                choose.data_type = 'FLOAT'
                choose.location = (-850, -650)
                tree.links.new(input_node.outputs['__TSG_Use_Source_Height'], choose.inputs[0])
                tree.links.new(bump_height, choose.inputs[2])
                tree.links.new(height, choose.inputs[3])
                bump_height = choose.outputs[0]
    for node in list(tree.nodes):
        if node.type == 'GROUP' and node.node_tree and node.node_tree.get(_OWNED):
            tree.links.new(scale_output, node.inputs[_SCALE_INPUT])
            for name, _kind, _value in _RELIEF_INPUTS:
                port = bump_height if name == '__TSG_Custom_ReliefHeight' else input_node.outputs[name]
                tree.links.new(port, node.inputs[name])
    tiles = triplanar.candidates(tree) if dimensions else []
    layer_mapping.map_texture_inputs(tree, scale_output, input_node.outputs[_ANGLE], {img for img, _ in tiles})
    _add_bump_normals(tree, index, input_node, bump_height)
    if root:
        group_output = tree.nodes.new('NodeGroupOutput')
        group_output.location = (1100, 0)
        for name in ('Surface', 'Volume', 'Displacement'):
            socket = output.inputs.get(name)
            if socket and socket.is_linked:
                link = socket.links[0]
                # The compositing edge fade is applied only once, outside the
                # complete stack. Do not copy its effect from a source material.
                while link.from_node.get('tsg_custom_edge_fade') and link.from_node.inputs.get('Surface') and link.from_node.inputs['Surface'].is_linked:
                    link = link.from_node.inputs['Surface'].links[0]
                origin = node_map[link.from_node]
                tree.links.new(_socket(link.from_node.outputs, origin.outputs, link.from_socket), group_output.inputs[name])
        if kind == 'BUMP' and signal:
            generated = _node(tree, 'ShaderNodeDisplacement', 'bump_to_offset', index)
            generated.space = 'OBJECT'
            generated.location = (800, -500)
            tree.links.new(height, generated.inputs['Height'])
            tree.links.new(input_node.outputs['__TSG_Bump_To_Offset'], generated.inputs['Scale'])
            tree.links.new(input_node.outputs['__TSG_Bump_Midlevel'], generated.inputs['Midlevel'])
            tree.links.new(generated.outputs[0], group_output.inputs['Displacement'])
        if not output.inputs['Surface'].is_linked and not output.inputs['Volume'].is_linked:
            raise ValueError('The material has no Surface or Volume shader connected.')
    if tiles:
        planes = triplanar.Planes(tree, scale_output, input_node.outputs[_ANGLE], dimensions)
        for image, chain in tiles:
            planes.project(image, chain, _copy_properties)
    return tree


def source_height(nt, out):
    # Reuse the same mapped scalar, including the artist's color ramps and math.
    # A normal map alone contains directions, not an absolute height.
    if not nt or not out:
        return None, None
    def incoming(port):
        visited = set()
        while port and port.is_linked:
            link = port.links[0]
            node = link.from_node
            if node.type != 'REROUTE':
                return link.from_socket
            if node in visited:
                break
            visited.add(node)
            port = node.inputs[0]
        return None
    disp = incoming(out.inputs.get('Displacement'))
    if disp:
        if disp.node.type == 'DISPLACEMENT':
            return 'DISPLACEMENT', incoming(disp.node.inputs.get('Height'))
        return 'CUSTOM', None
    shader = incoming(out.inputs.get('Surface'))
    normal = incoming(shader.node.inputs.get('Normal')) if shader else None
    if normal and normal.node.type == 'BUMP':
        return 'BUMP', incoming(normal.node.inputs.get('Height'))
    return None, None


def _add_bump_normals(tree, index, inputs, bump_height):
    """Append relief to copied BSDF normals without replacing existing bump."""
    for shader in list(tree.nodes):
        normal = shader.inputs.get('Normal')
        if normal is None or not (shader.type.startswith('BSDF_') or shader.type == 'SUBSURFACE_SCATTERING'):
            continue
        bump = _node(tree, 'ShaderNodeBump', 'relief_bump', index, 'Additional Layer Bump')
        bump.location = (shader.location.x - 210, shader.location.y - 180)
        if normal.is_linked:
            tree.links.new(normal.links[0].from_socket, bump.inputs['Normal'])
        tree.links.new(bump_height, bump.inputs['Height'])
        tree.links.new(inputs.outputs['__TSG_Custom_BumpStrength'], bump.inputs['Strength'])
        tree.links.new(inputs.outputs['__TSG_Custom_BumpDistance'], bump.inputs['Distance'])
        tree.links.new(bump.outputs['Normal'], normal)


def _relief_graph(tree, group, index, dimensions=None):
    """Native height, extra displacement and source displacement in one layer."""
    coords = _node(tree, 'ShaderNodeTexCoord', 'relief_coordinates', index)
    scale = _node(tree, 'ShaderNodeVectorMath', 'relief_texture_scale', index)
    scale.operation = 'MULTIPLY'
    rotation = _node(tree, 'ShaderNodeVectorRotate', 'height_rotation', index)
    rotation.rotation_type = 'Z_AXIS'
    rotation.invert = True
    tree.links.new(coords.outputs['Object' if dimensions else 'UV'], rotation.inputs['Vector'])
    tree.links.new(rotation.outputs['Vector'], scale.inputs[0])
    image = _node(tree, 'ShaderNodeTexImage', 'relief_height_image', index, 'Layer Heightmap')
    image.interpolation = 'Cubic'
    image.extension = 'REPEAT'
    if dimensions:
        # Keep extra heightmaps in the very same frame as the surface.
        size = _node(tree, 'ShaderNodeCombineXYZ', 'plane_size', index)
        turn = _node(tree, 'ShaderNodeValue', 'plane_rotation', index)
        planes = triplanar.Planes(tree, size.outputs[0], turn.outputs[0], dimensions,
                                  origin=(-4100, -1800 - index*1600))
        tree.links.new(planes.position, rotation.inputs['Vector'])
        samples = planes.images(image, (), _copy_properties)
        for i in (1, 2):
            _tag(samples[i], 'plane_height_' + str(i), index)
        combined = planes.mix([tex.outputs['Color'] for tex in samples])
        _tag(combined.node, 'plane_height', index)
    else:
        tree.links.new(scale.outputs['Vector'], image.inputs['Vector'])
    noise = _node(tree, 'ShaderNodeTexNoise', 'relief_height_noise', index)
    tree.links.new(scale.outputs['Vector'], noise.inputs['Vector'])
    height = _node(tree, 'ShaderNodeMath', 'relief_height', index)
    height.operation = 'MULTIPLY'
    height.inputs[1].default_value = 1.0
    tree.links.new(height.outputs[0], group.inputs['__TSG_Custom_ReliefHeight'])
    extra = _node(tree, 'ShaderNodeDisplacement', 'relief_displacement', index, 'Layer Displacement')
    extra.space = 'OBJECT'
    tree.links.new(height.outputs[0], extra.inputs['Height'])
    native = _node(tree, 'ShaderNodeVectorMath', 'relief_source_displacement', index)
    native.operation = 'SCALE'
    tree.links.new(group.outputs['Displacement'], native.inputs[0])
    combined = _node(tree, 'ShaderNodeVectorMath', 'relief_total_displacement', index)
    combined.operation = 'ADD'
    tree.links.new(native.outputs['Vector'], combined.inputs[0])
    tree.links.new(extra.outputs['Displacement'], combined.inputs[1])
    if not group.node_tree.get('tsg_dynamic_offset'):
        return combined.outputs['Vector']
    # A linked scale or an arbitrary vector has no known nominal range.
    # Bound its magnitude without changing its direction.
    length = _node(tree, 'ShaderNodeVectorMath', 'relief_length', index)
    length.operation = 'LENGTH'
    tree.links.new(combined.outputs['Vector'], length.inputs[0])
    bound = _node(tree, 'ShaderNodeValue', 'relief_bound', index)
    denom = _math(tree, 'MAXIMUM', 'relief_denom', index, length.outputs['Value'], bound.outputs[0])
    ratio = _math(tree, 'DIVIDE', 'relief_ratio', index, bound.outputs[0], denom.outputs[0])
    limited = _node(tree, 'ShaderNodeVectorMath', 'relief_limited', index)
    limited.operation = 'SCALE'
    tree.links.new(combined.outputs['Vector'], limited.inputs[0])
    tree.links.new(ratio.outputs[0], limited.inputs['Scale'])
    return limited.outputs['Vector']


def _math(tree, operation, role, index, a=None, b=None):
    node = _node(tree, 'ShaderNodeMath', role, index)
    node.operation = operation
    for socket, value in ((node.inputs[0], a), (node.inputs[1], b)):
        if value is None:
            continue
        if isinstance(value, (int, float)):
            socket.default_value = value
        else:
            tree.links.new(value, socket)
    return node


def _mask_graph(tree, index, local_position):
    coords = _node(tree, 'ShaderNodeTexCoord', 'mask_coords', index)
    planar = _node(tree, 'ShaderNodeVectorMath', 'mask_axes', index)
    planar.operation = 'MULTIPLY'
    tree.links.new(coords.outputs['Object'], planar.inputs[0])
    distance = _node(tree, 'ShaderNodeVectorMath', 'mask_distance', index)
    distance.operation = 'LENGTH'
    tree.links.new(planar.outputs[0], distance.inputs[0])
    image = _node(tree, 'ShaderNodeTexImage', 'mask_image', index)
    image.extension = 'EXTEND'
    tree.links.new(coords.outputs['UV'], image.inputs['Vector'])
    channels = _node(tree, 'ShaderNodeSeparateColor', 'mask_rgb', index)
    tree.links.new(image.outputs['Color'], channels.inputs[0])
    terrain = _node(tree, 'ShaderNodeAttribute', 'terrain_mask', index)
    attr = _node(tree, 'ShaderNodeAttribute', 'mask_attribute', index)
    attr.attribute_type = 'GEOMETRY'
    return mask_curve(tree, index, local_position, terrain.outputs['Fac'])


def mask_curve(tree, index, local_position, terrain):
    """Common nodes for the shader preview and the vertex field."""
    combine = _math(tree, 'MULTIPLY', 'combine_masks', index, None, terrain)
    combine.use_clamp = True
    separate = _node(tree, 'ShaderNodeSeparateXYZ', 'mask_position', index)
    tree.links.new(local_position, separate.inputs[0])
    noise = _node(tree, 'ShaderNodeTexNoise', 'mask_noise', index)
    tree.links.new(local_position, noise.inputs['Vector'])
    centered = _math(tree, 'SUBTRACT', 'noise_center', index, noise.outputs['Fac'], .5)
    perturb = _math(tree, 'MULTIPLY', 'noise_amount', index, centered.outputs[0], 0.)
    primary = _math(tree, 'ADD', 'mask_primary', index, 1., perturb.outputs[0])
    mapping = _node(tree, 'ShaderNodeMapRange', 'mask_range', index)
    mapping.interpolation_type = 'SMOOTHSTEP'
    mapping.clamp = True
    mapping.inputs['To Min'].default_value = 0.
    mapping.inputs['To Max'].default_value = 1.
    tree.links.new(primary.outputs[0], mapping.inputs['Value'])
    invert = _math(tree, 'SUBTRACT', 'mask_invert', index, 1., mapping.outputs['Result'])
    factor = _math(tree, 'MULTIPLY', 'layer_factor', index, mapping.outputs['Result'], 1.)
    factor.use_clamp = True
    return factor.outputs[0]


# Append to preserve Blender's stored enum indices in previous scenes.
ZONES = ('low', 'high', 'rock', 'beach', 'lowground')
ZONE_MASK = {'low': masks.SHADER[masks.LOW], 'high': masks.SHADER[masks.HIGH],
             'rock': masks.SHADER[masks.ROCK], 'beach': masks.SHADER[masks.TRANSITION],
             'lowground': LOWGROUND}
ZONE_ITEMS = [(zone, zone.title(), '') for zone in ('global', *ZONES)]


def stack_for(settings, zone):
    return settings if zone == 'global' else getattr(settings, zone + '_stack')


def all_layers(settings):
    for zone in (*ZONES, 'global'):
        stack = stack_for(settings, zone)
        for slot, layer in enumerate(stack.layers):
            yield zone, slot, layer


def lowground_range(context, obj):
    # Evaluate only on request / first creation. Do not recalculate thresholds
    # every frame, or moving the camera would affect the texture transition.
    import numpy as np
    context.view_layer.update()
    mesh = obj.evaluated_get(context.evaluated_depsgraph_get()).data
    attr = mesh.attributes.get('tsg_height')
    if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT':
        return False
    values = np.empty(len(attr.data), dtype=np.float32)
    attr.data.foreach_get('value', values)
    # The optional water plane has no tsg_height data. Ignore its zero fill
    # when it is below the land or above it, including subdivided water.
    from .operators import modifier, socket, nodes_builder
    mod = modifier(obj)
    if mod and 'Show Water' in nodes_builder.input_ids(mod.node_group) and socket(mod, 'Show Water').value:
        actual = np.empty(len(values) * 3, dtype=np.float32)
        mesh.vertices.foreach_get('co', actual)
        values = values[(values != 0.) | (np.abs(actual[2::3]) < .00001)]
    values = values[np.isfinite(values)]
    if not len(values):
        return False
    floor, start, end, peak = np.percentile(values, [0, 20, 40, 100])
    span = peak - floor
    if span < .002:
        start, fade = peak, .1
    else:
        start = min(start, floor + .55 * span)
        end = min(max(end, start + .08 * span), floor + .72 * span)
        fade = max(.001, end - start)
    return float(start), float(fade)


def fit_lowground(context, obj):
    limits = lowground_range(context, obj)
    if not limits:
        return False
    obj.tsg_landscape.lowground_height, obj.tsg_landscape.lowground_fade = limits
    return True


# This boundary is shared by the region and mask picker. Sampling the stored
# pre-displacement grid avoids a feedback loop between height and relief.
def lowground_graph(tree):
    def attr(name, y):
        if tree.type == 'GEOMETRY':
            node = _node(tree, 'GeometryNodeInputNamedAttribute', 'lg_' + name, label=name)
            node.data_type = 'FLOAT'
            node.inputs['Name'].default_value = name
            node.location = (-3000, y)
            return node.outputs['Attribute']
        node = _node(tree, 'ShaderNodeAttribute', 'lg_' + name, label=name)
        node.attribute_name = name
        node.location = (-3000, y)
        return node.outputs['Fac']

    def descending(role, value, y):
        node = _node(tree, 'ShaderNodeMapRange', role, label='LowGround • ' + role)
        node.interpolation_type = 'SMOOTHERSTEP'
        node.clamp = True
        node.location = (-2700, y)
        tree.links.new(value, node.inputs['Value'])
        node.inputs['To Min'].default_value = 1.
        node.inputs['To Max'].default_value = 0.
        return node.outputs['Result']

    height = descending('lg_height', attr('tsg_height', -1200), -1200)
    slope = descending('lg_slope', attr('tsg_slope', -1500), -1500)
    zone = _math(tree, 'MULTIPLY', 'lg_profile', -1, height, slope)
    zone.location = (-2450, -1200)
    # Priority areas also remain excluded in Solo and mask preview.
    blocked = attr(masks.SHADER[masks.ROCK], -1800)
    for i, mask in enumerate((masks.outcrop.SHADER, masks.ROAD_SHADER, masks.SHADER[masks.BED],
                              masks.SHADER[masks.TRANSITION])):
        maximum = _math(tree, 'MAXIMUM', 'lg_exclude_' + str(i), -1,
                        blocked, attr(mask, -2020 - i * 220))
        maximum.location = (-2700 + i * 190, -1820 - i * 120)
        blocked = maximum.outputs[0]
    available = _math(tree, 'SUBTRACT', 'lg_available', -1, 1., blocked)
    available.location = (-1850, -1700)
    result = _math(tree, 'MULTIPLY', 'lg_region', -1, zone.outputs[0], available.outputs[0])
    result.label, result.location = 'LowGround', (-1620, -1400)
    result.use_clamp = True
    return result.outputs[0]


def update_lowground(nodes, settings):
    if 'lg_region' not in nodes:
        return
    height = nodes['lg_height']
    height.inputs['From Min'].default_value = settings.lowground_height
    height.inputs['From Max'].default_value = settings.lowground_height + settings.lowground_fade
    # tsg_slope is stored as 1 - normal.z. UI angles are in radians.
    slope = nodes['lg_slope']
    slope.inputs['From Min'].default_value = 1. - math.cos(settings.lowground_slope)
    slope.inputs['From Max'].default_value = 1. - math.cos(min(
        math.pi / 2, settings.lowground_slope + settings.lowground_slope_fade))




def prepare_masks(tree, settings):
    layers = [layer for _, _, layer in all_layers(settings) if layer.material]
    if not layers:
        return None
    seen = set()
    for layer in layers:
        if not layer.uid or layer.uid in seen:
            layer.uid = uuid4().hex
        seen.add(layer.uid)
    indices = {layer.uid: index for index, layer in enumerate(layers)}
    geometry = _node(tree, 'ShaderNodeNewGeometry', 'terrain_geometry')
    transform = _node(tree, 'ShaderNodeVectorTransform', 'local_position')
    transform.vector_type = 'POINT'
    transform.convert_from = 'WORLD'
    transform.convert_to = 'OBJECT'
    tree.links.new(geometry.outputs['Position'], transform.inputs['Vector'])
    normal = _node(tree, 'ShaderNodeVectorTransform', 'local_normal')
    normal.vector_type = 'NORMAL'
    normal.convert_from = 'WORLD'
    normal.convert_to = 'OBJECT'
    tree.links.new(geometry.outputs['Normal'], normal.inputs['Vector'])
    position, direction = transform.outputs['Vector'], normal.outputs['Vector']
    if any(_project(layer, zone) for zone, _, layer in all_layers(settings) if layer.material):
        position, direction = triplanar.surface_frame(tree, position, direction, (-3450, 1100))
    separate = _node(tree, 'ShaderNodeSeparateXYZ', 'slope_z')
    tree.links.new(direction, separate.inputs[0])
    absolute = _math(tree, 'ABSOLUTE', 'slope_abs', -1, separate.outputs['Z'])
    clamp = _math(tree, 'MINIMUM', 'slope_clamp', -1, absolute.outputs[0], 1.)
    angle = _math(tree, 'ARCCOSINE', 'slope_angle', -1, clamp.outputs[0])
    _math(tree, 'MULTIPLY', 'slope_degrees', -1, angle.outputs[0], 180. / math.pi)
    return indices, position, lowground_graph(tree)


def _blend_channels(tree, index, inputs, group, layer_displacement, factor, prefix=''):
    surface, volume, displacement = inputs
    mix = _node(tree, 'ShaderNodeMixShader', prefix + 'surface_mix', index)
    mix.location = (600 + index * 220, 100)
    tree.links.new(factor, mix.inputs[0])
    tree.links.new(surface, mix.inputs[1])
    tree.links.new(group.outputs['Surface'], mix.inputs[2])
    surface = mix.outputs[0]
    mix_volume = _node(tree, 'ShaderNodeMixShader', prefix + 'volume_mix', index)
    tree.links.new(factor, mix_volume.inputs[0])
    if volume is not None:
        tree.links.new(volume, mix_volume.inputs[1])
    tree.links.new(group.outputs['Volume'], mix_volume.inputs[2])
    volume = mix_volume.outputs[0]
    mix_disp = _node(tree, 'ShaderNodeMix', prefix + 'displacement_mix', index)
    mix_disp.data_type = 'VECTOR'
    inputs = {socket.identifier: socket for socket in mix_disp.inputs if socket.enabled}
    tree.links.new(factor, inputs['Factor_Float'])
    if displacement is not None:
        tree.links.new(displacement, inputs['A_Vector'])
    tree.links.new(layer_displacement, inputs['B_Vector'])
    displacement = next(s for s in mix_disp.outputs if s.identifier == 'Result_Vector')
    return surface, volume, displacement


def _project(layer, zone):
    return layer.projection == 'TRIPLANAR' or (layer.projection == 'AUTO' and zone == 'rock')


def _dimensions(obj):
    # The original grid spans one UV tile. Height is deliberately absent.
    from .operators import modifier, socket
    mod = modifier(obj)
    if not mod and 'tsg_mesh_span' in obj:
        return tuple(obj['tsg_mesh_span'])
    return tuple(max(.0001, socket(mod, 'Size ' + axis).value) for axis in 'XY')


def blend_stack(tree, stack, created, masks_data, inputs, region=None, fill_ground=False, zone='global'):
    underlay = None
    indices, position, lowground = masks_data
    for layer in stack.layers:
        source = layer.material
        if source is None:
            continue
        index = indices[layer.uid]
        if source.get('tsg_layered') or source.get('tsg_outcrop_surface'):
            raise ValueError('A material layer composite cannot be nested inside another layer.')
        if source.node_tree is None:
            raise ValueError('Material %s has no node shader.' % source.name)
        group = _node(tree, 'ShaderNodeGroup', 'source_shader', index, source.name)
        size = _dimensions(stack.id_data)
        group['tsg_relief_size'] = size
        dimensions = size if _project(layer, zone) else None
        group.node_tree = _clone_tree(source.node_tree, index, created, {}, set(),
                                      root=True, dimensions=dimensions)
        if dimensions:
            group['tsg_plane_size'] = dimensions
        group['layer_uid'] = layer.uid
        group.location = (250, -index * 440)
        layer_displacement = _relief_graph(tree, group, index, dimensions)
        factor = _mask_graph(tree, index, position)
        if region is not None:
            coverage = _math(tree, 'MULTIPLY', 'regional_factor', index, factor, region)
            group['region_attribute'] = LOWGROUND if region == lowground else region.node.attribute_name
            if fill_ground and underlay is None:
                # The first full soil is also the surface outside the lowland mask.
                # Share its mapped shader and displacement, including their strength.
                fill = _math(tree, 'MULTIPLY', 'ground_factor', index, factor, 0.)
                underlay = _blend_channels(tree, index, inputs, group, layer_displacement,
                                           fill.outputs[0], 'ground_')
                _math(tree, 'MAXIMUM', 'ground_preview', index, coverage.outputs[0], fill.outputs[0])
        inputs = _blend_channels(tree, index, inputs, group, layer_displacement, factor)
    return inputs, underlay


def finish_layers(obj, material, output, created, masks_data, volume):
    if not masks_data:
        return
    tree = material.node_tree
    surface = output.inputs['Surface'].links[0].from_socket
    relief = output.inputs['Displacement'].links
    displacement = relief[0].from_socket if relief else None
    (surface, volume, displacement), _ = blend_stack(
        tree, obj.tsg_landscape, created, masks_data, (surface, volume, displacement))
    preview = _node(tree, 'ShaderNodeEmission', 'mask_preview', label='Mask preview')
    switch = _node(tree, 'ShaderNodeMixShader', 'preview_switch', label='Material / Mask')
    preview.location = (output.location.x, -300)
    switch.location = output.location.copy()
    output.location.x += 240
    tree.links.new(surface, switch.inputs[1])
    tree.links.new(preview.outputs[0], switch.inputs[2])
    tree.links.new(switch.outputs[0], output.inputs['Surface'])
    if volume is not None:
        tree.links.new(volume, output.inputs['Volume'])
    if displacement is not None:
        tree.links.new(displacement, output.inputs['Displacement'])
    _update_nodes(obj, material)

def _roles(tree, index):
    return {node.get('tsg_custom_role'): node for node in tree.nodes if node.get('tsg_custom_layer_index') == index}


def _connect(tree, port, value):
    if value is None:
        for link in list(port.links):
            tree.links.remove(link)
        port.default_value = 1.
    elif not port.is_linked or port.links[0].from_socket != value:
        tree.links.new(value, port)


def configure_mask(tree, nodes, layer, settings, zone, region, rock_base, signal, *, underlay=True):
    """Match Preview Mask, including Solo, base layers and regional exclusions."""
    mode = layer.mask_mode
    noise = nodes['mask_noise']
    if zone != 'global' or layer.get('tsg_noise_4d'):
        noise.noise_dimensions = '4D'
        noise.inputs['W'].default_value = layer.noise_seed * .731
    nodes['mask_noise'].inputs['Scale'].default_value = layer.noise_scale
    nodes['mask_noise'].inputs['Detail'].default_value = layer.noise_detail
    nodes['noise_amount'].inputs[1].default_value = 0. if mode == 'FULL' else layer.noise_amount
    _connect(tree, nodes['mask_primary'].inputs[0], signal)
    mapping = nodes['mask_range']
    lower = min(layer.mask_min, layer.mask_max)
    upper = max(layer.mask_min, layer.mask_max)
    # A nonzero minimum interval avoids NaNs for equal endpoints. Falloff
    # is a radius around the chosen threshold interval in mask units.
    lower -= layer.falloff if mode in {'HEIGHT', 'SLOPE', 'NOISE'} else 0.
    upper += layer.falloff if mode in {'HEIGHT', 'SLOPE', 'NOISE'} else 0.
    mapping.inputs['From Min'].default_value = 0. if mode == 'FULL' else lower
    mapping.inputs['From Max'].default_value = 1. if mode == 'FULL' else max(lower + 1e-6, upper)
    if mode == 'DISTANCE':
        mapping.inputs['From Min'].default_value = layer.radius
        mapping.inputs['From Max'].default_value = layer.radius + max(.0001, layer.fade)
    mapping.interpolation_type = layer.easing
    inverted = (mode == 'DISTANCE') != (layer.invert and mode != 'FULL')
    mask = nodes['mask_invert'].outputs[0] if inverted else mapping.outputs['Result']
    # A regional stack already multiplies by its geometry mask at its output.
    stack = stack_for(settings, zone)
    solo = stack.solo_uid if zone != 'global' else ''
    isolated = bool(solo and solo == layer.uid)
    same_region = layer.combine == 'MULTIPLY' and layer.terrain_mask == region
    if 'ground_factor' in nodes:
        full_soil = mode == 'FULL' and (layer.combine == 'NONE' or same_region)
        nodes['ground_factor'].inputs[1].default_value = float(underlay and settings.fill_ground and (full_soil or isolated))
    if layer.combine != 'NONE' and not same_region and 'combine_masks' in nodes:
        combine = nodes['combine_masks']
        if combine.operation != layer.combine:
            combine.operation = layer.combine
        _connect(tree, combine.inputs[0], mask)
        mask = combine.outputs[0]
    ready = ((mode != 'DISTANCE' or layer.center is not None) and
             (mode != 'IMAGE' or layer.mask_image is not None))
    factor = nodes['layer_factor']
    # Fill inside the existing regional mix only, including its displacement.
    foundation = zone == 'rock' and not solo and layer.uid == rock_base
    _connect(tree, factor.inputs[0], None if isolated or foundation else mask)
    mixing = bool(layer.material) and (zone == 'global' or stack.enabled)
    if solo:
        factor.inputs[1].default_value = float(mixing and isolated)
    elif foundation:
        factor.inputs[1].default_value = float(mixing)
    else:
        factor.inputs[1].default_value = layer.strength if mixing and layer.enabled and ready else 0.


def _update_nodes(obj, material):
    settings = obj.tsg_landscape
    tree = material.node_tree
    indices, by_index = {}, {}
    for node in tree.nodes:
        role = node.get('tsg_custom_role')
        if role:
            index = node.get('tsg_custom_layer_index')
            by_index.setdefault(index, {})[role] = node
            if role == 'source_shader':
                indices[node.get('layer_uid')] = index
    if not indices:
        return
    shared = by_index[-1]
    rock_base = next((item.uid for item in settings.rock_stack.layers
                      if item.enabled and item.material and item.uid in indices), None) if settings.fill_rock else None
    update_lowground(shared, settings)
    slope = shared['slope_degrees'].outputs[0]
    switch = shared.get('preview_switch')
    if switch:
        switch.inputs[0].default_value = 0.
    for zone, slot, layer in all_layers(settings):
        if layer.uid not in indices:
            continue
        index = indices[layer.uid]
        nodes = by_index[index]
        if 'source_shader' not in nodes:
            continue
        if 'mask_coords' not in nodes and (layer.mask_mode in {'DISTANCE', 'IMAGE'} or layer.combine != 'NONE'):
            continue  # Older material graphs gain these nodes on Apply Materials.
        source = nodes['source_shader']
        # Existing Object/BOX materials already have a physical tile size.
        # Apply their layer multiplier in Z as well without remapping them.
        sz = math.sqrt(layer.scale_x * layer.scale_y) if 'tsg_plane_size' in source else 1.
        source.inputs[_SCALE_INPUT].default_value = (layer.scale_x, layer.scale_y, sz)
        if _ANGLE in source.inputs:
            source.inputs[_ANGLE].default_value = layer.rotation
            nodes['height_rotation'].inputs['Angle'].default_value = layer.rotation
        _update_relief(tree, nodes, source, layer)
        nodes['mask_attribute'].attribute_name = layer.mask_name
        mode = layer.mask_mode
        if 'mask_coords' in nodes:
            nodes['mask_coords'].object = layer.center if mode == 'DISTANCE' else None
            nodes['mask_axes'].inputs[1].default_value = (1., 1., 0. if layer.planar else 1.)
            nodes['mask_image'].image = layer.mask_image if mode == 'IMAGE' else None
            nodes['terrain_mask'].attribute_name = layer.terrain_mask
            if 'lg_region' in shared:
                socket = (shared['lg_region'].outputs[0] if layer.terrain_mask == LOWGROUND
                          else nodes['terrain_mask'].outputs['Fac'])
                _connect(tree, nodes['combine_masks'].inputs[1], socket)
        signal = None
        if mode == 'DISTANCE':
            signal = nodes['mask_distance'].outputs['Value']
        elif mode == 'IMAGE':
            output = nodes['mask_image'] if layer.channel in {'Color', 'Alpha'} else nodes['mask_rgb']
            signal = output.outputs[layer.channel]
        elif mode != 'FULL':
            signal = {'HEIGHT': nodes['mask_position'].outputs['Z'], 'SLOPE': slope,
                      'NOISE': nodes['mask_noise'].outputs['Fac'],
                      'ATTRIBUTE': nodes['mask_attribute'].outputs['Fac']}[mode]
        configure_mask(tree, nodes, layer, settings, zone, source.get('region_attribute'), rock_base, signal)
        if (switch and settings.preview_mask and settings.preview_zone == zone
                and stack_for(settings, zone).active_index == slot):
            coverage = nodes.get('ground_preview') or nodes.get('regional_factor', nodes['layer_factor'])
            tree.links.new(coverage.outputs[0], shared['mask_preview'].inputs['Color'])
            switch.inputs[0].default_value = 1.
    obj.update_tag(refresh={'DATA'})


def _relief_limit(layer, size):
    if not size or not layer.rock_relief_limit:
        return 0.
    tile = min(size[0] / layer.scale_x, size[1] / layer.scale_y)
    return tile * layer.rock_relief_limit / 100.


def _update_relief(tree, nodes, source, layer):
    """Edit only native sockets; no graph copies are made by numeric controls."""
    nodes['relief_texture_scale'].inputs[1].default_value = (layer.scale_x, layer.scale_y, 1.)
    if 'plane_size' in nodes:
        width, depth = source['tsg_plane_size']
        x, y = layer.scale_x / width, layer.scale_y / depth
        nodes['relief_texture_scale'].inputs[1].default_value = (x, y, math.sqrt(x*y))
        nodes['plane_size'].inputs[0].default_value = layer.scale_x
        nodes['plane_size'].inputs[1].default_value = layer.scale_y
        nodes['plane_size'].inputs[2].default_value = 1.
        nodes['plane_rotation'].outputs[0].default_value = layer.rotation
        for i in (1, 2):
            nodes['plane_height_' + str(i)].image = layer.height_image
    nodes['relief_height_image'].image = layer.height_image
    nodes['relief_height_noise'].inputs['Scale'].default_value = layer.height_noise_scale
    nodes['relief_height_noise'].inputs['Detail'].default_value = layer.height_noise_detail
    selected = nodes['relief_height'].inputs[0]
    for link in list(selected.links):
        tree.links.remove(link)
    valid_height = layer.height_source == 'NOISE' or (layer.height_source == 'IMAGE' and layer.height_image is not None)
    if valid_height:
        image = (next(s for s in nodes['plane_height'].outputs if s.enabled)
                 if 'plane_height' in nodes else nodes['relief_height_image'].outputs['Color'])
        output = (image if layer.height_source == 'IMAGE'
                  else nodes['relief_height_noise'].outputs['Fac'])
        tree.links.new(output, selected)
    else:
        selected.default_value = 0.0
    kind = source.node_tree.get('tsg_height_kind')
    native_height = layer.height_source == 'SOURCE' and kind == 'DISPLACEMENT'
    from_bump = kind == 'BUMP' and layer.height_source == 'SOURCE' and layer.bump_to_offset
    gain = 1. if kind == 'BUMP' else layer.source_displacement_scale
    scale = layer.displacement_scale if valid_height or from_bump else 0.
    limit = _relief_limit(layer, source.get('tsg_relief_size', source.get('tsg_plane_size')))
    if 'relief_limited' in nodes:
        nodes['relief_bound'].outputs[0].default_value = limit
        nodes['relief_limited'].mute = not limit
    elif limit:
        # Share the allowance across the source and extra height. One uniform
        # factor preserves the ratio, sign, midlevels and fine relief of both.
        span = source.node_tree.get('tsg_height_span', 0.) * gain + abs(scale)
        if span > limit:
            factor = limit / span
            if kind != 'BUMP':
                gain *= factor
            scale *= factor
    if '__TSG_Use_Source_Height' in source.inputs:
        source.inputs['__TSG_Use_Source_Height'].default_value = float(native_height)
        source.inputs['__TSG_Bump_To_Offset'].default_value = scale if from_bump else 0.
        source.inputs['__TSG_Bump_Midlevel'].default_value = layer.displacement_midlevel
    source.inputs['__TSG_Custom_BumpStrength'].default_value = (
        layer.bump_strength if (valid_height or native_height) and layer.bump_enabled else 0.)
    source.inputs['__TSG_Custom_BumpDistance'].default_value = layer.bump_distance
    extra = nodes['relief_displacement']
    extra.inputs['Scale'].default_value = scale if valid_height and layer.displacement_enabled else 0.
    extra.inputs['Midlevel'].default_value = layer.displacement_midlevel
    nodes['relief_source_displacement'].inputs['Scale'].default_value = gain if layer.displacement_enabled else 0.
    seen = set()
    def update_bump(group):
        if group.as_pointer() in seen:
            return
        seen.add(group.as_pointer())
        for node in group.nodes:
            if node.get('tsg_custom_role') == 'relief_bump':
                node.invert = layer.bump_invert
            elif node.type == 'GROUP' and node.node_tree and node.node_tree.get(_OWNED):
                update_bump(node.node_tree)
    update_bump(source.node_tree)


# A numeric edit can update sockets in place. A different source or order
# requires a new graph. Defer that work until Blender finishes editing RNA.
_pending = {}
_errors = {}


def stack_key(settings):
    return json.dumps([(zone, layer.uid, layer.material.name_full, 4, _project(layer, zone))
                       for zone, _, layer in all_layers(settings) if layer.material])


def needs_refresh(obj):
    mat = obj.active_material
    key = stack_key(obj.tsg_landscape)
    if not mat or not mat.get('tsg_layered'):
        return key != '[]'
    if key != '[]' and not mat.get('tsg_lowground_ready'):
        return True
    return mat.get('tsg_stack_key', '[]') != key or (
        key == '[]' and 'tsg_stack_key' not in mat and
        any(n.get('layer_uid') for n in mat.node_tree.nodes))


def clear_refresh(obj):
    _pending.pop(obj.session_uid, None)
    _errors.pop(obj.session_uid, None)


def _flush_refresh():
    # Keep only integer IDs between events. Undo or closing a file may
    # invalidate the objects that triggered the callback.
    jobs = dict(_pending)
    _pending.clear()
    if not jobs:
        return None
    obj = getattr(bpy.context, 'active_object', None)
    if not obj or obj.session_uid not in jobs:
        return None
    mat = obj.active_material
    if (jobs[obj.session_uid] != (mat.session_uid if mat else 0) or
            obj.mode != 'OBJECT' or not obj.is_editable or
            not bpy.ops.object.tsg_apply_layers.poll() or not needs_refresh(obj)):
        return None
    try:
        if bpy.ops.object.tsg_apply_layers('EXEC_DEFAULT', True) != {'FINISHED'}:
            raise RuntimeError('Apply Materials')
    except RuntimeError as exc:
        _errors[obj.session_uid] = str(exc)
        print('Terrain Styles:', exc)
    return None


def cancel_refresh():
    if bpy.app.timers.is_registered(_flush_refresh):
        bpy.app.timers.unregister(_flush_refresh)
    _pending.clear()
    _errors.clear()


def queue_refresh(obj):
    if not obj or obj != getattr(bpy.context, 'active_object', None) or obj.mode != 'OBJECT':
        return
    clear_refresh(obj)
    if not needs_refresh(obj):
        return
    mat = obj.active_material
    _pending[obj.session_uid] = mat.session_uid if mat else 0
    if not bpy.app.timers.is_registered(_flush_refresh):
        bpy.app.timers.register(_flush_refresh, first_interval=.18)


_restoring = set()

def _source_changed(self, context):
    if self.id_data.session_uid in _restoring:
        return
    if self.uid:
        obj = self.id_data
        for zone in ZONES:
            stack = stack_for(obj.tsg_landscape, zone)
            if stack.solo_uid == self.uid and not self.material:
                stack.solo_uid = ''
        _sync_scatter(obj)
        queue_refresh(obj)


def _sync_scatter(obj, uid=None):
    from . import material_scatter
    material_scatter.sync(obj, uid)


def _mask_updated(self, context):
    if self.id_data.session_uid in _restoring or not self.uid:
        return
    if self.scatter_group:
        _sync_scatter(self.id_data, self.uid)
    _controls_updated(self, context)


def _visibility_changed(self, context):
    if self.id_data.session_uid in _restoring:
        return
    if not self.uid:
        return
    for zone in ZONES:
        stack = stack_for(self.id_data.tsg_landscape, zone)
        if stack.solo_uid and any(item.uid == self.uid for item in stack.layers):
            stack.solo_uid = ''
            break
    else:
        _sync_scatter(self.id_data)
        _controls_updated(self, context)
    queue_refresh(self.id_data)


def _controls_updated(self, context):
    if self.id_data.session_uid in _restoring:
        return
    obj = self.id_data
    material = obj.active_material
    if isinstance(self, TSG_Custom_MaterialLayer) and not self.uid:
        return
    if not isinstance(self, TSG_Custom_MaterialLayer):
        _sync_scatter(obj)
    if material and material.get('tsg_layered') and material.get('tsg_custom_owner') == obj:
        if not any(other != obj and other.active_material == material for other in bpy.data.objects if other.type == 'MESH'):
            _update_nodes(obj, material)


def _allowed(self, material):
    return not (material.get('tsg_layered') or material.get('tsg_outcrop_surface'))


class TSG_Custom_MaterialLayer(bpy.types.PropertyGroup):
    uid: StringProperty()
    scatter_group: StringProperty(options={'HIDDEN'})
    material: PointerProperty(name='Material', type=bpy.types.Material, poll=_allowed, update=_source_changed)
    enabled: BoolProperty(name='Show Layer', default=True, update=_visibility_changed)
    strength: FloatProperty(name='Mix Strength', default=1., min=0., max=1., update=_mask_updated)
    projection: EnumProperty(name='Projection', items=(
        ('AUTO', 'Auto', 'Use triplanar mapping for Rock and the original mapping for other regions'),
        ('TRIPLANAR', 'Triplanar', 'Project tiling UV textures from three directions based on surface slope'),
        ('ORIGINAL', 'Original', 'Use the original mapping of the source material')),
        default='AUTO', update=_source_changed)
    rotation: FloatProperty(name='Rotation Z', subtype='ANGLE', update=_controls_updated)
    noise_seed: IntProperty(name='Noise Seed', default=0, min=0, max=100000, update=_mask_updated)
    scale_x: FloatProperty(name='Scale X', description='Scale texture coordinates along X. Higher values make the pattern smaller', default=1., min=.0001, soft_max=20., update=_controls_updated)
    scale_y: FloatProperty(name='Scale Y', description='Scale texture coordinates along Y. Higher values make the pattern smaller', default=1., min=.0001, soft_max=20., update=_controls_updated)
    height_source: EnumProperty(name='Relief Source', items=(
        ('SOURCE', 'Original Shader', 'Keep the source material’s original bump and displacement'),
        ('IMAGE', 'Heightmap', 'Use an image for additional bump and displacement'),
        ('NOISE', 'Procedural Noise', 'Generate procedural height without an image')),
        default='SOURCE', update=_controls_updated)
    height_image: PointerProperty(name='Layer Heightmap', type=bpy.types.Image, update=_controls_updated)
    height_noise_scale: FloatProperty(name='Relief Frequency', default=5., min=.0001, soft_max=50., update=_controls_updated)
    height_noise_detail: FloatProperty(name='Relief Detail', default=3., min=0., max=15., update=_controls_updated)
    bump_enabled: BoolProperty(name='Additional Bump', default=False, update=_controls_updated)
    bump_strength: FloatProperty(name='Bump Strength', default=.2, min=0., max=1., update=_controls_updated)
    bump_distance: FloatProperty(name='Bump Distance', default=.1, min=0., soft_max=1., update=_controls_updated)
    bump_invert: BoolProperty(name='Invert Bump', default=False, update=_controls_updated)
    bump_to_offset: BoolProperty(name='Bump Height → Displacement', default=False, update=_controls_updated,
        description='Also use the source Bump node’s Height signal to displace the surface')
    displacement_enabled: BoolProperty(name='Layer Displacement', default=True, update=_controls_updated)
    # Keep the original RNA key so saved values and animation paths survive.
    rock_relief_limit: FloatProperty(
        name='Relief Limit (%)', default=5., min=0., max=100., soft_max=20., precision=2,
        description='Displacement range as a percentage of the shorter tile dimension before the global multiplier. '
                    'For custom vectors, this limits displacement length. Set to 0 to disable the limit',
        update=_controls_updated)
    source_displacement_scale: FloatProperty(name='Original Displacement Strength', default=1., min=0., soft_max=5., update=_controls_updated)
    displacement_scale: FloatProperty(name='Displacement Scale', default=.1, soft_min=-1., soft_max=1., update=_controls_updated)
    displacement_midlevel: FloatProperty(name='Displacement Midlevel', default=.5, min=0., max=1., update=_controls_updated)
    mask_mode: EnumProperty(name='Mask', items=(('FULL', 'Entire Surface', ''), ('HEIGHT', 'Height', 'Local surface height'), ('SLOPE', 'Slope', 'Surface angle in degrees'), ('NOISE', 'Noise', 'Irregular procedural mask'), ('ATTRIBUTE', 'Attribute / Vertex Group', 'Named attribute or painted vertex group'),
        ('DISTANCE', 'Distance from Object', 'In the selected object’s coordinate space'),
        ('IMAGE', 'Image / RGBA', 'Use terrain UVs for the mask')), default='FULL', update=_mask_updated)
    center: PointerProperty(type=bpy.types.Object, name='Center', update=_mask_updated)
    planar: BoolProperty(name='Ignore Height', default=True, update=_mask_updated)
    radius: FloatProperty(name='Radius', default=1., min=0., update=_mask_updated)
    fade: FloatProperty(name='Transition Width', default=.5, min=.0001, update=_mask_updated)
    mask_image: PointerProperty(type=bpy.types.Image, name='Image', update=_mask_updated)
    channel: EnumProperty(name='Channel', items=[(name, label, '') for name, label in
        [('Color','Brightness'), ('Red','R'), ('Green','G'), ('Blue','B'), ('Alpha','A')]], update=_mask_updated)
    easing: EnumProperty(name='Transition', items=[
        ('SMOOTHSTEP', 'Smooth', ''), ('LINEAR', 'Linear', ''), ('SMOOTHERSTEP', 'Smoother', '')],
        update=_mask_updated)
    combine: EnumProperty(name='Terrain Mask', items=[
        ('NONE', 'Unrestricted', ''), ('MULTIPLY', 'Intersect', 'A × B'),
        ('SUBTRACT', 'Subtract', 'A − B'), ('MAXIMUM', 'Union', 'Maximum of A and B')],
        update=_mask_updated)
    terrain_mask: EnumProperty(name='Region', items=TERRAIN_MASKS, update=_mask_updated)
    mask_name: StringProperty(name='Mask Name', default='tsg_layer_lowlands', update=_mask_updated)
    mask_min: FloatProperty(name='From', default=0., update=_mask_updated)
    mask_max: FloatProperty(name='To', default=1., update=_mask_updated)
    falloff: FloatProperty(name='Transition Margin', description='Extend the smooth transition by this amount in mask units. Attributes use the exact From and To limits', default=.1, min=0., soft_max=2., update=_mask_updated)
    invert: BoolProperty(name='Invert Mask', default=False, update=_mask_updated)
    noise_scale: FloatProperty(name='Noise Scale', default=2., min=.0001, soft_max=20., update=_mask_updated)
    noise_detail: FloatProperty(name='Noise Detail', default=2., min=0., max=15., update=_mask_updated)
    noise_amount: FloatProperty(name='Transition Irregularity', description='Add centered noise to the mask value before smoothing the transition', default=0., min=0., soft_max=1., update=_mask_updated)


# Apply explicitly to additions, not RNA defaults: old .blend files omit
# unchanged properties and must keep their original interpretation.
def mask_defaults(layer):
    layer['tsg_noise_4d'] = True
    layer.mask_mode = 'NOISE'
    layer.mask_min, layer.mask_max = .40, .50
    layer.falloff = .15
    layer.easing = 'SMOOTHERSTEP'
    layer.invert = False
    layer.noise_amount = 1.
    layer.noise_scale = .50
    layer.noise_detail = 1.
    layer.noise_seed = 1
    layer.combine = 'NONE'


class TSG_PG_zone_stack(bpy.types.PropertyGroup):
    solo_uid: StringProperty(default='', update=_controls_updated)
    enabled: BoolProperty(name='Blend Custom Materials', default=True, update=_controls_updated)
    layers: CollectionProperty(type=TSG_Custom_MaterialLayer)
    active_index: IntProperty(default=0, min=0, update=_controls_updated)


class TSG_OT_custom_layer(bpy.types.Operator):
    bl_idname = 'object.tsg_custom_layer'
    bl_label = 'Edit custom material layers'
    bl_options = {'REGISTER', 'UNDO'}
    zone: EnumProperty(items=ZONE_ITEMS, default='global')
    index: IntProperty(default=-1, options={'SKIP_SAVE', 'HIDDEN'})
    action: EnumProperty(items=[(key, key.title(), '') for key in ('ADD', 'REMOVE', 'UP', 'DOWN', 'COPY', 'PREVIEW', 'SOLO', 'DEFAULT_MASK', 'FIT_GROUND', 'SCATTER', 'UNLINK')])

    @classmethod
    def description(cls, context, properties):
        return {
            'FIT_GROUND': 'Estimate lowland height and transition width from the current terrain',
            'DEFAULT_MASK': 'Reset noise only for the selected layer. Keep its material and relief settings',
            'ADD': 'Add a material to the list',
            'REMOVE': 'Remove the selected layer',
            'UP': 'Move the layer up',
            'DOWN': 'Move the layer down',
            'COPY': 'Duplicate the selected layer and its settings',
            'SOLO': 'Show only the selected material across the region without its internal mask. Click again to restore the blend',
            'PREVIEW': 'Toggle the selected layer’s mask preview',
            'SCATTER': 'Create or select a live Geo-Scatter vertex group for this material mask',
            'UNLINK': 'Remove the Geo-Scatter group and keep the material layer',
        }[properties.action]

    @classmethod
    def poll(cls, context):
        from .operators import has_landscape
        return has_landscape(context.active_object) and context.active_object.mode == 'OBJECT'

    def execute(self, context):
        terrain = context.active_object.tsg_landscape
        settings = stack_for(terrain, self.zone)
        layers = settings.layers
        index = settings.active_index
        if self.action == 'SCATTER' and self.index >= 0:
            index = self.index
        if self.action in {'SCATTER', 'UNLINK', 'REMOVE'}:
            if not 0 <= index < len(layers):
                return {'CANCELLED'}
            from . import material_scatter
            layer = layers[index]
            try:
                if self.action == 'SCATTER':
                    name = material_scatter.create(context.active_object, self.zone, layer)
                    if settings.active_index != index:
                        settings.active_index = index
                    self.report({'INFO'}, 'Geo-Scatter mask: ' + name)
                    return {'FINISHED'}
                material_scatter.remove(context.active_object, layer.uid, layer.scatter_group)
                layer.scatter_group = ''
                if self.action == 'UNLINK':
                    return {'FINISHED'}
            except (ValueError, RuntimeError, KeyError) as exc:
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
        if self.action == 'FIT_GROUND':
            if self.zone != 'lowground' or not fit_lowground(context, context.active_object):
                self.report({'WARNING'}, 'Terrain height data is missing. Set the height manually.')
                return {'CANCELLED'}
            return {'FINISHED'}
        if self.action == 'PREVIEW':
            from . import vegetation
            vegetation.stop_preview(context.active_object)
            enable = not (terrain.preview_mask and terrain.preview_zone == self.zone)
            terrain.preview_zone = self.zone
            terrain.preview_mask = enable
            return {'FINISHED'}
        terrain.preview_mask = False
        if self.action == 'DEFAULT_MASK':
            if not 0 <= index < len(layers):
                return {'CANCELLED'}
            mask_defaults(layers[index])
            _controls_updated(layers[index], context)
            return {'FINISHED'}
        if self.action == 'SOLO':
            if self.zone == 'global' or not 0 <= index < len(layers):
                return {'CANCELLED'}
            layer = layers[index]
            if not layer.material or not settings.enabled:
                return {'CANCELLED'}
            settings.solo_uid = '' if settings.solo_uid == layer.uid else layer.uid
            queue_refresh(context.active_object)
            return {'FINISHED'}
        if self.zone != 'global' and settings.solo_uid:
            settings.solo_uid = ''
        if self.action == 'ADD':
            if (self.zone == 'lowground' and not layers
                    and not terrain.is_property_set('lowground_height')
                    and not terrain.is_property_set('lowground_fade')):
                fit_lowground(context, context.active_object)
            layer = layers.add()
            mask_defaults(layer)
            if (self.zone == 'global' or len(layers) > 1 or getattr(terrain, self.zone, None)
                    or (self.zone == 'rock' and terrain.rock_b)):
                layer.strength = .5
            layer.uid = uuid4().hex
            settings.active_index = len(layers) - 1
        elif not 0 <= index < len(layers):
            return {'CANCELLED'}
        elif self.action == 'COPY':
            source = layers[index]
            values = {key: getattr(source, key) for key in TSG_Custom_MaterialLayer.__annotations__
                      if key not in {'uid', 'scatter_group'}}
            uses_seed = source.get('tsg_noise_4d', False)
            layer = layers.add()
            layer['tsg_noise_4d'] = uses_seed
            for key, value in values.items():
                setattr(layer, key, value)
            layer.uid = uuid4().hex
            layers.move(len(layers) - 1, index + 1)
            settings.active_index = index + 1
        elif self.action == 'REMOVE':
            layers.remove(index)
            settings.active_index = max(0, min(index, len(layers) - 1))
        else:
            end = index + (-1 if self.action == 'UP' else 1)
            if not 0 <= end < len(layers):
                return {'CANCELLED'}
            layers.move(index, end)
            settings.active_index = end
        if self.action != 'ADD':
            queue_refresh(context.active_object)
        return {'FINISHED'}


class TSG_UL_custom_material_layers(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        if getattr(data, 'solo_uid', '') == item.uid and item.uid:
            row.label(text='', icon='SOLO_ON')
        row.prop(item, 'enabled', text='')
        row.label(text=item.material.name if item.material else 'Select a material', icon='MATERIAL')
        if item.material:
            op = row.operator('object.tsg_custom_layer', icon='GROUP_VERTEX', text='',
                              depress=bool(item.scatter_group))
            op.action, op.zone, op.index = 'SCATTER', self.list_id, index


def draw_material_layers(body, obj, zone):
    terrain = obj.tsg_landscape
    settings = stack_for(terrain, zone)
    body.enabled = obj.mode == 'OBJECT' and obj.is_editable
    if zone != 'global':
        body.prop(settings, 'enabled')
        mat = obj.active_material
        if mat and mat.get('tsg_layered'):
            body.prop(mat, 'displacement_method', text='Cycles Surface Mode')
        else:
            body.prop(terrain, 'surface_method', text='Cycles Surface Mode')
    if needs_refresh(obj):
        if obj.session_uid in _pending:
            body.label(text='Updating materials…', icon='TIME')
        else:
            warning = body.column()
            warning.alert = True
            warning.label(text='Click Apply Materials to apply pending changes', icon='ERROR')
            if obj.session_uid in _errors:
                warning.label(text=_errors[obj.session_uid][:90])
            warning.operator('object.tsg_apply_layers', icon='FILE_REFRESH')
    row = body.row()
    row.template_list('TSG_UL_custom_material_layers', zone, settings, 'layers', settings, 'active_index', rows=3)
    buttons = row.column(align=True)
    for action, icon in [('ADD', 'ADD'), ('REMOVE', 'REMOVE'), ('UP', 'TRIA_UP'), ('DOWN', 'TRIA_DOWN')]:
        button = buttons.row(align=True)
        button.enabled = (action == 'ADD' or bool(settings.layers) and
                          (action == 'REMOVE' or action == 'UP' and settings.active_index > 0 or
                           action == 'DOWN' and settings.active_index < len(settings.layers) - 1))
        op = button.operator('object.tsg_custom_layer', text='', icon=icon)
        op.action, op.zone = action, zone
    if settings.layers:
        body.label(text='Later layers cover earlier layers.', icon='INFO')
        layer = settings.layers[min(settings.active_index, len(settings.layers) - 1)]
        box = body.box()
        row = box.row(align=True)
        row.prop(layer, 'material')
        if zone != 'global':
            importer = row.operator('object.tsg_import_layer_maps', text='', icon='FILE_FOLDER')
            importer.layer, importer.target_uid = zone, layer.uid
        op = row.operator('object.tsg_custom_layer', text='', icon='DUPLICATE')
        op.action, op.zone = 'COPY', zone
        if zone != 'global':
            solo = settings.solo_uid
            isolated = bool(solo and solo == layer.uid)
            row = box.row(align=True)
            row.enabled = bool(layer.material and settings.enabled)
            op = row.operator('object.tsg_custom_layer', text='Exit Solo' if isolated else 'Solo',
                              icon='SOLO_ON' if isolated else 'SOLO_OFF', depress=isolated)
            op.action, op.zone = 'SOLO', zone
            if solo:
                selected = next((x.material for x in settings.layers if x.uid == solo), None)
                if selected:
                    box.label(text='Solo • ' + selected.name, icon='SOLO_ON')
            elif layer.material and layer.enabled:
                region = ZONE_MASK[zone]
                for i, other in enumerate(settings.layers):
                    if (i > settings.active_index and other.enabled and other.material
                            and other.mask_mode == 'FULL' and other.strength == 1.
                            and (other.combine == 'NONE' or
                                 (other.combine == 'MULTIPLY' and other.terrain_mask == region))):
                        box.label(text='Covered by layer ' + str(i + 1) + ' • ' + other.material.name, icon='INFO')
                        break
        box.prop(layer, 'strength', slider=True)
        automatic = 'Triplanar' if zone == 'rock' else 'Original'
        box.prop(layer, 'projection', text='Projection' if layer.projection != 'AUTO'
                 else 'Projection • ' + automatic)
        row = box.row(align=True)
        row.prop(layer, 'scale_x')
        row.prop(layer, 'scale_y')
        box.prop(layer, 'rotation')
        relief = box.box()
        relief.label(text='Displacement a Bump')
        relief.prop(layer, 'height_source')
        if layer.height_source == 'IMAGE':
            relief.prop(layer, 'height_image')
            if layer.height_image is None:
                relief.label(text='Select or generate a heightmap.', icon='INFO')
            elif layer.height_image.colorspace_settings.name != 'Non-Color':
                relief.label(text='Use Non-Color for height data.', icon='INFO')
        elif layer.height_source == 'NOISE':
            relief.prop(layer, 'height_noise_scale')
            relief.prop(layer, 'height_noise_detail')
        nt = layer.material.node_tree if layer.material else None
        engine = 'CYCLES' if bpy.context.scene.render.engine == 'CYCLES' else 'EEVEE'
        kind, height = source_height(nt, nt.get_output_node(engine) if nt else None)
        native_bump = kind == 'BUMP' and height is not None
        if layer.height_source == 'SOURCE' and layer.material:
            if kind == 'DISPLACEMENT' and height:
                relief.label(text='Height from Source Displacement', icon='CHECKMARK')
            elif native_bump:
                relief.prop(layer, 'bump_to_offset')
            elif kind is None:
                relief.label(text='No height data. Choose a map or noise.', icon='INFO')
        if layer.height_source != 'SOURCE' or (kind == 'DISPLACEMENT' and height):
            relief.prop(layer, 'bump_enabled')
            if layer.bump_enabled:
                relief.prop(layer, 'bump_strength', slider=True)
                relief.prop(layer, 'bump_distance')
                relief.prop(layer, 'bump_invert')
        relief.prop(layer, 'displacement_enabled')
        if layer.displacement_enabled:
            if kind in {'DISPLACEMENT', 'CUSTOM'}:
                relief.prop(layer, 'source_displacement_scale')
            if layer.height_source != 'SOURCE' or (native_bump and layer.bump_to_offset):
                relief.prop(layer, 'displacement_scale')
                relief.prop(layer, 'displacement_midlevel')
            relief.prop(layer, 'rock_relief_limit')
            if layer.rock_relief_limit and layer.material:
                active = obj.active_material
                group = next((n for n in active.node_tree.nodes
                              if n.get('layer_uid') == layer.uid and 'tsg_relief_size' in n),
                             None) if active and active.node_tree else None
                if group and group.node_tree and (kind in {'DISPLACEMENT', 'CUSTOM'}
                        or layer.height_source != 'SOURCE' or (native_bump and layer.bump_to_offset)):
                    limit = _relief_limit(layer, group['tsg_relief_size'])
                    title = 'Layer Offset Limit' if group.node_tree.get('tsg_dynamic_offset') else 'Layer Range Limit'
                    relief.label(text=f'{title} {limit:.4g} m', icon='INFO')
        row = box.row(align=True)
        row.prop(layer, 'mask_mode')
        reset = row.operator('object.tsg_custom_layer', text='', icon='LOOP_BACK')
        reset.action, reset.zone = 'DEFAULT_MASK', zone
        if (zone == 'low' and terrain.fill_ground and not terrain.ground and not terrain.low
                and layer.mask_mode != 'FULL' and layer.material
                and next((entry.uid for entry in settings.layers if entry.material), None) == layer.uid):
            box.label(text='For continuous coverage, select Entire Surface.', icon='INFO')
        mode = layer.mask_mode
        if mode == 'DISTANCE':
            box.prop(layer, 'center')
            box.prop(layer, 'planar')
            box.prop(layer, 'radius')
            box.prop(layer, 'fade')
        elif mode == 'IMAGE':
            box.template_ID(layer, 'mask_image', open='image.open')
            box.row(align=True).prop(layer, 'channel', expand=True)
        elif mode == 'ATTRIBUTE':
            box.prop(layer, 'mask_name')
        if mode != 'FULL':
            if mode != 'DISTANCE':
                row = box.row(align=True)
                row.prop(layer, 'mask_min')
                row.prop(layer, 'mask_max')
            if mode in {'HEIGHT', 'SLOPE', 'NOISE'}:
                box.prop(layer, 'falloff')
            box.prop(layer, 'easing')
            box.prop(layer, 'invert')
            box.prop(layer, 'noise_amount')
            if mode == 'NOISE' or layer.noise_amount:
                box.prop(layer, 'noise_scale')
                box.prop(layer, 'noise_detail')
                if zone != 'global' or layer.get('tsg_noise_4d'):
                    box.prop(layer, 'noise_seed')
        box.prop(layer, 'combine')
        if layer.combine != 'NONE':
            box.prop(layer, 'terrain_mask')
        if (mode == 'DISTANCE' and not layer.center) or (mode == 'IMAGE' and not layer.mask_image):
            box.label(text='Choose a mask source to display the layer.', icon='INFO')
        preview = box.row()
        active = terrain.preview_mask and terrain.preview_zone == zone
        preview.alert = active
        mat = obj.active_material
        preview.enabled = active or bool(mat and mat.node_tree and any(
            node.get('layer_uid') == layer.uid for node in mat.node_tree.nodes))
        op = preview.operator('object.tsg_custom_layer', icon='HIDE_OFF', depress=active,
                              text='End Mask Preview' if active else 'Preview Mask')
        op.action, op.zone = 'PREVIEW', zone
        name = layer.scatter_group
        row = box.row(align=True)
        button = row.row(align=True)
        button.enabled = bool(layer.material)
        op = button.operator('object.tsg_custom_layer', icon='GROUP_VERTEX', depress=bool(name),
                             text=name or 'Create Geo-Scatter Mask')
        op.action, op.zone = 'SCATTER', zone
        if name:
            op = row.operator('object.tsg_custom_layer', icon='X', text='')
            op.action, op.zone = 'UNLINK', zone
