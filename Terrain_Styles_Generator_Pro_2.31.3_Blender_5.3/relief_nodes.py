# SPDX-License-Identifier: GPL-3.0-or-later
"""Reusable point displacement on the regular grid, upstream of thermal erosion."""
from math import pi
import bpy
from . import paint_masks

SCHEMA = 1
MASK_PREFIX = "tsg_relief_"
SOURCES = (
    ('NOISE', 'Noise', 'Add variation above and below zero'),
    ('RIDGES', 'Ridges', 'Raise a network of mountain ridges'),
    ('WAVES', 'Dunes', 'Create rolling bands with adjustable direction'),
    ('FLAT', 'Plateau', 'Use a constant elevation or offset'),
    ('IMAGE', 'Heightmap', 'Read elevation from the red channel of an image'),
)
BLENDS = (
    ('ADD', 'Add', 'Add to the current height'),
    ('SUBTRACT', 'Subtract', 'Subtract from the current height'),
    ('REPLACE', 'Replace', 'Replace the elevation within the mask'),
    ('MAX', 'Maximum', 'Only raise the surface'),
    ('MIN', 'Minimum', 'Only lower the surface'),
)
PAINT = [('NONE', 'Off', 'Ignore painted masks')] + [
    (key, key, label) for key, label in paint_masks.CHANNELS]

# Field order is also the order of the group sockets. Enum values are mapped
# to indices at the edge of the graph, never persisted as numeric positions.
INPUTS = {
    'source': 'Int', 'blend': 'Int', 'opacity': 'Float', 'height': 'Float',
    'bias': 'Float', 'scale': 'Float', 'detail': 'Float', 'roughness': 'Float',
    'seed': 'Float', 'rotation': 'Float', 'offset_x': 'Float', 'offset_y': 'Float',
    'elevation': 'Image', 'midlevel': 'Float', 'flip_y': 'Bool',
    'use_height': 'Bool', 'low': 'Float', 'high': 'Float', 'height_fade': 'Float',
    'use_slope': 'Bool', 'min_slope': 'Float', 'max_slope': 'Float', 'slope_fade': 'Float',
    'use_radius': 'Bool', 'center_x': 'Float', 'center_y': 'Float', 'radius': 'Float',
    'edge': 'Float', 'use_noise': 'Bool', 'noise_scale': 'Float', 'noise_seed': 'Float',
    'threshold': 'Float', 'noise_fade': 'Float', 'use_image': 'Bool', 'mask_image': 'Image',
    'paint': 'Int', 'invert': 'Bool',
}
ENUMS = {'source': SOURCES, 'blend': BLENDS, 'paint': PAINT}
CONTROLS = ('Size X', 'Size Y', 'Paint Guide', 'Use Painted Masks')


def build():
    for tree in bpy.data.node_groups:
        if tree.get('tsg_relief_core') == SCHEMA and not tree.library:
            return tree
    tree = bpy.data.node_groups.new('TSG • Terrain layer', 'GeometryNodeTree')
    try:
        _populate(tree)
        tree['tsg_relief_core'] = SCHEMA
        return tree
    except Exception:
        bpy.data.node_groups.remove(tree)
        raise


def _populate(tree):
    tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    for key, kind in [('Geometry', 'Geometry'), ('Size X', 'Float'), ('Size Y', 'Float'),
                      ('Paint Guide', 'Object'), ('Use Painted Masks', 'Bool'),
                      ('Mask Attribute', 'String'), ('Enabled', 'Bool'), *INPUTS.items()]:
        socket = tree.interface.new_socket(name=key, in_out='INPUT', socket_type='NodeSocket' + kind)
        if hasattr(socket, 'force_non_field') and kind in {'Int', 'Float', 'Bool'}:
            socket.force_non_field = True
    rows = {}
    link = tree.links.new

    def node(kind, label, col):
        n = tree.nodes.new(kind)
        n.label = label
        n.location = (col * 230, -rows.get(col, 0) * 370)
        rows[col] = rows.get(col, 0) + (2 if kind == 'ShaderNodeTexNoise' else 1)
        return n

    def plug(value, port):
        if isinstance(value, bpy.types.NodeSocket):
            link(value, port)
        else:
            port.default_value = value

    def calc(op, label, col, a, b=None):
        n = node('ShaderNodeMath', label, col)
        n.operation = op
        plug(a, n.inputs[0])
        if b is not None:
            plug(b, n.inputs[1])
        return n.outputs[0]

    def choose(test, yes, no, label, col, kind='FLOAT'):
        n = node('GeometryNodeSwitch', label, col)
        n.input_type = kind
        plug(test, n.inputs['Switch'])
        plug(yes, n.inputs['True'])
        plug(no, n.inputs['False'])
        return n.outputs[0]

    def select(index, values, label, col):
        n = node('GeometryNodeIndexSwitch', label, col)
        n.data_type = 'FLOAT'
        while len(n.index_switch_items) < len(values):
            n.index_switch_items.new()
        plug(index, n.inputs['Index'])
        for i, value in enumerate(values):
            plug(value, n.inputs[i + 1])
        return n.outputs[0]

    def xyz(x, y, z, label, col):
        n = node('ShaderNodeCombineXYZ', label, col)
        for i, component in enumerate((x, y, z)):
            plug(component, n.inputs[i])
        return n.outputs[0]

    def noise(coords, scale, seed, detail, roughness, label, col):
        n = node('ShaderNodeTexNoise', label, col)
        n.noise_dimensions = '4D'
        n.normalize = True
        for port, value in [('Vector', coords), ('W', seed), ('Scale', scale),
                            ('Detail', detail), ('Roughness', roughness)]:
            plug(value, n.inputs[port])
        return n.outputs['Fac']

    def ramp(x, start, end, label, col, reverse=False):
        n = node('ShaderNodeMapRange', label, col)
        n.clamp = True
        n.interpolation_type = 'SMOOTHERSTEP'
        for port, value in [('Value', x), ('From Min', start), ('From Max', end)]:
            plug(value, n.inputs[port])
        if reverse:
            n.inputs['To Min'].default_value = 1.
            n.inputs['To Max'].default_value = 0.
        return n.outputs['Result']

    def band(x, lo, hi, fade, label):
        first = calc('SUBTRACT', label + ' start', 4, lo, fade)
        last = calc('ADD', label + ' end', 4, hi, fade)
        return calc('MULTIPLY', label, 6, ramp(x, first, lo, 'Lower edge', 5),
                    ramp(x, hi, last, 'Upper edge', 5, True))

    def image_data(image, x, y, label, flip=None):
        u, v = [calc('ADD', axis + ' center', 7, .5,
                     calc('DIVIDE', axis + ' coordinate', 6, coord, g['Size ' + axis]))
                for axis, coord in (('X', x), ('Y', y))]
        if flip is not None:
            v = choose(flip, calc('SUBTRACT', 'Flip V', 8, 1., v), v, 'Image orientation', 9)
        tex = node('GeometryNodeImageTexture', label, 11)
        tex.extension, tex.interpolation = 'EXTEND', 'Linear'
        plug(image, tex.inputs['Image'])
        plug(xyz(u, v, 0., label + ' UV', 10), tex.inputs['Vector'])
        red = node('FunctionNodeSeparateColor', label + ' • red', 12)
        link(tex.outputs['Color'], red.inputs[0])
        info = node('GeometryNodeImageInfo', label + ' • pixels', 10)
        plug(image, info.inputs['Image'])
        return red.outputs[0], calc('GREATER_THAN', 'Image loaded', 11, info.outputs['Width'], 0.)

    g = node('NodeGroupInput', 'Layer controls', -3).outputs
    pos = node('GeometryNodeInputPosition', 'Incoming terrain', -2).outputs[0]
    split = node('ShaderNodeSeparateXYZ', 'Local axes', -1)
    link(pos, split.inputs[0])
    x, y, z = split.outputs[:3]
    flat = xyz(x, y, 0., 'Footprint', 0)
    source_xy = xyz(calc('SUBTRACT', 'Local X', 0, x, g['offset_x']),
                    calc('SUBTRACT', 'Local Y', 0, y, g['offset_y']), 0., 'Source origin', 1)
    rotate = node('ShaderNodeVectorRotate', 'Direction', 2)
    rotate.rotation_type, rotate.invert = 'Z_AXIS', True
    plug(source_xy, rotate.inputs['Vector'])
    plug(g['rotation'], rotate.inputs['Angle'])
    coords = rotate.outputs[0]
    axes = node('ShaderNodeSeparateXYZ', 'Rotated axes', 3)
    link(coords, axes.inputs[0])
    field = noise(coords, g['scale'], g['seed'], g['detail'], g['roughness'], 'Relief noise', 4)
    signed = calc('SUBTRACT', 'Signed noise', 6, calc('MULTIPLY', 'Full range', 5, field, 2.), 1.)
    ridge = calc('SUBTRACT', 'Ridge profile', 8, 1., calc('ABSOLUTE', 'Fold', 7, signed))
    phase = calc('MULTIPLY', 'Spacing', 5, axes.outputs['X'], g['scale'])
    phase = calc('ADD', 'Bend', 7, phase, calc('MULTIPLY', 'Drift', 6, signed, .28))
    wave = calc('SINE', 'Dunes', 9, calc('MULTIPLY', 'Cycles', 8, phase, 2 * pi))
    red, valid = image_data(g['elevation'], axes.outputs['X'], axes.outputs['Y'], 'Elevation', g['flip_y'])
    raster = calc('SUBTRACT', 'Image zero', 13, red, g['midlevel'])
    shape = select(g['source'], [signed, ridge, wave, 1., raster], 'Terrain source', 14)
    h = calc('ADD', 'Level', 16, calc('MULTIPLY', 'Amplitude', 15, shape, g['height']), g['bias'])

    # Evaluate all masks on the surface handed to this layer, before changing Z.
    normal = node('GeometryNodeInputNormal', 'Incoming normal', 0)
    nz = node('ShaderNodeSeparateXYZ', 'Normal Z', 1)
    link(normal.outputs[0], nz.inputs[0])
    slope = calc('ARCCOSINE', 'Slope in radians', 2, nz.outputs['Z'])
    dist = node('ShaderNodeVectorMath', 'Planar distance', 3)
    dist.operation = 'DISTANCE'
    link(flat, dist.inputs[0])
    link(xyz(g['center_x'], g['center_y'], 0., 'Mask center', 2), dist.inputs[1])
    edge = calc('ADD', 'Outer radius', 4, g['radius'], g['edge'])
    radius = ramp(dist.outputs['Value'], g['radius'], edge, 'Radial mask', 5, True)
    variation = noise(flat, g['noise_scale'], g['noise_seed'], 3., .55, 'Mask noise', 3)
    start = calc('SUBTRACT', 'Noise lower bound', 5, g['threshold'], g['noise_fade'])
    end = calc('ADD', 'Noise upper bound', 5, g['threshold'], g['noise_fade'])
    patch = ramp(variation, start, end, 'Noise mask', 6)
    mask_red, mask_valid = image_data(g['mask_image'], x, y, 'Mask')
    clamp = node('ShaderNodeClamp', 'Grayscale 0–1', 13)
    link(mask_red, clamp.inputs['Value'])
    channels, paint_valid = paint_masks.sample(tree, g, node, calc, with_validity=True)
    paint = select(g['paint'], [1., *channels], 'Paint channel', 10)
    weight = paint
    for i, (key, signal) in enumerate((
        ('height', band(z, g['low'], g['high'], g['height_fade'], 'Height mask')),
        ('slope', band(slope, g['min_slope'], g['max_slope'], g['slope_fade'], 'Slope mask')),
        ('radius', radius), ('noise', patch), ('image', clamp.outputs[0]),
    )):
        mask = choose(g['use_' + key], signal, 1., key.title(), 14)
        weight = calc('MULTIPLY', 'Intersect ' + key, 15 + i, weight, mask)
    weight = choose(g['invert'], calc('SUBTRACT', 'Negative', 20, 1., weight), weight, 'Invert masks', 21)
    # A missing UV sample must stay inactive even when the mask is inverted.
    painted = calc('GREATER_THAN', 'Uses paint', 19, g['paint'], 0.)
    valid_paint = choose(painted, paint_valid, 1., 'Valid painted area', 20)
    strength = calc('MULTIPLY', 'Paint coverage', 21, g['opacity'], valid_paint)
    weight = calc('MULTIPLY', 'Layer influence', 22, weight, strength)
    store = node('GeometryNodeStoreNamedAttribute', 'Effective layer mask', 23)
    store.data_type, store.domain = 'FLOAT', 'POINT'
    for key, signal in [('Geometry', g['Geometry']), ('Name', g['Mask Attribute']), ('Value', weight)]:
        plug(signal, store.inputs[key])
    read = node('GeometryNodeInputNamedAttribute', 'Stored mask', 23)
    read.data_type = 'FLOAT'
    link(g['Mask Attribute'], read.inputs['Name'])

    # Mix offsets, so a zero mask always preserves the incoming height exactly.
    delta = calc('SUBTRACT', 'Absolute level minus Z', 17, h, z)
    change = select(g['blend'], [h, calc('MULTIPLY', 'Cut', 17, h, -1.), delta,
                    calc('MAXIMUM', 'Raise only', 18, delta, 0.),
                    calc('MINIMUM', 'Lower only', 18, delta, 0.)], 'Blend mode', 19)
    lift = calc('MULTIPLY', 'Masked displacement', 24, change, read.outputs['Attribute'])
    offset = node('GeometryNodeSetPosition', 'Apply terrain layer', 26)
    link(store.outputs['Geometry'], offset.inputs['Geometry'])
    link(xyz(0., 0., lift, 'Vertical only', 25), offset.inputs['Offset'])
    image_source = calc('GREATER_THAN', 'Uses elevation image', 19, g['source'], 3.5)
    ok = choose(image_source, valid, True, 'Elevation available', 20, 'BOOLEAN')
    mask_ok = choose(g['use_image'], mask_valid, True, 'Mask available', 20, 'BOOLEAN')
    ok = choose(mask_ok, ok, False, 'Check image dependencies', 21, 'BOOLEAN')
    can_paint = choose(painted, g['Use Painted Masks'], True, 'Paint enabled', 21, 'BOOLEAN')
    ok = choose(can_paint, ok, False, 'Check paint guide', 22, 'BOOLEAN')
    active = choose(g['Enabled'], ok, False, 'Visible', 24, 'BOOLEAN')
    result = choose(active, offset.outputs[0], g['Geometry'], 'Bypass inactive layer', 27, 'GEOMETRY')
    link(result, node('NodeGroupOutput', 'Surface', 28).inputs[0])
