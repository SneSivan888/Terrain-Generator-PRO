# SPDX-License-Identifier: GPL-3.0-or-later
"""Sample editable curve centrelines in terrain-local horizontal space."""


def planar_distance(tree, node, curve, label):
    link = tree.links.new
    source = node('GeometryNodeObjectInfo', label, 0)
    source.transform_space = 'RELATIVE'
    link(curve, source.inputs['Object'])
    wire = node('GeometryNodeCurveToMesh', 'Evaluated splines as edges', 1)
    link(source.outputs['Geometry'], wire.inputs['Curve'])
    xy = node('ShaderNodeVectorMath', 'Project to terrain XY', 1)
    xy.operation = 'MULTIPLY'
    xy.inputs[1].default_value = (1., 1., 0.)
    pos = node('GeometryNodeInputPosition', 'Local position', 0)
    link(pos.outputs['Position'], xy.inputs[0])
    flat = node('GeometryNodeSetPosition', 'Project centreline', 2)
    link(wire.outputs['Mesh'], flat.inputs['Geometry'])
    link(xy.outputs['Vector'], flat.inputs['Position'])
    near = node('GeometryNodeProximity', 'Distance to nearest segment', 3)
    near.target_element = 'EDGES'
    link(flat.outputs['Geometry'], near.inputs['Geometry'])
    link(xy.outputs['Vector'], near.inputs['Sample Position'])
    return near.outputs['Distance'], near.outputs['Is Valid'], xy.outputs['Vector']
