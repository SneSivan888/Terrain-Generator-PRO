# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-destructive raster sampling and talus transport on the original regular grid."""
from math import radians
import bpy

DELTA = 'tsg_thermal_delta'
SCREE_SHADER = 'tsg_layer_scree'
SCREE = 'GeoScatter_Scree'
EXPOSURE = 'GeoScatter_Thermal_Exposure'
SOCKETS = [
    ('Heightmap Image', 'NodeSocketImage', None, None, None),
    ('Heightmap Strength', 'NodeSocketFloat', 1., 0., 1.),
    ('Heightmap Relief', 'NodeSocketFloat', 5., 0., 20000.),
    ('Heightmap Midlevel', 'NodeSocketFloat', .5, 0., 1.),
    ('Heightmap Replace', 'NodeSocketBool', False, None, None),
    ('Heightmap Flip Y', 'NodeSocketBool', False, None, None),
    ('Thermal Steps', 'NodeSocketInt', 0, 0, 48),
    ('Talus Angle', 'NodeSocketFloat', radians(32), 0., radians(89)),
    ('Transport Rate', 'NodeSocketFloat', .8, 0., 1.),
    ('Deposit Start', 'NodeSocketFloat', .015, 0., 1000.),
    ('Deposit Fade', 'NodeSocketFloat', .10, .001, 1000.),
    ('Scatter Deposit Start', 'NodeSocketFloat', .015, 0., 1000.),
    ('Scatter Deposit Fade', 'NodeSocketFloat', .10, .001, 1000.),
]


def build(tree: bpy.types.GeometryNodeTree, surface, inputs):
    links = tree.links
    rows = {}

    def frame_at(title, x, y):
        rows.clear()
        n = tree.nodes.new('NodeFrame')
        n.name = n.label = title
        n.location = (x, y)
        return n

    def node(kind, label, col):
        n = tree.nodes.new(kind)
        n.parent, n.label = frame, label
        n.location = (220 * col, -220 * rows.get(col, 0))
        rows[col] = rows.get(col, 0) + 1
        return n

    def plug(value, socket):
        if isinstance(value, (float, int)):
            socket.default_value = value
        else:
            links.new(value, socket)

    def calc(op, a, b, label, col):
        n = node('ShaderNodeMath', label, col)
        n.operation = op
        plug(a, n.inputs[0])
        if b is not None:
            plug(b, n.inputs[1])
        return n.outputs[0]

    def switch(kind, condition, off, on, label, col):
        n = node('GeometryNodeSwitch', label, col)
        n.input_type = kind
        for port, value in (('Switch', condition), ('False', off), ('True', on)):
            plug(value, n.inputs[port])
        return n.outputs[0]

    def lift(mesh, offset, label, col):
        vector = node('ShaderNodeCombineXYZ', label + ' Z', col)
        plug(offset, vector.inputs['Z'])
        n = node('GeometryNodeSetPosition', label, col + 1)
        plug(mesh, n.inputs['Geometry'])
        plug(vector.outputs[0], n.inputs['Offset'])
        return n.outputs['Geometry']

    frame = frame_at('Heightmap • local grid coordinates', -1600, 6300)
    axes = node('ShaderNodeSeparateXYZ', 'Local grid position', 0)
    plug(node('GeometryNodeInputPosition', 'Position', -1).outputs[0], axes.inputs[0])
    z = axes.outputs['Z']
    uv = node('ShaderNodeCombineXYZ', 'Raster coordinates', 4)
    for axis in ('X', 'Y'):
        coord = calc('DIVIDE', axes.outputs[axis], inputs['Size ' + axis], axis + ' span', 1)
        coord = calc('ADD', coord, .5, axis + ' in unit interval', 2)
        if axis == 'Y':
            flipped = calc('SUBTRACT', 1., coord, 'Reverse Y', 3)
            coord = switch('FLOAT', inputs['Heightmap Flip Y'], coord, flipped, 'Image orientation', 4)
        plug(coord, uv.inputs[axis])
    image = inputs['Heightmap Image']
    texture = node('GeometryNodeImageTexture', 'Raster elevation (red channel)', 5)
    texture.extension = 'EXTEND'
    texture.interpolation = 'Linear'
    plug(image, texture.inputs['Image'])
    plug(uv.outputs[0], texture.inputs['Vector'])
    red = node('FunctionNodeSeparateColor', 'Height data', 6)
    plug(texture.outputs['Color'], red.inputs[0])
    value = calc('SUBTRACT', red.outputs[0], inputs['Heightmap Midlevel'], 'Zero elevation', 7)
    target = calc('MULTIPLY', value, inputs['Heightmap Relief'], 'Raster height in metres', 8)
    replace = calc('SUBTRACT', target, z, 'Offset to absolute height', 9)
    offset = switch('FLOAT', inputs['Heightmap Replace'], target, replace, 'Add or replace', 10)
    offset = calc('MULTIPLY', offset, inputs['Heightmap Strength'], 'Blend raster', 11)
    info = node('GeometryNodeImageInfo', 'Assigned raster', 6)
    plug(image, info.inputs['Image'])
    enabled = calc('GREATER_THAN', info.outputs['Width'], 0., 'Has raster data', 7)
    surface = switch('GEOMETRY', enabled, surface, lift(surface, offset, 'Apply heightmap', 12), 'Raster layer', 14)

    frame = frame_at('Thermal erosion • simultaneous transport on grid edges', 1700, 6800)
    flow = node('GeometryNodeImageTexture', 'Upslope contributing area', 0)
    flow.extension = 'EXTEND'
    plug(inputs['Runoff Image'], flow.inputs['Image'])
    plug(uv.outputs[0], flow.inputs['Vector'])
    runoff = node('GeometryNodeStoreNamedAttribute', 'Runoff on source grid', 1)
    runoff.data_type, runoff.domain = 'FLOAT', 'POINT'
    runoff.inputs['Name'].default_value = 'tsg_flow'
    plug(surface, runoff.inputs['Geometry'])
    plug(calc('MULTIPLY', flow.outputs['Color'], enabled, 'Require heightmap', 1), runoff.inputs['Value'])
    surface = runoff.outputs['Geometry']
    baseline = node('GeometryNodeCaptureAttribute', 'Elevation before transport', 0)
    baseline.domain = 'POINT'
    baseline.capture_items.new('FLOAT', 'Start Z')
    plug(surface, baseline.inputs['Geometry'])
    plug(z, baseline.inputs['Start Z'])
    loop = node('GeometryNodeRepeatInput', 'Current surface', 3)
    end = node('GeometryNodeRepeatOutput', 'Relaxed surface', 15)
    # Blender may translate the default repeat item when data names are localized.
    end.repeat_items[0].name = 'Geometry'
    loop.pair_with_output(end)
    plug(inputs['Thermal Steps'], loop.inputs['Iterations'])
    plug(baseline.outputs['Geometry'], loop.inputs['Geometry'])
    index = node('GeometryNodeInputIndex', 'Grid vertex', 0).outputs[0]
    nx, ny = inputs['Vertices X'], inputs['Vertices Y']
    count = calc('MULTIPLY', nx, ny, 'Number of grid points', 1)
    row = calc('MODULO', index, ny, 'Y index in X column', 1)
    tangent = calc('TANGENT', inputs['Talus Angle'], None, 'Resting gradient', 0)
    fluxes = []
    for axis, stride, npoints in (('X', ny, nx), ('Y', 1., ny)):
        edges = calc('SUBTRACT', npoints, 1., axis + ' grid intervals', 1)
        spacing = calc('DIVIDE', inputs['Size ' + axis], edges, axis + ' cell length', 2)
        limit = calc('MULTIPLY', spacing, tangent, axis + ' stable height difference', 3)
        for positive in (False, True):
            label = axis + ('+' if positive else '-')
            neighbour = calc('ADD' if positive else 'SUBTRACT', index, stride, label + ' index', 2)
            if axis == 'X':
                valid = (calc('LESS_THAN', neighbour, count, label + ' valid', 3) if positive else
                         calc('GREATER_THAN', neighbour, -1., label + ' valid', 3))
            else:
                valid = (calc('LESS_THAN', row, edges, label + ' valid', 3) if positive else
                         calc('GREATER_THAN', row, 0., label + ' valid', 3))
            source = switch('INT', valid, index, neighbour, label + ' closed boundary', 4)
            sample = node('GeometryNodeFieldAtIndex', label + ' neighbour elevation', 5)
            sample.data_type, sample.domain = 'FLOAT', 'POINT'
            plug(source, sample.inputs['Index'])
            plug(z, sample.inputs['Value'])
            dh = calc('SUBTRACT', sample.outputs['Value'], z, label + ' elevation difference', 6)
            excess = calc('SUBTRACT', calc('ABSOLUTE', dh, None, label + ' magnitude', 7),
                          limit, label + ' unstable difference', 8)
            mobile = calc('MAXIMUM', excess, 0., label + ' mobile material', 9)
            fluxes.append(calc('MULTIPLY', mobile, calc('SIGN', dh, None, label + ' direction', 7),
                               label + ' signed transport', 10))
    # Opposite ends of every edge receive equal and opposite contributions. At
    # most a quarter of the excess may move per edge in a simultaneous four-way step.
    flux_x = calc('ADD', *fluxes[:2], 'Net X transfer', 11)
    flux_y = calc('ADD', *fluxes[2:], 'Net Y transfer', 11)
    rate = calc('MULTIPLY', inputs['Transport Rate'], .24, 'Stable step size', 11)
    step = calc('MULTIPLY', calc('ADD', flux_x, flux_y, 'Net transfer', 12), rate, 'Step in metres', 13)
    plug(lift(loop.outputs['Geometry'], step, 'Move loose material', 13), end.inputs['Geometry'])
    result = node('GeometryNodeStoreNamedAttribute', 'Net deposited or removed height', 17)
    result.domain, result.data_type = 'POINT', 'FLOAT'
    result.inputs['Name'].default_value = DELTA
    plug(end.outputs['Geometry'], result.inputs['Geometry'])
    plug(calc('SUBTRACT', z, baseline.outputs['Start Z'], 'Net elevation change', 16), result.inputs['Value'])
    return result.outputs['Geometry']
