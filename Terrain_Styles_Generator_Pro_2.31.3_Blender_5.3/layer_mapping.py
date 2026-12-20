# SPDX-License-Identifier: GPL-3.0-or-later
"""Inject mapping at coordinate sources, before the material's own transforms."""
import bpy

SCALE_PORT = 'Landscape XY multiplier'
ANGLE_PORT = 'Landscape Z rotation'
_COORDS = {'TEX_COORD': {'Generated', 'UV', 'Object'}, 'UVMAP': {'UV'},
           'NEW_GEOMETRY': {'Position'}}


def multiply(tree, first, second, label, location):
    node = tree.nodes.new('ShaderNodeVectorMath')
    node.operation = 'MULTIPLY'
    node.label, node.location = label, location
    tree.links.new(first, node.inputs[0])
    tree.links.new(second, node.inputs[1])
    return node.outputs['Vector']


def _targets(tree):
    """Coordinates used explicitly, and 3D/image textures using implicit coordinates."""
    explicit, implicit = [], []
    for n in tree.nodes:
        for output in n.outputs:
            if output.name in _COORDS.get(n.type, ()) and output.is_linked:
                explicit.append(output)
        vector = n.inputs.get('Vector')
        if (n.bl_idname.startswith('ShaderNodeTex') and n.type not in {'TEX_ENVIRONMENT', 'TEX_IES'}
                and vector and vector.enabled and not vector.is_linked and vector.hide_value):
            implicit.append((vector, 'UV' if n.type == 'TEX_IMAGE' else 'Generated'))
    return explicit, implicit


def _rotate_tangent_maps(tree, angle, projected):
    """Turn a sampled UV normal's tangent direction along with a rotated PBR tile."""
    for normal in list(tree.nodes):
        if normal.type != 'NORMAL_MAP' or normal.space != 'TANGENT' or not normal.inputs['Color'].is_linked:
            continue
        color = normal.inputs['Color']
        sample = color.links[0].from_node
        if sample in projected or sample.type != 'TEX_IMAGE' or sample.projection != 'FLAT':
            continue
        # Limit the correction to tiles with UV origins, including the PBR importer's
        # scaling and ordinary Mapping nodes. Artist-defined vector fields keep their basis.
        coord = sample.inputs['Vector']
        if coord.is_linked:
            source = coord.links[0].from_socket
            while source.node.type in {'MAPPING', 'VECT_MATH', 'REROUTE'} and source.node.inputs[0].is_linked:
                source = source.node.inputs[0].links[0].from_socket
            if source.node.type not in {'TEX_COORD', 'UVMAP'} or source.name != 'UV':
                continue
        turn = tree.nodes.new('ShaderNodeVectorRotate')
        turn.label = 'Rotate tangent normal with UV tile'
        turn.rotation_type = 'Z_AXIS'
        turn.inputs['Center'].default_value = (.5, .5, 0.)
        turn.location = (normal.location.x - 160, normal.location.y - 200)
        tree.links.new(color.links[0].from_socket, turn.inputs['Vector'])
        tree.links.new(angle, turn.inputs['Angle'])
        tree.links.new(turn.outputs['Vector'], color)


def map_coordinates(tree, coords, scale, angle, label, location):
    rotate = tree.nodes.new('ShaderNodeVectorRotate')
    rotate.rotation_type = 'Z_AXIS'
    # Inverse sampling rotates the visible pattern counter-clockwise in the XY plane.
    rotate.invert = True
    rotate.label, rotate.location = label + ' rotation', (location[0] - 180, location[1])
    tree.links.new(coords, rotate.inputs['Vector'])
    tree.links.new(angle, rotate.inputs['Angle'])
    return multiply(tree, rotate.outputs['Vector'], scale, label, location)


def map_texture_inputs(tree, scale, angle, projected=()):
    explicit, implicit = _targets(tree)
    _rotate_tangent_maps(tree, angle, projected)
    for output in explicit:
        destinations = [edge.to_socket for edge in output.links]
        node = output.node
        mapped = map_coordinates(tree, output, scale, angle, 'Landscape XY', (node.location.x + 350, node.location.y - 100))
        for dest in destinations:
            tree.links.new(mapped, dest)
    if implicit:
        coords = tree.nodes.new('ShaderNodeTexCoord')
        coords.location = (-1200, 0)
        mapped = {}
        for dest, name in implicit:
            if name not in mapped:
                mapped[name] = map_coordinates(tree, coords.outputs[name], scale, angle, 'Landscape ' + name,
                                               (-800, -240 * len(mapped)))
            tree.links.new(mapped[name], dest)


def add_mapping_port(tree: bpy.types.NodeTree, private: list, cache: dict) -> tuple[str, str]:
    """Copy coordinate-generating nested groups once. Keep source assets intact."""
    socket = tree.interface.new_socket(name=SCALE_PORT, in_out='INPUT', socket_type='NodeSocketVector')
    socket.default_value = (1., 1., 1.)
    rotation = tree.interface.new_socket(name=ANGLE_PORT, in_out='INPUT', socket_type='NodeSocketFloat')
    rotation.subtype = 'ANGLE'
    inlet = tree.nodes.new('NodeGroupInput')
    inlet.location = (-1200, 500)
    scale = next(s for s in inlet.outputs if s.identifier == socket.identifier)
    angle = next(s for s in inlet.outputs if s.identifier == rotation.identifier)
    map_texture_inputs(tree, scale, angle)
    for instance in list(tree.nodes):
        if instance.type != 'GROUP' or not instance.node_tree or instance.get('tsg_wet_shoreline_shader'):
            continue
        source = instance.node_tree
        if source not in cache:
            edited = source.copy()
            edited.name = 'TSG mapped • ' + source.name
            edited.use_fake_user = False
            edited.use_extra_user = False
            edited['tsg_mapping_copy'] = True
            private.append(edited)
            ports = add_mapping_port(edited, private, cache)
            cache[source] = (edited, ports)
        edited, ports = cache[source]
        instance.node_tree = edited
        for field, port in zip((scale, angle), ports):
            tree.links.new(field, next(s for s in instance.inputs if s.identifier == port))
    return socket.identifier, rotation.identifier


def remove_unused_groups(groups) -> None:
    """Release only private groups, in dependency order, including shared children."""
    pending = set(groups)
    while pending:
        unused = {g for g in pending if not g.users}
        if not unused:
            break
        pending -= unused
        for group in unused:
            pending.update(n.node_tree for n in group.nodes if n.type == 'GROUP' and
                           n.node_tree and (n.node_tree.get('tsg_custom_layer_owned') or n.node_tree.get('tsg_mapping_copy') or n.node_tree.get('tsg_layer_snapshot')))
            bpy.data.node_groups.remove(group)
