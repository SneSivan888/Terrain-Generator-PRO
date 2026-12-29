# SPDX-License-Identifier: GPL-3.0-or-later
"""Live vertex weights for individual Custom Materials previews."""
import bpy

from . import custom_materials as cm, operators, terrain_layers

KEY = 'tsg_material_scatter'
PREFIX = 'GeoScatter_Mat_'
TITLES = {'rock': 'Rock', 'beach': 'Beach', 'low': 'Lowlands', 'lowground': 'LowGround',
          'high': 'Highlands', 'global': 'Global'}


def _build(tree, zone):
    """Sample the material's inputs at displaced vertices, before joining water."""
    for direction in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    link = tree.links.new

    def node(kind, role):
        return cm._node(tree, kind, role, label=role.replace('_', ' ').title())

    def attribute(role, name, kind='FLOAT'):
        n = node('GeometryNodeInputNamedAttribute', role)
        n.data_type = kind
        n.inputs['Name'].default_value = name
        return n.outputs['Attribute']

    source = node('NodeGroupInput', 'surface')
    result = node('NodeGroupOutput', 'output')
    position = node('GeometryNodeInputPosition', 'position').outputs[0]
    normal = node('GeometryNodeInputNormal', 'normal')
    split = node('ShaderNodeSeparateXYZ', 'direction')
    link(normal.outputs[0], split.inputs[0])
    absolute = cm._math(tree, 'ABSOLUTE', 'slope_abs', -1, split.outputs['Z'])
    clamp = cm._math(tree, 'MINIMUM', 'slope_clamp', -1, absolute.outputs[0], 1.)
    angle = cm._math(tree, 'ARCCOSINE', 'slope_angle', -1, clamp.outputs[0])
    cm._math(tree, 'DEGREES', 'slope_degrees', -1, angle.outputs[0])

    # Relative transforms include the terrain transform, rotation and non-uniform scale.
    center = node('GeometryNodeObjectInfo', 'center')
    center.transform_space = 'RELATIVE'
    inverse = node('FunctionNodeInvertMatrix', 'inverse')
    link(center.outputs['Transform'], inverse.inputs[0])
    local = node('FunctionNodeTransformPoint', 'relative_position')
    link(position, local.inputs['Vector'])
    link(inverse.outputs[0], local.inputs['Transform'])
    axes = node('ShaderNodeVectorMath', 'mask_axes')
    axes.operation = 'MULTIPLY'
    link(local.outputs[0], axes.inputs[0])
    distance = node('ShaderNodeVectorMath', 'mask_distance')
    distance.operation = 'LENGTH'
    link(axes.outputs[0], distance.inputs[0])

    image = node('GeometryNodeImageTexture', 'mask_image')
    image.extension = 'EXTEND'
    link(attribute('uv', 'UVMap', 'FLOAT_VECTOR'), image.inputs['Vector'])
    channels = node('FunctionNodeSeparateColor', 'mask_rgb')
    link(image.outputs['Color'], channels.inputs['Color'])
    brightness = node('ShaderNodeVectorMath', 'brightness')
    brightness.operation = 'DOT_PRODUCT'
    brightness.inputs[1].default_value = (.2126, .7152, .0722)
    link(image.outputs['Color'], brightness.inputs[0])
    attribute('mask_attribute', '')
    terrain = attribute('terrain_mask', '')
    lowground = cm.lowground_graph(tree)
    value = cm.mask_curve(tree, -1, position, terrain)
    if zone != 'global':
        region = lowground if zone == 'lowground' else attribute('region', cm.ZONE_MASK[zone])
        regional = cm._math(tree, 'MULTIPLY', 'regional_factor', -1, value, region)
        if zone == 'low':
            base = cm._math(tree, 'MULTIPLY', 'ground_factor', -1, value, 0.)
            regional = cm._math(tree, 'MAXIMUM', 'ground_preview', -1, regional.outputs[0], base.outputs[0])
        value = regional.outputs[0]
    limit = node('ShaderNodeClamp', 'weights')
    link(value, limit.inputs['Value'])
    store = node('GeometryNodeStoreNamedAttribute', 'store')
    store.data_type, store.domain = 'FLOAT', 'POINT'
    link(source.outputs[0], store.inputs['Geometry'])
    link(limit.outputs[0], store.inputs['Value'])
    link(store.outputs['Geometry'], result.inputs[0])

    # Keep the optional sources readable when inspecting the generated graph.
    nodes = cm._roles(tree, -1)
    columns = (
        ('normal', 'center', 'position', 'uv'),
        ('direction', 'inverse', 'mask_position', 'mask_noise', 'mask_image'),
        ('slope_abs', 'relative_position', 'noise_center', 'mask_rgb', 'brightness'),
        ('slope_clamp', 'mask_axes', 'noise_amount', 'mask_attribute'),
        ('slope_angle', 'mask_distance'), ('slope_degrees',),
        ('mask_primary', 'terrain_mask'), ('mask_range',), ('mask_invert',),
        ('combine_masks', 'region'), ('layer_factor',), ('regional_factor', 'ground_factor'),
        ('ground_preview',), ('weights', 'surface'), ('store',), ('output',),
    )
    for col, roles in enumerate(columns):
        y = 1600
        for role in roles:
            if role in nodes:
                nodes[role].location = (col * 230 - 3000, y)
                y -= 600 if role in {'mask_noise', 'mask_image'} else 360


def _configure(tree, settings, zone, layer, name):
    nodes = cm._roles(tree, -1)
    mode = layer.mask_mode
    nodes['store'].inputs['Name'].default_value = name
    nodes['center'].inputs['Object'].default_value = layer.center if mode == 'DISTANCE' else None
    nodes['mask_axes'].inputs[1].default_value = (1., 1., 0. if layer.planar else 1.)
    nodes['mask_image'].inputs['Image'].default_value = layer.mask_image if mode == 'IMAGE' else None
    nodes['mask_attribute'].inputs['Name'].default_value = layer.mask_name
    nodes['terrain_mask'].inputs['Name'].default_value = layer.terrain_mask
    cm.update_lowground(nodes, settings)
    terrain = nodes['lg_region'] if layer.terrain_mask == cm.LOWGROUND else nodes['terrain_mask']
    cm._connect(tree, nodes['combine_masks'].inputs[1], terrain.outputs[0])
    if mode == 'IMAGE':
        if layer.channel == 'Color':
            signal = nodes['brightness'].outputs['Value']
        elif layer.channel == 'Alpha':
            signal = nodes['mask_image'].outputs['Alpha']
        else:
            signal = nodes['mask_rgb'].outputs[layer.channel]
    else:
        signal = {'FULL': None, 'HEIGHT': nodes['mask_position'].outputs['Z'],
                  'SLOPE': nodes['slope_degrees'].outputs[0], 'NOISE': nodes['mask_noise'].outputs['Fac'],
                  'ATTRIBUTE': nodes['mask_attribute'].outputs['Attribute'],
                  'DISTANCE': nodes['mask_distance'].outputs['Value']}[mode]
    first = next((item.uid for item in settings.low_stack.layers if item.material), None)
    underlay = not settings.ground and not settings.low and first == layer.uid
    rock = next((item.uid for item in settings.rock_stack.layers
                 if item.enabled and item.material), None) if settings.fill_rock else None
    cm.configure_mask(tree, nodes, layer, settings, zone, cm.ZONE_MASK.get(zone),
                      rock, signal, underlay=underlay)


def _node(tree, uid):
    node = tree.nodes.get(KEY + uid)
    if node and node.get(KEY) == uid and node.type == 'GROUP':
        return node
    return next((n for n in tree.nodes if n.get(KEY) == uid and n.type == 'GROUP'), None)


def _refresh(node, settings, zone, layer):
    graph = node.node_tree
    if graph.users > 1 or graph.library:
        graph = node.node_tree = graph.copy()
    _configure(graph, settings, zone, layer, layer.scatter_group)


def sync(obj, uid=None):
    """Control callbacks can change the active layer and its siblings (Solo/base)."""
    settings = obj.tsg_landscape
    linked = [(zone, layer) for zone, _, layer in cm.all_layers(settings)
              if layer.scatter_group and (uid is None or uid == layer.uid)]
    if not linked or not obj.is_editable or not operators.modifier(obj):
        return
    tree = terrain_layers._private_tree(obj)
    for zone, layer in linked:
        node = _node(tree, layer.uid)
        if node:
            _refresh(node, settings, zone, layer)
    obj.update_tag()


def create(obj, zone, layer):
    if not layer.material or not layer.uid:
        raise ValueError('Choose a material for this layer first.')
    tree = terrain_layers._private_tree(obj)
    node = _node(tree, layer.uid)
    group = obj.vertex_groups.get(layer.scatter_group) if layer.scatter_group else None
    if node and group:
        _refresh(node, obj.tsg_landscape, zone, layer)
        obj.vertex_groups.active_index = group.index
        return group.name
    target = next((n for n in tree.nodes if n.type == 'SET_SHADE_SMOOTH'
                   and n.label == 'Smooth normals'), None)
    if not target or not target.inputs['Geometry'].is_linked:
        raise ValueError('The terrain surface is disconnected. Check the Smooth normals node.')
    port = target.inputs['Geometry']
    source = port.links[0].from_socket
    created = group is None
    if created:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        title = '_'.join(layer.material.name.split())
        group = obj.vertex_groups.new(name=layer.scatter_group or PREFIX + TITLES[zone] + '_' + title)
    graph = None
    added = None
    try:
        if not node:
            graph = bpy.data.node_groups.new('TSG • ' + group.name, 'GeometryNodeTree')
            _build(graph, zone)
            _configure(graph, obj.tsg_landscape, zone, layer, group.name)
            added = tree.nodes.new('GeometryNodeGroup')
            added.node_tree = graph
            added.name = KEY + layer.uid
            added[KEY] = layer.uid
            added.label = group.name
            added.location = (source.node.location.x + 260 if source.node.get(KEY) else -1100, 8900)
            tree.links.new(source, added.inputs['Geometry'])
            tree.links.new(added.outputs['Geometry'], port)
        else:
            _refresh(node, obj.tsg_landscape, zone, layer)
        layer.scatter_group = group.name
        obj.vertex_groups.active_index = group.index
        obj.update_tag()
        return group.name
    except Exception:
        if added:
            tree.nodes.remove(added)
            tree.links.new(source, port)
        if graph and not graph.users:
            bpy.data.node_groups.remove(graph)
        if created:
            obj.vertex_groups.remove(group)
        raise


def remove(obj, uid, name):
    if not name:
        return
    tree = terrain_layers._private_tree(obj)
    node = _node(tree, uid)
    if node:
        port = node.inputs['Geometry']
        if not port.is_linked and node.outputs['Geometry'].is_linked:
            raise ValueError('Reconnect the material mask input before removing it.')
        for link in list(node.outputs['Geometry'].links):
            tree.links.new(port.links[0].from_socket, link.to_socket)
        graph = node.node_tree
        tree.nodes.remove(node)
        if graph and not graph.users and not graph.library:
            bpy.data.node_groups.remove(graph)
    if name.startswith(PREFIX) and name in obj.vertex_groups and not obj.data.vertices:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.vertex_groups.remove(obj.vertex_groups[name])
    obj.update_tag()
