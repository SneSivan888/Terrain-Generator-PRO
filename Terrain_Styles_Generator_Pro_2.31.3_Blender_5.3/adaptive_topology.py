# SPDX-License-Identifier: GPL-3.0-or-later
"""Conforming refinement of long, inclined edges on the final terrain surface."""
from math import radians

ON = 'Adaptive Terrain Topology'
ANGLE = 'Refine Slope'
TARGET = 'Target Edge Length'
STEPS = 'Refinement Passes'
BUDGET = 'Extra Vertices'
LEVEL = 'tsg_refinement'
SHADE = 'Shade Smooth'
ROUNDING = 'Slope Rounding'
SOCKETS = [
    (ON, 'NodeSocketBool', True, None, None),
    (ANGLE, 'NodeSocketFloat', radians(45.), 0., radians(89.9)),
    (TARGET, 'NodeSocketFloat', 0., 0., 10000.),
    (STEPS, 'NodeSocketInt', 4, 1, 5),
    (BUDGET, 'NodeSocketInt', 300000, 100, 1500000),
    (SHADE, 'NodeSocketBool', True, None, None),
    (ROUNDING, 'NodeSocketFloat', .75, 0., 1.),
]


def build(tree, surface, controls):
    """Split only marked edges. Both incident faces use the same midpoint.
    Complete an entire pass or skip it when the vertex budget is exhausted.
    Geometry is refined after the regular-grid erosion and before all masks.
    """
    frame = tree.nodes.new('NodeFrame')
    frame.label = 'Adaptive Terrain Topology • conforming edge splits'
    frame.location = (-1800, 11000)
    rows = {}

    def node(kind, col, label=''):
        n = tree.nodes.new(kind)
        n.parent, n.label = frame, label
        n.location = (230 * col, -265 * rows.get(col, 0))
        rows[col] = rows.get(col, 0) + (2 if kind == 'GeometryNodeIndexSwitch' else 1)
        return n

    def link(value, port):
        if hasattr(value, 'node'):
            tree.links.new(value, port)
        else:
            port.default_value = value

    def calc(op, a, b, col):
        n = node('ShaderNodeMath', col)
        n.operation = op
        link(a, n.inputs[0])
        if b is not None:
            link(b, n.inputs[1])
        return n.outputs[0]

    def vec(op, a, b, col):
        n = node('ShaderNodeVectorMath', col)
        n.operation = op
        link(a, n.inputs[0])
        if b is not None:
            link(b, n.inputs['Scale'] if op == 'SCALE' else n.inputs[1])
        return n.outputs['Value' if op == 'LENGTH' else 'Vector']

    def switch(cond, first, second, col, kind='GEOMETRY', label=''):
        n = node('GeometryNodeSwitch', col, label)
        n.input_type = kind
        link(cond, n.inputs['Switch'])
        link(first, n.inputs['False'])
        link(second, n.inputs['True'])
        return n.outputs[0]

    def domain(field, where, col, dtype='FLOAT'):
        n = node('GeometryNodeFieldOnDomain', col, where)
        n.data_type, n.domain = dtype, where
        link(field, n.inputs['Value'])
        return n.outputs[0]

    def store(geometry, name, value, col, dtype='FLOAT', where='POINT'):
        n = node('GeometryNodeStoreNamedAttribute', col, name)
        n.data_type, n.domain = dtype, where
        link(geometry, n.inputs['Geometry'])
        link(name, n.inputs['Name'])
        link(value, n.inputs['Value'])
        return n.outputs[0]

    def named(name, dtype, col):
        n = node('GeometryNodeInputNamedAttribute', col, name)
        n.data_type = dtype
        link(name, n.inputs['Name'])
        return n.outputs['Attribute']

    def choose(idx, values, col, label):
        n = node('GeometryNodeIndexSwitch', col, label)
        n.data_type = 'INT'
        while len(n.index_switch_items) < len(values):
            n.index_switch_items.new()
        link(idx, n.inputs[0])
        for i, val in enumerate(values):
            link(val, n.inputs[i + 1])
        return n.outputs[0]

    def count(geo, col):
        n = node('GeometryNodeAttributeDomainSize', col)
        link(geo, n.inputs[0])
        return n.outputs['Point Count']

    dx, dy = [calc('DIVIDE', controls['Size ' + k], calc('SUBTRACT', controls['Vertices ' + k], 1., 0), 1)
              for k in 'XY']
    auto = calc('MULTIPLY', 1.5, calc('MAXIMUM', dx, dy, 2), 3)
    target = switch(calc('GREATER_THAN', controls[TARGET], 0., 2), auto, controls[TARGET], 4, 'FLOAT')
    threshold = calc('SINE', controls[ANGLE], None, 2)
    ceiling = calc('ADD', count(surface, 1), controls[BUDGET], 2)
    loop = node('GeometryNodeRepeatInput', 3, 'Current terrain')
    end = node('GeometryNodeRepeatOutput', 34, 'Refined terrain')
    # Blender may translate the default repeat item when data names are localized.
    end.repeat_items[0].name = 'Geometry'
    loop.pair_with_output(end)
    link(surface, loop.inputs['Geometry'])
    link(controls[STEPS], loop.inputs['Iterations'])
    current = loop.outputs['Geometry']

    edges = node('GeometryNodeInputMeshEdgeVertices', 4)
    d = vec('SUBTRACT', edges.outputs['Position 1'], edges.outputs['Position 2'], 5)
    length = vec('LENGTH', d, None, 6)
    xyz = node('ShaderNodeSeparateXYZ', 6)
    link(d, xyz.inputs[0])
    rise = calc('ABSOLUTE', xyz.outputs['Z'], None, 7)
    steep = calc('GREATER_THAN', rise, calc('MULTIPLY', length, threshold, 7), 8)
    long = calc('GREATER_THAN', length, target, 8)
    marked = domain(calc('MULTIPLY', long, steep, 9), 'EDGE', 10)
    # A float (not a boolean) averages incident edges, so a single long
    # edge suffices to select BOTH sides of that edge.
    split = node('GeometryNodeSeparateGeometry', 12, 'Only incident faces')
    split.domain = 'FACE'
    link(current, split.inputs['Geometry'])
    link(calc('GREATER_THAN', marked, 0., 11), split.inputs['Selection'])
    tri = node('GeometryNodeTriangulate', 13, 'Leave distant quads intact')
    link(split.outputs['Selection'], tri.inputs['Mesh'])
    triangles = tri.outputs[0]
    stats = node('GeometryNodeAttributeStatistic', 14, 'One new point per marked edge')
    stats.domain = 'EDGE'
    link(triangles, stats.inputs['Geometry'])
    link(marked, stats.inputs['Attribute'])
    needed = stats.outputs['Sum']
    remaining = calc('SUBTRACT', ceiling, count(current, 13), 14)
    fits = calc('LESS_THAN', needed, calc('ADD', remaining, .5, 15), 16)
    run = calc('MULTIPLY', fits, calc('GREATER_THAN', needed, 0., 15), 17)

    # Orient each triangle ABC. For one split AB is marked, for two AB
    # is the sole unsplit edge. Zero and three are rotationally symmetric.
    cuts = domain(calc('ROUND', calc('MULTIPLY', marked, 3., 11), None, 12), 'FACE', 13)
    next_edge = node('GeometryNodeEdgesOfCorner', 11)
    flag = node('GeometryNodeFieldAtIndex', 12)
    flag.domain, flag.data_type = 'EDGE', 'FLOAT'
    link(next_edge.outputs['Next Edge Index'], flag.inputs['Index'])
    link(marked, flag.inputs['Value'])
    weight = calc('ABSOLUTE', calc('SUBTRACT', flag.outputs[0],
                                    calc('COMPARE', cuts, 1., 14), 15), None, 16)
    anchor = node('GeometryNodeCornersOfFace', 17, 'First corner of AB')
    link(weight, anchor.inputs['Weights'])
    face = node('GeometryNodeCaptureAttribute', 20, 'Indices on the input patch')
    face.domain = 'FACE'
    link(triangles, face.inputs[0])
    positions = []
    for i, key in enumerate('ABC'):
        corner = node('GeometryNodeOffsetCornerInFace', 18, key)
        link(anchor.outputs['Corner Index'], corner.inputs['Corner Index'])
        link(i, corner.inputs['Offset'])
        vertex = node('GeometryNodeVertexOfCorner', 19, key)
        link(corner.outputs['Corner Index'], vertex.inputs[0])
        point = node('GeometryNodeFieldAtIndex', 19, 'Position ' + key)
        point.data_type, point.domain = 'FLOAT_VECTOR', 'POINT'
        link(vertex.outputs[0], point.inputs['Index'])
        link(node('GeometryNodeInputPosition', 18).outputs[0], point.inputs['Value'])
        positions.append(point.outputs[0])
        face.capture_items.new('INT', key)
        link(vertex.outputs[0], face.inputs[key])
    # In a two-edge split use the shorter of the two quadrilateral
    # diagonals. AE is shorter than BF exactly when AC is shorter than BC.
    ac, bc = [vec('LENGTH', vec('SUBTRACT', point, positions[2], 19), None, 20)
              for point in positions[:2]]
    flip = calc('MULTIPLY', calc('COMPARE', cuts, 2., 19), calc('GREATER_THAN', ac, bc, 20), 21)
    face.capture_items.new('INT', 'Template')
    link(switch(flip, cuts, 4, 21, 'INT'), face.inputs['Template'])
    copies = node('GeometryNodeDuplicateElements', 21, 'One isolated face per child')
    copies.domain = 'FACE'
    link(face.outputs[0], copies.inputs['Geometry'])
    link(calc('ADD', cuts, 1., 19), copies.inputs['Amount'])

    # Winding-preserving templates. 0,1,2 = A,B,C and 3,4,5 = AB,BC,CA.
    pattern = (0,1,2,
               0,3,2, 3,1,2,
               0,1,4, 0,4,5, 5,4,2,
               0,3,5, 3,1,4, 5,4,2, 3,4,5,
               0,1,5, 5,1,4, 5,4,2)
    offset = choose(face.outputs['Template'], [0,3,9,18,30], 21, 'Pattern offset')
    local = node('GeometryNodeFaceOfCorner', 21)
    idx = domain(local.outputs['Index in Face'], 'CORNER', 22, 'INT')
    start = calc('ADD', offset, calc('MULTIPLY', copies.outputs['Duplicate Index'], 3., 22), 23)
    code = choose(calc('ADD', start, idx, 24), pattern, 25, 'Child vertices')
    a, b, c = (face.outputs[k] for k in 'ABC')
    ids = node('GeometryNodeCaptureAttribute', 27, 'Endpoints on source triangles')
    ids.domain = 'POINT'
    link(copies.outputs[0], ids.inputs[0])
    for name, options in [('P', [a,b,c,a,b,c]), ('Q', [a,b,c,b,c,a])]:
        ids.capture_items.new('INT', name)
        link(choose(code, options, 26, name), ids.inputs[name])

    def midpoint(field, dtype, col):
        values = []
        for key in ('P', 'Q'):
            read = node('GeometryNodeSampleIndex', col, 'Sample ' + key)
            read.data_type, read.domain = dtype, 'POINT'
            link(triangles, read.inputs['Geometry'])
            link(field, read.inputs['Value'])
            link(ids.outputs[key], read.inputs['Index'])
            values.append(read.outputs[0])
        if dtype == 'FLOAT_VECTOR':
            return vec('SCALE', vec('ADD', *values, col+1), .5, col+2)
        return calc('MULTIPLY', calc('ADD', *values, col+1), .5, col+2)

    move = node('GeometryNodeSetPosition', 30, 'Exact edge midpoint')
    link(ids.outputs[0], move.inputs[0])
    link(midpoint(node('GeometryNodeInputPosition', 26).outputs[0], 'FLOAT_VECTOR', 27), move.inputs['Position'])
    patch = move.outputs[0]
    for key in ('tsg_flow', 'tsg_thermal_delta'):
        patch = store(patch, key, midpoint(named(key, 'FLOAT', 26), 'FLOAT', 27), 30)
    patch = store(patch, 'UVMap', midpoint(named('UVMap', 'FLOAT_VECTOR', 26),
                  'FLOAT_VECTOR', 27), 30, 'FLOAT2', 'CORNER')
    patch = store(patch, LEVEL, calc('ADD', loop.outputs['Iteration'], 1., 29), 30, 'FLOAT', 'FACE')
    join = node('GeometryNodeJoinGeometry', 31, 'Replace refined region')
    link(split.outputs['Inverted'], join.inputs[0])
    link(patch, join.inputs[0])
    weld = node('GeometryNodeMergeByDistance', 32, 'Weld coincident endpoints')
    link(join.outputs[0], weld.inputs[0])
    link(.000001, weld.inputs['Distance'])
    result = switch(run, current, weld.outputs[0], 33, label='Respect vertex budget')
    link(result, end.inputs['Geometry'])
    return switch(controls[ON], surface, end.outputs['Geometry'], 35, label='Adaptive topology')



def round_slopes(tree, base, refined, controls):
    """Sample a uniform cubic B-spline on the pre-refinement grid.

    The Blender grid has Y as the inner dimension. Evaluate height at each
    refined XY, so adjacent child triangles see the same continuous surface.
    B-spline weights are positive and sum to one. Don't extrapolate peaks.
    """
    frame = tree.nodes.new('NodeFrame')
    frame.label = 'Slope Rounding • cubic height surface'
    frame.location = (7400, 11000)
    rows = {}

    def node(kind, col, label=''):
        n = tree.nodes.new(kind)
        n.parent, n.label = frame, label
        n.location = (230 * col, -265 * rows.get(col, 0))
        rows[col] = rows.get(col, 0) + 1
        return n

    def link(value, port):
        if hasattr(value, 'node'):
            tree.links.new(value, port)
        else:
            port.default_value = value

    def math(op, a, b, col):
        n = node('ShaderNodeMath', col)
        n.operation = op
        link(a, n.inputs[0])
        if b is not None:
            link(b, n.inputs[1])
        return n.outputs[0]

    xyz = node('ShaderNodeSeparateXYZ', 1)
    link(node('GeometryNodeInputPosition', 0).outputs[0], xyz.inputs[0])
    z = xyz.outputs['Z']

    def kernel(axis):
        last = math('SUBTRACT', controls['Vertices ' + axis], 1, 0)
        uv = math('ADD', math('DIVIDE', xyz.outputs[axis], controls['Size ' + axis], 2), .5, 3)
        coord = math('MULTIPLY', uv, last, 4)
        cell = math('FLOOR', coord, None, 5)
        t = math('FRACT', coord, None, 5)
        r = math('SUBTRACT', 1, t, 6)

        def weights(x):
            square = math('MULTIPLY', x, x, 7)
            cube = math('MULTIPLY', square, x, 8)
            inner = math('ADD', math('MULTIPLY', cube, .5, 9), math('SUBTRACT', 2/3, square, 8), 10)
            return math('MULTIPLY', cube, 1/6, 9), inner

        left, right_mid = weights(r)
        right, left_mid = weights(t)
        offsets = []
        for i in (-1, 0, 1, 2):
            idx = math('ADD', cell, i, 6)
            idx = math('MINIMUM', math('MAXIMUM', idx, 0, 7), last, 8)
            if axis == 'X':
                idx = math('MULTIPLY', idx, controls['Vertices Y'], 9)
            offsets.append(idx)
        return zip(offsets, (left, left_mid, right_mid, right))

    def total(terms, col):
        a,b,c,d = terms
        return math('ADD', math('ADD', a, b, col), math('ADD', c, d, col), col + 1)

    xs, ys = list(kernel('X')), list(kernel('Y'))
    columns = []
    for ix, wx in xs:
        terms = []
        for iy, wy in ys:
            sample = node('GeometryNodeSampleIndex', 12, 'Original terrain height')
            sample.data_type, sample.domain = 'FLOAT', 'POINT'
            link(base, sample.inputs['Geometry'])
            link(z, sample.inputs['Value'])
            link(math('ADD', ix, iy, 11), sample.inputs['Index'])
            terms.append(math('MULTIPLY', sample.outputs[0], wy, 13))
        columns.append(math('MULTIPLY', total(terms, 14), wx, 16))
    dz = math('SUBTRACT', total(columns, 17), z, 19)
    level = node('GeometryNodeInputNamedAttribute', 16, 'Refined faces only')
    level.data_type = 'FLOAT'
    link(LEVEL, level.inputs['Name'])
    marked = node('GeometryNodeFieldOnDomain', 18, 'Feather shared boundary')
    marked.data_type, marked.domain = 'FLOAT', 'FACE'
    link(math('GREATER_THAN', level.outputs['Attribute'], 0, 17), marked.inputs['Value'])
    weight = math('MULTIPLY', marked.outputs[0], controls[ROUNDING], 19)
    offset = node('ShaderNodeCombineXYZ', 21, 'Vertical correction only')
    link(math('MULTIPLY', weight, dz, 20), offset.inputs['Z'])
    move = node('GeometryNodeSetPosition', 22, 'Round refined slopes')
    link(refined, move.inputs['Geometry'])
    link(marked.outputs[0], move.inputs['Selection'])
    link(offset.outputs[0], move.inputs['Offset'])
    choose = node('GeometryNodeSwitch', 23, 'Bypass rounding')
    choose.input_type = 'GEOMETRY'
    link(math('MULTIPLY', controls[ON], controls[ROUNDING], 22), choose.inputs['Switch'])
    link(refined, choose.inputs['False'])
    link(move.outputs[0], choose.inputs['True'])
    return choose.outputs[0]
