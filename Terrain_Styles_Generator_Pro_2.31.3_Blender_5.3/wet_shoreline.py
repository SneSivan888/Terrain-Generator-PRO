# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure shoreline distance in terrain space and shade the drying edge per pixel."""
import bpy
from . import landscape_masks

ENABLED = 'Enable Wet Shoreline'
SOCKETS = [
    (ENABLED, 'NodeSocketBool', False, None, None),
    ('Wetness', 'NodeSocketFloat', .88, 0., 1.),
    ('Wet Width', 'NodeSocketFloat', .85, .001, 1000.),
    ('Softness', 'NodeSocketFloat', .92, .01, 1.),
    ('Edge Variation', 'NodeSocketFloat', .74, 0., 1.),
    ('Patch Size', 'NodeSocketFloat', 1.1, .001, 1000.),
    ('Darkening', 'NodeSocketFloat', .69, 0., 1.),
    ('Sheen', 'NodeSocketFloat', .82, 0., 1.),
]
PROFILE = 'tsg_wet_profile'
RESPONSE = 'tsg_wet_response'
SHADER = 'tsg_wet_shoreline_shader'


def attach(tree, controls):
    """Insert a bypassable branch before shading, after all terrain deformation."""
    new, plug, calc, _, choose, section = landscape_masks.mask_tools(tree)
    section('Wet Shoreline • Waterline samples', (3400, -20800))
    shade = next(n for n in tree.nodes if n.bl_idname == 'GeometryNodeSetShadeSmooth'
                 and n.label == 'Smooth normals')
    port = shade.inputs['Geometry']
    surface = port.links[0].from_socket
    # Sample the refined surface before it carries all the scatter attributes.
    base = next(n for n in tree.nodes if n.bl_idname == 'GeometryNodeStoreNamedAttribute'
                and n.inputs['Name'].default_value == 'tsg_height').inputs['Geometry'].links[0].from_socket
    level = controls['Water Level']
    edge = new('GeometryNodeInputMeshEdgeVertices', 'Edge endpoints', 0)
    a, b = edge.outputs['Position 1'], edge.outputs['Position 2']

    def split(title, col, vector):
        node = new('ShaderNodeSeparateXYZ', title, col)
        plug(vector, node.inputs[0])
        return node.outputs

    def vector(op, title, col, *values):
        node = new('ShaderNodeVectorMath', title, col)
        node.operation = op
        for socket, value in zip(node.inputs, values):
            plug(value, socket)
        return node.outputs[0]

    za, zb = split('First endpoint', 1, a)['Z'], split('Second endpoint', 1, b)['Z']
    # Interpolate the actual intersection, not the midpoint or nearest wet vertex.
    below_a = calc('LESS_THAN', 'First end submerged', 2, za, level)
    below_b = calc('LESS_THAN', 'Second end submerged', 2, zb, level)
    crossing = calc('ABSOLUTE', 'Crosses water', 4,
                    calc('SUBTRACT', 'Change of side', 3, below_a, below_b))
    fraction = calc('DIVIDE', 'Fraction along edge', 3,
                    calc('SUBTRACT', 'Rise to water', 2, level, za),
                    calc('SUBTRACT', 'Edge rise', 2, zb, za))
    delta = vector('SUBTRACT', 'Edge direction', 3, b, a)
    hit = vector('MULTIPLY_ADD', 'Waterline intersection', 4, delta, fraction, a)
    xy = split('Waterline coordinates', 5, hit)
    for axis in 'XY':
        size = calc('MULTIPLY', 'Water size ' + axis, 4,
                    controls['Size ' + axis], controls['Water Scale ' + axis])
        inside = calc('LESS_THAN', 'Inside water ' + axis, 7,
                      calc('ABSOLUTE', 'Distance from center ' + axis, 6, xy[axis]),
                      calc('MULTIPLY', 'Water half extent ' + axis, 6, size, .5))
        crossing = calc('MULTIPLY', 'Within bounds ' + axis, 8, crossing, inside)
    points = new('GeometryNodeMeshToPoints', 'Shoreline samples', 9)
    points.mode = 'EDGES'
    plug(base, points.inputs['Mesh'])
    plug(crossing, points.inputs['Selection'])
    plug(hit, points.inputs['Position'])
    vertices = new('GeometryNodePointsToVertices', 'Waterline vertices', 10)
    plug(points.outputs[0], vertices.inputs['Points'])
    proximity = new('GeometryNodeProximity', 'Distance to the waterline', 11)
    proximity.target_element = 'POINTS'
    plug(vertices.outputs[0], proximity.inputs['Geometry'])

    # Signed distances interpolate through zero on faces spanning the shore.
    position = new('GeometryNodeInputPosition', 'Terrain position', 10)
    z = split('Land height', 11, position.outputs[0])['Z']
    below = calc('LESS_THAN', 'Under water', 12, z, level)
    distance = calc('DIVIDE', 'Distance in band widths', 12, proximity.outputs['Distance'], controls['Wet Width'])
    signed = choose('Signed shore distance', 14, below, distance,
                    calc('MULTIPLY', 'Below water', 13, distance, -1.))
    # A reduced water plane must not leave a stripe wherever dry land crosses
    # the same elevation outside the plane.
    footprint = next(n.outputs[0] for n in tree.nodes if n.label == 'Water footprint')
    strength = calc('MULTIPLY', 'Wet only with a shoreline', 12, controls['Wetness'], proximity.outputs['Is Valid'])
    strength = calc('MULTIPLY', 'Limit to water footprint', 13, strength, footprint)
    # Two vector attributes keep the shader independent of material sharing and
    # allow the material to work on a converted mesh without object drivers.
    fields = {
        PROFILE: (signed, controls['Edge Variation'], calc('DIVIDE', 'Frequency', 13, 1., controls['Patch Size'])),
        RESPONSE: (controls['Softness'], calc('MULTIPLY', 'Tint', 13, strength, controls['Darkening']),
                   calc('MULTIPLY', 'Shine', 13, strength, controls['Sheen'])),
    }
    prev = surface
    for i, (name, values) in enumerate(fields.items()):
        packed = new('ShaderNodeCombineXYZ', name, 15)
        for socket, value in zip(packed.inputs, values):
            plug(value, socket)
        store = new('GeometryNodeStoreNamedAttribute', name, 16 + i)
        store.data_type, store.domain = 'FLOAT_VECTOR', 'POINT'
        store.inputs['Name'].default_value = name
        plug(packed.outputs[0], store.inputs['Value'])
        plug(prev, store.inputs['Geometry'])
        prev = store.outputs[0]
    active = calc('MULTIPLY', 'Visible water and wet banks', 16, controls['Show Water'], controls[ENABLED])
    switch = new('GeometryNodeSwitch', 'Wet Shoreline', 18)
    switch.input_type = 'GEOMETRY'
    plug(active, switch.inputs['Switch'])
    plug(surface, switch.inputs['False'])
    plug(prev, switch.inputs['True'])
    plug(switch.outputs[0], port)


def _shader():
    """A shared, stateless PBR adjustment. Absent attributes leave both inputs intact."""
    for group in bpy.data.node_groups:
        if group.get(SHADER) and not group.library:
            return group
    tree = bpy.data.node_groups.new('TSG • Wet Shoreline', 'ShaderNodeTree')
    for direction in ('INPUT', 'OUTPUT'):
        for name, kind in (('Base Color', 'NodeSocketColor'), ('Roughness', 'NodeSocketFloat')):
            tree.interface.new_socket(name=name, in_out=direction, socket_type=kind)
    new, plug, calc, ramp, _, section = landscape_masks.mask_tools(tree)
    section('Wet Shoreline • Damp sand and surface reflections', (0, 0))

    def unpack(name):
        attr = new('ShaderNodeAttribute', name, 0)
        attr.attribute_name = name
        xyz = new('ShaderNodeSeparateXYZ', name, 1)
        plug(attr.outputs['Vector'], xyz.inputs[0])
        return xyz.outputs

    distance, variation, frequency = unpack(PROFILE)
    softness, dark, sheen = unpack(RESPONSE)
    noise = new('ShaderNodeTexNoise', 'Uneven drying edge', 2)
    plug(new('ShaderNodeTexCoord', 'Local terrain space', 1).outputs['Object'], noise.inputs['Vector'])
    plug(frequency, noise.inputs['Scale'])
    noise.inputs['Detail'].default_value = 5.
    noise.inputs['Roughness'].default_value = .64
    centered = calc('SUBTRACT', 'Center patches', 3, noise.outputs['Fac'], .5)
    warp = calc('MULTIPLY', 'Adjust variation', 4, centered, variation)
    # Vary the width rather than shifting the waterline. The bounded multiplier
    # keeps the contact strip wet and prevents distant patches.
    depth = calc('MULTIPLY', 'Patch depth', 5, warp, 2.8)
    scale = calc('MAXIMUM', 'Bound variation', 7, .5, calc('ADD', 'Even band at zero', 6, 1., depth))
    edge = calc('MULTIPLY', 'Irregular distance', 8, calc('ABSOLUTE', 'Both banks', 7, distance), scale)
    softness = calc('MAXIMUM', 'Valid fade without attributes', 7, .01, softness)
    mask = ramp('Fade to dry', 9, edge, calc('SUBTRACT', 'Full wet region', 8, 1., softness), 1., True)
    mask.node.interpolation_type = 'SMOOTHERSTEP'
    tint = calc('MULTIPLY', 'Wet tint', 10, mask, dark)
    film = calc('MULTIPLY', 'Narrow reflections', 10, mask, mask)
    gloss = calc('MULTIPLY', 'Smoother near water', 11, film, sheen)
    dry = new('NodeGroupInput', 'Original surface', 11).outputs
    mix = new('ShaderNodeMixRGB', 'Darken original albedo', 12)
    plug(tint, mix.inputs[0])
    plug(dry['Base Color'], mix.inputs[1])
    mix.inputs[2].default_value = (0., 0., 0., 1.)
    rough = calc('MULTIPLY', 'Retain texture detail', 13, dry['Roughness'],
                 calc('SUBTRACT', 'Roughness multiplier', 12, 1., gloss))
    out = new('NodeGroupOutput', 'Wet surface', 14)
    plug(mix.outputs[0], out.inputs['Base Color'])
    plug(rough, out.inputs['Roughness'])
    tree[SHADER] = True
    return tree


def prepare(tree):
    """Only call on generated materials and private copies of layer graphs."""
    count = 0
    for bsdf in list(tree.nodes):
        if bsdf.type not in {'BSDF_PRINCIPLED', 'BSDF_DIFFUSE'}:
            continue
        color = bsdf.inputs['Base Color' if bsdf.type == 'BSDF_PRINCIPLED' else 'Color']
        if color.is_linked and color.links[0].from_node.get(SHADER):
            continue
        node = tree.nodes.new('ShaderNodeGroup')
        node.node_tree = _shader()
        node[SHADER] = True
        node.parent = bsdf.parent
        node.location = (bsdf.location.x - 210, bsdf.location.y - 100)
        node.label = 'Wet Shoreline'
        for i, socket in enumerate((color, bsdf.inputs['Roughness'])):
            if socket.is_linked:
                tree.links.new(socket.links[0].from_socket, node.inputs[i])
            else:
                node.inputs[i].default_value = socket.default_value
            tree.links.new(node.outputs[i], socket)
        count += 1
    return count


def prepared_copy(source):
    """Support older scenes and external materials without changing shared graphs."""
    from . import layer_mapping
    mat = source.copy()
    copies = {}

    def visit(tree):
        count = prepare(tree)
        for node in list(tree.nodes):
            if node.type != 'GROUP' or not node.node_tree or node.get(SHADER):
                continue
            original = node.node_tree
            if original not in copies:
                child = copies[original] = original.copy()
                child.use_fake_user = False
                child.use_extra_user = False
                child['tsg_mapping_copy'] = True
                count += visit(child)
            node.node_tree = copies[original]
        return count

    try:
        if not mat.node_tree or not visit(mat.node_tree):
            raise ValueError('Wet Shoreline needs a Principled BSDF or Diffuse BSDF surface')
        # Keep the original material available after saving and reopening the file.
        mat['tsg_wet_source'] = source
        mat['tsg_wet_ready'] = True
        return mat
    except Exception:
        bpy.data.materials.remove(mat)
        layer_mapping.remove_unused_groups(copies.values())
        raise
