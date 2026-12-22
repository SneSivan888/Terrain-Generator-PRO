# SPDX-License-Identifier: GPL-3.0-or-later
"""Persistent weight-paint channels sampled in the terrain footprint, independent of material UVs."""
import bpy

STONES = 'GeoScatter_Painted_Stones'
PLANTS = 'GeoScatter_Painted_Plants'
OVERLAY = 'tsg_layer_painted'
UV_NAME = 'TSG_PaintUV'
CHANNELS = (('Grass Clearance', 'Remove grass'), ('Stone Density', 'Place stones'),
            ('Plant Density', 'Place plants'), ('Surface Blend', 'Blend material'))
SOCKETS = [('Paint Guide', 'NodeSocketObject', None, None, None),
           ('Use Painted Masks', 'NodeSocketBool', True, None, None),
           ('Paint Surface Clears Grass', 'NodeSocketBool', False, None, None)]


def sample(tree: bpy.types.GeometryNodeTree, controls, new, calc, *, with_validity=False):
    link = tree.links.new
    obj = new('GeometryNodeObjectInfo', 'Weight paint guide', 0)
    obj.transform_space = 'ORIGINAL'
    link(controls['Paint Guide'], obj.inputs['Object'])
    pos = new('GeometryNodeInputPosition', 'Terrain-local position', 0)
    xy = new('ShaderNodeSeparateXYZ', 'Terrain axes', 1)
    link(pos.outputs[0], xy.inputs[0])
    uv = new('ShaderNodeCombineXYZ', 'Normalized footprint', 5)
    for axis in ('X', 'Y'):
        ratio = calc('DIVIDE', 'Normalize ' + axis, 2, xy.outputs[axis], controls['Size ' + axis])
        unit = calc('ADD', 'Unit ' + axis, 3, ratio, .5)
        # Sample just inside the square at boundary vertices, including the upper UV seam.
        unit = calc('MINIMUM', 'Upper UV edge', 4, calc('MAXIMUM', 'Lower UV edge', 3, unit, .000001), .999999)
        link(unit, uv.inputs[axis])
    uv_map = new('GeometryNodeInputNamedAttribute', 'Guide UV map', 1)
    uv_map.data_type = 'FLOAT_VECTOR'
    uv_map.inputs['Name'].default_value = UV_NAME
    packed = new('FunctionNodeCombineColor', 'Four painted weights', 3)
    for i, (name, _) in enumerate(CHANNELS):
        attr = new('GeometryNodeInputNamedAttribute', name, 1)
        attr.data_type = 'FLOAT'
        attr.inputs['Name'].default_value = name
        link(attr.outputs['Attribute'], packed.inputs[i])
    sample_uv = new('GeometryNodeSampleUVSurface', 'Interpolate weights on guide', 6)
    sample_uv.data_type = 'FLOAT_COLOR'
    for value, dest in ((obj.outputs['Geometry'], 'Mesh'), (uv_map.outputs['Attribute'], 'UV Map'),
                        (packed.outputs[0], 'Value'), (uv.outputs[0], 'Sample UV')):
        link(value, sample_uv.inputs[dest])
    enable = calc('MULTIPLY', 'Use valid paint only', 7, sample_uv.outputs['Is Valid'], controls['Use Painted Masks'])
    split = new('FunctionNodeSeparateColor', 'Paint channels', 7)
    link(sample_uv.outputs['Value'], split.inputs[0])
    weights = [calc('MULTIPLY', name, 8, enable, split.outputs[i]) for i, (name, _) in enumerate(CHANNELS)]
    return (weights, enable) if with_validity else weights
