# SPDX-License-Identifier: GPL-3.0-or-later
"""Extend the sampled region around a fixed origin without changing the noise domain."""
from math import ceil
import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from . import dune_field, presets

REFERENCE = 'Pattern Size '
PITCH = 'Grid Pitch '
ANCHOR = 'TSG Pattern Span '


def attach(tree):
    """Separate pattern coordinates, grid spacing and the actual water/mesh bounds.

    This also works on previously saved generators without rebuilding their
    layer stacks. All four extra inputs default to zero (original behavior).
    """
    grid = next(n for n in tree.nodes if n.bl_idname == 'GeometryNodeMeshGrid'
                and n.inputs['Vertices X'].is_linked and n.inputs['Vertices Y'].is_linked)
    control = grid.inputs['Size X'].links[0].from_node
    if control.type != 'GROUP_INPUT':
        raise ValueError('The terrain grid has custom size links.')
    for axis in 'XY':
        for prefix in (REFERENCE, PITCH):
            socket = tree.interface.new_socket(name=prefix + axis, in_out='INPUT', socket_type='NodeSocketFloat')
            socket.hide_in_modifier = True
            socket.default_value = 0.
    g = control.outputs
    link = tree.links.new
    frame = tree.nodes.new('NodeFrame')
    frame.label = 'Shape • fixed pattern and centered grid'
    frame.location = (-4600, 3400)
    rows = {}

    def node(kind, label, col):
        n = tree.nodes.new(kind)
        n.label, n.parent = label, frame
        n.location = (230 * col, -260 * rows.get(col, 0))
        rows[col] = rows.get(col, 0) + 1
        return n

    def op(kind, a, b, label, col):
        n = node('ShaderNodeMath', label, col)
        n.operation = kind
        link(a, n.inputs[0])
        if isinstance(b, float):
            n.inputs[1].default_value = b
        else:
            link(b, n.inputs[1])
        return n.outputs[0]

    limit = node('ShaderNodeCombineXYZ', 'Half extent', 2)
    spacing = node('ShaderNodeCombineXYZ', 'Vertex spacing', 4)
    uv = node('ShaderNodeCombineXYZ', 'Anchored UV', 5)
    position = node('GeometryNodeInputPosition', 'Local coordinates', 0)
    axes = node('ShaderNodeSeparateXYZ', 'Map coordinates', 1)
    link(position.outputs[0], axes.inputs[0])
    for axis in 'XY':
        size = g['Size ' + axis]
        consumers = [(edge.to_node, edge.to_socket) for edge in size.links]
        fixed = node('GeometryNodeSwitch', 'Pattern span ' + axis, 1)
        fixed.name = ANCHOR + axis
        fixed.input_type = 'FLOAT'
        link(g[REFERENCE + axis], fixed.inputs['Switch'])
        link(size, fixed.inputs['False'])
        link(g[REFERENCE + axis], fixed.inputs['True'])
        ref = fixed.outputs[0]
        # Build a unit grid with exactly representable centered indices.
        # Multiplying by the original pitch once avoids a second rounding
        # through (pitch * new_intervals) / new_intervals on every resize.
        intervals = op('SUBTRACT', g['Vertices ' + axis], 1., 'Intervals ' + axis, 0)
        step = g[PITCH + axis]
        fit = op('DIVIDE', size, intervals, 'Fit grid ' + axis, 1)
        # Native modifier edits can bypass the Shape controls. A stale
        # spacing must never leave coincident rows or a gap at the edge.
        cells = op('DIVIDE', size, step, 'Requested cells ' + axis, 1)
        diff = op('SUBTRACT', intervals, cells, 'Partial cells ' + axis, 2)
        within = op('LESS_THAN', diff, 2., 'At most one ring ' + axis, 3)
        within = op('MULTIPLY', within, op('GREATER_THAN', step, 0., 'Pitch set ' + axis, 2),
                    'Spacing enabled ' + axis, 4)
        covers = op('GREATER_THAN', diff, -.0002, 'Covers bounds ' + axis, 3)
        valid = op('MULTIPLY', within, covers, 'Use stored pitch ' + axis, 4)
        pitch = node('GeometryNodeSwitch', 'Spacing ' + axis, 5)
        pitch.input_type = 'FLOAT'
        link(valid, pitch.inputs['Switch'])
        link(fit, pitch.inputs['False'])
        link(step, pitch.inputs['True'])
        link(pitch.outputs[0], spacing.inputs[axis])
        padded = op('MULTIPLY', intervals, pitch.outputs[0], 'Complete grid ' + axis, 6)
        for target, port in consumers:
            # Water uses the real extent. Grid calculations use the full cell
            # pitch, even when only part of the outermost cell is visible.
            parent = target.parent.label if target.parent else ''
            if target == grid:
                link(intervals, port)
            elif target.label == axis + ' cell length' or parent.startswith(
                    ('Adaptive Terrain Topology', 'Slope Rounding')):
                link(padded, port)
            # The base raster and its runoff cover the entire current grid.
            # Leave their X/Y span divisors connected to the true Size inputs.
            elif (target.get('tsg_relief_uid') or target.label == 'Normalize ' + axis
                  or (target.type == 'MATH' and target.operation == 'MULTIPLY'
                      and port == target.inputs[0] and not target.inputs[1].is_linked
                      and target.inputs[1].default_value == .5)
                  or (target.type == 'MATH' and target.operation == 'DIVIDE'
                      and any(e.to_node.label == 'Normalize terrain dimensions' for e in target.outputs[0].links))):
                link(ref, port)
        # Only crop partial cells. At a complete row, Blender's native grid
        # can exceed size / 2 by one float rounding step (e.g. 40 m / 39).
        # Clamping that row would change its noise sample after a round trip.
        partial = op('GREATER_THAN', diff, .0002, 'Partial outer row ' + axis, 3)
        bounds = node('GeometryNodeSwitch', 'Visible span ' + axis, 6)
        bounds.input_type = 'FLOAT'
        link(op('MULTIPLY', valid, partial, 'Crop needed ' + axis, 5), bounds.inputs['Switch'])
        link(padded, bounds.inputs['False'])
        link(size, bounds.inputs['True'])
        link(op('MULTIPLY', bounds.outputs[0], .5, 'Half width ' + axis, 7), limit.inputs[axis])
        coord = op('DIVIDE', axes.outputs[axis], ref, 'Texture span ' + axis, 3)
        link(op('ADD', coord, .5, 'Texture origin ' + axis, 4), uv.inputs[axis])

    # The extra ring is cropped before evaluating the displacement field.
    # This keeps the requested dimensions exact without sliding interior rows.
    lower = node('ShaderNodeVectorMath', 'Negative bounds', 3)
    lower.operation = 'SCALE'
    link(limit.outputs[0], lower.inputs[0])
    lower.inputs['Scale'].default_value = -1.
    lattice = node('ShaderNodeVectorMath', 'Centered lattice', 6)
    lattice.operation = 'MULTIPLY'
    link(position.outputs[0], lattice.inputs[0])
    link(spacing.outputs[0], lattice.inputs[1])
    clipped = lattice.outputs[0]
    for i, (operation, bounds) in enumerate((('MAXIMUM', lower), ('MINIMUM', limit))):
        clamp = node('ShaderNodeVectorMath', 'Crop outer row', 7 + i)
        clamp.operation = operation
        link(clipped, clamp.inputs[0])
        link(bounds.outputs[0], clamp.inputs[1])
        clipped = clamp.outputs[0]
    mesh_targets = [edge.to_socket for edge in grid.outputs['Mesh'].links]
    crop = node('GeometryNodeSetPosition', 'Exact terrain bounds', 9)
    link(grid.outputs['Mesh'], crop.inputs['Geometry'])
    link(clipped, crop.inputs['Position'])
    for port in mesh_targets:
        link(crop.outputs[0], port)
    # The prebuilt template also handles the untouched base grid. Keep
    # Blender's original corner UVs until the first anchored resize.
    for edge in list(grid.outputs['UV Map'].links):
        if edge.to_node.label == 'Terrain UV rotation':
            mapping = node('GeometryNodeSwitch', 'Anchored mapping', 6)
            mapping.input_type = 'VECTOR'
            link(g[REFERENCE + 'X'], mapping.inputs['Switch'])
            link(grid.outputs['UV Map'], mapping.inputs['False'])
            link(uv.outputs[0], mapping.inputs['True'])
            link(mapping.outputs[0], edge.to_socket)


def _legacy_raster_links(tree):
    """Only recognize the two stock links made by the old extent builder."""
    for axis in 'XY':
        anchor = tree.nodes.get(ANCHOR + axis)
        if not anchor or anchor.type != 'SWITCH':
            continue
        source = anchor.inputs['False'].links
        if not source or source[0].from_node.type != 'GROUP_INPUT' or source[0].from_socket.name != 'Size ' + axis:
            continue
        for edge in anchor.outputs[0].links:
            node = edge.to_node
            if (node.label == axis + ' span' and node.type == 'MATH'
                    and node.operation == 'DIVIDE' and edge.to_socket == node.inputs[1]):
                yield source[0].from_socket, edge.to_socket


def needs_raster_fit(tree):
    return next(_legacy_raster_links(tree), None) is not None


def fit_raster(mod):
    """Upgrade an existing landscape on explicit raster use, never on file load."""
    original = mod.node_group
    if not needs_raster_fit(original):
        return
    tree = original.copy() if original.users > 1 or original.library else original
    try:
        for size, divisor in list(_legacy_raster_links(tree)):
            tree.links.new(size, divisor)
        if tree != original:
            mod.node_group = tree
        mod.id_data.update_tag()
    except Exception:
        if tree != original and not tree.users:
            bpy.data.node_groups.remove(tree)
        raise


def _inputs(mod):
    from .nodes_builder import input_ids
    return {k: getattr(mod.properties.inputs, ident) for k, ident in input_ids(mod.node_group).items()
            if k.startswith(('Size ', 'Vertices ', REFERENCE, PITCH))}


def _prepare(mod):
    if mod.node_group.nodes.get(ANCHOR + 'X'):
        return
    # A linked duplicate can have a different size. Only install the extra
    # sockets on a private copy and never rebuild an existing generator.
    copy = mod.node_group.copy()
    try:
        attach(copy)
    except Exception:
        bpy.data.node_groups.remove(copy)
        raise
    mod.node_group = copy


def span(mod):
    inputs = _inputs(mod)
    return min((inputs[REFERENCE + a].value if REFERENCE + a in inputs else 0.)
               or inputs['Size ' + a].value for a in 'XY')


def _grid(size, spacing, parity):
    # Add/remove complete pairs of rows. An even grid stays even so its
    # half-cell offset from the origin stays unchanged.
    intervals = size / spacing
    count = max(2 + parity, parity + 2 * ceil((intervals + 1 - parity) / 2 - .00005))
    if count > dune_field.MAX_RESOLUTION:
        return dune_field.MAX_RESOLUTION, 0., True
    return count, spacing, False


def _modifier(settings):
    from .operators import modifier
    return modifier(settings.id_data)


def _get(settings, name, fallback):
    mod = _modifier(settings)
    if not mod:
        return fallback
    return _inputs(mod)[name].value


def _resize(settings, axis, size):
    mod = _modifier(settings)
    if not mod:
        return
    inputs = _inputs(mod)
    if size == inputs['Size ' + axis].value:
        return
    if settings.extend:
        _prepare(mod)
        inputs = _inputs(mod)
        for a in 'XY':
            if not inputs[REFERENCE + a].value:
                inputs[REFERENCE + a].value = inputs['Size ' + a].value
        if settings.auto_vertices:
            vertices = inputs['Vertices ' + axis]
            if 'pitch_' + axis not in settings:
                settings['pitch_' + axis] = inputs['Size ' + axis].value / (vertices.value - 1)
                settings['parity_' + axis] = vertices.value % 2
            count, pitch, limited = _grid(size, settings['pitch_' + axis], settings['parity_' + axis])
            vertices.value = count
            inputs[PITCH + axis].value = pitch
            settings['limited_' + axis] = limited
    inputs['Size ' + axis].value = size
    settings.id_data.update_tag()


def _reset_pitch(settings, inputs, axis):
    if PITCH + axis in inputs:
        inputs[PITCH + axis].value = 0.
    for prefix in ('pitch_', 'parity_', 'limited_'):
        if prefix + axis in settings:
            del settings[prefix + axis]


def apply_grid(obj, mod, size, vertices):
    """Start a new pattern at the preset size, even after extending the previous one."""
    settings = obj.tsg_extent
    if not settings.extend:
        settings.extend = True
    if not settings.auto_vertices:
        settings.auto_vertices = True
    inputs = _inputs(mod)
    for axis in 'XY':
        _reset_pitch(settings, inputs, axis)
        if REFERENCE + axis in inputs:
            inputs[REFERENCE + axis].value = 0.
        inputs['Size ' + axis].value = size
        inputs['Vertices ' + axis].value = vertices
    obj.update_tag()


def _vertices(settings, axis, value):
    mod = _modifier(settings)
    if mod:
        inputs = _inputs(mod)
        _reset_pitch(settings, inputs, axis)
        inputs['Vertices ' + axis].value = value
        settings.id_data.update_tag()


def _reset(settings, context):
    mod = _modifier(settings)
    if mod:
        inputs = _inputs(mod)
        for axis in 'XY':
            _reset_pitch(settings, inputs, axis)
            if not settings.extend and REFERENCE + axis in inputs:
                inputs[REFERENCE + axis].value = 0.
        settings.id_data.update_tag()


def _size(axis):
    name = 'Size ' + axis
    return FloatProperty(name=name, default=presets.DEFAULT_SIZE, min=1., max=10000., precision=3, options=set(),
                         get=lambda s: _get(s, name, presets.DEFAULT_SIZE), set=lambda s, v: _resize(s, axis, v))


def _count(axis):
    name = 'Vertices ' + axis
    return IntProperty(name=name, default=presets.DEFAULT_VERTICES, min=2, max=dune_field.MAX_RESOLUTION, options=set(),
                       get=lambda s: _get(s, name, presets.DEFAULT_VERTICES), set=lambda s, v: _vertices(s, axis, v))


class TSG_PG_extent(bpy.types.PropertyGroup):
    extend: BoolProperty(name='Extend Terrain', default=True, options=set(), update=_reset,
                         description='Keep the pattern at its current scale when resizing around the center')
    auto_vertices: BoolProperty(name='Keep Vertex Spacing', default=True, options=set(), update=_reset,
                                description='Add or remove grid rows as the terrain changes size')
    size_x: _size('X')
    size_y: _size('Y')
    vertices_x: _count('X')
    vertices_y: _count('Y')


def draw(box, obj):
    settings = obj.tsg_extent
    box.prop(settings, 'extend')
    if not settings.extend:
        return
    box.prop(settings, 'auto_vertices')
    for key in ('size_x', 'size_y', 'vertices_x', 'vertices_y'):
        box.prop(settings, key)
    if any(settings.get('limited_' + axis) for axis in 'XY'):
        box.label(text='Grid limit reached. Spacing increased.', icon='INFO')
