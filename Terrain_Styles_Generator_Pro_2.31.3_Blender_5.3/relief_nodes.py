# SPDX-License-Identifier: GPL-3.0-or-later
"""Reusable point displacement on the regular grid, upstream of thermal erosion."""
from math import pi
import bpy
from . import paint_masks

SCHEMA = 3
MASK_PREFIX = "tsg_relief_"
# Append new entries to preserve Blender enum values in saved scenes.
SOURCES = (
    ('NOISE', 'Noise', 'Add variation above and below zero'),
    ('RIDGES', 'Ridges', 'Raise a network of mountain ridges'),
    ('WAVES', 'Dunes', 'Create rolling bands with adjustable direction'),
    ('FLAT', 'Plateau', 'Use a constant elevation or offset'),
    ('IMAGE', 'Heightmap', 'Read elevation from the red channel of an image'),
    ('MAGIC', 'Magic', 'Create interwoven, turbulent rock patterns'),
    ('VORONOI', 'Voronoi', 'Build cellular rock formations or carve cracks along cell edges'),
    ('WAVE', 'Wave', 'Shape directional bands or concentric rings'),
)
BLENDS = (
    ('ADD', 'Add', 'Add to the current height'),
    ('SUBTRACT', 'Subtract', 'Subtract from the current height'),
    ('REPLACE', 'Replace', 'Replace the elevation within the mask'),
    ('MAX', 'Maximum', 'Only raise the surface'),
    ('MIN', 'Minimum', 'Only lower the surface'),
    ('SMOOTH_MAX', 'Smooth Maximum', 'Raise the surface with a rounded intersection'),
    ('SMOOTH_MIN', 'Smooth Minimum', 'Lower the surface with a rounded intersection'),
    ('MULTIPLY', 'Multiply', 'Multiply incoming height by the layer value'),
    ('DIFFERENCE', 'Difference', 'Use the absolute difference between the two heights'),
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
    'lacunarity': 'Float', 'distortion': 'Float', 'fractal_offset': 'Float', 'gain': 'Float',
    'randomness': 'Float', 'smoothness': 'Float', 'exponent': 'Float',
    'magic_distortion': 'Float', 'detail_scale': 'Float', 'phase': 'Float',
    'scale_x': 'Float', 'scale_y': 'Float', 'warp_size': 'Float', 'main_scale': 'Float',
    'height_multiplier': 'Float', 'height_offset': 'Float', 'mix_factor': 'Float', 'rounding': 'Float',
    'remap': 'Bool', 'from_min': 'Float', 'from_max': 'Float', 'to_min': 'Float', 'to_max': 'Float',
    'curve': 'Bool', 'power': 'Float', 'curve_range': 'Float',
    'terrace': 'Bool', 'step_height': 'Float', 'step_softness': 'Float',
    'blur': 'Bool', 'iterations': 'Int', 'flatten': 'Bool', 'flat_level': 'Float',
    'flat_x': 'Float', 'flat_y': 'Float', 'flat_radius': 'Float', 'flat_fade': 'Float',
    'inflate': 'Bool', 'distance': 'Float',
}
ENUMS = {'source': SOURCES, 'blend': BLENDS, 'paint': PAINT}
CONTROLS = ('Size X', 'Size Y', 'Paint Guide', 'Use Painted Masks')


# Blender stores these modes on texture nodes, not on their input sockets.
# Share a graph only between layers with the same modes. Slider values remain
# on the individual group instances, including after a layer is duplicated.
MODES = {
    'NOISE': ('dimensions', 'fractal', 'normalize'),
    'MAGIC': ('depth',),
    'VORONOI': ('dimensions', 'feature', 'metric', 'normalize'),
    'WAVE': ('wave_type', 'direction', 'profile'),
}


# Keep the original socket identifiers stable when upgrading older scenes.
SUB_INPUTS = {k: INPUTS[k] for k in (
    'scale', 'detail', 'roughness', 'seed', 'rotation', 'offset_x', 'offset_y', 'scale_x', 'scale_y',
    'lacunarity', 'distortion', 'fractal_offset', 'gain', 'randomness', 'smoothness', 'exponent',
    'magic_distortion', 'detail_scale', 'phase')}
STACK_INPUTS = {'auto_height': 'Bool', 'global_height': 'Float'}


def _variant(settings):
    keys = MODES.get(settings.source, ())
    return ':'.join([settings.source if keys else 'BASE', *(str(getattr(settings, k)) for k in keys)])


def build(layer, current=None):
    variant = _variant(layer)
    if layer.source in MODES:
        variant += '/' + layer.height_mode
        if layer.use_warp:
            variant += '/' + _variant(layer.warp_x) + '/' + _variant(layer.warp_y)

    def matches(tree):
        return tree.get('tsg_relief_core') == SCHEMA and tree.get('tsg_variant') == variant

    if current and matches(current):
        return current
    for tree in bpy.data.node_groups:
        if not tree.library and matches(tree):
            return tree
    tree = bpy.data.node_groups.new('TSG • Terrain layer • ' + variant, 'GeometryNodeTree')
    try:
        _populate(tree, layer)
        tree['tsg_variant'] = variant
        tree['tsg_relief_core'] = SCHEMA
        return tree
    except Exception:
        bpy.data.node_groups.remove(tree)
        raise


def _populate(tree, layer):
    tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    controls = dict(INPUTS, **STACK_INPUTS)
    if layer.source in MODES and layer.use_warp:
        for prefix in ('x_', 'y_'):
            controls.update({prefix + key: kind for key, kind in SUB_INPUTS.items()})
    for key, kind in [('Geometry', 'Geometry'), ('Size X', 'Float'), ('Size Y', 'Float'),
                      ('Paint Guide', 'Object'), ('Use Painted Masks', 'Bool'),
                      ('Mask Attribute', 'String'), ('Enabled', 'Bool'), *controls.items()]:
        socket = tree.interface.new_socket(name=key, in_out='INPUT', socket_type='NodeSocket' + kind)
        if hasattr(socket, 'force_non_field') and kind in {'Int', 'Float', 'Bool'}:
            socket.force_non_field = True
    rows = {}
    link = tree.links.new

    def node(kind, label, col):
        n = tree.nodes.new(kind)
        n.label = label
        n.location = (col * 230, -rows.get(col, 0) * 370)
        rows[col] = rows.get(col, 0) + (2 if kind.startswith('ShaderNodeTex') else 1)
        return n

    def plug(value, port):
        if isinstance(value, bpy.types.NodeSocket):
            link(value, port)
        else:
            port.default_value = value

    def calc(op, label, col, a, b=None, c=None):
        n = node('ShaderNodeMath', label, col)
        n.operation = op
        plug(a, n.inputs[0])
        if b is not None:
            plug(b, n.inputs[1])
        if c is not None:
            plug(c, n.inputs[2])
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

    def texture(settings, ports_in, coords, scale, random_span=None):
        kind = settings.source
        tex = node('ShaderNodeTex' + kind.title(), 'Layer texture', 8)
        ports = tex.inputs
        plug(scale, ports['Scale'])
        dims = settings.dimensions if kind in {'NOISE', 'VORONOI'} else '2D'
        if kind == 'NOISE':
            tex.noise_dimensions, tex.noise_type = dims, settings.fractal
            tex.normalize = settings.normalize
        elif kind == 'VORONOI':
            tex.voronoi_dimensions, tex.feature = dims, settings.feature
            tex.distance, tex.normalize = settings.metric, settings.normalize
        elif kind == 'MAGIC':
            tex.turbulence_depth = settings.depth
        else:
            tex.wave_type, tex.wave_profile = settings.wave_type, settings.profile
            tex.bands_direction, tex.rings_direction = settings.direction, 'Z'

        if random_span is not None:
            # One random translation per texture, constant across all vertices.
            shift = node('FunctionNodeRandomValue', 'Domain seed', 5)
            shift.data_type = 'FLOAT_VECTOR'
            plug(calc('MULTIPLY', 'Negative extent', 4, random_span, -1.), shift.inputs['Min'])
            plug(xyz(random_span, random_span, random_span, 'Seed extent', 4), shift.inputs['Max'])
            # Unlinked ID implicitly uses the vertex index, producing speckles.
            plug(node('FunctionNodeInputInt', 'Constant ID', 4).outputs[0], shift.inputs['ID'])
            plug(ports_in['seed'], shift.inputs['Seed'])
            shifted = node('ShaderNodeVectorMath', 'Domain position', 7)
            shifted.operation = 'ADD'
            plug(coords, shifted.inputs[0])
            plug(shift.outputs['Value'], shifted.inputs[1])
            coords = shifted.outputs[0]
            if dims == '4D':
                plug(ports_in['seed'], ports['W'])
            if kind == 'WAVE':
                plug(ports_in['phase'], ports['Phase Offset'])
        elif kind == 'WAVE':
            # Shift phase instead of moving the center of the rings.
            phase = calc('ADD', 'Wave phase', 6, ports_in['phase'],
                         calc('MULTIPLY', 'Seed phase', 5, ports_in['seed'], 2.39996323))
            plug(phase, ports['Phase Offset'])
        elif dims == '4D':
            # Preserve the exact W coordinate used by existing Noise layers.
            plug(ports_in['seed'], ports['W'])
        else:
            # Offset in texture space so even very large landscapes get
            # distinct seeds. 3D follows the incoming relief, 2D stays flat.
            seed = node('ShaderNodeTexWhiteNoise', 'Seed offset', 3)
            seed.noise_dimensions = '1D'
            plug(ports_in['seed'], seed.inputs['W'])
            offset = node('ShaderNodeVectorMath', 'Texture offset', 4)
            offset.operation = 'SCALE'
            plug(seed.outputs['Color'], offset.inputs[0])
            plug(calc('DIVIDE', 'Offset scale', 3, 16., scale), offset.inputs['Scale'])
            shifted = node('ShaderNodeVectorMath', 'Seeded position', 5)
            shifted.operation = 'ADD'
            if dims == '3D':
                coords = xyz(axes.outputs['X'], axes.outputs['Y'], z, 'Surface position', 4)
            plug(coords, shifted.inputs[0])
            plug(offset.outputs[0], shifted.inputs[1])
            coords = shifted.outputs[0]
        if dims == '1D':
            axis = node('ShaderNodeSeparateXYZ', 'Band axis', 6)
            plug(coords, axis.inputs[0])
            plug(axis.outputs['X'], ports['W'])
        else:
            plug(coords, ports['Vector'])

        for port, key in [('Detail', 'detail'), ('Roughness', 'roughness'), ('Lacunarity', 'lacunarity'),
                          ('Offset', 'fractal_offset'), ('Gain', 'gain'), ('Randomness', 'randomness'),
                          ('Smoothness', 'smoothness'), ('Exponent', 'exponent'),
                          ('Detail Scale', 'detail_scale'), ('Detail Roughness', 'roughness'),
                          ('Distortion', 'magic_distortion' if kind == 'MAGIC' else 'distortion')]:
            if port in ports and ports[port].enabled:
                plug(ports_in[key], ports[port])
        if kind == 'VORONOI':
            return tex.outputs['Radius' if settings.feature == 'N_SPHERE_RADIUS' else 'Distance']
        return tex.outputs['Factor']

    def stretch(vector, inputs):
        n = node('ShaderNodeVectorMath', 'Axis scale', 3)
        n.operation = 'MULTIPLY'
        plug(vector, n.inputs[0])
        plug(xyz(inputs['scale_x'], inputs['scale_y'], 1., 'Axis factors', 2), n.inputs[1])
        return n.outputs[0]

    def warp_axis(settings, prefix, coords, span, size):
        inputs = {k: g[prefix + k] for k in SUB_INPUTS}
        move = node('ShaderNodeVectorMath', 'SubNoise origin', 3)
        move.operation = 'SUBTRACT'
        plug(coords, move.inputs[0])
        plug(xyz(inputs['offset_x'], inputs['offset_y'], 0., 'SubNoise offset', 2), move.inputs[1])
        turn = node('ShaderNodeVectorRotate', 'SubNoise rotation', 4)
        turn.rotation_type, turn.invert = 'Z_AXIS', True
        plug(move.outputs[0], turn.inputs['Vector'])
        plug(inputs['rotation'], turn.inputs['Angle'])
        uv = stretch(turn.outputs[0], inputs)
        frequency = calc('DIVIDE', 'SubNoise frequency', 5, inputs['scale'], size)
        signal = texture(settings, inputs, uv, frequency, span)
        return calc('SUBTRACT', 'Center ' + prefix[0].upper() + ' coordinates', 9, signal, .5)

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

    def modify_height(value, flat):
        # Apply modifiers to this layer only, before blending into the surface.
        remap = node('ShaderNodeMapRange', 'Remap heights', 16)
        remap.clamp = True
        plug(value, remap.inputs['Value'])
        for key in ('from_min', 'from_max', 'to_min', 'to_max'):
            plug(g[key], remap.inputs[key.replace('_', ' ').title()])
        value = choose(g['remap'], remap.outputs['Result'], value, 'Remap Values', 17)
        magnitude = calc('ABSOLUTE', 'Height magnitude', 17, value)
        unit = calc('DIVIDE', 'Relative height', 18, magnitude, g['curve_range'])
        curved = calc('POWER', 'Power curve', 18, unit, g['power'])
        sign = calc('SIGN', 'Height sign', 17, value)
        curved = calc('MULTIPLY', 'Signed height', 19, curved, calc('MULTIPLY', 'Extent', 18, sign, g['curve_range']))
        value = choose(g['curve'], curved, value, 'Curve', 19)

        steps = calc('DIVIDE', 'Step number', 19, value, g['step_height'])
        base = calc('FLOOR', 'Lower terrace', 20, steps)
        fraction = calc('FRACT', 'Step progress', 20, steps)
        half = calc('MULTIPLY', 'Half transition', 19, g['step_softness'], .5)
        edge = ramp(fraction, calc('SUBTRACT', 'Start', 20, .5, half),
                    calc('ADD', 'End', 20, .5, half), 'Terrace edge', 21)
        level = calc('MULTIPLY', 'Step elevation', 22, calc('ADD', 'Steps', 21, base, edge), g['step_height'])
        value = choose(g['terrace'], level, value, 'Terracing', 22)
        blur = node('GeometryNodeBlurAttribute', 'Smooth neighboring heights', 22)
        blur.data_type = 'FLOAT'
        plug(value, blur.inputs['Value'])
        plug(g['iterations'], blur.inputs['Iterations'])
        value = choose(g['blur'], blur.outputs['Value'], value, 'Blur', 23)

        dist = node('ShaderNodeVectorMath', 'Distance to flat area', 20)
        dist.operation = 'DISTANCE'
        plug(flat, dist.inputs[0])
        plug(xyz(g['flat_x'], g['flat_y'], 0., 'Flatten center', 19), dist.inputs[1])
        end = calc('ADD', 'Flatten falloff', 21, g['flat_radius'], g['flat_fade'])
        factor = ramp(dist.outputs['Value'], g['flat_radius'], end, 'Flatten weight', 22, True)
        delta = calc('SUBTRACT', 'Level difference', 23, g['flat_level'], value)
        level = calc('MULTIPLY_ADD', 'Flattened height', 24, factor, delta, value)
        return choose(g['flatten'], level, value, 'Flatten Area', 25)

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
    coords = stretch(rotate.outputs[0], g)
    axes = node('ShaderNodeSeparateXYZ', 'Rotated axes', 3)
    link(coords, axes.inputs[0])
    if layer.source in MODES:
        span = calc('MINIMUM', 'Terrain span', 3, g['Size X'], g['Size Y'])
        if layer.use_warp:
            size = calc('MULTIPLY', 'Domain size', 4, span, g['warp_size'])
            u = warp_axis(layer.warp_x, 'x_', coords, span, size)
            v = warp_axis(layer.warp_y, 'y_', coords, span, size)
            # Replace the lookup coordinates, leaving the original mask space intact.
            warped = xyz(u, v, 0., 'Warped coordinates', 10)
            field = texture(layer, g, warped, g['main_scale'], 1000.)
        else:
            field = texture(layer, g, coords, g['scale'])
        if layer.height_mode == 'SCALED':
            reference = choose(g['auto_height'], calc('MULTIPLY', 'One fifth of span', 10, span, .2),
                               g['global_height'], 'Global height', 11)
            amplitude = calc('MULTIPLY', 'Height multiplier', 12, reference, g['height_multiplier'])
            centered = calc('SUBTRACT', 'Center signal', 12, field, .5)
            h = calc('MULTIPLY_ADD', 'Offset in meters', 15, centered, amplitude, g['height_offset'])
        else:
            centered = calc('SUBTRACT', 'Texture midlevel', 9, field, g['midlevel'])
            shape = calc('MULTIPLY', 'Signed texture', 10, centered, 2.)
        ok = True
    else:
        # Keep the original shared graph and socket order for the other sources.
        field = noise(coords, g['scale'], g['seed'], g['detail'], g['roughness'], 'Relief noise', 4)
        signed = calc('SUBTRACT', 'Signed noise', 6, calc('MULTIPLY', 'Full range', 5, field, 2.), 1.)
        ridge = calc('SUBTRACT', 'Ridge profile', 8, 1., calc('ABSOLUTE', 'Fold', 7, signed))
        phase = calc('MULTIPLY', 'Spacing', 5, axes.outputs['X'], g['scale'])
        phase = calc('ADD', 'Bend', 7, phase, calc('MULTIPLY', 'Drift', 6, signed, .28))
        wave = calc('SINE', 'Dunes', 9, calc('MULTIPLY', 'Cycles', 8, phase, 2 * pi))
        red, valid = image_data(g['elevation'], axes.outputs['X'], axes.outputs['Y'], 'Elevation', g['flip_y'])
        raster = calc('SUBTRACT', 'Image zero', 13, red, g['midlevel'])
        shape = select(g['source'], [signed, ridge, wave, 1., raster], 'Terrain source', 14)
        image_source = calc('COMPARE', 'Uses elevation image', 19, g['source'], 4.)
        ok = choose(image_source, valid, True, 'Elevation available', 20, 'BOOLEAN')
    if layer.source not in MODES or layer.height_mode == 'CLASSIC':
        h = calc('ADD', 'Level', 16, calc('MULTIPLY', 'Amplitude', 15, shape, g['height']), g['bias'])
    h = modify_height(h, flat)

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
    strength = calc('MULTIPLY', 'Mix factor', 21, strength, g['mix_factor'])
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
                    calc('MINIMUM', 'Lower only', 18, delta, 0.),
                    calc('SMOOTH_MAX', 'Rounded union', 18, delta, 0., g['rounding']),
                    calc('SMOOTH_MIN', 'Rounded cut', 18, delta, 0., g['rounding']),
                    calc('SUBTRACT', 'Multiply', 18, calc('MULTIPLY', 'Product', 17, h, z), z),
                    calc('SUBTRACT', 'Difference', 18, calc('ABSOLUTE', 'Gap', 17, delta), z)],
                    'Blend mode', 19)
    lift = calc('MULTIPLY', 'Masked displacement', 24, change, read.outputs['Attribute'])
    offset = node('GeometryNodeSetPosition', 'Apply terrain layer', 26)
    link(store.outputs['Geometry'], offset.inputs['Geometry'])
    link(xyz(0., 0., lift, 'Vertical only', 25), offset.inputs['Offset'])
    inflate = node('GeometryNodeSetPosition', 'Inflate along surface normal', 27)
    push = node('ShaderNodeVectorMath', 'Normal displacement', 26)
    push.operation = 'SCALE'
    plug(normal.outputs[0], push.inputs[0])
    plug(calc('MULTIPLY', 'Masked distance', 25, g['distance'], read.outputs['Attribute']), push.inputs['Scale'])
    plug(offset.outputs[0], inflate.inputs['Geometry'])
    plug(push.outputs[0], inflate.inputs['Offset'])
    surface = choose(g['inflate'], inflate.outputs[0], offset.outputs[0], 'Inflate / Deflate', 28, 'GEOMETRY')
    mask_ok = choose(g['use_image'], mask_valid, True, 'Mask available', 20, 'BOOLEAN')
    ok = choose(mask_ok, ok, False, 'Check image dependencies', 21, 'BOOLEAN')
    can_paint = choose(painted, g['Use Painted Masks'], True, 'Paint enabled', 21, 'BOOLEAN')
    ok = choose(can_paint, ok, False, 'Check paint guide', 22, 'BOOLEAN')
    active = choose(g['Enabled'], ok, False, 'Visible', 24, 'BOOLEAN')
    result = choose(active, surface, g['Geometry'], 'Bypass inactive layer', 29, 'GEOMETRY')
    link(result, node('NodeGroupOutput', 'Surface', 30).inputs[0])
