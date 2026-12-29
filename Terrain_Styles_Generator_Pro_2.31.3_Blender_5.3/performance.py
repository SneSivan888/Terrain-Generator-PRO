# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent viewport and render grids. The base lattice remains editable."""

import bpy

from . import dune_field, extent

VIEW = 'Viewport Resolution'
RENDER = 'Render Resolution'
EDIT = 'TSG Editing Percent'
LIMIT = dune_field.MAX_RESOLUTION


def attach(tree):
    """Route all index arithmetic through the same counts as the actual grid."""
    if not tree.nodes.get(extent.ANCHOR + 'X'):
        extent.attach(tree)
    ctrl = next(n for n in tree.nodes if n.type == 'GROUP_INPUT' and 'Vertices X' in n.outputs)
    for name, high in ((VIEW, 200), (RENDER, 200), (EDIT, 100)):
        port = tree.interface.new_socket(name=name, in_out='INPUT', socket_type='NodeSocketInt')
        port.min_value, port.max_value = 10, high
        port.default_value = 100
        port.subtype = 'PERCENTAGE'
        port.hide_in_modifier = name == EDIT

    g = ctrl.outputs
    link = tree.links.new
    frame = tree.nodes.new('NodeFrame')
    frame.label = 'Performance • viewport and render grids'
    frame.location = (-4600, 4900)
    rows = {}

    def node(kind, label, col):
        n = tree.nodes.new(kind)
        n.parent, n.label = frame, label
        n.location = (220 * col, -240 * rows.get(col, 0))
        rows[col] = rows.get(col, 0) + 1
        return n

    def math(op, x, y, label, col):
        n = node('ShaderNodeMath', label, col)
        n.operation = op
        link(x, n.inputs[0])
        if isinstance(y, (int, float)):
            n.inputs[1].default_value = y
        elif y is not None:
            link(y, n.inputs[1])
        return n.outputs[0]

    view = node('GeometryNodeIsViewport', 'Viewport only', 0)
    edit = math('MULTIPLY', g[VIEW], g[EDIT], 'Interactive scale', 0)
    switch = node('GeometryNodeSwitch', 'Resolution percent', 2)
    switch.input_type = 'FLOAT'
    link(view.outputs[0], switch.inputs['Switch'])
    link(g[RENDER], switch.inputs['False'])
    link(math('DIVIDE', edit, 100, 'Viewport percent', 1), switch.inputs['True'])
    for axis in 'XY':
        base = g['Vertices ' + axis]
        targets = [edge.to_socket for edge in base.links]
        value = math('MULTIPLY', base, switch.outputs[0], 'Scale ' + axis, 3)
        value = math('DIVIDE', value, 100, 'Vertices ' + axis, 4)
        value = math('ROUND', value, None, 'Integer count ' + axis, 5)
        value = math('MAXIMUM', value, 2, 'Minimum ' + axis, 6)
        value = math('MINIMUM', value, LIMIT, 'Maximum ' + axis, 7)
        for dest in targets:
            link(value, dest)
    tree['tsg_performance'] = 1
