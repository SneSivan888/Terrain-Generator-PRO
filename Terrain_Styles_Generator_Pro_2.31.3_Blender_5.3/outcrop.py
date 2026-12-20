# SPDX-License-Identifier: GPL-3.0-or-later
"""A compact, terrain-local height field. Its footprint is evaluated only in XY."""
from math import radians
import bpy
from . import curve_fields

GROUP = 'GeoScatter_Outcrop'
SHADER = 'tsg_layer_outcrop'
FOOT = 'GeoScatter_Outcrop_Foot'
FACES = 'GeoScatter_Outcrop_Faces'
SUMMIT = 'GeoScatter_Outcrop_Summit'
FOOT_MIX = 'tsg_outcrop_foot_mix'
SUMMIT_MIX = 'tsg_outcrop_summit_mix'
SHAPES = ('Dome', 'Ridge', 'Mesa')
SOCKETS = [
    ('Show Outcrop', 'NodeSocketBool', False, None, None),
    ('Outcrop Size X', 'NodeSocketFloat', 10., .05, 10000.),
    ('Outcrop Size Y', 'NodeSocketFloat', 6., .05, 10000.),
    ('Outcrop Height', 'NodeSocketFloat', 3., 0., 10000.),
    ('Outcrop Center X', 'NodeSocketFloat', 0., -10000., 10000.),
    ('Outcrop Center Y', 'NodeSocketFloat', 0., -10000., 10000.),
    ('Outcrop Rotation', 'NodeSocketFloat', 0., -62.832, 62.832),
    ('Outcrop Shape', 'NodeSocketInt', 0, 0, 2),
    ('Outcrop Ruggedness', 'NodeSocketFloat', .58, 0., 1.),
    ('Outcrop Seed', 'NodeSocketInt', 3, 0, 10000),
    ('Outcrop Texture Fade', 'NodeSocketFloat', .45, .01, 1.),
    ('Outcrop Grass Clearance', 'NodeSocketFloat', 1., 0., 1.),
    ('Outcrop Use Curve', 'NodeSocketBool', True, None, None),
    ('Outcrop Curve', 'NodeSocketObject', None, None, None),
    ('Outcrop Width', 'NodeSocketFloat', 4., .05, 10000.),
    ('Outcrop Foot End', 'NodeSocketFloat', .36, 0., 1.),
    ('Outcrop Summit Start', 'NodeSocketFloat', .66, 0., 1.),
    ('Outcrop Zone Fade', 'NodeSocketFloat', .16, .001, 1.),
    ('Outcrop Wall Slope', 'NodeSocketFloat', radians(42), 0., radians(90)),
]


def build(tree: bpy.types.GeometryNodeTree, geometry, controls):
    frame = tree.nodes.new('NodeFrame')
    frame.label = 'Rock outcrop • local footprint, profile and surface relief'
    frame.location = (1200, 3700)
    rows = {}

    def node(kind, label, col):
        n = tree.nodes.new(kind)
        n.parent, n.label = frame, label
        n.location = (220 * col, -220 * rows.get(col, 0))
        rows[col] = rows.get(col, 0) + 1
        return n

    def plug(value, dest):
        if isinstance(value, (float, int)):
            dest.default_value = value
        else:
            tree.links.new(value, dest)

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
        for field, port in ((condition,'Switch'), (off,'False'), (on,'True')):
            plug(field, n.inputs[port])
        return n.outputs[0]

    def combine(x, y, z, label, col):
        n = node('ShaderNodeCombineXYZ', label, col)
        for value, dest in zip((x, y, z), n.inputs):
            plug(value, dest)
        return n.outputs[0]

    def ramp(value, end, label, col):
        n = node('ShaderNodeMapRange', label, col)
        n.interpolation_type = 'SMOOTHSTEP'
        n.clamp = True
        plug(value, n.inputs['Value'])
        plug(end, n.inputs['From Max'])
        return n.outputs['Result']

    xy = node('ShaderNodeSeparateXYZ', 'Terrain-local XY', 0)
    plug(node('GeometryNodeInputPosition', 'Sample position', -1).outputs[0], xy.inputs[0])
    x = calc('SUBTRACT', xy.outputs['X'], controls['Outcrop Center X'], 'Centre X', 1)
    y = calc('SUBTRACT', xy.outputs['Y'], controls['Outcrop Center Y'], 'Centre Y', 1)
    rotate = node('ShaderNodeVectorRotate', 'Rotate footprint', 3)
    rotate.rotation_type, rotate.invert = 'Z_AXIS', True
    plug(combine(x, y, 0., 'Horizontal coordinates', 2), rotate.inputs['Vector'])
    plug(controls['Outcrop Rotation'], rotate.inputs['Angle'])
    size = combine(controls['Outcrop Size X'], controls['Outcrop Size Y'], 1., 'Full dimensions', 3)
    normalized = node('ShaderNodeVectorMath', 'Normalize by footprint dimensions', 4)
    normalized.operation = 'DIVIDE'
    plug(rotate.outputs[0], normalized.inputs[0])
    plug(size, normalized.inputs[1])
    coords = node('ShaderNodeVectorMath', 'Coordinates in half-widths', 5)
    coords.operation = 'SCALE'
    plug(normalized.outputs[0], coords.inputs[0])
    coords.inputs['Scale'].default_value = 2.
    v = coords.outputs[0]
    length = node('ShaderNodeVectorMath', 'Elliptical distance', 6)
    length.operation = 'LENGTH'
    plug(v, length.inputs[0])
    axes = node('ShaderNodeSeparateXYZ', 'Profile axes', 6)
    plug(v, axes.inputs[0])
    ax = calc('ABSOLUTE', axes.outputs['X'], None, 'Absolute X', 7)
    ay = calc('ABSOLUTE', axes.outputs['Y'], None, 'Absolute Y', 7)
    ridge = calc('ADD', ax, ay, 'Tapered ridge footprint', 8)
    mesa = calc('MAXIMUM', ax, ay, 'Mesa footprint', 8)
    shape = controls['Outcrop Shape']
    is_ridge = calc('COMPARE', shape, 1., 'Ridge', 7)
    is_mesa = calc('COMPARE', shape, 2., 'Mesa', 7)
    radius = switch('FLOAT', is_ridge, length.outputs['Value'], ridge, 'Ellipse or ridge', 9)
    radius = switch('FLOAT', is_mesa, radius, mesa, 'Selected footprint', 10)
    follow = controls['Outcrop Use Curve']
    distance, valid, local_xy = curve_fields.planar_distance(tree, node, controls['Outcrop Curve'], 'Rock centreline')
    inv_radius = calc('DIVIDE', 2., controls['Outcrop Width'], 'Inverse half width', 4)
    along = calc('MULTIPLY', distance, inv_radius, 'Distance in half-widths', 5)
    # The outline noise multiplier is at least 0.5. A missing/empty curve stays
    # outside every profile without generating a substitute rock at the origin.
    along = switch('FLOAT', valid, 4., along, 'Only valid curve segments', 6)
    radius = switch('FLOAT', follow, radius, along, 'Choose rock footprint', 10)
    noise_xy = node('ShaderNodeVectorMath', 'Rock texture coordinates along trail', 5)
    noise_xy.operation = 'SCALE'
    plug(local_xy, noise_xy.inputs[0])
    plug(inv_radius, noise_xy.inputs['Scale'])
    noise_coords = switch('VECTOR', follow, v, noise_xy.outputs['Vector'], 'Profile detail coordinates', 6)

    def noise(label, scale, detail):
        n = node('ShaderNodeTexNoise', label, 7)
        n.noise_dimensions = '4D'
        plug(noise_coords, n.inputs['Vector'])
        plug(controls['Outcrop Seed'], n.inputs['W'])
        n.inputs['Scale'].default_value, n.inputs['Detail'].default_value = scale, detail
        return n.outputs['Fac']

    strength = controls['Outcrop Ruggedness']
    irregular = calc('MULTIPLY', calc('SUBTRACT', noise('Broken outline', 2., 2.), .5,
                                     'Centred outline noise', 8), strength, 'Outline variation', 9)
    radius = calc('MULTIPLY', radius, calc('ADD', irregular, 1., 'Boundary multiplier', 10),
                  'Local edge distance', 11)
    rim = calc('MAXIMUM', 0., calc('SUBTRACT', 1., radius, 'Distance inside footprint', 12), 'Interior', 13)
    dome = ramp(rim, 1., 'Rounded dome', 14)
    spine = calc('POWER', rim, 1.6, 'Pronounced crest', 14)
    table = ramp(rim, .40, 'Mesa walls and table', 14)
    profile = switch('FLOAT', is_ridge, dome, spine, 'Dome or crest', 15)
    profile = switch('FLOAT', is_mesa, profile, table, 'Elevation profile', 16)
    rough = calc('SUBTRACT', noise('Rock faces', 3.7, 4.), .5, 'Centred relief', 8)
    relief = calc('MULTIPLY', rough, strength, 'Face relief amplitude', 9)
    relief = calc('ADD', 1., relief, 'Height multiplier', 10)
    h = calc('MULTIPLY', profile, controls['Outcrop Height'], 'Height above terrain', 17)
    h = calc('MULTIPLY', h, relief, 'Broken rock surface', 18)
    lift = node('GeometryNodeSetPosition', 'Raise continuous terrain surface', 20)
    plug(geometry, lift.inputs['Geometry'])
    plug(combine(0., 0., h, 'Vertical relief', 19), lift.inputs['Offset'])
    active = calc('GREATER_THAN', controls['Outcrop Height'], 0., 'Positive height', 14)
    on = calc('MULTIPLY', active, controls['Show Outcrop'], 'Enable layer', 15)
    surface = switch('GEOMETRY', on, geometry, lift.outputs['Geometry'], 'Outcrop on or off', 21)
    tex = ramp(rim, controls['Outcrop Texture Fade'], 'Material transition', 16)
    scatter = ramp(rim, .32, 'Scatter footprint', 16)
    beyond_rim = calc('SUBTRACT', radius, 1., 'Distance outside rock', 13)
    margin = calc('MULTIPLY', controls['Outcrop Grass Clearance'], .20, 'Extra grass margin', 14)
    margin_end = calc('MAXIMUM', margin, .00001, 'Nonzero ramp length', 15)
    halo = calc('SUBTRACT', 1., ramp(beyond_rim, margin_end, 'Outer grass falloff', 16),
                'Grass clearance outside rim', 17)
    halo = calc('MULTIPLY', halo, calc('GREATER_THAN', margin, 0., 'Optional clearance', 16),
                'Extra setback', 18)
    return (surface, switch('FLOAT', on, 0., tex, 'Texture weight', 17),
            switch('FLOAT', on, 0., scatter, 'Scatter weight', 17), profile,
            switch('FLOAT', on, 0., halo, 'Grass margin weight', 19))
