## blender_manifest.toml

```toml
schema_version = "1.0.0"
id = "terrain_styles_53"
version = "2.33.9"
name = "Terrain Styles Generator Pro"
tagline = "Build layered terrain with editable paths and scatter masks"
maintainer = "Terrain Styles contributors"
type = "add-on"
tags = ["Add Mesh", "Geometry Nodes", "Material"]
blender_version_min = "5.3.0"
license = ["SPDX:GPL-3.0-or-later"]

[permissions]
files = "Save presets, read textures and exchange heightmaps"
```

## __init__.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Terrain Styles Generator – a self-contained Blender extension."""
import bpy
from bpy.app.handlers import persistent
from bpy.props import PointerProperty
from . import operators, ui, layer_materials, road_tools, paint_tools, asset_scatter, heightmaps

from . import custom_materials, vegetation, material_presets, mesh_presets, terrain_layers, extent, preview, terrain_presets

CLASSES = ((custom_materials.TSG_Custom_MaterialLayer, custom_materials.TSG_PG_zone_stack,
            layer_materials.TSG_PG_landscape,
            custom_materials.TSG_OT_custom_layer, custom_materials.TSG_UL_custom_material_layers) + mesh_presets.CLASSES + operators.CLASSES + road_tools.CLASSES +
           paint_tools.CLASSES + asset_scatter.CLASSES + heightmaps.CLASSES + vegetation.CLASSES +
           terrain_layers.CLASSES + (extent.TSG_PG_extent, preview.TSG_PG_performance, preview.TSG_OT_enable_performance) + terrain_presets.CLASSES + ui.CLASSES + material_presets.CLASSES)
_syncing = False

@persistent
def sync_surface_materials(scene, depsgraph=None):
    """Mirror normal Material Properties changes to the GN material input."""
    global _syncing
    if _syncing: return
    _syncing=True
    try:
        for obj in scene.objects:
            try: operators.synchronize_surface_slot(obj)
            except (ReferenceError,AttributeError,KeyError,TypeError,RuntimeError,ValueError) as exc:
                print('Terrain Styles material sync warning:',obj.name,exc)
    finally: _syncing=False

def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    material_presets.register_properties()
    bpy.types.Object.tsg_performance = PointerProperty(type=preview.TSG_PG_performance)
    bpy.types.Object.tsg_extent = PointerProperty(type=extent.TSG_PG_extent)
    bpy.types.Object.tsg_relief = PointerProperty(type=terrain_layers.TSG_PG_relief_stack)
    bpy.types.Object.tsg_mesh_style = PointerProperty(type=mesh_presets.MeshStyle)
    bpy.types.Object.tsg_heightmap = PointerProperty(type=heightmaps.TSG_PG_heightmap)
    bpy.types.Object.tsg_landscape = PointerProperty(type=layer_materials.TSG_PG_landscape)
    bpy.types.Scene.tsg_road_edit_terrain = PointerProperty(type=bpy.types.Object, options={'SKIP_SAVE'})
    bpy.types.WindowManager.tsg_terrain_preset = bpy.props.StringProperty(options={'SKIP_SAVE'})
    preview.register()
    bpy.types.VIEW3D_MT_mesh_add.append(ui.menu_func)
    if sync_surface_materials not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(sync_surface_materials)

def unregister() -> None:
    material_presets.unregister_properties()
    preview.unregister()
    del bpy.types.WindowManager.tsg_terrain_preset
    del bpy.types.Object.tsg_performance
    del bpy.types.Object.tsg_extent
    del bpy.types.Object.tsg_relief
    del bpy.types.Object.tsg_mesh_style
    vegetation._views.clear()
    custom_materials.cancel_refresh()
    if sync_surface_materials in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(sync_surface_materials)
    bpy.types.VIEW3D_MT_mesh_add.remove(ui.menu_func)
    del bpy.types.Object.tsg_heightmap
    del bpy.types.Object.tsg_landscape
    del bpy.types.Scene.tsg_road_edit_terrain
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
```

## adaptive_topology.py

```python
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
```

## asset_scatter.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Native instances on an independent object, driven by the same density masks as Geo-Scatter."""
from math import tau
import bpy
from bpy.props import EnumProperty
from . import operators, road_tools, paint_masks


def scatter_modifier(obj):
    if not obj:
        return None
    return next((m for m in obj.modifiers if m.type == 'NODES' and m.node_group
                 and m.node_group.get('tsg_asset_scatter') == 1), None)


def graph():
    tree = next((t for t in bpy.data.node_groups if t.get('tsg_asset_scatter') == 1), None)
    if tree:
        return tree
    tree = bpy.data.node_groups.new('TSG • Masked Asset Scatter', 'GeometryNodeTree')
    try:
        tree.is_modifier = True
        tree.interface.new_socket(name='Instances', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        for name, kind, default, bounds in (
            ('Terrain','Object',None,None), ('Asset','Object',None,None), ('Mask','String',paint_masks.STONES,None),
            ('Density','Float',.5,(0.,10000.)), ('Size Min','Float',.8,(.001,1000.)),
            ('Size Max','Float',1.2,(.001,1000.)), ('Seed','Int',1,(0,100000)),
            ('Follow Slope','Bool',True,None)):
            s = tree.interface.new_socket(name=name, in_out='INPUT', socket_type='NodeSocket'+kind)
            if default is not None:
                s.default_value = default
            if bounds:
                s.min_value, s.max_value = bounds

        def node(kind, label, x, y):
            n = tree.nodes.new(kind)
            n.label, n.location = label, (x, y)
            return n

        link = tree.links.new
        inputs = node('NodeGroupInput', 'Scatter settings', -900, 120).outputs
        terrain = node('GeometryNodeObjectInfo', 'Terrain in local coordinates', -650, 350)
        link(inputs['Terrain'], terrain.inputs['Object'])
        attr = node('GeometryNodeInputNamedAttribute', 'Selected density mask', -650, 60)
        attr.data_type = 'FLOAT'
        link(inputs['Mask'], attr.inputs['Name'])
        density = node('ShaderNodeMath', 'Points per square metre', -400, 110)
        density.operation = 'MULTIPLY'
        link(attr.outputs['Attribute'], density.inputs[0])
        link(inputs['Density'], density.inputs[1])
        dist = node('GeometryNodeDistributePointsOnFaces', 'Masked points', -150, 350)
        link(terrain.outputs['Geometry'], dist.inputs['Mesh'])
        link(density.outputs[0], dist.inputs['Density'])
        link(inputs['Seed'], dist.inputs['Seed'])
        asset = node('GeometryNodeObjectInfo', 'Asset at its origin', -650, -200)
        link(inputs['Asset'], asset.inputs['Object'])
        shape = node('GeometryNodeTransform', 'Keep source scale and rotation', -350, -170)
        for name in ('Geometry', 'Scale', 'Rotation'):
            link(asset.outputs[name], shape.inputs[name])
        follow = node('GeometryNodeSwitch', 'Upright or aligned to normal', 120, 260)
        follow.input_type = 'ROTATION'
        link(inputs['Follow Slope'], follow.inputs['Switch'])
        link(dist.outputs['Rotation'], follow.inputs['True'])
        yaw = node('FunctionNodeRandomValue', 'Random heading', -120, -500)
        yaw.data_type = 'FLOAT'
        yaw.inputs['Max'].default_value = tau
        link(inputs['Seed'], yaw.inputs['Seed'])
        axis = node('FunctionNodeAxisAngleToRotation', 'Spin about local Z', 110, -100)
        axis.inputs['Axis'].default_value = (0.,0.,1.)
        link(yaw.outputs['Value'], axis.inputs['Angle'])
        turn = node('FunctionNodeRotateRotation', 'Rotate in tangent plane', 340, 160)
        turn.rotation_space = 'LOCAL'
        link(follow.outputs[0], turn.inputs['Rotation'])
        link(axis.outputs[0], turn.inputs['Rotate By'])
        scale = node('FunctionNodeRandomValue', 'Instance scale', 110, -380)
        scale.data_type = 'FLOAT'
        for op, port in (('MINIMUM','Min'),('MAXIMUM','Max')):
            bound = node('ShaderNodeMath', port + 'imum size', -350, -650 if port == 'Min' else -840)
            bound.operation = op
            link(inputs['Size Min'], bound.inputs[0])
            link(inputs['Size Max'], bound.inputs[1])
            link(bound.outputs[0], scale.inputs[port])
        seed = node('FunctionNodeIntegerMath', 'Independent size seed', -350, -450)
        seed.operation = 'ADD'
        link(inputs['Seed'], seed.inputs[0])
        seed.inputs[1].default_value = 1
        link(seed.outputs[0], scale.inputs['Seed'])
        instances = node('GeometryNodeInstanceOnPoints', 'Asset instances', 570, 330)
        for port, source in (('Points',dist.outputs['Points']),('Instance',shape.outputs[0]),
                             ('Rotation',turn.outputs[0]),('Scale',scale.outputs['Value'])):
            link(source, instances.inputs[port])
        link(instances.outputs[0], node('NodeGroupOutput', 'Output', 790, 330).inputs[0])
        tree['tsg_asset_scatter'] = 1
        return tree
    except Exception:
        bpy.data.node_groups.remove(tree)
        raise


class TSG_OT_scatter_asset(bpy.types.Operator):
    bl_idname = 'object.tsg_scatter_asset'
    bl_label = 'Add Asset Scatter'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return context.mode == 'OBJECT' and operators.has_paint(obj) and obj.tsg_landscape.scatter_asset is not None

    def execute(self, context):
        terrain = context.active_object
        settings = terrain.tsg_landscape
        asset = settings.scatter_asset
        layer = mesh = None
        try:
            if not asset or asset.type != 'MESH' or asset == terrain or operators.modifier(asset) or scatter_modifier(asset):
                raise ValueError('Choose a source mesh for this layer')
            tree = graph()
            mesh = bpy.data.meshes.new('TSG scatter carrier')
            layer = bpy.data.objects.new(terrain.name + ' • ' + asset.name, mesh)
            context.collection.objects.link(layer)
            layer.parent = terrain
            mod = layer.modifiers.new('Asset Scatter', 'NODES')
            mod.node_group = tree
            for k, value in (('Terrain',terrain),('Asset',asset),('Mask',settings.asset_mask)):
                operators.set_input(mod, k, value)
            if context.area and context.area.type == 'VIEW_3D' and context.space_data.local_view:
                layer.local_view_set(context.space_data, True)
            road_tools.activate(context, layer)
            return {'FINISHED'}
        except Exception as exc:
            if layer:
                bpy.data.objects.remove(layer, do_unlink=True)
            if mesh and not mesh.users:
                bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TSG_OT_scatter_mask(bpy.types.Operator):
    bl_idname = 'object.tsg_scatter_mask'
    bl_label = 'Set Scatter Mask'
    bl_options = {'REGISTER', 'UNDO'}
    mask: EnumProperty(items=operators.landscape_masks.MASK_ITEMS)

    @classmethod
    def poll(cls, context):
        return scatter_modifier(context.active_object) is not None

    def execute(self, context):
        operators.set_input(scatter_modifier(context.active_object), 'Mask', self.mask)
        context.active_object.update_tag()
        return {'FINISHED'}


class TSG_OT_scatter_terrain(bpy.types.Operator):
    bl_idname = 'object.tsg_scatter_terrain'
    bl_label = 'Back to Terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        mod = scatter_modifier(context.active_object)
        return bool(mod and operators.socket(mod, 'Terrain').value)

    def execute(self, context):
        terrain = operators.socket(scatter_modifier(context.active_object),'Terrain').value
        if not terrain.visible_get(view_layer=context.view_layer):
            self.report({'WARNING'}, 'The terrain is hidden in this view layer')
            return {'CANCELLED'}
        road_tools.activate(context, terrain)
        return {'FINISHED'}


CLASSES = (TSG_OT_scatter_asset, TSG_OT_scatter_mask, TSG_OT_scatter_terrain)
```

## curve_fields.py

```python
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
```

## custom_materials.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-destructive user material layers, expressed entirely as native shaders.

Source graphs are snapshots: Apply Materials imports edited sources again.
Linked Geo-Scatter masks use the same controls on the generated terrain.
"""

import math
import json
from uuid import uuid4

import bpy
from . import landscape_masks as masks, layer_mapping, triplanar

LOWGROUND = 'tsg_lowground_profile'
TERRAIN_MASKS = [
    (masks.SHADER[masks.LOW], 'Lowlands', ''),
    (masks.SHADER[masks.HIGH], 'Highlands', ''),
    (masks.SHADER[masks.ROCK], 'Rock', ''),
    (masks.SHADER[masks.TRANSITION], 'Beach', ''),
    (masks.SHADER[masks.BED], 'Underwater bed', ''),
    (masks.ROAD_SHADER, 'Road', ''),
    ('tsg_layer_runoff', 'Runoff', ''),
    (masks.process.SCREE_SHADER, 'Scree', ''),
    (masks.paint_masks.OVERLAY, 'Painted Surface', ''),
    (LOWGROUND, 'LowGround', 'Low, gently sloping terrain'),
]
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty,
                       FloatProperty, IntProperty, PointerProperty, StringProperty)


_SCALE_INPUT = '__TSG_Custom_TextureScale'
_OWNED = 'tsg_custom_layer_owned'
_ANGLE = '__TSG_Custom_Angle'
_RELIEF_INPUTS = (
    (_ANGLE, 'NodeSocketFloat', 0.),
    ('__TSG_Use_Source_Height', 'NodeSocketFloat', 0.),
    ('__TSG_Bump_To_Offset', 'NodeSocketFloat', 0.),
    ('__TSG_Bump_Midlevel', 'NodeSocketFloat', .5),
    ('__TSG_Custom_ReliefHeight', 'NodeSocketFloat', 0.0),
    ('__TSG_Custom_BumpStrength', 'NodeSocketFloat', 0.0),
    ('__TSG_Custom_BumpDistance', 'NodeSocketFloat', 0.1),
)


def _tag(node, role, index=-1):
    node['tsg_custom_role'] = role
    node['tsg_custom_layer_index'] = index
    return node


def _node(tree, kind, role, index=-1, label=''):
    node = tree.nodes.new(kind)
    _tag(node, role, index)
    if label:
        node.label = label
    return node


def _copy_properties(source, target, exclude=()):
    """Copy writable scalar/ID RNA, avoiding context operators and localization."""
    excluded = {'rna_type', 'type', 'parent', 'node_tree', *exclude}
    for prop in source.bl_rna.properties:
        key = prop.identifier
        if key in excluded or prop.is_readonly or prop.type == 'COLLECTION':
            continue
        value = getattr(source, key)
        if prop.type == 'POINTER' and value is not None and not isinstance(value, bpy.types.ID):
            continue
        try:
            if getattr(prop, 'is_array', False):
                value = tuple(value)
            setattr(target, key, value)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            # Display-only and version-specific RNA need not round-trip. Socket
            # topology and links are checked explicitly below.
            continue


def _copy_ramp(source, target):
    target.color_mode = source.color_mode
    target.interpolation = source.interpolation
    target.hue_interpolation = source.hue_interpolation
    while len(target.elements) > 2:
        target.elements.remove(target.elements[-1])
    for index, element in enumerate(source.elements):
        other = target.elements[index] if index < 2 else target.elements.new(element.position)
        other.position = element.position
        other.color = tuple(element.color)


def _copy_curve(source, target):
    target.initialize()
    _copy_properties(source, target)
    for a, b in zip(source.curves, target.curves):
        while len(b.points) > 2:
            b.points.remove(b.points[-2])
        for i, point in enumerate(a.points):
            other = b.points[i] if i < 2 else b.points.new(*point.location)
            other.location = point.location
            other.handle_type = point.handle_type
    target.update()


def _socket(source, destination, socket):
    """Resolve by identifier first, then index for regular material nodes."""
    index = list(source).index(socket)
    identifiers = [s for s in destination if s.identifier == socket.identifier]
    if len(identifiers) == 1:
        return identifiers[0]
    if index < len(destination):
        return destination[index]
    raise ValueError('Unsupported dynamic sockets in the source material.')


def _set_default(source, target):
    if not hasattr(source, 'default_value') or not hasattr(target, 'default_value'):
        return
    value = source.default_value
    try:
        target.default_value = tuple(value) if hasattr(value, '__len__') and not isinstance(value, str) else value
    except (TypeError, ValueError, AttributeError):
        pass


def _clone_tree(source, index, created, cache, stack, root=False, dimensions=None):
    if source.as_pointer() in stack:
        raise ValueError('The source material contains a recursive node group.')
    if source.animation_data and (source.animation_data.drivers or source.animation_data.action):
        raise ValueError('An animated shader cannot be imported safely. Use a static copy of the material.')
    if not root and source.as_pointer() in cache:
        return cache[source.as_pointer()]
    tree = bpy.data.node_groups.new('TSG Custom Layer %d · %s' % (index + 1, source.name), 'ShaderNodeTree')
    tree[_OWNED] = True
    tree['tsg_custom_layer_index'] = index
    created.append(tree)
    if not root:
        cache[source.as_pointer()] = tree
        # Copying the interface preserves original socket identifiers/order and
        # custom panels through Blender's own ID copy implementation.
        bpy.data.node_groups.remove(tree)
        created.pop()
        tree = source.copy()
        tree.use_fake_user = False
        tree.use_extra_user = False
        tree.name = 'TSG Custom Layer %d · %s' % (index + 1, source.name)
        tree[_OWNED] = True
        tree['tsg_custom_layer_index'] = index
        cache[source.as_pointer()] = tree
        created.append(tree)
        tree.nodes.clear()
    else:
        tree.interface.new_socket(name='Surface', in_out='OUTPUT', socket_type='NodeSocketShader')
        tree.interface.new_socket(name='Volume', in_out='OUTPUT', socket_type='NodeSocketShader')
        tree.interface.new_socket(name='Displacement', in_out='OUTPUT', socket_type='NodeSocketVector')
    if any(item.name == _SCALE_INPUT for item in tree.interface.items_tree):
        raise ValueError('The source material already contains an internal Terrain Styles input.')
    scale_socket = tree.interface.new_socket(name=_SCALE_INPUT, in_out='INPUT', socket_type='NodeSocketVector')
    scale_socket.default_value = (1, 1, 1)
    scale_socket.hide_value = True
    for name, kind, value in _RELIEF_INPUTS:
        if any(item.name == name for item in tree.interface.items_tree):
            raise ValueError('The source material already contains an internal Terrain Styles relief input.')
        socket = tree.interface.new_socket(name=name, in_out='INPUT', socket_type=kind)
        socket.default_value = value
        socket.hide_value = True
    node_map = {}
    local_stack = {*stack, source.as_pointer()}
    for source_node in source.nodes:
        if root and source_node.type == 'OUTPUT_MATERIAL':
            continue
        if source_node.type == 'SCRIPT':
            raise ValueError('Material layers do not support OSL Script nodes.')
        target = tree.nodes.new(source_node.bl_idname)
        _copy_properties(source_node, target)
        for key in source_node.keys():
            if key not in {'tsg_custom_edge_fade'}:
                try:
                    target[key] = source_node[key]
                except (TypeError, ValueError):
                    pass
        if source_node.type == 'GROUP' and source_node.node_tree:
            # Shoreline noise is in terrain meters, independent of layer tiling.
            if source_node.get('tsg_wet_shoreline_shader'):
                target.node_tree = source_node.node_tree
            else:
                target.node_tree = _clone_tree(source_node.node_tree, index, created, cache, local_stack, dimensions=dimensions)
        for name in ('texture_mapping', 'color_mapping', 'image_user'):
            if hasattr(source_node, name) and hasattr(target, name):
                _copy_properties(getattr(source_node, name), getattr(target, name))
        if hasattr(source_node, 'color_mapping') and hasattr(source_node.color_mapping, 'color_ramp'):
            _copy_ramp(source_node.color_mapping.color_ramp, target.color_mapping.color_ramp)
        if hasattr(source_node, 'color_ramp'):
            _copy_ramp(source_node.color_ramp, target.color_ramp)
        if hasattr(source_node, 'mapping') and isinstance(source_node.mapping, bpy.types.CurveMapping):
            _copy_curve(source_node.mapping, target.mapping)
        for src, dst in ((source_node.inputs, target.inputs), (source_node.outputs, target.outputs)):
            for socket in src:
                _set_default(socket, _socket(src, dst, socket))
        node_map[source_node] = target
    for src, dst in node_map.items():
        if src.parent in node_map:
            dst.parent = node_map[src.parent]
            dst.location = src.location
    for link in source.links:
        if link.from_node in node_map and link.to_node in node_map:
            a, b = node_map[link.from_node], node_map[link.to_node]
            tree.links.new(_socket(link.from_node.outputs, a.outputs, link.from_socket),
                           _socket(link.to_node.inputs, b.inputs, link.to_socket))
    input_node = next((node for node in tree.nodes if node.type == 'GROUP_INPUT'), None)
    if input_node is None:
        input_node = tree.nodes.new('NodeGroupInput')
        input_node.location = (-1200, 0)
    scale_output = next(socket for socket in input_node.outputs if socket.identifier == scale_socket.identifier)
    bump_height = input_node.outputs['__TSG_Custom_ReliefHeight']
    if root:
        engine = 'CYCLES' if bpy.context.scene.render.engine == 'CYCLES' else 'EEVEE'
        output = source.get_output_node(engine)
        if not output:
            raise ValueError('The material has no active Material Output for the current renderer.')
        kind, signal = source_height(source, output)
        if kind == 'CUSTOM':
            tree['tsg_dynamic_offset'] = True
        if kind == 'DISPLACEMENT':
            disp = output.inputs['Displacement'].links[0].from_node
            while disp.type == 'REROUTE':
                disp = disp.inputs[0].links[0].from_node
            if disp.inputs['Scale'].is_linked or disp.inputs['Midlevel'].is_linked:
                tree['tsg_dynamic_offset'] = True
            elif signal:
                # The nominal 0..1 height range is independent of projection.
                # A constant, untextured offset has no height variation.
                tree['tsg_height_span'] = abs(disp.inputs['Scale'].default_value)
        if signal:
            tree['tsg_height_kind'] = kind
            height = _socket(signal.node.outputs, node_map[signal.node].outputs, signal)
            if kind == 'DISPLACEMENT':
                choose = _node(tree, 'ShaderNodeMix', 'source_bump_height', index)
                choose.data_type = 'FLOAT'
                choose.location = (-850, -650)
                tree.links.new(input_node.outputs['__TSG_Use_Source_Height'], choose.inputs[0])
                tree.links.new(bump_height, choose.inputs[2])
                tree.links.new(height, choose.inputs[3])
                bump_height = choose.outputs[0]
    for node in list(tree.nodes):
        if node.type == 'GROUP' and node.node_tree and node.node_tree.get(_OWNED):
            tree.links.new(scale_output, node.inputs[_SCALE_INPUT])
            for name, _kind, _value in _RELIEF_INPUTS:
                port = bump_height if name == '__TSG_Custom_ReliefHeight' else input_node.outputs[name]
                tree.links.new(port, node.inputs[name])
    tiles = triplanar.candidates(tree) if dimensions else []
    layer_mapping.map_texture_inputs(tree, scale_output, input_node.outputs[_ANGLE], {img for img, _ in tiles})
    _add_bump_normals(tree, index, input_node, bump_height)
    if root:
        group_output = tree.nodes.new('NodeGroupOutput')
        group_output.location = (1100, 0)
        for name in ('Surface', 'Volume', 'Displacement'):
            socket = output.inputs.get(name)
            if socket and socket.is_linked:
                link = socket.links[0]
                # The compositing edge fade is applied only once, outside the
                # complete stack. Do not copy its effect from a source material.
                while link.from_node.get('tsg_custom_edge_fade') and link.from_node.inputs.get('Surface') and link.from_node.inputs['Surface'].is_linked:
                    link = link.from_node.inputs['Surface'].links[0]
                origin = node_map[link.from_node]
                tree.links.new(_socket(link.from_node.outputs, origin.outputs, link.from_socket), group_output.inputs[name])
        if kind == 'BUMP' and signal:
            generated = _node(tree, 'ShaderNodeDisplacement', 'bump_to_offset', index)
            generated.space = 'OBJECT'
            generated.location = (800, -500)
            tree.links.new(height, generated.inputs['Height'])
            tree.links.new(input_node.outputs['__TSG_Bump_To_Offset'], generated.inputs['Scale'])
            tree.links.new(input_node.outputs['__TSG_Bump_Midlevel'], generated.inputs['Midlevel'])
            tree.links.new(generated.outputs[0], group_output.inputs['Displacement'])
        if not output.inputs['Surface'].is_linked and not output.inputs['Volume'].is_linked:
            raise ValueError('The material has no Surface or Volume shader connected.')
    if tiles:
        planes = triplanar.Planes(tree, scale_output, input_node.outputs[_ANGLE], dimensions)
        for image, chain in tiles:
            planes.project(image, chain, _copy_properties)
    return tree


def source_height(nt, out):
    # Reuse the same mapped scalar, including the artist's color ramps and math.
    # A normal map alone contains directions, not an absolute height.
    if not nt or not out:
        return None, None
    def incoming(port):
        visited = set()
        while port and port.is_linked:
            link = port.links[0]
            node = link.from_node
            if node.type != 'REROUTE':
                return link.from_socket
            if node in visited:
                break
            visited.add(node)
            port = node.inputs[0]
        return None
    disp = incoming(out.inputs.get('Displacement'))
    if disp:
        if disp.node.type == 'DISPLACEMENT':
            return 'DISPLACEMENT', incoming(disp.node.inputs.get('Height'))
        return 'CUSTOM', None
    shader = incoming(out.inputs.get('Surface'))
    normal = incoming(shader.node.inputs.get('Normal')) if shader else None
    if normal and normal.node.type == 'BUMP':
        return 'BUMP', incoming(normal.node.inputs.get('Height'))
    return None, None


def _add_bump_normals(tree, index, inputs, bump_height):
    """Append relief to copied BSDF normals without replacing existing bump."""
    for shader in list(tree.nodes):
        normal = shader.inputs.get('Normal')
        if normal is None or not (shader.type.startswith('BSDF_') or shader.type == 'SUBSURFACE_SCATTERING'):
            continue
        bump = _node(tree, 'ShaderNodeBump', 'relief_bump', index, 'Additional Layer Bump')
        bump.location = (shader.location.x - 210, shader.location.y - 180)
        if normal.is_linked:
            tree.links.new(normal.links[0].from_socket, bump.inputs['Normal'])
        tree.links.new(bump_height, bump.inputs['Height'])
        tree.links.new(inputs.outputs['__TSG_Custom_BumpStrength'], bump.inputs['Strength'])
        tree.links.new(inputs.outputs['__TSG_Custom_BumpDistance'], bump.inputs['Distance'])
        tree.links.new(bump.outputs['Normal'], normal)


def _relief_graph(tree, group, index, dimensions=None):
    """Native height, extra displacement and source displacement in one layer."""
    coords = _node(tree, 'ShaderNodeTexCoord', 'relief_coordinates', index)
    scale = _node(tree, 'ShaderNodeVectorMath', 'relief_texture_scale', index)
    scale.operation = 'MULTIPLY'
    rotation = _node(tree, 'ShaderNodeVectorRotate', 'height_rotation', index)
    rotation.rotation_type = 'Z_AXIS'
    rotation.invert = True
    tree.links.new(coords.outputs['Object' if dimensions else 'UV'], rotation.inputs['Vector'])
    tree.links.new(rotation.outputs['Vector'], scale.inputs[0])
    image = _node(tree, 'ShaderNodeTexImage', 'relief_height_image', index, 'Layer Heightmap')
    image.interpolation = 'Cubic'
    image.extension = 'REPEAT'
    if dimensions:
        # Keep extra heightmaps in the very same frame as the surface.
        size = _node(tree, 'ShaderNodeCombineXYZ', 'plane_size', index)
        turn = _node(tree, 'ShaderNodeValue', 'plane_rotation', index)
        planes = triplanar.Planes(tree, size.outputs[0], turn.outputs[0], dimensions,
                                  origin=(-4100, -1800 - index*1600))
        tree.links.new(planes.position, rotation.inputs['Vector'])
        samples = planes.images(image, (), _copy_properties)
        for i in (1, 2):
            _tag(samples[i], 'plane_height_' + str(i), index)
        combined = planes.mix([tex.outputs['Color'] for tex in samples])
        _tag(combined.node, 'plane_height', index)
    else:
        tree.links.new(scale.outputs['Vector'], image.inputs['Vector'])
    noise = _node(tree, 'ShaderNodeTexNoise', 'relief_height_noise', index)
    tree.links.new(scale.outputs['Vector'], noise.inputs['Vector'])
    height = _node(tree, 'ShaderNodeMath', 'relief_height', index)
    height.operation = 'MULTIPLY'
    height.inputs[1].default_value = 1.0
    tree.links.new(height.outputs[0], group.inputs['__TSG_Custom_ReliefHeight'])
    extra = _node(tree, 'ShaderNodeDisplacement', 'relief_displacement', index, 'Layer Displacement')
    extra.space = 'OBJECT'
    tree.links.new(height.outputs[0], extra.inputs['Height'])
    native = _node(tree, 'ShaderNodeVectorMath', 'relief_source_displacement', index)
    native.operation = 'SCALE'
    tree.links.new(group.outputs['Displacement'], native.inputs[0])
    combined = _node(tree, 'ShaderNodeVectorMath', 'relief_total_displacement', index)
    combined.operation = 'ADD'
    tree.links.new(native.outputs['Vector'], combined.inputs[0])
    tree.links.new(extra.outputs['Displacement'], combined.inputs[1])
    if not group.node_tree.get('tsg_dynamic_offset'):
        return combined.outputs['Vector']
    # A linked scale or an arbitrary vector has no known nominal range.
    # Bound its magnitude without changing its direction.
    length = _node(tree, 'ShaderNodeVectorMath', 'relief_length', index)
    length.operation = 'LENGTH'
    tree.links.new(combined.outputs['Vector'], length.inputs[0])
    bound = _node(tree, 'ShaderNodeValue', 'relief_bound', index)
    denom = _math(tree, 'MAXIMUM', 'relief_denom', index, length.outputs['Value'], bound.outputs[0])
    ratio = _math(tree, 'DIVIDE', 'relief_ratio', index, bound.outputs[0], denom.outputs[0])
    limited = _node(tree, 'ShaderNodeVectorMath', 'relief_limited', index)
    limited.operation = 'SCALE'
    tree.links.new(combined.outputs['Vector'], limited.inputs[0])
    tree.links.new(ratio.outputs[0], limited.inputs['Scale'])
    return limited.outputs['Vector']


def _math(tree, operation, role, index, a=None, b=None):
    node = _node(tree, 'ShaderNodeMath', role, index)
    node.operation = operation
    for socket, value in ((node.inputs[0], a), (node.inputs[1], b)):
        if value is None:
            continue
        if isinstance(value, (int, float)):
            socket.default_value = value
        else:
            tree.links.new(value, socket)
    return node


def _mask_graph(tree, index, local_position):
    coords = _node(tree, 'ShaderNodeTexCoord', 'mask_coords', index)
    planar = _node(tree, 'ShaderNodeVectorMath', 'mask_axes', index)
    planar.operation = 'MULTIPLY'
    tree.links.new(coords.outputs['Object'], planar.inputs[0])
    distance = _node(tree, 'ShaderNodeVectorMath', 'mask_distance', index)
    distance.operation = 'LENGTH'
    tree.links.new(planar.outputs[0], distance.inputs[0])
    image = _node(tree, 'ShaderNodeTexImage', 'mask_image', index)
    image.extension = 'EXTEND'
    tree.links.new(coords.outputs['UV'], image.inputs['Vector'])
    channels = _node(tree, 'ShaderNodeSeparateColor', 'mask_rgb', index)
    tree.links.new(image.outputs['Color'], channels.inputs[0])
    terrain = _node(tree, 'ShaderNodeAttribute', 'terrain_mask', index)
    attr = _node(tree, 'ShaderNodeAttribute', 'mask_attribute', index)
    attr.attribute_type = 'GEOMETRY'
    return mask_curve(tree, index, local_position, terrain.outputs['Fac'])


def mask_curve(tree, index, local_position, terrain):
    """Common nodes for the shader preview and the vertex field."""
    combine = _math(tree, 'MULTIPLY', 'combine_masks', index, None, terrain)
    combine.use_clamp = True
    separate = _node(tree, 'ShaderNodeSeparateXYZ', 'mask_position', index)
    tree.links.new(local_position, separate.inputs[0])
    noise = _node(tree, 'ShaderNodeTexNoise', 'mask_noise', index)
    tree.links.new(local_position, noise.inputs['Vector'])
    centered = _math(tree, 'SUBTRACT', 'noise_center', index, noise.outputs['Fac'], .5)
    perturb = _math(tree, 'MULTIPLY', 'noise_amount', index, centered.outputs[0], 0.)
    primary = _math(tree, 'ADD', 'mask_primary', index, 1., perturb.outputs[0])
    mapping = _node(tree, 'ShaderNodeMapRange', 'mask_range', index)
    mapping.interpolation_type = 'SMOOTHSTEP'
    mapping.clamp = True
    mapping.inputs['To Min'].default_value = 0.
    mapping.inputs['To Max'].default_value = 1.
    tree.links.new(primary.outputs[0], mapping.inputs['Value'])
    invert = _math(tree, 'SUBTRACT', 'mask_invert', index, 1., mapping.outputs['Result'])
    factor = _math(tree, 'MULTIPLY', 'layer_factor', index, mapping.outputs['Result'], 1.)
    factor.use_clamp = True
    return factor.outputs[0]


# Append to preserve Blender's stored enum indices in previous scenes.
ZONES = ('low', 'high', 'rock', 'beach', 'lowground')
ZONE_MASK = {'low': masks.SHADER[masks.LOW], 'high': masks.SHADER[masks.HIGH],
             'rock': masks.SHADER[masks.ROCK], 'beach': masks.SHADER[masks.TRANSITION],
             'lowground': LOWGROUND}
ZONE_ITEMS = [(zone, zone.title(), '') for zone in ('global', *ZONES)]


def stack_for(settings, zone):
    return settings if zone == 'global' else getattr(settings, zone + '_stack')


def all_layers(settings):
    for zone in (*ZONES, 'global'):
        stack = stack_for(settings, zone)
        for slot, layer in enumerate(stack.layers):
            yield zone, slot, layer


def lowground_range(context, obj):
    # Evaluate only on request / first creation. Do not recalculate thresholds
    # every frame, or moving the camera would affect the texture transition.
    import numpy as np
    context.view_layer.update()
    mesh = obj.evaluated_get(context.evaluated_depsgraph_get()).data
    attr = mesh.attributes.get('tsg_height')
    if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT':
        return False
    values = np.empty(len(attr.data), dtype=np.float32)
    attr.data.foreach_get('value', values)
    # The optional water plane has no tsg_height data. Ignore its zero fill
    # when it is below the land or above it, including subdivided water.
    from .operators import modifier, socket, nodes_builder
    mod = modifier(obj)
    if mod and 'Show Water' in nodes_builder.input_ids(mod.node_group) and socket(mod, 'Show Water').value:
        actual = np.empty(len(values) * 3, dtype=np.float32)
        mesh.vertices.foreach_get('co', actual)
        values = values[(values != 0.) | (np.abs(actual[2::3]) < .00001)]
    values = values[np.isfinite(values)]
    if not len(values):
        return False
    floor, start, end, peak = np.percentile(values, [0, 20, 40, 100])
    span = peak - floor
    if span < .002:
        start, fade = peak, .1
    else:
        start = min(start, floor + .55 * span)
        end = min(max(end, start + .08 * span), floor + .72 * span)
        fade = max(.001, end - start)
    return float(start), float(fade)


def fit_lowground(context, obj):
    limits = lowground_range(context, obj)
    if not limits:
        return False
    obj.tsg_landscape.lowground_height, obj.tsg_landscape.lowground_fade = limits
    return True


# This boundary is shared by the region and mask picker. Sampling the stored
# pre-displacement grid avoids a feedback loop between height and relief.
def lowground_graph(tree):
    def attr(name, y):
        if tree.type == 'GEOMETRY':
            node = _node(tree, 'GeometryNodeInputNamedAttribute', 'lg_' + name, label=name)
            node.data_type = 'FLOAT'
            node.inputs['Name'].default_value = name
            node.location = (-3000, y)
            return node.outputs['Attribute']
        node = _node(tree, 'ShaderNodeAttribute', 'lg_' + name, label=name)
        node.attribute_name = name
        node.location = (-3000, y)
        return node.outputs['Fac']

    def descending(role, value, y):
        node = _node(tree, 'ShaderNodeMapRange', role, label='LowGround • ' + role)
        node.interpolation_type = 'SMOOTHERSTEP'
        node.clamp = True
        node.location = (-2700, y)
        tree.links.new(value, node.inputs['Value'])
        node.inputs['To Min'].default_value = 1.
        node.inputs['To Max'].default_value = 0.
        return node.outputs['Result']

    height = descending('lg_height', attr('tsg_height', -1200), -1200)
    slope = descending('lg_slope', attr('tsg_slope', -1500), -1500)
    zone = _math(tree, 'MULTIPLY', 'lg_profile', -1, height, slope)
    zone.location = (-2450, -1200)
    # Priority areas also remain excluded in Solo and mask preview.
    blocked = attr(masks.SHADER[masks.ROCK], -1800)
    for i, mask in enumerate((masks.outcrop.SHADER, masks.ROAD_SHADER, masks.SHADER[masks.BED],
                              masks.SHADER[masks.TRANSITION])):
        maximum = _math(tree, 'MAXIMUM', 'lg_exclude_' + str(i), -1,
                        blocked, attr(mask, -2020 - i * 220))
        maximum.location = (-2700 + i * 190, -1820 - i * 120)
        blocked = maximum.outputs[0]
    available = _math(tree, 'SUBTRACT', 'lg_available', -1, 1., blocked)
    available.location = (-1850, -1700)
    result = _math(tree, 'MULTIPLY', 'lg_region', -1, zone.outputs[0], available.outputs[0])
    result.label, result.location = 'LowGround', (-1620, -1400)
    result.use_clamp = True
    return result.outputs[0]


def update_lowground(nodes, settings):
    if 'lg_region' not in nodes:
        return
    height = nodes['lg_height']
    height.inputs['From Min'].default_value = settings.lowground_height
    height.inputs['From Max'].default_value = settings.lowground_height + settings.lowground_fade
    # tsg_slope is stored as 1 - normal.z. UI angles are in radians.
    slope = nodes['lg_slope']
    slope.inputs['From Min'].default_value = 1. - math.cos(settings.lowground_slope)
    slope.inputs['From Max'].default_value = 1. - math.cos(min(
        math.pi / 2, settings.lowground_slope + settings.lowground_slope_fade))




def prepare_masks(tree, settings):
    layers = [layer for _, _, layer in all_layers(settings) if layer.material]
    if not layers:
        return None
    seen = set()
    for layer in layers:
        if not layer.uid or layer.uid in seen:
            layer.uid = uuid4().hex
        seen.add(layer.uid)
    indices = {layer.uid: index for index, layer in enumerate(layers)}
    geometry = _node(tree, 'ShaderNodeNewGeometry', 'terrain_geometry')
    transform = _node(tree, 'ShaderNodeVectorTransform', 'local_position')
    transform.vector_type = 'POINT'
    transform.convert_from = 'WORLD'
    transform.convert_to = 'OBJECT'
    tree.links.new(geometry.outputs['Position'], transform.inputs['Vector'])
    normal = _node(tree, 'ShaderNodeVectorTransform', 'local_normal')
    normal.vector_type = 'NORMAL'
    normal.convert_from = 'WORLD'
    normal.convert_to = 'OBJECT'
    tree.links.new(geometry.outputs['Normal'], normal.inputs['Vector'])
    position, direction = transform.outputs['Vector'], normal.outputs['Vector']
    if any(_project(layer, zone) for zone, _, layer in all_layers(settings) if layer.material):
        position, direction = triplanar.surface_frame(tree, position, direction, (-3450, 1100))
    separate = _node(tree, 'ShaderNodeSeparateXYZ', 'slope_z')
    tree.links.new(direction, separate.inputs[0])
    absolute = _math(tree, 'ABSOLUTE', 'slope_abs', -1, separate.outputs['Z'])
    clamp = _math(tree, 'MINIMUM', 'slope_clamp', -1, absolute.outputs[0], 1.)
    angle = _math(tree, 'ARCCOSINE', 'slope_angle', -1, clamp.outputs[0])
    _math(tree, 'MULTIPLY', 'slope_degrees', -1, angle.outputs[0], 180. / math.pi)
    return indices, position, lowground_graph(tree)


def _blend_channels(tree, index, inputs, group, layer_displacement, factor, prefix=''):
    surface, volume, displacement = inputs
    mix = _node(tree, 'ShaderNodeMixShader', prefix + 'surface_mix', index)
    mix.location = (600 + index * 220, 100)
    tree.links.new(factor, mix.inputs[0])
    tree.links.new(surface, mix.inputs[1])
    tree.links.new(group.outputs['Surface'], mix.inputs[2])
    surface = mix.outputs[0]
    mix_volume = _node(tree, 'ShaderNodeMixShader', prefix + 'volume_mix', index)
    tree.links.new(factor, mix_volume.inputs[0])
    if volume is not None:
        tree.links.new(volume, mix_volume.inputs[1])
    tree.links.new(group.outputs['Volume'], mix_volume.inputs[2])
    volume = mix_volume.outputs[0]
    mix_disp = _node(tree, 'ShaderNodeMix', prefix + 'displacement_mix', index)
    mix_disp.data_type = 'VECTOR'
    inputs = {socket.identifier: socket for socket in mix_disp.inputs if socket.enabled}
    tree.links.new(factor, inputs['Factor_Float'])
    if displacement is not None:
        tree.links.new(displacement, inputs['A_Vector'])
    tree.links.new(layer_displacement, inputs['B_Vector'])
    displacement = next(s for s in mix_disp.outputs if s.identifier == 'Result_Vector')
    return surface, volume, displacement


def _project(layer, zone):
    return layer.projection == 'TRIPLANAR' or (layer.projection == 'AUTO' and zone == 'rock')


def _dimensions(obj):
    # The original grid spans one UV tile. Height is deliberately absent.
    from .operators import modifier, socket
    mod = modifier(obj)
    if not mod and 'tsg_mesh_span' in obj:
        return tuple(obj['tsg_mesh_span'])
    return tuple(max(.0001, socket(mod, 'Size ' + axis).value) for axis in 'XY')


def blend_stack(tree, stack, created, masks_data, inputs, region=None, fill_ground=False, zone='global'):
    underlay = None
    indices, position, lowground = masks_data
    for layer in stack.layers:
        source = layer.material
        if source is None:
            continue
        index = indices[layer.uid]
        if source.get('tsg_layered') or source.get('tsg_outcrop_surface'):
            raise ValueError('A material layer composite cannot be nested inside another layer.')
        if source.node_tree is None:
            raise ValueError('Material %s has no node shader.' % source.name)
        group = _node(tree, 'ShaderNodeGroup', 'source_shader', index, source.name)
        size = _dimensions(stack.id_data)
        group['tsg_relief_size'] = size
        dimensions = size if _project(layer, zone) else None
        group.node_tree = _clone_tree(source.node_tree, index, created, {}, set(),
                                      root=True, dimensions=dimensions)
        if dimensions:
            group['tsg_plane_size'] = dimensions
        group['layer_uid'] = layer.uid
        group.location = (250, -index * 440)
        layer_displacement = _relief_graph(tree, group, index, dimensions)
        factor = _mask_graph(tree, index, position)
        if region is not None:
            coverage = _math(tree, 'MULTIPLY', 'regional_factor', index, factor, region)
            group['region_attribute'] = LOWGROUND if region == lowground else region.node.attribute_name
            if fill_ground and underlay is None:
                # The first full soil is also the surface outside the lowland mask.
                # Share its mapped shader and displacement, including their strength.
                fill = _math(tree, 'MULTIPLY', 'ground_factor', index, factor, 0.)
                underlay = _blend_channels(tree, index, inputs, group, layer_displacement,
                                           fill.outputs[0], 'ground_')
                _math(tree, 'MAXIMUM', 'ground_preview', index, coverage.outputs[0], fill.outputs[0])
        inputs = _blend_channels(tree, index, inputs, group, layer_displacement, factor)
    return inputs, underlay


def finish_layers(obj, material, output, created, masks_data, volume):
    if not masks_data:
        return
    tree = material.node_tree
    surface = output.inputs['Surface'].links[0].from_socket
    relief = output.inputs['Displacement'].links
    displacement = relief[0].from_socket if relief else None
    (surface, volume, displacement), _ = blend_stack(
        tree, obj.tsg_landscape, created, masks_data, (surface, volume, displacement))
    preview = _node(tree, 'ShaderNodeEmission', 'mask_preview', label='Mask preview')
    switch = _node(tree, 'ShaderNodeMixShader', 'preview_switch', label='Material / Mask')
    preview.location = (output.location.x, -300)
    switch.location = output.location.copy()
    output.location.x += 240
    tree.links.new(surface, switch.inputs[1])
    tree.links.new(preview.outputs[0], switch.inputs[2])
    tree.links.new(switch.outputs[0], output.inputs['Surface'])
    if volume is not None:
        tree.links.new(volume, output.inputs['Volume'])
    if displacement is not None:
        tree.links.new(displacement, output.inputs['Displacement'])
    _update_nodes(obj, material)

def _roles(tree, index):
    return {node.get('tsg_custom_role'): node for node in tree.nodes if node.get('tsg_custom_layer_index') == index}


def _connect(tree, port, value):
    if value is None:
        for link in list(port.links):
            tree.links.remove(link)
        port.default_value = 1.
    elif not port.is_linked or port.links[0].from_socket != value:
        tree.links.new(value, port)


def configure_mask(tree, nodes, layer, settings, zone, region, rock_base, signal, *, underlay=True):
    """Match Preview Mask, including Solo, base layers and regional exclusions."""
    mode = layer.mask_mode
    noise = nodes['mask_noise']
    if zone != 'global' or layer.get('tsg_noise_4d'):
        noise.noise_dimensions = '4D'
        noise.inputs['W'].default_value = layer.noise_seed * .731
    nodes['mask_noise'].inputs['Scale'].default_value = layer.noise_scale
    nodes['mask_noise'].inputs['Detail'].default_value = layer.noise_detail
    nodes['noise_amount'].inputs[1].default_value = 0. if mode == 'FULL' else layer.noise_amount
    _connect(tree, nodes['mask_primary'].inputs[0], signal)
    mapping = nodes['mask_range']
    lower = min(layer.mask_min, layer.mask_max)
    upper = max(layer.mask_min, layer.mask_max)
    # A nonzero minimum interval avoids NaNs for equal endpoints. Falloff
    # is a radius around the chosen threshold interval in mask units.
    lower -= layer.falloff if mode in {'HEIGHT', 'SLOPE', 'NOISE'} else 0.
    upper += layer.falloff if mode in {'HEIGHT', 'SLOPE', 'NOISE'} else 0.
    mapping.inputs['From Min'].default_value = 0. if mode == 'FULL' else lower
    mapping.inputs['From Max'].default_value = 1. if mode == 'FULL' else max(lower + 1e-6, upper)
    if mode == 'DISTANCE':
        mapping.inputs['From Min'].default_value = layer.radius
        mapping.inputs['From Max'].default_value = layer.radius + max(.0001, layer.fade)
    mapping.interpolation_type = layer.easing
    inverted = (mode == 'DISTANCE') != (layer.invert and mode != 'FULL')
    mask = nodes['mask_invert'].outputs[0] if inverted else mapping.outputs['Result']
    # A regional stack already multiplies by its geometry mask at its output.
    stack = stack_for(settings, zone)
    solo = stack.solo_uid if zone != 'global' else ''
    isolated = bool(solo and solo == layer.uid)
    same_region = layer.combine == 'MULTIPLY' and layer.terrain_mask == region
    if 'ground_factor' in nodes:
        full_soil = mode == 'FULL' and (layer.combine == 'NONE' or same_region)
        nodes['ground_factor'].inputs[1].default_value = float(underlay and settings.fill_ground and (full_soil or isolated))
    if layer.combine != 'NONE' and not same_region and 'combine_masks' in nodes:
        combine = nodes['combine_masks']
        if combine.operation != layer.combine:
            combine.operation = layer.combine
        _connect(tree, combine.inputs[0], mask)
        mask = combine.outputs[0]
    ready = ((mode != 'DISTANCE' or layer.center is not None) and
             (mode != 'IMAGE' or layer.mask_image is not None))
    factor = nodes['layer_factor']
    # Fill inside the existing regional mix only, including its displacement.
    foundation = zone == 'rock' and not solo and layer.uid == rock_base
    _connect(tree, factor.inputs[0], None if isolated or foundation else mask)
    mixing = bool(layer.material) and (zone == 'global' or stack.enabled)
    if solo:
        factor.inputs[1].default_value = float(mixing and isolated)
    elif foundation:
        factor.inputs[1].default_value = float(mixing)
    else:
        factor.inputs[1].default_value = layer.strength if mixing and layer.enabled and ready else 0.


def _update_nodes(obj, material):
    settings = obj.tsg_landscape
    tree = material.node_tree
    indices, by_index = {}, {}
    for node in tree.nodes:
        role = node.get('tsg_custom_role')
        if role:
            index = node.get('tsg_custom_layer_index')
            by_index.setdefault(index, {})[role] = node
            if role == 'source_shader':
                indices[node.get('layer_uid')] = index
    if not indices:
        return
    shared = by_index[-1]
    rock_base = next((item.uid for item in settings.rock_stack.layers
                      if item.enabled and item.material and item.uid in indices), None) if settings.fill_rock else None
    update_lowground(shared, settings)
    slope = shared['slope_degrees'].outputs[0]
    switch = shared.get('preview_switch')
    if switch:
        switch.inputs[0].default_value = 0.
    for zone, slot, layer in all_layers(settings):
        if layer.uid not in indices:
            continue
        index = indices[layer.uid]
        nodes = by_index[index]
        if 'source_shader' not in nodes:
            continue
        if 'mask_coords' not in nodes and (layer.mask_mode in {'DISTANCE', 'IMAGE'} or layer.combine != 'NONE'):
            continue  # Older material graphs gain these nodes on Apply Materials.
        source = nodes['source_shader']
        # Existing Object/BOX materials already have a physical tile size.
        # Apply their layer multiplier in Z as well without remapping them.
        sz = math.sqrt(layer.scale_x * layer.scale_y) if 'tsg_plane_size' in source else 1.
        source.inputs[_SCALE_INPUT].default_value = (layer.scale_x, layer.scale_y, sz)
        if _ANGLE in source.inputs:
            source.inputs[_ANGLE].default_value = layer.rotation
            nodes['height_rotation'].inputs['Angle'].default_value = layer.rotation
        _update_relief(tree, nodes, source, layer)
        nodes['mask_attribute'].attribute_name = layer.mask_name
        mode = layer.mask_mode
        if 'mask_coords' in nodes:
            nodes['mask_coords'].object = layer.center if mode == 'DISTANCE' else None
            nodes['mask_axes'].inputs[1].default_value = (1., 1., 0. if layer.planar else 1.)
            nodes['mask_image'].image = layer.mask_image if mode == 'IMAGE' else None
            nodes['terrain_mask'].attribute_name = layer.terrain_mask
            if 'lg_region' in shared:
                socket = (shared['lg_region'].outputs[0] if layer.terrain_mask == LOWGROUND
                          else nodes['terrain_mask'].outputs['Fac'])
                _connect(tree, nodes['combine_masks'].inputs[1], socket)
        signal = None
        if mode == 'DISTANCE':
            signal = nodes['mask_distance'].outputs['Value']
        elif mode == 'IMAGE':
            output = nodes['mask_image'] if layer.channel in {'Color', 'Alpha'} else nodes['mask_rgb']
            signal = output.outputs[layer.channel]
        elif mode != 'FULL':
            signal = {'HEIGHT': nodes['mask_position'].outputs['Z'], 'SLOPE': slope,
                      'NOISE': nodes['mask_noise'].outputs['Fac'],
                      'ATTRIBUTE': nodes['mask_attribute'].outputs['Fac']}[mode]
        configure_mask(tree, nodes, layer, settings, zone, source.get('region_attribute'), rock_base, signal)
        if (switch and settings.preview_mask and settings.preview_zone == zone
                and stack_for(settings, zone).active_index == slot):
            coverage = nodes.get('ground_preview') or nodes.get('regional_factor', nodes['layer_factor'])
            tree.links.new(coverage.outputs[0], shared['mask_preview'].inputs['Color'])
            switch.inputs[0].default_value = 1.
    obj.update_tag(refresh={'DATA'})


def _relief_limit(layer, size):
    if not size or not layer.rock_relief_limit:
        return 0.
    tile = min(size[0] / layer.scale_x, size[1] / layer.scale_y)
    return tile * layer.rock_relief_limit / 100.


def _update_relief(tree, nodes, source, layer):
    """Edit only native sockets; no graph copies are made by numeric controls."""
    nodes['relief_texture_scale'].inputs[1].default_value = (layer.scale_x, layer.scale_y, 1.)
    if 'plane_size' in nodes:
        width, depth = source['tsg_plane_size']
        x, y = layer.scale_x / width, layer.scale_y / depth
        nodes['relief_texture_scale'].inputs[1].default_value = (x, y, math.sqrt(x*y))
        nodes['plane_size'].inputs[0].default_value = layer.scale_x
        nodes['plane_size'].inputs[1].default_value = layer.scale_y
        nodes['plane_size'].inputs[2].default_value = 1.
        nodes['plane_rotation'].outputs[0].default_value = layer.rotation
        for i in (1, 2):
            nodes['plane_height_' + str(i)].image = layer.height_image
    nodes['relief_height_image'].image = layer.height_image
    nodes['relief_height_noise'].inputs['Scale'].default_value = layer.height_noise_scale
    nodes['relief_height_noise'].inputs['Detail'].default_value = layer.height_noise_detail
    selected = nodes['relief_height'].inputs[0]
    for link in list(selected.links):
        tree.links.remove(link)
    valid_height = layer.height_source == 'NOISE' or (layer.height_source == 'IMAGE' and layer.height_image is not None)
    if valid_height:
        image = (next(s for s in nodes['plane_height'].outputs if s.enabled)
                 if 'plane_height' in nodes else nodes['relief_height_image'].outputs['Color'])
        output = (image if layer.height_source == 'IMAGE'
                  else nodes['relief_height_noise'].outputs['Fac'])
        tree.links.new(output, selected)
    else:
        selected.default_value = 0.0
    kind = source.node_tree.get('tsg_height_kind')
    native_height = layer.height_source == 'SOURCE' and kind == 'DISPLACEMENT'
    from_bump = kind == 'BUMP' and layer.height_source == 'SOURCE' and layer.bump_to_offset
    gain = 1. if kind == 'BUMP' else layer.source_displacement_scale
    scale = layer.displacement_scale if valid_height or from_bump else 0.
    limit = _relief_limit(layer, source.get('tsg_relief_size', source.get('tsg_plane_size')))
    if 'relief_limited' in nodes:
        nodes['relief_bound'].outputs[0].default_value = limit
        nodes['relief_limited'].mute = not limit
    elif limit:
        # Share the allowance across the source and extra height. One uniform
        # factor preserves the ratio, sign, midlevels and fine relief of both.
        span = source.node_tree.get('tsg_height_span', 0.) * gain + abs(scale)
        if span > limit:
            factor = limit / span
            if kind != 'BUMP':
                gain *= factor
            scale *= factor
    if '__TSG_Use_Source_Height' in source.inputs:
        source.inputs['__TSG_Use_Source_Height'].default_value = float(native_height)
        source.inputs['__TSG_Bump_To_Offset'].default_value = scale if from_bump else 0.
        source.inputs['__TSG_Bump_Midlevel'].default_value = layer.displacement_midlevel
    source.inputs['__TSG_Custom_BumpStrength'].default_value = (
        layer.bump_strength if (valid_height or native_height) and layer.bump_enabled else 0.)
    source.inputs['__TSG_Custom_BumpDistance'].default_value = layer.bump_distance
    extra = nodes['relief_displacement']
    extra.inputs['Scale'].default_value = scale if valid_height and layer.displacement_enabled else 0.
    extra.inputs['Midlevel'].default_value = layer.displacement_midlevel
    nodes['relief_source_displacement'].inputs['Scale'].default_value = gain if layer.displacement_enabled else 0.
    seen = set()
    def update_bump(group):
        if group.as_pointer() in seen:
            return
        seen.add(group.as_pointer())
        for node in group.nodes:
            if node.get('tsg_custom_role') == 'relief_bump':
                node.invert = layer.bump_invert
            elif node.type == 'GROUP' and node.node_tree and node.node_tree.get(_OWNED):
                update_bump(node.node_tree)
    update_bump(source.node_tree)


# A numeric edit can update sockets in place. A different source or order
# requires a new graph. Defer that work until Blender finishes editing RNA.
_pending = {}
_errors = {}


def stack_key(settings):
    return json.dumps([(zone, layer.uid, layer.material.name_full, 4, _project(layer, zone))
                       for zone, _, layer in all_layers(settings) if layer.material])


def needs_refresh(obj):
    mat = obj.active_material
    key = stack_key(obj.tsg_landscape)
    if not mat or not mat.get('tsg_layered'):
        return key != '[]'
    if key != '[]' and not mat.get('tsg_lowground_ready'):
        return True
    return mat.get('tsg_stack_key', '[]') != key or (
        key == '[]' and 'tsg_stack_key' not in mat and
        any(n.get('layer_uid') for n in mat.node_tree.nodes))


def clear_refresh(obj):
    _pending.pop(obj.session_uid, None)
    _errors.pop(obj.session_uid, None)


def _flush_refresh():
    # Keep only integer IDs between events. Undo or closing a file may
    # invalidate the objects that triggered the callback.
    jobs = dict(_pending)
    _pending.clear()
    if not jobs:
        return None
    obj = getattr(bpy.context, 'active_object', None)
    if not obj or obj.session_uid not in jobs:
        return None
    mat = obj.active_material
    if (jobs[obj.session_uid] != (mat.session_uid if mat else 0) or
            obj.mode != 'OBJECT' or not obj.is_editable or
            not bpy.ops.object.tsg_apply_layers.poll() or not needs_refresh(obj)):
        return None
    try:
        if bpy.ops.object.tsg_apply_layers('EXEC_DEFAULT', True) != {'FINISHED'}:
            raise RuntimeError('Apply Materials')
    except RuntimeError as exc:
        _errors[obj.session_uid] = str(exc)
        print('Terrain Styles:', exc)
    return None


def cancel_refresh():
    if bpy.app.timers.is_registered(_flush_refresh):
        bpy.app.timers.unregister(_flush_refresh)
    _pending.clear()
    _errors.clear()


def queue_refresh(obj):
    if not obj or obj != getattr(bpy.context, 'active_object', None) or obj.mode != 'OBJECT':
        return
    clear_refresh(obj)
    if not needs_refresh(obj):
        return
    mat = obj.active_material
    _pending[obj.session_uid] = mat.session_uid if mat else 0
    if not bpy.app.timers.is_registered(_flush_refresh):
        bpy.app.timers.register(_flush_refresh, first_interval=.18)


_restoring = set()

def _source_changed(self, context):
    if self.id_data.session_uid in _restoring:
        return
    if self.uid:
        obj = self.id_data
        for zone in ZONES:
            stack = stack_for(obj.tsg_landscape, zone)
            if stack.solo_uid == self.uid and not self.material:
                stack.solo_uid = ''
        _sync_scatter(obj)
        queue_refresh(obj)


def _sync_scatter(obj, uid=None):
    from . import material_scatter
    material_scatter.sync(obj, uid)


def _mask_updated(self, context):
    if self.id_data.session_uid in _restoring or not self.uid:
        return
    if self.scatter_group:
        _sync_scatter(self.id_data, self.uid)
    _controls_updated(self, context)


def _visibility_changed(self, context):
    if self.id_data.session_uid in _restoring:
        return
    if not self.uid:
        return
    for zone in ZONES:
        stack = stack_for(self.id_data.tsg_landscape, zone)
        if stack.solo_uid and any(item.uid == self.uid for item in stack.layers):
            stack.solo_uid = ''
            break
    else:
        _sync_scatter(self.id_data)
        _controls_updated(self, context)
    queue_refresh(self.id_data)


def _controls_updated(self, context):
    if self.id_data.session_uid in _restoring:
        return
    obj = self.id_data
    material = obj.active_material
    if isinstance(self, TSG_Custom_MaterialLayer) and not self.uid:
        return
    if not isinstance(self, TSG_Custom_MaterialLayer):
        _sync_scatter(obj)
    if material and material.get('tsg_layered') and material.get('tsg_custom_owner') == obj:
        if not any(other != obj and other.active_material == material for other in bpy.data.objects if other.type == 'MESH'):
            _update_nodes(obj, material)


def _allowed(self, material):
    return not (material.get('tsg_layered') or material.get('tsg_outcrop_surface'))


class TSG_Custom_MaterialLayer(bpy.types.PropertyGroup):
    uid: StringProperty()
    scatter_group: StringProperty(options={'HIDDEN'})
    material: PointerProperty(name='Material', type=bpy.types.Material, poll=_allowed, update=_source_changed)
    enabled: BoolProperty(name='Show Layer', default=True, update=_visibility_changed)
    strength: FloatProperty(name='Mix Strength', default=1., min=0., max=1., update=_mask_updated)
    projection: EnumProperty(name='Projection', items=(
        ('AUTO', 'Auto', 'Use triplanar mapping for Rock and the original mapping for other regions'),
        ('TRIPLANAR', 'Triplanar', 'Project tiling UV textures from three directions based on surface slope'),
        ('ORIGINAL', 'Original', 'Use the original mapping of the source material')),
        default='AUTO', update=_source_changed)
    rotation: FloatProperty(name='Rotation Z', subtype='ANGLE', update=_controls_updated)
    noise_seed: IntProperty(name='Noise Seed', default=0, min=0, max=100000, update=_mask_updated)
    scale_x: FloatProperty(name='Scale X', description='Scale texture coordinates along X. Higher values make the pattern smaller', default=1., min=.0001, soft_max=20., update=_controls_updated)
    scale_y: FloatProperty(name='Scale Y', description='Scale texture coordinates along Y. Higher values make the pattern smaller', default=1., min=.0001, soft_max=20., update=_controls_updated)
    height_source: EnumProperty(name='Relief Source', items=(
        ('SOURCE', 'Original Shader', 'Keep the source material’s original bump and displacement'),
        ('IMAGE', 'Heightmap', 'Use an image for additional bump and displacement'),
        ('NOISE', 'Procedural Noise', 'Generate procedural height without an image')),
        default='SOURCE', update=_controls_updated)
    height_image: PointerProperty(name='Layer Heightmap', type=bpy.types.Image, update=_controls_updated)
    height_noise_scale: FloatProperty(name='Relief Frequency', default=5., min=.0001, soft_max=50., update=_controls_updated)
    height_noise_detail: FloatProperty(name='Relief Detail', default=3., min=0., max=15., update=_controls_updated)
    bump_enabled: BoolProperty(name='Additional Bump', default=False, update=_controls_updated)
    bump_strength: FloatProperty(name='Bump Strength', default=.2, min=0., max=1., update=_controls_updated)
    bump_distance: FloatProperty(name='Bump Distance', default=.1, min=0., soft_max=1., update=_controls_updated)
    bump_invert: BoolProperty(name='Invert Bump', default=False, update=_controls_updated)
    bump_to_offset: BoolProperty(name='Bump Height → Displacement', default=False, update=_controls_updated,
        description='Also use the source Bump node’s Height signal to displace the surface')
    displacement_enabled: BoolProperty(name='Layer Displacement', default=True, update=_controls_updated)
    # Keep the original RNA key so saved values and animation paths survive.
    rock_relief_limit: FloatProperty(
        name='Relief Limit (%)', default=5., min=0., max=100., soft_max=20., precision=2,
        description='Displacement range as a percentage of the shorter tile dimension before the global multiplier. '
                    'For custom vectors, this limits displacement length. Set to 0 to disable the limit',
        update=_controls_updated)
    source_displacement_scale: FloatProperty(name='Original Displacement Strength', default=1., min=0., soft_max=5., update=_controls_updated)
    displacement_scale: FloatProperty(name='Displacement Scale', default=.1, soft_min=-1., soft_max=1., update=_controls_updated)
    displacement_midlevel: FloatProperty(name='Displacement Midlevel', default=.5, min=0., max=1., update=_controls_updated)
    mask_mode: EnumProperty(name='Mask', items=(('FULL', 'Entire Surface', ''), ('HEIGHT', 'Height', 'Local surface height'), ('SLOPE', 'Slope', 'Surface angle in degrees'), ('NOISE', 'Noise', 'Irregular procedural mask'), ('ATTRIBUTE', 'Attribute / Vertex Group', 'Named attribute or painted vertex group'),
        ('DISTANCE', 'Distance from Object', 'In the selected object’s coordinate space'),
        ('IMAGE', 'Image / RGBA', 'Use terrain UVs for the mask')), default='FULL', update=_mask_updated)
    center: PointerProperty(type=bpy.types.Object, name='Center', update=_mask_updated)
    planar: BoolProperty(name='Ignore Height', default=True, update=_mask_updated)
    radius: FloatProperty(name='Radius', default=1., min=0., update=_mask_updated)
    fade: FloatProperty(name='Transition Width', default=.5, min=.0001, update=_mask_updated)
    mask_image: PointerProperty(type=bpy.types.Image, name='Image', update=_mask_updated)
    channel: EnumProperty(name='Channel', items=[(name, label, '') for name, label in
        [('Color','Brightness'), ('Red','R'), ('Green','G'), ('Blue','B'), ('Alpha','A')]], update=_mask_updated)
    easing: EnumProperty(name='Transition', items=[
        ('SMOOTHSTEP', 'Smooth', ''), ('LINEAR', 'Linear', ''), ('SMOOTHERSTEP', 'Smoother', '')],
        update=_mask_updated)
    combine: EnumProperty(name='Terrain Mask', items=[
        ('NONE', 'Unrestricted', ''), ('MULTIPLY', 'Intersect', 'A × B'),
        ('SUBTRACT', 'Subtract', 'A − B'), ('MAXIMUM', 'Union', 'Maximum of A and B')],
        update=_mask_updated)
    terrain_mask: EnumProperty(name='Region', items=TERRAIN_MASKS, update=_mask_updated)
    mask_name: StringProperty(name='Mask Name', default='tsg_layer_lowlands', update=_mask_updated)
    mask_min: FloatProperty(name='From', default=0., update=_mask_updated)
    mask_max: FloatProperty(name='To', default=1., update=_mask_updated)
    falloff: FloatProperty(name='Transition Margin', description='Extend the smooth transition by this amount in mask units. Attributes use the exact From and To limits', default=.1, min=0., soft_max=2., update=_mask_updated)
    invert: BoolProperty(name='Invert Mask', default=False, update=_mask_updated)
    noise_scale: FloatProperty(name='Noise Scale', default=2., min=.0001, soft_max=20., update=_mask_updated)
    noise_detail: FloatProperty(name='Noise Detail', default=2., min=0., max=15., update=_mask_updated)
    noise_amount: FloatProperty(name='Transition Irregularity', description='Add centered noise to the mask value before smoothing the transition', default=0., min=0., soft_max=1., update=_mask_updated)


# Apply explicitly to additions, not RNA defaults: old .blend files omit
# unchanged properties and must keep their original interpretation.
def mask_defaults(layer):
    layer['tsg_noise_4d'] = True
    layer.mask_mode = 'NOISE'
    layer.mask_min, layer.mask_max = .40, .50
    layer.falloff = .15
    layer.easing = 'SMOOTHERSTEP'
    layer.invert = False
    layer.noise_amount = 1.
    layer.noise_scale = .50
    layer.noise_detail = 1.
    layer.noise_seed = 1
    layer.combine = 'NONE'


class TSG_PG_zone_stack(bpy.types.PropertyGroup):
    solo_uid: StringProperty(default='', update=_controls_updated)
    enabled: BoolProperty(name='Blend Custom Materials', default=True, update=_controls_updated)
    layers: CollectionProperty(type=TSG_Custom_MaterialLayer)
    active_index: IntProperty(default=0, min=0, update=_controls_updated)


class TSG_OT_custom_layer(bpy.types.Operator):
    bl_idname = 'object.tsg_custom_layer'
    bl_label = 'Edit custom material layers'
    bl_options = {'REGISTER', 'UNDO'}
    zone: EnumProperty(items=ZONE_ITEMS, default='global')
    index: IntProperty(default=-1, options={'SKIP_SAVE', 'HIDDEN'})
    action: EnumProperty(items=[(key, key.title(), '') for key in ('ADD', 'REMOVE', 'UP', 'DOWN', 'COPY', 'PREVIEW', 'SOLO', 'DEFAULT_MASK', 'FIT_GROUND', 'SCATTER', 'UNLINK')])

    @classmethod
    def description(cls, context, properties):
        return {
            'FIT_GROUND': 'Estimate lowland height and transition width from the current terrain',
            'DEFAULT_MASK': 'Reset noise only for the selected layer. Keep its material and relief settings',
            'ADD': 'Add a material to the list',
            'REMOVE': 'Remove the selected layer',
            'UP': 'Move the layer up',
            'DOWN': 'Move the layer down',
            'COPY': 'Duplicate the selected layer and its settings',
            'SOLO': 'Show only the selected material across the region without its internal mask. Click again to restore the blend',
            'PREVIEW': 'Toggle the selected layer’s mask preview',
            'SCATTER': 'Create or select a live Geo-Scatter vertex group for this material mask',
            'UNLINK': 'Remove the Geo-Scatter group and keep the material layer',
        }[properties.action]

    @classmethod
    def poll(cls, context):
        from .operators import has_landscape
        return has_landscape(context.active_object) and context.active_object.mode == 'OBJECT'

    def execute(self, context):
        terrain = context.active_object.tsg_landscape
        settings = stack_for(terrain, self.zone)
        layers = settings.layers
        index = settings.active_index
        if self.action == 'SCATTER' and self.index >= 0:
            index = self.index
        if self.action in {'SCATTER', 'UNLINK', 'REMOVE'}:
            if not 0 <= index < len(layers):
                return {'CANCELLED'}
            from . import material_scatter
            layer = layers[index]
            try:
                if self.action == 'SCATTER':
                    name = material_scatter.create(context.active_object, self.zone, layer)
                    if settings.active_index != index:
                        settings.active_index = index
                    self.report({'INFO'}, 'Geo-Scatter mask: ' + name)
                    return {'FINISHED'}
                material_scatter.remove(context.active_object, layer.uid, layer.scatter_group)
                layer.scatter_group = ''
                if self.action == 'UNLINK':
                    return {'FINISHED'}
            except (ValueError, RuntimeError, KeyError) as exc:
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
        if self.action == 'FIT_GROUND':
            if self.zone != 'lowground' or not fit_lowground(context, context.active_object):
                self.report({'WARNING'}, 'Terrain height data is missing. Set the height manually.')
                return {'CANCELLED'}
            return {'FINISHED'}
        if self.action == 'PREVIEW':
            from . import vegetation
            vegetation.stop_preview(context.active_object)
            enable = not (terrain.preview_mask and terrain.preview_zone == self.zone)
            terrain.preview_zone = self.zone
            terrain.preview_mask = enable
            return {'FINISHED'}
        terrain.preview_mask = False
        if self.action == 'DEFAULT_MASK':
            if not 0 <= index < len(layers):
                return {'CANCELLED'}
            mask_defaults(layers[index])
            _controls_updated(layers[index], context)
            return {'FINISHED'}
        if self.action == 'SOLO':
            if self.zone == 'global' or not 0 <= index < len(layers):
                return {'CANCELLED'}
            layer = layers[index]
            if not layer.material or not settings.enabled:
                return {'CANCELLED'}
            settings.solo_uid = '' if settings.solo_uid == layer.uid else layer.uid
            queue_refresh(context.active_object)
            return {'FINISHED'}
        if self.zone != 'global' and settings.solo_uid:
            settings.solo_uid = ''
        if self.action == 'ADD':
            if (self.zone == 'lowground' and not layers
                    and not terrain.is_property_set('lowground_height')
                    and not terrain.is_property_set('lowground_fade')):
                fit_lowground(context, context.active_object)
            layer = layers.add()
            mask_defaults(layer)
            if (self.zone == 'global' or len(layers) > 1 or getattr(terrain, self.zone, None)
                    or (self.zone == 'rock' and terrain.rock_b)):
                layer.strength = .5
            layer.uid = uuid4().hex
            settings.active_index = len(layers) - 1
        elif not 0 <= index < len(layers):
            return {'CANCELLED'}
        elif self.action == 'COPY':
            source = layers[index]
            values = {key: getattr(source, key) for key in TSG_Custom_MaterialLayer.__annotations__
                      if key not in {'uid', 'scatter_group'}}
            uses_seed = source.get('tsg_noise_4d', False)
            layer = layers.add()
            layer['tsg_noise_4d'] = uses_seed
            for key, value in values.items():
                setattr(layer, key, value)
            layer.uid = uuid4().hex
            layers.move(len(layers) - 1, index + 1)
            settings.active_index = index + 1
        elif self.action == 'REMOVE':
            layers.remove(index)
            settings.active_index = max(0, min(index, len(layers) - 1))
        else:
            end = index + (-1 if self.action == 'UP' else 1)
            if not 0 <= end < len(layers):
                return {'CANCELLED'}
            layers.move(index, end)
            settings.active_index = end
        if self.action != 'ADD':
            queue_refresh(context.active_object)
        return {'FINISHED'}


class TSG_UL_custom_material_layers(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        if getattr(data, 'solo_uid', '') == item.uid and item.uid:
            row.label(text='', icon='SOLO_ON')
        row.prop(item, 'enabled', text='')
        row.label(text=item.material.name if item.material else 'Select a material', icon='MATERIAL')
        if item.material:
            op = row.operator('object.tsg_custom_layer', icon='GROUP_VERTEX', text='',
                              depress=bool(item.scatter_group))
            op.action, op.zone, op.index = 'SCATTER', self.list_id, index


def draw_material_layers(body, obj, zone):
    terrain = obj.tsg_landscape
    settings = stack_for(terrain, zone)
    body.enabled = obj.mode == 'OBJECT' and obj.is_editable
    if zone != 'global':
        body.prop(settings, 'enabled')
        mat = obj.active_material
        if mat and mat.get('tsg_layered'):
            body.prop(mat, 'displacement_method', text='Cycles Surface Mode')
        else:
            body.prop(terrain, 'surface_method', text='Cycles Surface Mode')
    if needs_refresh(obj):
        if obj.session_uid in _pending:
            body.label(text='Updating materials…', icon='TIME')
        else:
            warning = body.column()
            warning.alert = True
            warning.label(text='Click Apply Materials to apply pending changes', icon='ERROR')
            if obj.session_uid in _errors:
                warning.label(text=_errors[obj.session_uid][:90])
            warning.operator('object.tsg_apply_layers', icon='FILE_REFRESH')
    row = body.row()
    row.template_list('TSG_UL_custom_material_layers', zone, settings, 'layers', settings, 'active_index', rows=3)
    buttons = row.column(align=True)
    for action, icon in [('ADD', 'ADD'), ('REMOVE', 'REMOVE'), ('UP', 'TRIA_UP'), ('DOWN', 'TRIA_DOWN')]:
        button = buttons.row(align=True)
        button.enabled = (action == 'ADD' or bool(settings.layers) and
                          (action == 'REMOVE' or action == 'UP' and settings.active_index > 0 or
                           action == 'DOWN' and settings.active_index < len(settings.layers) - 1))
        op = button.operator('object.tsg_custom_layer', text='', icon=icon)
        op.action, op.zone = action, zone
    if settings.layers:
        body.label(text='Later layers cover earlier layers.', icon='INFO')
        layer = settings.layers[min(settings.active_index, len(settings.layers) - 1)]
        box = body.box()
        row = box.row(align=True)
        row.prop(layer, 'material')
        if zone != 'global':
            importer = row.operator('object.tsg_import_layer_maps', text='', icon='FILE_FOLDER')
            importer.layer, importer.target_uid = zone, layer.uid
        op = row.operator('object.tsg_custom_layer', text='', icon='DUPLICATE')
        op.action, op.zone = 'COPY', zone
        if zone != 'global':
            solo = settings.solo_uid
            isolated = bool(solo and solo == layer.uid)
            row = box.row(align=True)
            row.enabled = bool(layer.material and settings.enabled)
            op = row.operator('object.tsg_custom_layer', text='Exit Solo' if isolated else 'Solo',
                              icon='SOLO_ON' if isolated else 'SOLO_OFF', depress=isolated)
            op.action, op.zone = 'SOLO', zone
            if solo:
                selected = next((x.material for x in settings.layers if x.uid == solo), None)
                if selected:
                    box.label(text='Solo • ' + selected.name, icon='SOLO_ON')
            elif layer.material and layer.enabled:
                region = ZONE_MASK[zone]
                for i, other in enumerate(settings.layers):
                    if (i > settings.active_index and other.enabled and other.material
                            and other.mask_mode == 'FULL' and other.strength == 1.
                            and (other.combine == 'NONE' or
                                 (other.combine == 'MULTIPLY' and other.terrain_mask == region))):
                        box.label(text='Covered by layer ' + str(i + 1) + ' • ' + other.material.name, icon='INFO')
                        break
        box.prop(layer, 'strength', slider=True)
        automatic = 'Triplanar' if zone == 'rock' else 'Original'
        box.prop(layer, 'projection', text='Projection' if layer.projection != 'AUTO'
                 else 'Projection • ' + automatic)
        row = box.row(align=True)
        row.prop(layer, 'scale_x')
        row.prop(layer, 'scale_y')
        box.prop(layer, 'rotation')
        relief = box.box()
        relief.label(text='Displacement a Bump')
        relief.prop(layer, 'height_source')
        if layer.height_source == 'IMAGE':
            relief.prop(layer, 'height_image')
            if layer.height_image is None:
                relief.label(text='Select or generate a heightmap.', icon='INFO')
            elif layer.height_image.colorspace_settings.name != 'Non-Color':
                relief.label(text='Use Non-Color for height data.', icon='INFO')
        elif layer.height_source == 'NOISE':
            relief.prop(layer, 'height_noise_scale')
            relief.prop(layer, 'height_noise_detail')
        nt = layer.material.node_tree if layer.material else None
        engine = 'CYCLES' if bpy.context.scene.render.engine == 'CYCLES' else 'EEVEE'
        kind, height = source_height(nt, nt.get_output_node(engine) if nt else None)
        native_bump = kind == 'BUMP' and height is not None
        if layer.height_source == 'SOURCE' and layer.material:
            if kind == 'DISPLACEMENT' and height:
                relief.label(text='Height from Source Displacement', icon='CHECKMARK')
            elif native_bump:
                relief.prop(layer, 'bump_to_offset')
            elif kind is None:
                relief.label(text='No height data. Choose a map or noise.', icon='INFO')
        if layer.height_source != 'SOURCE' or (kind == 'DISPLACEMENT' and height):
            relief.prop(layer, 'bump_enabled')
            if layer.bump_enabled:
                relief.prop(layer, 'bump_strength', slider=True)
                relief.prop(layer, 'bump_distance')
                relief.prop(layer, 'bump_invert')
        relief.prop(layer, 'displacement_enabled')
        if layer.displacement_enabled:
            if kind in {'DISPLACEMENT', 'CUSTOM'}:
                relief.prop(layer, 'source_displacement_scale')
            if layer.height_source != 'SOURCE' or (native_bump and layer.bump_to_offset):
                relief.prop(layer, 'displacement_scale')
                relief.prop(layer, 'displacement_midlevel')
            relief.prop(layer, 'rock_relief_limit')
            if layer.rock_relief_limit and layer.material:
                active = obj.active_material
                group = next((n for n in active.node_tree.nodes
                              if n.get('layer_uid') == layer.uid and 'tsg_relief_size' in n),
                             None) if active and active.node_tree else None
                if group and group.node_tree and (kind in {'DISPLACEMENT', 'CUSTOM'}
                        or layer.height_source != 'SOURCE' or (native_bump and layer.bump_to_offset)):
                    limit = _relief_limit(layer, group['tsg_relief_size'])
                    title = 'Layer Offset Limit' if group.node_tree.get('tsg_dynamic_offset') else 'Layer Range Limit'
                    relief.label(text=f'{title} {limit:.4g} m', icon='INFO')
        row = box.row(align=True)
        row.prop(layer, 'mask_mode')
        reset = row.operator('object.tsg_custom_layer', text='', icon='LOOP_BACK')
        reset.action, reset.zone = 'DEFAULT_MASK', zone
        if (zone == 'low' and terrain.fill_ground and not terrain.ground and not terrain.low
                and layer.mask_mode != 'FULL' and layer.material
                and next((entry.uid for entry in settings.layers if entry.material), None) == layer.uid):
            box.label(text='For continuous coverage, select Entire Surface.', icon='INFO')
        mode = layer.mask_mode
        if mode == 'DISTANCE':
            box.prop(layer, 'center')
            box.prop(layer, 'planar')
            box.prop(layer, 'radius')
            box.prop(layer, 'fade')
        elif mode == 'IMAGE':
            box.template_ID(layer, 'mask_image', open='image.open')
            box.row(align=True).prop(layer, 'channel', expand=True)
        elif mode == 'ATTRIBUTE':
            box.prop(layer, 'mask_name')
        if mode != 'FULL':
            if mode != 'DISTANCE':
                row = box.row(align=True)
                row.prop(layer, 'mask_min')
                row.prop(layer, 'mask_max')
            if mode in {'HEIGHT', 'SLOPE', 'NOISE'}:
                box.prop(layer, 'falloff')
            box.prop(layer, 'easing')
            box.prop(layer, 'invert')
            box.prop(layer, 'noise_amount')
            if mode == 'NOISE' or layer.noise_amount:
                box.prop(layer, 'noise_scale')
                box.prop(layer, 'noise_detail')
                if zone != 'global' or layer.get('tsg_noise_4d'):
                    box.prop(layer, 'noise_seed')
        box.prop(layer, 'combine')
        if layer.combine != 'NONE':
            box.prop(layer, 'terrain_mask')
        if (mode == 'DISTANCE' and not layer.center) or (mode == 'IMAGE' and not layer.mask_image):
            box.label(text='Choose a mask source to display the layer.', icon='INFO')
        preview = box.row()
        active = terrain.preview_mask and terrain.preview_zone == zone
        preview.alert = active
        mat = obj.active_material
        preview.enabled = active or bool(mat and mat.node_tree and any(
            node.get('layer_uid') == layer.uid for node in mat.node_tree.nodes))
        op = preview.operator('object.tsg_custom_layer', icon='HIDE_OFF', depress=active,
                              text='End Mask Preview' if active else 'Preview Mask')
        op.action, op.zone = 'PREVIEW', zone
        name = layer.scatter_group
        row = box.row(align=True)
        button = row.row(align=True)
        button.enabled = bool(layer.material)
        op = button.operator('object.tsg_custom_layer', icon='GROUP_VERTEX', depress=bool(name),
                             text=name or 'Create Geo-Scatter Mask')
        op.action, op.zone = 'SCATTER', zone
        if name:
            op = row.operator('object.tsg_custom_layer', icon='X', text='')
            op.action, op.zone = 'UNLINK', zone
```

## dune_field.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dune Field 1.0.0 adapted for the shared Terrain Styles grid and height pipeline."""
import bpy

PRESET = 'DUNE_FIELD'
ENABLED = 'Use Dune Field'
PREFIX = 'Dune Field '
SIZE = 200.
RESOLUTION = 512
MAX_RESOLUTION = 2048

# Keep these separate from the original desert style's noise and bend inputs.
CONTROLS = [
    ('Scale', 5., .1, 50.),
    ('Seed', 0, 0, 10000),
    ('Stretch', 1., .15, 5.), ('Bend', .2, 0., .9),
    ('Crest Smoothness', .01, 0., 1.), ('Variation', .5, 0., 1.),
    ('Ripples', 0., 0., 5.), ('Ripple Scale', 1., .05, 2.),
    ('Surface Detail', 0., 0., 1.)]
SOCKETS = [(ENABLED, 'NodeSocketBool', False, None, None)] + [
    (PREFIX + name, 'NodeSocketInt' if isinstance(value, int) else 'NodeSocketFloat',
     value, low, high) for name, value, low, high in CONTROLS]
DEFAULTS = {PREFIX + name: value for name, value, _, _ in CONTROLS}


def select_shape(tree, inputs, original):
    """Switch the normalized height field before height, offset and terrain effects."""
    frame = tree.nodes.new('NodeFrame')
    frame.label = 'Dune Field • wind, crests and fine geometry'
    frame.location = (-1200, -6000)

    def node(kind, label, x, y, **settings):
        n = tree.nodes.new(kind)
        n.parent = frame
        n.label = label
        n.location = (x*240, y*450)
        for key, value in settings.items():
            setattr(n, key, value)
        return n

    def put(n, key, value):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, n.inputs[key])
        else:
            n.inputs[key].default_value = value

    def calc(op, a, b, x, y):
        n = node('ShaderNodeMath', op, x, y, operation=op)
        put(n, 0, a)
        put(n, 1, b)
        return n.outputs[0]

    def mapping(v, loc, rot, scale, x, y):
        mul = node('ShaderNodeVectorMath','Scale',x,y,operation='MULTIPLY')
        put(mul,0,v)
        put(mul,1,scale)
        r = node('ShaderNodeVectorRotate','Rotate',x,y-.3,rotation_type='EULER_XYZ')
        put(r,0,mul.outputs[0])
        put(r,'Rotation',rot)
        n = node('ShaderNodeVectorMath','Translate',x,y-.7,operation='ADD')
        put(n,0,r.outputs[0])
        put(n,1,loc)
        mul.hide = r.hide = n.hide = True
        return n.outputs[0]

    def mix(mode, a, b, fac, x, y):
        n = node('ShaderNodeMix', mode, x, y, data_type='RGBA', blend_type=mode)
        for i, val in ((0, fac), (6, a), (7, b)):
            put(n, i, (val,val,val,1.) if i and isinstance(val,float) else val)
        return n.outputs[2]

    def noise(v, scale, detail, rough, distortion, x, y, dim='3D'):
        n = node('ShaderNodeTexNoise', 'Sand noise', x, y, noise_dimensions=dim)
        for key, val in zip(('Vector','Scale','Detail','Roughness','Distortion'),
                            (v,scale,detail,rough,distortion)):
            put(n,key,val)
        return n.outputs[0]

    def cells(v, scale, x, y, smooth=None, dim='3D'):
        n = node('ShaderNodeTexVoronoi', 'Dune cells', x, y, voronoi_dimensions=dim)
        if smooth is not None:
            n.feature = 'SMOOTH_F1'
            put(n,'Smoothness',smooth)
        put(n,'Vector',v)
        put(n,'Scale',scale)
        return n.outputs['Distance']

    p = {name: inputs[PREFIX + name] for name, *_ in CONTROLS}
    pos = node('GeometryNodeInputPosition', 'Position', -5, 1).outputs[0]
    unit = node('ShaderNodeCombineXYZ', 'Normalize terrain dimensions', -5, -1)
    for i, axis in enumerate('XY'):
        put(unit, i, calc('DIVIDE', 1., inputs['Size ' + axis], -6, -i))
    rot = node('ShaderNodeCombineXYZ', 'Wind', -5, -2)
    put(rot, 2, inputs['Wind Direction'])
    uv = mapping(pos, (.5, .5, 0.), rot.outputs[0], unit.outputs[0], -4, 1)
    offset = node('ShaderNodeCombineXYZ','Seed',-4,-1)
    put(offset,0,calc('ADD',2.,p['Seed'],-5,-3))
    stretch = node('ShaderNodeCombineXYZ','Stretch',-4,-2)
    put(stretch,0,1.)
    put(stretch,1,p['Stretch'])
    put(stretch,2,1.)
    mapped = mapping(uv,offset.outputs[0],(0.,)*3,stretch.outputs[0],-3,1)
    bend = noise(uv,1.5,4.,.5,1.5,-3,0)
    domain = mix('DARKEN',mapped,bend,p['Bend'],-2,1)
    base = cells(domain,p['Scale'],-1,1,p['Crest Smoothness'])
    relief = calc('MULTIPLY',base,1.5,0,1)
    variation = noise(mapped,p['Scale'],2.,1.,1.,0,0)
    main = mix('OVERLAY',relief,variation,p['Variation'],1,1)

    # Fine displacement is optional because it needs a dense grid.
    bands = mapping(uv,(0.,)*3,(0.,)*3,(1.,5.,1.),-2,-2)
    freq = p['Ripple Scale']
    a = cells(bands,calc('MULTIPLY',freq,120.,-1,-1),0,-1,0.)
    warped = mix('OVERLAY',bands,noise(uv,40.,1.,0.,.2,-2,-3,'2D'),.08,-1,-3)
    b = cells(warped,calc('MULTIPLY',freq,150.,-1,-2),0,-3,dim='2D')
    fine = mix('OVERLAY',main,a,calc('MULTIPLY',p['Ripples'],.005,1,-1),2,1)
    fine = mix('OVERLAY',fine,calc('MULTIPLY',b,.1,1,-3),
               calc('MULTIPLY',p['Ripples'],.01,2,-1),3,1)
    fine = mix('LIGHTEN',fine,noise(uv,20.,5.,1.,0.,2,-3),
               calc('MULTIPLY',p['Surface Detail'],.02,3,-1),4,1)
    total = 0.
    for i,(v,f) in enumerate(((uv,40.),(mapping(uv,(4.2,)*3,(0.,)*3,(1.,)*3,0,-6),50.),
                              (mapping(uv,(-8.8,)*3,(-13.,)*3,(1.6,)*3,0,-8),60.))):
        y = -4-2*i
        mask = node('ShaderNodeValToRGB','Detail mask',2,y)
        mask.color_ramp.elements[0].position = .622727
        mask.color_ramp.elements[1].position = .913636
        put(mask,0,noise(v,f,5.,1.,0.,1,y))
        detail = calc('MULTIPLY',cells(v,f,1,y-1),mask.outputs[0],4,y)
        total = calc('ADD',total,detail,5,y)
    result = mix('SCREEN',fine,calc('MULTIPLY',total,.25,6,-3),
                 calc('MULTIPLY',p['Surface Detail'],.7,6,-1),7,1)
    shape = calc('SUBTRACT', result, .5, 8, 1)
    switch = node('GeometryNodeSwitch', 'Dune Field', 9, 1, input_type='FLOAT')
    put(switch, 'Switch', inputs[ENABLED])
    put(switch, 'False', original)
    put(switch, 'True', shape)
    return switch.outputs[0]
```

## extent.py

```python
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
```

## generator_settings.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable generator settings with no Blender data-block references."""
import json
from uuid import uuid4

from . import heightmaps, landscape_masks, operators as ops, performance, terrain_layers

GRID_KEYS = tuple(prefix + axis for axis in 'XY' for prefix in ('pitch_', 'parity_', 'limited_'))


def _inputs(mod):
    for port in mod.node_group.interface.items_tree:
        if (port.item_type == 'SOCKET' and port.in_out == 'INPUT'
                and port.socket_type in {'NodeSocketFloat', 'NodeSocketInt', 'NodeSocketBool'}
                and port.name not in {performance.EDIT, landscape_masks.PREVIEW_ON}):
            yield port.name, getattr(mod.properties.inputs, port.identifier)


def _keys(group):
    # Only public scalar controls, including inherited noise controls. Never
    # follow image, object or material pointers, even on nested layers.
    return (p.identifier for p in group.bl_rna.properties
            if p.type in {'BOOLEAN', 'INT', 'FLOAT', 'ENUM', 'STRING'}
            and not p.is_hidden and not p.is_readonly)


def _values(group):
    return {key: getattr(group, key) for key in _keys(group)}


def _apply(group, values):
    for key in _keys(group):
        if key in values:
            setattr(group, key, values[key])


def encode(obj):
    mod, extent, stack = ops.modifier(obj), obj.tsg_extent, obj.tsg_relief
    image = ops.socket(mod, 'Heightmap Image').value if ops.has_thermal(obj) else None
    settings = {
        'version': 1,
        'preset': obj.get('tsg_preset', 'MOUNTAINS'),
        'inputs': {name: port.value for name, port in _inputs(mod)},
        'extent': {'extend': extent.extend, 'auto_vertices': extent.auto_vertices,
                   **{key: extent[key] for key in GRID_KEYS if key in extent}},
        'performance': _values(obj.tsg_performance),
        'heightmap': _values(obj.tsg_heightmap),
        'regenerate': bool(image and image.get('tsg_generated_heightmap')),
        'stack': _values(stack),
        'layers': [{'controls': _values(layer), 'x': _values(layer.warp_x),
                    'y': _values(layer.warp_y), 'solo': layer.uid == stack.solo}
                   for layer in stack.layers],
    }
    return json.dumps(settings, allow_nan=False, separators=(',', ':'))


def create(collection, encoded):
    data = json.loads(encoded)
    if not isinstance(data, dict) or data.get('version') != 1:
        raise ValueError('Unsupported generator preset version.')
    obj = ops.create_terrain(collection, data['preset'])
    mod, extent, stack = ops.modifier(obj), obj.tsg_extent, obj.tsg_relief
    _apply(obj.tsg_performance, data['performance'])
    _apply(obj.tsg_heightmap, data['heightmap'])
    extent.extend = data['extent']['extend']
    extent.auto_vertices = data['extent']['auto_vertices']
    for key in GRID_KEYS:
        if key in data['extent']:
            extent[key] = data['extent'][key]
    for name, port in _inputs(mod):
        if name in data['inputs']:
            port.value = data['inputs'][name]
    if data['regenerate']:
        # Regenerate from the seed at the restored grid size. Preserve any
        # manual relief and midlevel adjustments made after generation.
        heightmaps.generate(obj, False)
        for key in ('Heightmap Relief', 'Heightmap Midlevel'):
            ops.set_input(mod, key, data['inputs'][key])

    _apply(stack, data['stack'])
    for item in data['layers']:
        layer = stack.layers.add()
        _apply(layer, item['controls'])
        _apply(layer.warp_x, item['x'])
        _apply(layer.warp_y, item['y'])
        # Assign IDs last so updates do not rebuild a partially loaded stack.
        layer.uid = uuid4().hex[:12]
        if item['solo']:
            stack.solo = layer.uid
    if stack.layers:
        tree = terrain_layers._private_tree(obj)
        terrain_layers._wire(obj, tree, terrain_layers._endpoints(tree))
    obj.update_tag()
    return obj
```

## heightmaps.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedural elevation rasters for the terrain heightmap input."""
import os
import struct
import tempfile
import zlib
from pathlib import Path

import bpy
import numpy as np
from bpy.props import EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import operators, extent


def noise(x, y, cells, lattice):
    """Sample smooth value noise from a periodic random lattice."""
    x, y = x * cells, y * cells
    ix, iy = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    n = lattice.shape[0]
    left, right = ix % n, (ix + 1) % n
    bottom, top = iy % n, (iy + 1) % n
    a = lattice[bottom, left] * (1 - fx) + lattice[bottom, right] * fx
    b = lattice[top, left] * (1 - fx) + lattice[top, right] * fx
    return a * (1 - fy) + b * fy


def valley_profile(settings, size, ridge=False):
    terrain = settings.id_data
    mod = operators.modifier(terrain)
    sx, sy = (operators.socket(mod, 'Size ' + axis).value for axis in 'XY')
    half = settings.floor_width * .5
    bank = settings.carve_depth / np.tan(settings.bank_angle)
    reach = half + max(bank, .001)
    if ridge:
        reach = settings.ridge_width / 2
    curve = settings.ridge_guide if ridge else settings.guide
    if curve is None:
        segments = [((0., -sy / 2), (0., sy / 2))]
    else:
        if curve.data.bevel_depth or curve.data.bevel_object or curve.data.extrude:
            raise ValueError('Choose a centreline curve without bevel or extrusion')
        evaluated = curve.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        if mesh is None:
            return np.zeros((size, size), dtype=np.float32)
        try:
            transform = terrain.matrix_world.inverted_safe() @ evaluated.matrix_world
            points = [(transform @ v.co).to_2d() for v in mesh.vertices]
            segments = [(points[e.vertices[0]], points[e.vertices[1]]) for e in mesh.edges]
        finally:
            evaluated.to_mesh_clear()
    dist = np.full((size, size), reach, dtype=np.float32)
    xs = ((np.arange(size) + .5) / size - .5) * sx
    ys = ((np.arange(size) + .5) / size - .5) * sy
    for (ax, ay), (bx, by) in segments:
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        if length2 < 1e-14:
            continue
        x0, x1 = xs.searchsorted((min(ax,bx)-reach, max(ax,bx)+reach))
        y0, y1 = ys.searchsorted((min(ay,by)-reach, max(ay,by)+reach))
        x, y = xs[None, x0:x1] - ax, ys[y0:y1, None] - ay
        t = np.clip((x * dx + y * dy) / length2, 0., 1.)
        view = dist[y0:y1, x0:x1]
        np.minimum(view, np.hypot(x - t * dx, y - t * dy), out=view)
    if ridge:
        return np.maximum(1. - dist[::-1] / reach, 0.) ** settings.sharpness
    t = np.clip((dist[::-1] - half) / max(bank, .001), 0., 1.)
    return 1. - t * t * (3. - 2. * t)


def height_data(settings):
    size = int(settings.resolution)
    rng = np.random.default_rng(settings.seed)
    grids = rng.uniform(-1, 1, (8, 128, 128))
    if settings.detail_seed:
        detail_rng = np.random.default_rng(settings.detail_seed)
        grids[5:] = detail_rng.uniform(-1, 1, grids[5:].shape)
    valley = settings.terrain_type == 'VALLEY' and settings.carve_depth > 0
    alpine = settings.terrain_type == 'ALPINE'
    influence = valley_profile(settings, size, ridge=alpine) if valley or alpine else None
    x = (np.arange(size) + .5)[None, :] / size
    lower = max(settings.valleys, settings.carve_depth) if valley else settings.valleys
    relief = settings.ridges + lower + (settings.crest_height if alpine else 0.)
    mid = lower / relief if relief else .5
    terrain = np.empty((size, size), dtype=np.float64)
    for start in range(0, size, 64):
        y = 1 - (np.arange(start, min(start + 64, size)) + .5)[:, None] / size
        u = x + .14 * noise(x, y, 3, grids[0])
        v = y + .14 * noise(x, y, 3, grids[1])
        base = noise(u, v, 3, grids[2])
        ridged = np.zeros_like(base)
        for octave, grid in enumerate(grids[3:]):
            ridged += (1 - abs(noise(u, v, 4 * 2**octave, grid))) * .5**octave
            if octave == 1:
                coarse = ridged.copy()
        shape = np.clip(.78 * base + .65 * (ridged / 1.9375 - .58), -1, 1)
        fine = ridged - coarse
        if settings.terrain_type == 'HILLS':
            shape = np.tanh(1.2 * noise(u, v, 2, grids[2]) + .25 * base + .10 * (fine - .25))
        elif alpine:
            crest = 1 - abs(noise(u * 1.8, v * .55, 4, grids[3]))
            shape = np.clip(.45 * base + .95 * crest ** 3 - .32 + .3 * (fine - .25), -1., 1.)
        height = np.where(shape >= 0, shape * settings.ridges, shape * settings.valleys)
        if valley:
            weight = influence[start:start + len(y)]
            floor = np.minimum(height, -settings.carve_depth)
            height += weight * (floor - height)
        if alpine:
            height += settings.crest_height * influence[start:start + len(y)]
        terrain[start:start + len(y)] = height
    runoff = None
    if settings.erosion_depth:
        mod = operators.modifier(settings.id_data)
        dx, dy = (operators.socket(mod, 'Size ' + axis).value / size for axis in 'XY')
        runoff = drainage(terrain, dx, dy)
        terrain -= settings.erosion_depth * runoff
        lower += settings.erosion_depth
        relief += settings.erosion_depth
        mid = lower / relief
    return terrain, relief, mid, runoff


def drainage(height, dx, dy):
    """Route each cell down its steepest descending edge, then accumulate contributing area."""
    n = len(height)
    indices = np.arange(height.size, dtype=np.int32).reshape(height.shape)
    receiver = np.full(height.shape, -1, np.int32)
    best = np.zeros(height.shape, np.float32)
    for oy, ox in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
        rows = slice(max(0,-oy), min(n,n-oy))
        cols = slice(max(0,-ox), min(n,n-ox))
        target = (slice(rows.start+oy,rows.stop+oy), slice(cols.start+ox,cols.stop+ox))
        slope = (height[rows, cols] - height[target]) / np.hypot(dx*ox, dy*oy)
        use = slope > best[rows, cols]
        np.copyto(receiver[rows,cols], indices[target], where=use)
        np.maximum(best[rows,cols], slope, out=best[rows,cols])
    receiver = receiver.ravel()
    area = np.ones(height.size, np.int32)
    # Process all upstream leaves simultaneously, including converging tributaries.
    pending = np.bincount(receiver[receiver >= 0], minlength=height.size)
    active = np.flatnonzero(pending == 0)
    while active.size:
        active = active[receiver[active] >= 0]
        destinations = receiver[active]
        np.add.at(area, destinations, area[active])
        np.subtract.at(pending, destinations, 1)
        active = np.unique(destinations[pending[destinations] == 0])
    return np.clip(np.log1p(area.reshape(height.shape) / (.002 * n * n)) /
                   np.log(21.), 0., 1.).astype(np.float32)


def encode_png(values, metadata=None):
    height, width = values.shape
    compressor = zlib.compressobj(4)
    blocks = []
    for start in range(0, height, 64):
        pixels = np.rint(np.clip(values[start:start+64], 0., 1.) * 65535).astype('>u2')
        blocks.append(compressor.compress(b''.join(b'\0' + row.tobytes() for row in pixels)))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    header = struct.pack('>IIBBBBB', width, height, 16, 0, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
            + b''.join(chunk(b'tEXt', (k+'\0'+str(v)).encode('ascii')) for k,v in (metadata or {}).items())
            + chunk(b'IDAT', b''.join(blocks) + compressor.flush()) + chunk(b'IEND', b''))


def generate(obj, activate):
    mod = operators.modifier(obj)
    old = operators.socket(mod, 'Heightmap Image').value
    terrain, relief, mid, runoff = height_data(obj.tsg_heightmap)
    supports_flow = 'Runoff Image' in operators.nodes_builder.input_ids(mod.node_group)
    if runoff is not None and not supports_flow:
        raise ValueError('Upgrade Terrain for Runoff before enabling erosion')
    old_flow = old.get('tsg_runoff') if old else None
    created = []
    with tempfile.TemporaryDirectory() as folder:
        def pack(name, pixels):
            path = Path(folder) / (name + '.png')
            path.write_bytes(encode_png(pixels))
            img = bpy.data.images.load(str(path), check_existing=False)
            created.append(img)
            img.colorspace_settings.name = 'Non-Color'
            img.pack()
            img.filepath_raw = '//' + path.name
            return img
        try:
            img = pack('Terrain Heightmap', terrain / (relief or 1) + mid)
            img['tsg_generated_heightmap'] = True
            flow = pack('Terrain Runoff', runoff) if runoff is not None else None
            if flow:
                img['tsg_runoff'] = flow
            extent.fit_raster(mod)
            operators.set_input(mod, 'Heightmap Image', img)
            if supports_flow:
                operators.set_input(mod, 'Runoff Image', flow)
        except Exception:
            for image in created:
                bpy.data.images.remove(image)
            raise
    operators.set_input(mod, 'Heightmap Relief', relief)
    operators.set_input(mod, 'Heightmap Midlevel', mid)
    if activate:
        operators.set_input(mod, 'Heightmap Replace', True)
        operators.set_input(mod, 'Heightmap Strength', 1.)
        operators.set_input(mod, 'Heightmap Flip Y', False)
    obj.update_tag()
    if old and old.get('tsg_generated_heightmap') and not old.users:
        bpy.data.images.remove(old)
    if old_flow and not old_flow.users:
        bpy.data.images.remove(old_flow)


def refresh(self, context):
    obj = self.id_data
    if operators.has_thermal(obj):
        img = operators.socket(operators.modifier(obj), 'Heightmap Image').value
        if img and img.get('tsg_generated_heightmap'):
            generate(obj, False)


class TSG_PG_heightmap(bpy.types.PropertyGroup):
    terrain_type: EnumProperty(name='Terrain Type', items=[
        ('CLASSIC', 'Classic', 'Original terrain profile'),
        ('VALLEY', 'River Valley', 'Carve a valley along the guide'),
        ('ALPINE', 'Alpine Ridges', 'Sharp elongated mountain crests'),
        ('HILLS', 'Rolling Hills', 'Broad rounded hills')], update=refresh)
    detail_seed: IntProperty(name='Detail Seed', default=0, min=0, update=refresh,
        description='Change only the three finest noise octaves. Zero follows the original seed')
    erosion_depth: FloatProperty(name='Runoff incision', default=0., min=0., max=100.,
        unit='LENGTH', update=refresh)
    ridge_guide: PointerProperty(name='Ridge guide', type=bpy.types.Object,
        poll=lambda self, obj: obj.type == 'CURVE', update=refresh)
    crest_height: FloatProperty(name='Crest height', default=4., min=0., max=1000., unit='LENGTH', update=refresh)
    ridge_width: FloatProperty(name='Ridge width', default=10., min=.01, unit='LENGTH', update=refresh)
    sharpness: FloatProperty(name='Crest sharpness', default=1.8, min=1., max=6., update=refresh)
    guide: PointerProperty(name='Valley guide', type=bpy.types.Object,
        poll=lambda self, obj: obj.type == 'CURVE', update=refresh)
    floor_width: FloatProperty(name='Floor width', default=2., min=.01, unit='LENGTH', update=refresh)
    carve_depth: FloatProperty(name='Floor below local zero', default=2., min=0., max=5000.,
        unit='LENGTH', update=refresh)
    bank_angle: FloatProperty(name='Bank steepness', default=.45, min=.02, max=1.52,
        subtype='ANGLE', update=refresh)
    seed: IntProperty(name='Seed', default=1, min=0, update=refresh)
    ridges: FloatProperty(name='Ridge height', default=6, min=0, max=5000, unit='LENGTH', update=refresh)
    valleys: FloatProperty(name='Valley depth', default=3, min=0, max=5000, unit='LENGTH', update=refresh)
    resolution: EnumProperty(name='Map size', items=[(str(s), f'{s} × {s}', '') for s in
                            (256, 512, 1024, 2048)], default='512', update=refresh)


class TSG_OT_fit_heightmap(bpy.types.Operator):
    bl_idname = 'object.tsg_fit_heightmap'
    bl_label = 'Fit Heightmap to Terrain'
    bl_description = 'Map the current image and runoff over the full terrain without regenerating the image'
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = operators.modifier(obj)
        return bool(mod and obj.is_editable and extent.needs_raster_fit(mod.node_group)
                    and operators.socket(mod, 'Heightmap Image').value)

    def execute(self, context):
        try:
            extent.fit_raster(operators.modifier(context.active_object))
        except (ValueError, RuntimeError, TypeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class TSG_OT_generate_heightmap(bpy.types.Operator):
    bl_idname = 'object.tsg_generate_heightmap'
    bl_label = 'Generate Heightmap'
    bl_description = 'Assign a packed procedural image and use it as the terrain base elevation'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return operators.has_thermal(context.active_object)

    def execute(self, context):
        try:
            generate(context.active_object, True)
        except (ValueError, RuntimeError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class TSG_OT_export_heightmap(bpy.types.Operator, ExportHelper):
    bl_idname = 'object.tsg_export_heightmap'
    bl_label = 'Export Heightmap PNG'
    bl_description = 'Save the generated source raster before erosion, roads and other terrain layers'
    filename_ext = '.png'
    filter_glob: StringProperty(default='*.png', options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        if not operators.has_thermal(context.active_object):
            return False
        img = operators.socket(operators.modifier(context.active_object), 'Heightmap Image').value
        return bool(img and img.get('tsg_generated_heightmap') and img.packed_file)

    def execute(self, context):
        obj = context.active_object
        if obj.tsg_heightmap.terrain_type in {'VALLEY','ALPINE'}:
            try:
                generate(obj, False)
            except (ValueError, RuntimeError, OSError) as exc:
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
        img = operators.socket(operators.modifier(obj), 'Heightmap Image').value
        path = Path(bpy.path.abspath(bpy.path.ensure_ext(self.filepath, '.png')))
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temp = Path(handle.name)
                handle.write(img.packed_file.data)
            os.replace(temp, path)
        except OSError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        finally:
            if temp and temp.exists():
                temp.unlink()
        return {'FINISHED'}


def final_elevations(obj, size, context):
    """Rasterize evaluated triangles in local XY, retaining the uppermost surface."""
    mod = operators.modifier(obj)
    water = operators.socket(mod, 'Show Water')
    visible = water.value
    try:
        if visible:
            water.value = False
            obj.update_tag()
        context.view_layer.update()
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            vertices = np.empty(len(mesh.vertices) * 3, np.float32)
            indices = np.empty(len(mesh.loop_triangles) * 3, np.int32)
            mesh.vertices.foreach_get('co', vertices)
            mesh.loop_triangles.foreach_get('vertices', indices)
        finally:
            evaluated.to_mesh_clear()
    finally:
        if visible:
            water.value = True
            obj.update_tag()
            context.view_layer.update()
    vertices = vertices.reshape(-1, 3).astype(np.float64)
    if not len(indices):
        raise ValueError('No terrain faces to export')
    xmin, ymin = vertices[:, :2].min(axis=0)
    xmax, ymax = vertices[:, :2].max(axis=0)
    if xmin == xmax or ymin == ymax:
        raise ValueError('Terrain has no area in local XY')
    vertices[:, 0] = (vertices[:, 0] - xmin) * size / (xmax - xmin) - .5
    vertices[:, 1] = (ymax - vertices[:, 1]) * size / (ymax - ymin) - .5
    result = np.full((size, size), -np.inf, np.float32)
    for a,b,c in vertices[indices.reshape(-1,3)]:
        x0,y0 = np.maximum(np.ceil(np.minimum(np.minimum(a[:2],b[:2]),c[:2])),0).astype(int)
        x1,y1 = np.minimum(np.floor(np.maximum(np.maximum(a[:2],b[:2]),c[:2])),size-1).astype(int)
        ab, ac = b-a, c-a
        den = ab[0]*ac[1] - ab[1]*ac[0]
        if abs(den)<1e-12 or x1<x0 or y1<y0:
            continue
        x = np.arange(x0,x1+1)[None,:] - a[0]
        for row in range(y0,y1+1,64):
            end = min(row+64,y1+1)
            y = np.arange(row,end)[:,None] - a[1]
            u = (x*ac[1] - y*ac[0])/den
            v = (ab[0]*y - ab[1]*x)/den
            block = result[row:end,x0:x1+1]
            np.maximum(block, a[2]+u*ab[2]+v*ac[2], out=block,
                       where=(u>=-1e-8)&(v>=-1e-8)&(u+v<=1.00000001))
    valid = np.isfinite(result)
    if not valid.any():
        raise ValueError('No surface covered the export grid')
    low, high = float(result[valid].min()), float(result[valid].max())
    result[~valid] = low
    result -= low
    result /= high-low or 1.
    return result, {'MinZ': low, 'MaxZ': high, 'MinX': xmin, 'MaxX': xmax,
                    'MinY': ymin, 'MaxY': ymax}


class TSG_OT_export_final_heightmap(bpy.types.Operator, ExportHelper):
    bl_idname = 'object.tsg_export_final_heightmap'
    bl_label = 'Export Final Terrain'
    bl_description = 'Export evaluated viewport geometry in local XY with water excluded'
    filename_ext = '.png'
    filter_glob: StringProperty(default='*.png', options={'HIDDEN'})
    resolution: EnumProperty(name='Output size', items=[(str(n), str(n), '') for n in
                             (256, 512, 1024, 2048, 4096)], default='4096')

    @classmethod
    def poll(cls, context):
        return operators.modifier(context.active_object) is not None

    def execute(self, context):
        path = Path(bpy.path.abspath(bpy.path.ensure_ext(self.filepath, '.png')))
        temporary = None
        try:
            from . import preview
            with preview.render_grid(context.active_object):
                raster, metadata = final_elevations(context.active_object, int(self.resolution), context)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(encode_png(raster, metadata))
            os.replace(temporary, path)
            self.report({'INFO'}, f"Elevation range {metadata['MinZ']:.3f} to {metadata['MaxZ']:.3f}")
        except (ValueError, RuntimeError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
        return {'FINISHED'}


CLASSES = (TSG_PG_heightmap, TSG_OT_fit_heightmap, TSG_OT_generate_heightmap, TSG_OT_export_heightmap, TSG_OT_export_final_heightmap)
```

## landscape_masks.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Landscape density fields, evaluated on the displaced terrain before the water join."""
from math import radians
import bpy
from . import outcrop, curve_fields, terrain_processes as process, paint_masks

GRASS = 'GeoScatter_Grass'
DRY_GRASS = 'GeoScatter_Grass_All_Dry_Land'
LOWGROUND = 'GeoScatter_LowGround'
PREVIEW_MAT = 'Vegetation Preview Material'
PREVIEW_ON = 'Vegetation Preview'
# Append only: existing socket IDs (including animated inputs) stay stable.
VEGETATION_SOCKETS = [
    ('Vegetation Height', 'NodeSocketFloat', 0., -10000., 10000.),
    ('Vegetation Fade', 'NodeSocketFloat', .8, .001, 10000.),
    ('Vegetation Slope', 'NodeSocketFloat', radians(15), 0., radians(89)),
    ('Vegetation Slope Fade', 'NodeSocketFloat', radians(15), radians(.1), radians(90)),
    ('Vegetation Density', 'NodeSocketFloat', 1., 0., 1.),
    ('Vegetation Noise', 'NodeSocketBool', False, None, None),
    ('Vegetation From', 'NodeSocketFloat', .4, -10., 10.),
    ('Vegetation To', 'NodeSocketFloat', .5, -10., 10.),
    ('Vegetation Falloff', 'NodeSocketFloat', .15, 0., 10.),
    ('Vegetation Ease', 'NodeSocketInt', 2, 0, 2),
    ('Vegetation Invert', 'NodeSocketBool', False, None, None),
    ('Vegetation Variation', 'NodeSocketFloat', 1., 0., 100.),
    ('Vegetation Scale', 'NodeSocketFloat', .5, .0001, 10000.),
    ('Vegetation Detail', 'NodeSocketFloat', 1., 0., 15.),
    ('Vegetation Seed', 'NodeSocketInt', 1, 0, 100000),
    (PREVIEW_ON, 'NodeSocketBool', False, None, None),
    (PREVIEW_MAT, 'NodeSocketMaterial', None, None, None),
]
ROCK = 'GeoScatter_Rock_Slopes'
HIGH = 'GeoScatter_Highlands'
LOW = 'GeoScatter_Lowlands'
BEACH = 'GeoScatter_Beach'
SHALLOW = 'GeoScatter_Shallow_Water'
TRANSITION = 'GeoScatter_Water_Transition'
BED = 'GeoScatter_Submerged'
ROAD = 'Road'
ROAD_ONLY = 'Road_Only'
ROAD_EDGE = 'tsg_road_edge_distance'
ROAD_SHADER = 'tsg_layer_road'
RUNOFF = 'GeoScatter_Runoff'
GROUPS = (ROCK, HIGH, LOW, BEACH, SHALLOW, TRANSITION, BED, ROAD, ROAD_ONLY,
          outcrop.GROUP, outcrop.FOOT, outcrop.FACES, outcrop.SUMMIT, process.SCREE, process.EXPOSURE,
          paint_masks.STONES, paint_masks.PLANTS, RUNOFF)
MASK_ITEMS = [(name, name.removeprefix('GeoScatter_').replace('_',' '), name)
              for name in (GRASS, 'GeoScatter_Shore_Stones', *GROUPS, LOWGROUND, DRY_GRASS)]
# Separate shader names survive conversion of the artist-facing fields to deform groups.
SHADER = {LOW: 'tsg_layer_lowlands', HIGH: 'tsg_layer_highlands', ROCK: 'tsg_layer_rock',
          TRANSITION: 'tsg_layer_shore', BED: 'tsg_layer_bed'}
BLEND_SOCKETS = [
    ('Rock Slope Start', 'NodeSocketFloat', radians(24), 0., radians(89)),
    ('Rock Slope Fade', 'NodeSocketFloat', radians(18), radians(.1), radians(90)),
    ('Highland Start', 'NodeSocketFloat', 1.3, -10000., 10000.),
    ('Highland Fade', 'NodeSocketFloat', 1., .001, 1000.),
    ('Beach Width', 'NodeSocketFloat', 1.5, .001, 1000.),
    ('Beach Rise', 'NodeSocketFloat', .65, .001, 1000.),
    ('Shallow Depth', 'NodeSocketFloat', .6, .001, 1000.),
    ('Bed Start Depth', 'NodeSocketFloat', 0., 0., 1000.),
    ('Bed Fade Depth', 'NodeSocketFloat', 0., 0., 1000.),
]
TEXTURE_LOWLAND = [
    ('Lowland Coverage', 'NodeSocketFloat', 1., 0., 1.),
    ('Lowland Ceiling', 'NodeSocketFloat', .7, -10000., 10000.),
    ('Lowland Blend Distance', 'NodeSocketFloat', 1., .001, 1000.),
    ('Lowland Slope Start', 'NodeSocketFloat', radians(18), 0., radians(90)),
    ('Lowland Slope Blend', 'NodeSocketFloat', radians(15), radians(.1), radians(90)),
    ('Lowland Edge Variation', 'NodeSocketFloat', .6, 0., 1000.),
    ('Lowland Patch Size', 'NodeSocketFloat', 3., .01, 10000.),
]
SCATTER_PREFIX = 'Scatter '
LOWLAND_SOCKETS = [
    ('Lowland Full Below', 'NodeSocketFloat', 1.3, -10000., 10000.),
    ('Lowland Upper Fade', 'NodeSocketFloat', 1., .001, 1000.),
    ('Lowland Limit Base', 'NodeSocketBool', False, None, None),
    ('Lowland Base Height', 'NodeSocketFloat', 0., -10000., 10000.),
    ('Lowland Base Fade', 'NodeSocketFloat', .25, .001, 1000.),
    ('Lowland Limit Slope', 'NodeSocketBool', False, None, None),
    ('Lowland Full Slope', 'NodeSocketFloat', radians(18), 0., radians(90)),
    ('Lowland Slope Fade', 'NodeSocketFloat', radians(12), radians(.1), radians(90)),
    # Reserve the old socket ID so later road and terrain animation paths survive upgrades.
    ('Grass Uses Lowlands', 'NodeSocketBool', False, None, None),
]
SOCKETS = [*BLEND_SOCKETS, *((SCATTER_PREFIX + name, *spec) for name, *spec in BLEND_SOCKETS),
           *LOWLAND_SOCKETS,
           ('Road Curve', 'NodeSocketObject', None, None, None),
           ('Road Width', 'NodeSocketFloat', 1.2, .01, 1000.),
           ('Road Feather', 'NodeSocketFloat', .35, .001, 1000.),
           ('Road Scatter Margin', 'NodeSocketFloat', 0., 0., 1000.),
           ('Road Includes Rock Slopes', 'NodeSocketBool', True, None, None)]
# Retain the original seven socket identifiers on the material side. Older terrain
# settings seed two independent sets of modifier inputs when the user upgrades.
LEGACY_VALUES = {SCATTER_PREFIX + name: name for name, *_ in BLEND_SOCKETS}
LEGACY_VALUES.update({'Lowland Full Below': 'Highland Start', 'Lowland Upper Fade': 'Highland Fade'})
ANGLE_CONTROLS = {'Vegetation Slope', 'Vegetation Slope Fade', 'Lowland Slope Start', 'Lowland Slope Blend', 'Rock Slope Start', 'Rock Slope Fade', 'Scatter Rock Slope Start',
                  'Scatter Rock Slope Fade', 'Lowland Full Slope', 'Lowland Slope Fade', 'Outcrop Wall Slope'}


def mask_tools(tree):
    nodes, links = tree.nodes, tree.links
    frame, rows = None, {}

    def new(kind, label, column):
        n = nodes.new(kind)
        n.parent = frame
        n.label = label
        n.location = (column * 240, -rows.get(column, 0) * 250)
        rows[column] = rows.get(column, 0) + 1
        return n

    def plug(value, socket):
        if isinstance(value, (int, float)):
            socket.default_value = value
        else:
            links.new(value, socket)

    def calc(op, label, col, a, b=None):
        n = new('ShaderNodeMath', label, col)
        n.operation = op
        plug(a, n.inputs[0])
        if b is not None:
            plug(b, n.inputs[1])
        return n.outputs[0]

    def ramp(label, col, value, start, end, descending=False):
        n = new('ShaderNodeMapRange', label, col)
        n.interpolation_type = 'SMOOTHSTEP'
        n.clamp = True
        for key, v in [('Value', value), ('From Min', start), ('From Max', end)]:
            plug(v, n.inputs[key])
        n.inputs['To Min'].default_value = float(descending)
        n.inputs['To Max'].default_value = float(not descending)
        return n.outputs['Result']

    def choose(label, col, condition, when_false, when_true):
        n = new('GeometryNodeSwitch', label, col)
        n.input_type = 'FLOAT'
        plug(condition, n.inputs['Switch'])
        plug(when_false, n.inputs['False'])
        plug(when_true, n.inputs['True'])
        return n.outputs[0]

    def section(title, location):
        nonlocal frame
        frame = nodes.new('NodeFrame')
        frame.label, frame.location = title, location
        rows.clear()

    return new, plug, calc, ramp, choose, section


# Appended after the existing modifier inputs to preserve animated socket IDs.
WATER_FADE = 'Dry Grass Water Fade'
ROAD_FADE = 'Dry Grass Road Fade'
BEACH_BLEND = 'Beach Terrain Blend'
EXCLUDE_BEACH = 'Dry Grass Exclude Beach'
FOLLOW_BEACH_BLEND = 'Dry Grass Follow Terrain Blend'
TRANSITIONS = [
    (WATER_FADE, 'NodeSocketFloat', 0., 0., 1000.),
    (ROAD_FADE, 'NodeSocketFloat', 0., 0., 1000.),
    (BEACH_BLEND, 'NodeSocketFloat', 1., 0., 1.),
    (EXCLUDE_BEACH, 'NodeSocketBool', False, None, None),
    (FOLLOW_BEACH_BLEND, 'NodeSocketBool', False, None, None),
]


def attach_transitions(tree, controls):
    """Extend the original masks in place, including on existing terrains."""
    if not tree.get('tsg_edge_transitions'):
        _attach_fades(tree, controls)
    if tree.get('tsg_grass_beach'):
        return

    # Grass is stored before the beach attribute. Reuse its source field
    # directly so the exclusion follows the material region on this mesh.
    stores = {n.inputs['Name'].default_value: n for n in tree.nodes
              if n.bl_idname == 'GeometryNodeStoreNamedAttribute'}
    shore = stores[SHADER[TRANSITION]].inputs['Value'].links[0].from_socket
    port = stores[DRY_GRASS].inputs['Value']
    grass = port.links[0].from_socket
    new, plug, calc, _, choose, section = mask_tools(tree)
    section('Grass • Beach exclusion', (6000, -19200))
    # Clear all corners on faces touching sand to avoid interpolating
    # nonzero density onto a beach between vertices.
    contact = calc('GREATER_THAN', 'Beach coverage', 0, shore, 0.)
    for col, domain in enumerate(('POINT', 'FACE'), 1):
        sample = new('GeometryNodeFieldOnDomain', 'Beach on ' + domain.lower(), col)
        sample.data_type, sample.domain = 'FLOAT', domain
        plug(contact, sample.inputs['Value'])
        contact = sample.outputs['Value']
    clear = calc('LESS_THAN', 'Outside beach', 3, contact, .000001)
    blend = calc('SUBTRACT', 'Remaining land coverage', 3, 1., shore)
    available = choose('Follow terrain blend', 4, controls[FOLLOW_BEACH_BLEND], clear, blend)
    reduced = calc('MULTIPLY', 'Grass outside sand', 5, grass, available)
    plug(choose('Exclude beach', 6, controls[EXCLUDE_BEACH], grass, reduced), port)
    tree['tsg_grass_beach'] = True


def _attach_fades(tree, controls):
    nodes = {n.label: n for n in tree.nodes if n.label}
    new, plug, calc, ramp, choose, section = mask_tools(tree)
    section('Grass • Shore and road transitions', (4350, -19200))
    store = nodes[DRY_GRASS]
    port = store.inputs['Value']
    # Preserve the hard face exclusions even with very wide fades. Reuse
    # the projected distances so steep slopes do not stretch the bands.
    safe = port.links[0].from_socket

    def fade(label, width, valid, distance):
        enabled = calc('GREATER_THAN', label + ' fade enabled', 1, width, 0.)
        active = calc('MULTIPLY', label + ' in use', 2, valid, enabled)
        weight = ramp(label + ' density', 2, distance, 0., width)
        return choose(label + ' falloff', 3, active, 1., weight)

    water = fade('Water', controls[WATER_FADE], nodes['Has nearby flooded mesh'].outputs[0],
                 nodes['Distance to shoreline'].outputs['Distance'])
    road_distance = nodes['Road scatter'].inputs['Value'].links[0].from_socket
    beyond = calc('SUBTRACT', 'Beyond road shoulder and clearance', 0, road_distance,
                  nodes['Road scatter fade end'].outputs[0])
    road = fade('Road', controls[ROAD_FADE], nodes['Valid path on dry land'].outputs[0], beyond)
    density = calc('MINIMUM', 'Nearest limiting edge', 4, water, road)
    plug(calc('MULTIPLY', 'Dry grass with transitions', 5, safe, density), port)

    # The material and the independent scatter profile each have a pair
    # of ramps. Follow only the two unprefixed material inputs.
    section('Beach • Landward blend', (4000, 3200))
    blend = controls[BEACH_BLEND]
    solid = calc('SUBTRACT', 'Full beach coverage', 0, 1., blend)
    soft = calc('GREATER_THAN', 'Soft beach edge', 0, blend, 0.)
    for key in ('Beach Width', 'Beach Rise'):
        limit = controls[key]
        edge = next(link.to_node for link in limit.links
                    if link.to_node.type == 'MAP_RANGE' and link.to_socket.name == 'From Max')
        distance = edge.inputs['Value'].links[0].from_socket
        plug(calc('MULTIPLY', key + ' fade start', 1, limit, solid), edge.inputs['From Min'])
        result = edge.outputs['Result']
        targets = [link.to_socket for link in result.links]
        hard = calc('LESS_THAN', key + ' hard edge', 1, distance, limit)
        weight = choose(key + ' transition', 2, soft, hard, result)
        for target in targets:
            plug(weight, target)
    tree['tsg_edge_transitions'] = True


def store_landscape_masks(tree: bpy.types.NodeTree, geometry, controls, z, normal_z,
                          inside, distance, valid, dry_neighbours, shore_grass, outcrop_tex, outcrop_scatter,
                          outcrop_profile, outcrop_margin):
    links = tree.links
    new, plug, calc, ramp, choose, section = mask_tools(tree)
    section('05  Landscape masks • local height, slope and shoreline', (3200, -300))

    def band(label, col, value, start, fade):
        return ramp(label, col, value, start, calc('ADD', label + ' end', col-1, start, fade))

    water = controls['Show Water']
    delta = calc('SUBTRACT', 'Height above water', 0, z, controls['Water Level'])
    # Use the exact water elevation for the new fields. The legacy grass mask
    # adds a small safety margin and suppresses neighbouring crossing faces.
    submerged = calc('MULTIPLY', 'Below water in its footprint', 2,
                     calc('MULTIPLY', 'Water footprint', 0, water, inside),
                     calc('LESS_THAN', 'Below surface', 1, delta, 0.))
    dry = calc('SUBTRACT', 'Dry land', 3, 1., submerged)
    # A vertex weight is interpolated across its faces. Reserve crossing faces
    # for the two-sided transition so strict dry/wet systems cannot leak over.
    dry_gate = new('GeometryNodeSwitch', 'Dry neighbourhood or water off', 2)
    dry_gate.input_type = 'FLOAT'
    dry_gate.inputs['False'].default_value = 1.
    links.new(water, dry_gate.inputs['Switch'])
    links.new(dry_neighbours, dry_gate.inputs['True'])
    dry_safe = dry_gate.outputs[0]
    interior = new('GeometryNodeBlurAttribute', 'Submerged neighbours', 3)
    interior.data_type = 'FLOAT'
    interior.inputs['Iterations'].default_value = 2
    links.new(submerged, interior.inputs['Value'])
    wet_safe = calc('GREATER_THAN', 'Fully submerged neighbourhood', 4, interior.outputs['Value'], .999999)
    angle = calc('ARCCOSINE', 'Local slope (radians)', 0, normal_z)
    depth = calc('MULTIPLY', 'Depth below surface', 1, delta, -1.)
    has_water = calc('MULTIPLY', 'Has nearby flooded mesh', 0, water, valid)

    def profile(prefix):
        def param(key):
            return controls[prefix + key]
        high = band('Upper elevation', 1, z, param('Highland Start'), param('Highland Fade'))
        rock = band('Slope exposure', 1, angle, param('Rock Slope Start'), param('Rock Slope Fade'))
        depth_fade = ramp('Shallows', 1, depth, 0., param('Shallow Depth'), True)
        shore = calc('MULTIPLY', 'Shore extent', 2,
                     ramp('Horizontal shore fade', 1, distance, 0., param('Beach Width'), True),
                     ramp('Limit cliffs above shore', 1, delta, 0., param('Beach Rise'), True))
        shore = calc('MULTIPLY', 'Existing shoreline', 3, has_water, shore)
        start, fade = param('Bed Start Depth'), param('Bed Fade Depth')
        bed = choose('Bed transition or hard edge', 3, calc('GREATER_THAN', 'Soft edge', 1, fade, 0.),
                     calc('SUBTRACT', 'At or below bed start', 2, 1., calc('LESS_THAN', 'Above bed start', 1, depth, start)),
                     band('Bed depth fade', 2, depth, start, fade))
        fields = {
            ROCK: calc('MULTIPLY', 'Dry rock faces', 4, dry_safe, rock),
            HIGH: calc('MULTIPLY', 'Dry highlands', 4, dry_safe, high),
            BED: calc('MULTIPLY', 'Submerged bed', 4, wet_safe, bed),
            TRANSITION: calc('ADD', 'Both sides of shore', 5,
                calc('MULTIPLY', 'Land to waterline', 4, dry, shore),
                calc('MULTIPLY', 'Bed to waterline', 4, submerged, depth_fade)),
        }
        if prefix:
            fields[BEACH] = calc('MULTIPLY', 'Dry beach', 4, dry_safe, shore)
            fields[SHALLOW] = calc('MULTIPLY', 'Shallow bottom', 4, wet_safe, depth_fade)
        return fields

    section('06  Texture blend masks', (4600, 1900))
    texture = profile('')
    noise = new('ShaderNodeTexNoise', 'Lowland boundary variation', 0)
    plug(new('GeometryNodeInputPosition', 'Terrain-local position', -2).outputs[0], noise.inputs['Vector'])
    plug(calc('DIVIDE', 'Inverse patch size', -1, 1., controls['Lowland Patch Size']), noise.inputs['Scale'])
    noise.inputs['Detail'].default_value = 2.
    signed_noise = calc('SUBTRACT', 'Signed boundary noise', 2,
                        calc('MULTIPLY', 'Double noise range', 1, noise.outputs['Fac'], 2.), 1.)
    variation = calc('MULTIPLY', 'Boundary offset in metres', 3, signed_noise, controls['Lowland Edge Variation'])
    ceiling = calc('ADD', 'Local lowland ceiling', 4, controls['Lowland Ceiling'], variation)
    altitude = ramp('Lowland elevation blend', 6, z, ceiling,
                    calc('ADD', 'Upper fade end', 5, ceiling, controls['Lowland Blend Distance']), True)
    slope = ramp('Lowland slope blend', 6, angle, controls['Lowland Slope Start'],
                 calc('ADD', 'Slope fade end', 5, controls['Lowland Slope Start'], controls['Lowland Slope Blend']), True)
    coverage = calc('MULTIPLY', 'Lowland on gentle slopes', 7, altitude, slope)
    texture[LOW] = calc('MULTIPLY', 'Dry lowland texture', 9, dry_safe,
                        calc('MULTIPLY', 'Lowland coverage', 8, coverage, controls['Lowland Coverage']))
    section('07  Geo-Scatter vertex groups', (4600, -500))
    fields = profile(SCATTER_PREFIX)
    section('08  Lowland and grass distribution', (4600, -3200))
    elevation = band('Lowland upper falloff', 1, z, controls['Lowland Full Below'], controls['Lowland Upper Fade'])
    low = calc('SUBTRACT', 'Low elevations', 2, 1., elevation)
    base = band('Lowland base fade', 1, z, controls['Lowland Base Height'], controls['Lowland Base Fade'])
    low = calc('MULTIPLY', 'Lowland height interval', 3, low,
               choose('Optional lower edge', 2, controls['Lowland Limit Base'], 1., base))
    steep = band('Slope falloff', 1, angle, controls['Lowland Full Slope'], controls['Lowland Slope Fade'])
    gentle = calc('SUBTRACT', 'Gentle slopes', 2, 1., steep)
    low = calc('MULTIPLY', 'Lowland distribution', 4, low,
               choose('Optional slope limit', 3, controls['Lowland Limit Slope'], 1., gentle))
    fields[LOW] = calc('MULTIPLY', 'Dry lowlands', 5, dry_safe, low)
    section('09  Road centreline in terrain-local XY', (6300, -3200))
    path_distance, has_path, _ = curve_fields.planar_distance(tree, new, controls['Road Curve'], 'Editable road curve')
    radius = calc('MULTIPLY', 'Half width', 3, controls['Road Width'], .5)
    margin = calc('ADD', 'Scatter clearance on each side', 4, radius, controls['Road Scatter Margin'])
    gate = calc('MULTIPLY', 'Valid path on dry land', 4, has_path, dry_safe)

    def road_band(edge, label):
        end = calc('ADD', label + ' fade end', 5, edge, controls['Road Feather'])
        weight = ramp(label, 6, path_distance, edge, end, True)
        return calc('MULTIPLY', label + ' on land', 7, gate, weight)

    fields[ROAD_EDGE] = ramp('Road centre to shoulder', 6, path_distance, 0., radius)
    fields[ROAD_SHADER] = road_band(radius, 'Road material')
    fields[ROAD_ONLY] = road_band(margin, 'Road scatter')
    combined = calc('MAXIMUM', 'Path and dry rock exposures', 8, fields[ROAD_ONLY], fields[ROCK])
    exclusion = choose('Add rock slopes to Road', 9, controls['Road Includes Rock Slopes'],
                       fields[ROAD_ONLY], combined)
    # Preserve the grass on existing scenes until there is an actual path.
    fields[ROAD] = choose('Active path exclusion', 10, has_path, 0., exclusion)
    # Keep feathered scatter weights for the Road group, but exclude the
    # whole visible road and its optional margin from grass.
    road_clear = calc('GREATER_THAN', 'Road including feather', 11, fields[ROAD_ONLY], 0.)
    fields[GRASS] = calc('MULTIPLY', 'Grass on dry land outside roads', 12, shore_grass,
                         calc('SUBTRACT', 'Outside road', 12, 1., road_clear))

    section('Rock outcrop • texture and independent scatter weights', (7800, -3800))
    # Give shoreline, submerged bed and road their existing visual precedence.
    visibility = dry_safe
    for i, (label, weight) in enumerate((('Shore', texture[TRANSITION]), ('Road', fields[ROAD_SHADER]))):
        outside = calc('SUBTRACT', 'Outside ' + label, 2 * i, 1., weight)
        visibility = calc('MULTIPLY', label + ' priority', 2 * i + 1, visibility, outside)
    fields[outcrop.SHADER] = calc('MULTIPLY', 'Blended rock material', 4, outcrop_tex, visibility)
    land_rock = calc('MULTIPLY', 'Dry outcrop', 0, outcrop_scatter, dry_safe)
    outside_path = calc('SUBTRACT', 'Outside scatter path', 0, 1., fields[ROAD_ONLY])
    fields[outcrop.GROUP] = calc('MULTIPLY', 'Exposed outcrop for scatter', 1, land_rock, outside_path)
    section('Rock materials and Geo-Scatter zones', (8000, -6000))
    fade = controls['Outcrop Zone Fade']
    foot_end = controls['Outcrop Foot End']
    foot = ramp('Talus at the foot', 1, outcrop_profile,
                calc('SUBTRACT', 'Foot transition starts', 0, foot_end, fade), foot_end, True)
    summit = band('Summit elevation', 1, outcrop_profile, controls['Outcrop Summit Start'], fade)
    wall = band('Wall exposure', 1, angle, controls['Outcrop Wall Slope'], radians(12))
    ledge = calc('SUBTRACT', 'Gentle surface', 2, 1., wall)
    foot = calc('MULTIPLY', 'Foot material', 3, foot, ledge)
    summit = calc('MULTIPLY', 'Summit material', 3, summit, ledge)
    # Local mixes are independent of the outer terrain blend. An empty slot
    # inherits the wall shader. The three scatter weights partition the existing group.
    fields[outcrop.FOOT_MIX], fields[outcrop.SUMMIT_MIX] = foot, summit
    remaining = calc('MULTIPLY', 'Below summit', 5, fields[outcrop.GROUP],
                     calc('SUBTRACT', 'Outside summit', 4, 1., summit))
    fields[outcrop.FOOT] = calc('MULTIPLY', 'Talus density', 6, remaining, foot)
    fields[outcrop.FACES] = calc('SUBTRACT', 'Exposed wall density', 7, remaining, fields[outcrop.FOOT])
    fields[outcrop.SUMMIT] = calc('MULTIPLY', 'Summit density', 6, fields[outcrop.GROUP], summit)

    section('Thermal deposits and exposed ground', (8300, -7200))
    delta = new('GeometryNodeInputNamedAttribute', 'Thermal height change in metres', 0)
    delta.data_type = 'FLOAT'
    delta.inputs['Name'].default_value = process.DELTA
    deposit = delta.outputs['Attribute']
    removed = calc('MULTIPLY', 'Eroded depth', 1, deposit, -1.)
    texture_gate = calc('MULTIPLY', 'Scree below the outcrop layer', 2, visibility,
                        calc('SUBTRACT', 'Outside drawn rock', 1, 1., outcrop_tex))
    scatter_gate = calc('MULTIPLY', 'Dry deposits off the road', 3,
                        calc('MULTIPLY', 'Dry off-road ground', 1, dry_safe, outside_path),
                        calc('SUBTRACT', 'Outside the scatter outcrop', 2, 1., outcrop_scatter))
    fields[process.SCREE_SHADER] = calc('MULTIPLY', 'Visible scree', 4, texture_gate,
                                       band('Deposit material', 2, deposit, controls['Deposit Start'], controls['Deposit Fade']))
    for name, depth in ((process.SCREE, deposit), (process.EXPOSURE, removed)):
        fields[name] = calc('MULTIPLY', name, 4, scatter_gate, band(name + ' threshold', 2, depth,
                            controls['Scatter Deposit Start'], controls['Scatter Deposit Fade']))

    section('Painted weights • terrain footprint', (8200, -10200))
    erase, stones, plants, overlay = paint_masks.sample(tree, controls, new, calc)
    fields[paint_masks.OVERLAY] = calc('MULTIPLY', 'Paint on exposed terrain', 10, overlay, texture_gate)
    fields[paint_masks.STONES] = calc('MULTIPLY', 'Painted stone density', 10, stones,
                                      calc('MULTIPLY', 'Dry ground off-road', 9, dry_safe, outside_path))
    painted_rock = calc('MULTIPLY', 'Optional exposed paint', 11, fields[paint_masks.OVERLAY],
                        controls['Paint Surface Clears Grass'])

    section('Grass exclusion on faces touching rock', (8400, -8200))
    exposed = calc('MAXIMUM', 'Rock material on terrain or outcrop', 0, texture[ROCK], fields[outcrop.SHADER])
    scatter_rock = calc('MAXIMUM', 'Designated rock scatter', 0, fields[ROCK], fields[outcrop.GROUP])
    rock = calc('MAXIMUM', 'All exposed rock', 1, exposed, scatter_rock)
    rock = calc('MAXIMUM', 'Include visible scree', 1, rock, fields[process.SCREE_SHADER])
    rock = calc('MAXIMUM', 'Include painted rock', 2, rock, painted_rock)
    # Sample the same point fields that the renderer and Geo-Scatter interpolate.
    # A face with even one rocky corner must have zero grass at every corner.
    for domain in ('POINT', 'FACE'):
        sample = new('GeometryNodeFieldOnDomain', 'Rock on ' + domain.lower() + ' domain', 2 if domain == 'POINT' else 3)
        sample.data_type, sample.domain = 'FLOAT', domain
        links.new(rock, sample.inputs['Value'])
        rock = sample.outputs['Value']
    blocked = calc('GREATER_THAN', 'Touches a rocky face', 4, rock, 0.)
    clear = calc('MAXIMUM', 'Rock and optional outer margin', 5, blocked, outcrop_margin)
    fields[GRASS] = calc('MULTIPLY', 'Grass on rock-free faces', 7, fields[GRASS],
                         calc('SUBTRACT', 'Available for grass', 6, 1., clear))
    fields[GRASS] = calc('MULTIPLY', 'Painted grass clearance', 9, fields[GRASS],
                         calc('SUBTRACT', 'Outside brush', 8, 1., erase))
    fields[paint_masks.PLANTS] = calc('MULTIPLY', 'Plants on eligible grassland', 10, plants, fields[GRASS])

    section('LowGround • vegetation', (6200, -11700))
    # Strict fallback. vegetation_edges.attach inserts the independent LowGround edge here.
    def lg(name):
        return controls['Vegetation ' + name]

    def falloff(label, value, start, end):
        result = ramp(label, 4, value, start, end, True)
        result.node.interpolation_type = 'SMOOTHERSTEP'
        return result

    height = falloff('LowGround height', z, lg('Height'),
                     calc('ADD', 'LowGround upper limit', 3, lg('Height'), lg('Fade')))
    slope_end = calc('MINIMUM', 'Limit to 90 degrees', 1, radians(90),
                     calc('ADD', 'Slope limit', 0, lg('Slope'), lg('Slope Fade')))

    def slope_value(label, limit):
        return calc('SUBTRACT', label, 3, 1., calc('COSINE', label + ' cosine', 2, limit))

    slope = falloff('LowGround slope', calc('SUBTRACT', 'Stored slope', 3, 1., normal_z),
                    slope_value('Full slope', lg('Slope')), slope_value('End slope', slope_end))
    profile_weight = calc('MULTIPLY', 'LowGround profile', 5, height, slope)
    # No interpolation back over the road on faces touching its feather.
    contact = road_clear
    for i, domain in enumerate(('POINT', 'FACE')):
        sample = new('GeometryNodeFieldOnDomain', 'Road on ' + domain.lower(), 2 + i)
        sample.data_type, sample.domain = 'FLOAT', domain
        links.new(contact, sample.inputs['Value'])
        contact = sample.outputs['Value']
    clear_road = calc('LESS_THAN', 'Off road', 4, contact, .000001)
    base = calc('MULTIPLY', 'Grass within lowlands', 6, fields[GRASS], profile_weight)
    base = calc('MULTIPLY', 'Exclude road edges', 7, base, clear_road)
    # Use the same 4D noise coordinates, seed and centred perturbation as
    # a custom material mask. Noise cannot reintroduce excluded regions.
    from . import vegetation_edges
    patches = vegetation_edges.noise_pattern('LowGround', lg, new, plug, calc, ramp, choose)
    coverage = calc('MULTIPLY', 'LowGround density', 11, patches, lg('Density'))
    fields[LOWGROUND] = calc('MULTIPLY', 'Dry LowGround only', 12, base, coverage)


    section('10  Named vertex weights and shader attributes', (9300, 500))
    flow = new('GeometryNodeInputNamedAttribute', 'Runoff raster', 1)
    flow.data_type = 'FLOAT'
    flow.inputs['Name'].default_value = 'tsg_flow'
    dry_flow = calc('MULTIPLY', 'Dry channel beds', 2, dry_safe, flow.outputs['Attribute'])
    fields['tsg_layer_runoff'] = calc('MULTIPLY', 'Channel material', 3, dry_flow, controls['Runoff Texture Strength'])
    fields[RUNOFF] = calc('MULTIPLY', 'Channel scatter', 3, dry_flow, controls['Runoff Scatter Strength'])
    fields.update({alias: texture[key] for key, alias in SHADER.items()})
    for i, (name, field) in enumerate(fields.items()):
        n = new('GeometryNodeStoreNamedAttribute', name, 6 + i)
        n.data_type = 'FLOAT'
        n.domain = 'POINT'
        n.inputs['Name'].default_value = name
        links.new(geometry, n.inputs['Geometry'])
        links.new(field, n.inputs['Value'])
        geometry = n.outputs['Geometry']
    return geometry
```

## layer_mapping.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inject mapping at coordinate sources, before the material's own transforms."""
import bpy

SCALE_PORT = 'Landscape XY multiplier'
ANGLE_PORT = 'Landscape Z rotation'
_COORDS = {'TEX_COORD': {'Generated', 'UV', 'Object'}, 'UVMAP': {'UV'},
           'NEW_GEOMETRY': {'Position'}}


def multiply(tree, first, second, label, location):
    node = tree.nodes.new('ShaderNodeVectorMath')
    node.operation = 'MULTIPLY'
    node.label, node.location = label, location
    tree.links.new(first, node.inputs[0])
    tree.links.new(second, node.inputs[1])
    return node.outputs['Vector']


def _targets(tree):
    """Coordinates used explicitly, and 3D/image textures using implicit coordinates."""
    explicit, implicit = [], []
    for n in tree.nodes:
        for output in n.outputs:
            if output.name in _COORDS.get(n.type, ()) and output.is_linked:
                explicit.append(output)
        vector = n.inputs.get('Vector')
        if (n.bl_idname.startswith('ShaderNodeTex') and n.type not in {'TEX_ENVIRONMENT', 'TEX_IES'}
                and vector and vector.enabled and not vector.is_linked and vector.hide_value):
            implicit.append((vector, 'UV' if n.type == 'TEX_IMAGE' else 'Generated'))
    return explicit, implicit


def _rotate_tangent_maps(tree, angle, projected):
    """Turn a sampled UV normal's tangent direction along with a rotated PBR tile."""
    for normal in list(tree.nodes):
        if normal.type != 'NORMAL_MAP' or normal.space != 'TANGENT' or not normal.inputs['Color'].is_linked:
            continue
        color = normal.inputs['Color']
        sample = color.links[0].from_node
        if sample in projected or sample.type != 'TEX_IMAGE' or sample.projection != 'FLAT':
            continue
        # Limit the correction to tiles with UV origins, including the PBR importer's
        # scaling and ordinary Mapping nodes. Artist-defined vector fields keep their basis.
        coord = sample.inputs['Vector']
        if coord.is_linked:
            source = coord.links[0].from_socket
            while source.node.type in {'MAPPING', 'VECT_MATH', 'REROUTE'} and source.node.inputs[0].is_linked:
                source = source.node.inputs[0].links[0].from_socket
            if source.node.type not in {'TEX_COORD', 'UVMAP'} or source.name != 'UV':
                continue
        turn = tree.nodes.new('ShaderNodeVectorRotate')
        turn.label = 'Rotate tangent normal with UV tile'
        turn.rotation_type = 'Z_AXIS'
        turn.inputs['Center'].default_value = (.5, .5, 0.)
        turn.location = (normal.location.x - 160, normal.location.y - 200)
        tree.links.new(color.links[0].from_socket, turn.inputs['Vector'])
        tree.links.new(angle, turn.inputs['Angle'])
        tree.links.new(turn.outputs['Vector'], color)


def map_coordinates(tree, coords, scale, angle, label, location):
    rotate = tree.nodes.new('ShaderNodeVectorRotate')
    rotate.rotation_type = 'Z_AXIS'
    # Inverse sampling rotates the visible pattern counter-clockwise in the XY plane.
    rotate.invert = True
    rotate.label, rotate.location = label + ' rotation', (location[0] - 180, location[1])
    tree.links.new(coords, rotate.inputs['Vector'])
    tree.links.new(angle, rotate.inputs['Angle'])
    return multiply(tree, rotate.outputs['Vector'], scale, label, location)


def map_texture_inputs(tree, scale, angle, projected=()):
    explicit, implicit = _targets(tree)
    _rotate_tangent_maps(tree, angle, projected)
    for output in explicit:
        destinations = [edge.to_socket for edge in output.links]
        node = output.node
        mapped = map_coordinates(tree, output, scale, angle, 'Landscape XY', (node.location.x + 350, node.location.y - 100))
        for dest in destinations:
            tree.links.new(mapped, dest)
    if implicit:
        coords = tree.nodes.new('ShaderNodeTexCoord')
        coords.location = (-1200, 0)
        mapped = {}
        for dest, name in implicit:
            if name not in mapped:
                mapped[name] = map_coordinates(tree, coords.outputs[name], scale, angle, 'Landscape ' + name,
                                               (-800, -240 * len(mapped)))
            tree.links.new(mapped[name], dest)


def add_mapping_port(tree: bpy.types.NodeTree, private: list, cache: dict) -> tuple[str, str]:
    """Copy coordinate-generating nested groups once. Keep source assets intact."""
    socket = tree.interface.new_socket(name=SCALE_PORT, in_out='INPUT', socket_type='NodeSocketVector')
    socket.default_value = (1., 1., 1.)
    rotation = tree.interface.new_socket(name=ANGLE_PORT, in_out='INPUT', socket_type='NodeSocketFloat')
    rotation.subtype = 'ANGLE'
    inlet = tree.nodes.new('NodeGroupInput')
    inlet.location = (-1200, 500)
    scale = next(s for s in inlet.outputs if s.identifier == socket.identifier)
    angle = next(s for s in inlet.outputs if s.identifier == rotation.identifier)
    map_texture_inputs(tree, scale, angle)
    for instance in list(tree.nodes):
        if instance.type != 'GROUP' or not instance.node_tree or instance.get('tsg_wet_shoreline_shader'):
            continue
        source = instance.node_tree
        if source not in cache:
            edited = source.copy()
            edited.name = 'TSG mapped • ' + source.name
            edited.use_fake_user = False
            edited.use_extra_user = False
            edited['tsg_mapping_copy'] = True
            private.append(edited)
            ports = add_mapping_port(edited, private, cache)
            cache[source] = (edited, ports)
        edited, ports = cache[source]
        instance.node_tree = edited
        for field, port in zip((scale, angle), ports):
            tree.links.new(field, next(s for s in instance.inputs if s.identifier == port))
    return socket.identifier, rotation.identifier


def remove_unused_groups(groups) -> None:
    """Release only private groups, in dependency order, including shared children."""
    pending = set(groups)
    while pending:
        unused = {g for g in pending if not g.users}
        if not unused:
            break
        pending -= unused
        for group in unused:
            pending.update(n.node_tree for n in group.nodes if n.type == 'GROUP' and
                           n.node_tree and (n.node_tree.get('tsg_custom_layer_owned') or n.node_tree.get('tsg_mapping_copy') or n.node_tree.get('tsg_layer_snapshot')))
            bpy.data.node_groups.remove(group)
```

## layer_materials.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compose editable material snapshots using Blender's native node-group operation."""
from contextlib import contextmanager, nullcontext
from math import radians
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty
from . import landscape_masks as masks
from . import layer_mapping, outcrop, custom_materials, wet_shoreline

ROCK_LAYERS = (('outcrop', 'Rock Faces'), ('outcrop_foot', 'Talus / Foot'), ('outcrop_summit', 'Summit'))
LAYERS = (('ground', 'Ground'), ('rock', 'Rock'), ('beach', 'Beach'),
          ('bed', 'Underwater bed'), ('high', 'Highlands (optional)'), ('road', 'Road'),
          *ROCK_LAYERS, ('scree', 'Thermal Scree (optional)'), ('painted', 'Painted Surface (optional)'),
          ('low', 'Lowlands (optional)'), ('rock_b', 'Rock B (optional)'),
          ('road_b', 'Road B (optional)'), ('runoff', 'Runoff (optional)'))
PALETTE = {
    'ground': ((.055, .035, .018), (.22, .17, .075), .85, 3.),
    'rock': ((.075, .080, .078), (.36, .35, .30), .74, 1.8),
    'beach': ((.14, .095, .050), (.48, .36, .19), .63, 6.),
    'bed': ((.06, .055, .035), (.22, .20, .13), .56, 4.),
    'road': ((.065, .034, .016), (.29, .16, .072), .92, 8.),
}


def source_allowed(self, material):
    return not (material.get('tsg_layered') or material.get('tsg_outcrop_surface'))


def _outcrop_axis_size(axis: int, key: str = 'outcrop'):
    """Expose tile size directly on the existing shader without rebuilding saved materials."""
    def controls(settings):
        mat = settings.id_data.active_material
        xy, _ = control_nodes(mat, key)
        if xy is None:
            return None, settings.outcrop_texture_size if key == 'outcrop' else 1.
        old_size = outcrop_size_node(mat) if key == 'outcrop' else None
        # The 2.10 graph samples UV/object coordinates at XY frequency / uniform size.
        # The 2.9 graph uses XY frequency directly. Keep Z and the shared mapping intact.
        unit = max(.001, old_size.inputs[0].default_value) if old_size else 1.
        return xy.inputs[axis], unit

    def get(settings):
        socket, unit = controls(settings)
        frequency = socket.default_value if socket is not None else getattr(settings, 'xy_' + key)[axis]
        return unit / frequency if frequency else 0.

    def set_value(settings, size):
        socket, unit = controls(settings)
        frequency = unit / size if size else 0.
        if socket is not None:
            socket.default_value = frequency
        else:
            getattr(settings, 'xy_' + key)[axis] = frequency

    direction = 'X' if axis == 0 else 'Y'
    return FloatProperty(name='Texture Size ' + direction, default=1., soft_min=.01, soft_max=8.,
                         precision=3, get=get, set=set_value,
                         description=f'Relative feature size along {direction}. 2 doubles the size, 0.5 halves it')


class TSG_PG_landscape(bpy.types.PropertyGroup):
    fill_rock: BoolProperty(name='Continuous Rock Base', default=False, update=custom_materials._controls_updated,
        description='The first enabled Rock material covers the rock region at full strength without its own mask. Subsequent layers blend as usual')
    mesh_mode: EnumProperty(name='Output', items=[
        ('MESH', 'Mesh', 'Static mesh without modifiers. Relief stays in the material'),
        ('RELIEF', 'Mesh + Displacement', 'Cycles bakes the final displacement into the copy’s vertices'),
        ('ADAPTIVE', 'Mesh + Adaptive', 'Keep the last active adaptive subdivision modifier on the copy')], default='MESH')
    mesh_levels: IntProperty(name='Mesh Subdivisions', min=0, max=3, default=0,
        description='Each level splits each quad into four. High resolutions require more RAM')
    mesh_hide_source: BoolProperty(name='Hide Original Terrain', default=True,
        description='Hide the original in the viewport and renders to prevent overlapping surfaces')
    lowground_height: FloatProperty(name='Full Coverage Up To (m)', default=0., soft_min=-10., soft_max=10.,
        description='Local terrain height where the material starts fading uphill', update=custom_materials._controls_updated)
    lowground_fade: FloatProperty(name='Uphill Fade (m)', default=.8, min=.001, soft_max=5.,
        description='Height difference between full and zero coverage', update=custom_materials._controls_updated)
    lowground_slope: FloatProperty(name='Full Strength Up to Slope', subtype='ANGLE', default=radians(15),
        min=0., max=radians(89.), update=custom_materials._controls_updated)
    lowground_slope_fade: FloatProperty(name='Slope Fade', subtype='ANGLE', default=radians(15),
        min=radians(.1), max=radians(90), update=custom_materials._controls_updated)
    fill_ground: BoolProperty(name='Continuous Base', default=True, update=custom_materials._controls_updated,
        description='The first full-coverage lowland material fills gaps between regions when Ground is unset')
    surface_method: EnumProperty(name='Cycles Surface Mode', items=[
        ('BUMP', 'Bump Only', ''), ('DISPLACEMENT', 'Displacement Only', ''),
        ('BOTH', 'Displacement and Bump', '')], default='BUMP',
        description='Shared mode for all terrain regions')
    preview_zone: EnumProperty(items=custom_materials.ZONE_ITEMS, default='global')
    layers: bpy.props.CollectionProperty(type=custom_materials.TSG_Custom_MaterialLayer)
    active_index: IntProperty(default=0, min=0, update=custom_materials._controls_updated)
    preview_mask: BoolProperty(name='Mask Preview', description='Show coverage in the material and render before applying Rock Outcrop',
                               update=custom_materials._controls_updated)
    paint_resolution: IntProperty(name='Paint grid (long side)', default=161, min=9, max=257,
        description='Number of brush samples along the long side when creating the paint guide')
    scatter_asset: PointerProperty(type=bpy.types.Object, name='Asset',
        poll=lambda self, obj: obj.type == 'MESH' and obj != self.id_data and not obj.get('tsg_weight_guide')
             and not any(m.type == 'NODES' and m.node_group and
                         (m.node_group.get('tsg_asset_scatter') or m.node_group.get('tsg_generator')) for m in obj.modifiers))
    asset_mask: EnumProperty(name='Distribution', items=masks.MASK_ITEMS, default=masks.paint_masks.STONES)
    keep_preset_surface: BoolProperty(name='Keep Material on Apply Preset',
        description='Apply the terrain preset while retaining the current surface and layered materials')
    outcrop_size_x: _outcrop_axis_size(0)
    outcrop_size_y: _outcrop_axis_size(1)
    # Saved 2.10 materials and unbuilt layer settings retain their uniform reference scale.
    outcrop_texture_size: FloatProperty(name='Texture size', default=1., min=.001, soft_max=8.,
        description='Relative tile size in all axes. Two makes each feature twice as large')
    ground: PointerProperty(type=bpy.types.Material, name='Ground', poll=source_allowed)
    rock_b: PointerProperty(type=bpy.types.Material, name='Rock B', poll=source_allowed)
    rock: PointerProperty(type=bpy.types.Material, name='Rock', poll=source_allowed)
    beach: PointerProperty(type=bpy.types.Material, name='Beach', poll=source_allowed)
    bed: PointerProperty(type=bpy.types.Material, name='Underwater bed', poll=source_allowed)
    low: PointerProperty(type=bpy.types.Material, name='Lowlands', poll=source_allowed)
    high: PointerProperty(type=bpy.types.Material, name='Highlands', poll=source_allowed)
    runoff: PointerProperty(type=bpy.types.Material, name='Runoff', poll=source_allowed)
    road_b: PointerProperty(type=bpy.types.Material, name='Road B', poll=source_allowed)
    road: PointerProperty(type=bpy.types.Material, name='Road', poll=source_allowed)
    outcrop: PointerProperty(type=bpy.types.Material, name='Rock Outcrop', poll=source_allowed)
    outcrop_foot: PointerProperty(type=bpy.types.Material, name='Talus / Foot', poll=source_allowed)
    outcrop_summit: PointerProperty(type=bpy.types.Material, name='Summit', poll=source_allowed)
    scree: PointerProperty(type=bpy.types.Material, name='Thermal Scree', poll=source_allowed)
    painted: PointerProperty(type=bpy.types.Material, name='Painted Surface', poll=source_allowed)
    rock_mapping: EnumProperty(name='Mapping', items=[(key, title, '') for key, title in ROCK_LAYERS])
    previous_surface: PointerProperty(type=bpy.types.Material, name='Previous surface')
    edit_scope: EnumProperty(name='Edit mapping', items=[('all', 'All layers', 'Shared multiplier'),
        *((key, title, '') for key, title in LAYERS)], default='all')


for _zone in custom_materials.ZONES:
    TSG_PG_landscape.__annotations__[_zone + '_stack'] = PointerProperty(type=custom_materials.TSG_PG_zone_stack)

SCOPES = ('all', *(key for key, _ in LAYERS))
for _key, _title in ROCK_LAYERS[1:]:
    for _axis, _suffix in enumerate(('x', 'y')):
        TSG_PG_landscape.__annotations__[f'{_key}_size_{_suffix}'] = _outcrop_axis_size(_axis, _key)
for _scope in SCOPES:
    TSG_PG_landscape.__annotations__['rotation_' + _scope] = FloatProperty(
        default=0., soft_min=-180., soft_max=180., name='Rotation Z (°)')
    TSG_PG_landscape.__annotations__['xy_' + _scope] = FloatVectorProperty(
        size=2, default=(1., 1.), soft_min=.001, soft_max=16., name='Mapping scale')
    TSG_PG_landscape.__annotations__['strength_' + _scope] = FloatProperty(
        default=1., soft_min=0., soft_max=5., name='Displacement multiplier')


def _control_tree(mat, key):
    if not mat or not mat.node_tree:
        return None
    if key.startswith('outcrop'):
        return next((n.node_tree for n in mat.node_tree.nodes if n.type == 'GROUP' and
                     n.node_tree and n.node_tree.get('tsg_outcrop_wrapper')), None)
    return mat.node_tree if mat.get('tsg_relief') else None


def control_nodes(mat, key):
    tree = _control_tree(mat, key)
    return ((tree.nodes.get('TSG Scale ' + key), tree.nodes.get('TSG Strength ' + key))
            if tree else (None, None))


def remember_controls(settings, mat):
    size = outcrop_size_node(mat)
    if size:
        settings.outcrop_texture_size = max(.001, size.inputs[0].default_value)
    for key in SCOPES:
        xy, strength = control_nodes(mat, key)
        if xy and strength:
            setattr(settings, 'xy_' + key, tuple(s.default_value for s in list(xy.inputs)[:2]))
            setattr(settings, 'strength_' + key, strength.outputs[0].default_value)
        rotation = rotation_node(mat, key)
        if rotation:
            setattr(settings, 'rotation_' + key, rotation.inputs[0].default_value)


def rotation_node(mat, key):
    tree = _control_tree(mat, key)
    return tree.nodes.get('TSG Rotation ' + key) if tree else None


def outcrop_size_node(mat):
    tree = _control_tree(mat, 'outcrop')
    return tree.nodes.get('TSG Outcrop Tile Size') if tree else None


def _controls(tree, key, settings, y):
    xy = tree.nodes.new('ShaderNodeCombineXYZ')
    xy.name = 'TSG Scale ' + key
    xy.label = key.title() + ' • mapping'
    xy.location = (-2300, y)
    for socket, value in zip(xy.inputs, (*getattr(settings, 'xy_' + key), 1.)):
        socket.default_value = value
    strength = tree.nodes.new('ShaderNodeValue')
    strength.name = 'TSG Strength ' + key
    strength.label = key.title() + ' • relief'
    strength.location = (-2080, y)
    strength.outputs[0].default_value = getattr(settings, 'strength_' + key)
    rotation = tree.nodes.new('ShaderNodeMath')
    rotation.operation = 'RADIANS'
    rotation.name = 'TSG Rotation ' + key
    rotation.label = key.title() + ' rotation Z (degrees)'
    rotation.location = (-2300, y - 200)
    rotation.inputs[0].default_value = getattr(settings, 'rotation_' + key)
    return xy.outputs[0], strength.outputs[0], rotation.outputs[0]


def _promote_legacy_height(tree, out):
    """Promote a 2.5 importer height on the copy; keep the upstream GL normal map."""
    if out.inputs['Displacement'].is_linked:
        return
    shader = out.inputs['Surface'].links[0].from_node
    normal = shader.inputs.get('Normal')
    if not normal or not normal.is_linked:
        return
    bump = normal.links[0].from_node
    if bump.type != 'BUMP' or not bump.inputs['Height'].is_linked:
        return
    img = bump.inputs['Height'].links[0].from_node
    if img.type != 'TEX_IMAGE' or img.label != 'Height' or not img.inputs['Vector'].is_linked:
        return
    mapping = img.inputs['Vector'].links[0].from_node
    if not mapping.label.startswith('Tile size '):
        return
    disp = tree.nodes.new('ShaderNodeDisplacement')
    disp.inputs['Scale'].default_value = bump.inputs['Distance'].default_value
    tree.links.new(bump.inputs['Height'].links[0].from_socket, disp.inputs['Height'])
    tree.links.remove(normal.links[0])
    if bump.inputs['Normal'].is_linked:
        tree.links.new(bump.inputs['Normal'].links[0].from_socket, normal)
    tree.links.new(disp.outputs[0], out.inputs['Displacement'])


@contextmanager
def _shader_editor(context):
    """Borrow a viewport for native grouping; restore its editor and any pinned shader path."""
    area = next((a for a in context.screen.areas if a.type == 'VIEW_3D'), None) if context.screen else None
    if area is None:
        raise ValueError('Apply landscape layers from the Terrain tab of a 3D Viewport')
    old_type = area.ui_type
    area.ui_type = 'ShaderNodeTree'
    try:
        space = area.spaces.active
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with context.temp_override(area=area, region=region):
            pinned, shader_type = space.pin, space.shader_type
            path = [entry.node_tree for entry in space.path]
            try:
                space.shader_type = 'OBJECT'
                space.pin = True
                yield space
            finally:
                space.path.clear()
                space.shader_type = shader_type
                space.pin = pinned
                if path and pinned:
                    space.path.start(path[0])
                    for parent, child in zip(path, path[1:]):
                        group = next((n for n in parent.nodes if getattr(n, 'node_tree', None) == child), None)
                        if group:
                            space.path.append(child, node=group)
    finally:
        area.ui_type = old_type


def _snapshot(source: bpy.types.Material, space, target: str, notices: set[str], private, nested):
    """Group Surface and Displacement on a local copy. Preserve output-socket identities."""
    if not source_allowed(None, source):
        raise ValueError('Choose a source material for each layer, not a landscape composite')
    scratch = source.copy()
    group = None
    try:
        tree = scratch.node_tree
        out = (tree.get_output_node('CYCLES') or tree.get_output_node(target)) if tree else None
        if not out or not out.inputs['Surface'].is_linked:
            raise ValueError(f'{source.name}: connect a shader to Material Output / Surface')
        if tree.animation_data:
            raise ValueError(f'{source.name}: animated top-level material nodes require a static source or a shader group')
        surface = out.inputs['Surface']
        _promote_legacy_height(tree, out)
        relief = out.inputs['Displacement']
        for sock in out.inputs:
            if sock not in (surface, relief) and sock.is_linked:
                notices.add('Skipped Material Output / ' + sock.name)
                for edge in list(sock.links):
                    tree.links.remove(edge)
        # Remove unused nodes on the copy. Retain parent frames and their layout.
        keep = {out}
        pending = [sock.links[0].from_node for sock in (surface, relief) if sock.is_linked]
        while pending:
            node = pending.pop()
            if node in keep:
                continue
            keep.add(node)
            pending.extend(edge.from_node for sock in node.inputs for edge in sock.links)
            if node.parent:
                pending.append(node.parent)
        for node in list(tree.nodes):
            if node not in keep:
                tree.nodes.remove(node)
        # Leaving the output outside exposes the original sockets and their native types.
        out.parent = None
        for node in tree.nodes:
            node.select = node != out
        space.path.start(tree)
        if not bpy.ops.node.group_make.poll() or bpy.ops.node.group_make() != {'FINISHED'}:
            raise ValueError(f'Blender could not group the surface of {source.name}')
        output_link = surface.links[0]
        group = output_link.from_node.node_tree
        group['tsg_surface_port'] = output_link.from_socket.identifier
        if relief.is_linked:
            group['tsg_relief_port'] = relief.links[0].from_socket.identifier
        group.name = 'TSG Layer • ' + source.name
        group.use_extra_user = False
        group['tsg_layer_snapshot'] = True
        group['tsg_xy_port'], group['tsg_angle_port'] = layer_mapping.add_mapping_port(group, private, nested)
        return group
    except Exception:
        if group:
            bpy.data.node_groups.remove(group)
        raise
    finally:
        space.path.clear()
        bpy.data.materials.remove(scratch)


def _fallback(tree, key: str, y: float, scale, angle):
    """Starter surface with object-space variation when no image material is selected."""
    low, high, rough, frequency = PALETTE['rock' if key == 'outcrop' else key]
    def new(kind, x, dy=0):
        n = tree.nodes.new(kind)
        n.location = (x, y + dy)
        n.label = key.title()
        return n
    coord = new('ShaderNodeTexCoord', -1600)
    noise = new('ShaderNodeTexNoise', -1380)
    noise.inputs['Scale'].default_value = frequency
    noise.inputs['Detail'].default_value = 4.
    mapped = layer_mapping.map_coordinates(tree, coord.outputs['Object'], scale, angle, 'Landscape XY', (-1520, y - 250))
    tree.links.new(mapped, noise.inputs['Vector'])
    ramp = new('ShaderNodeValToRGB', -1140)
    for elem, pos, color in zip(ramp.color_ramp.elements, (.2, .8), (low, high)):
        elem.position, elem.color = pos, (*color, 1.)
    tree.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    disp = new('ShaderNodeDisplacement', -885, -220)
    disp.inputs['Scale'].default_value = .012
    tree.links.new(noise.outputs['Fac'], disp.inputs['Height'])
    # The generic outcrop is matte stone. One diffuse closure keeps the optional
    # layer inexpensive in Cycles even on an already layered terrain material.
    matte = key == 'outcrop'
    bsdf = new('ShaderNodeBsdfDiffuse' if matte else 'ShaderNodeBsdfPrincipled', -640)
    bsdf.inputs['Roughness'].default_value = rough
    tree.links.new(ramp.outputs['Color'], bsdf.inputs['Color' if matte else 'Base Color'])
    return bsdf.outputs[0], disp.outputs[0]


def discard_composite(mat: bpy.types.Material) -> None:
    if mat.users or not (mat.get('tsg_layered') or mat.get('tsg_outcrop_surface')):
        return
    groups = {n.node_tree for n in mat.node_tree.nodes if n.type == 'GROUP' and n.node_tree}
    bpy.data.materials.remove(mat)
    layer_mapping.remove_unused_groups(g for g in groups if g.get('tsg_custom_layer_owned') or g.get('tsg_layer_snapshot') or g.get('tsg_outcrop_wrapper'))


def _scale_relief(tree, vector, strength, x, y):
    if vector is None:
        return None
    n = tree.nodes.new('ShaderNodeVectorMath')
    n.operation = 'SCALE'
    n.label, n.location = 'Displacement strength', (x, y)
    tree.links.new(vector, n.inputs[0])
    tree.links.new(strength, n.inputs['Scale'])
    return n.outputs['Vector']


def _mix_relief(tree, a, b, factor, location):
    if a is None and b is None:
        return None
    node = tree.nodes.new('ShaderNodeMix')
    node.data_type = 'VECTOR'
    node.label, node.location = 'Blend displacement', location
    for sock in node.inputs:
        if not sock.enabled:
            continue
        if sock.name == 'Factor':
            tree.links.new(factor, sock)
        else:
            value = a if sock.name == 'A' else b
            if value is None:
                sock.default_value = (0., 0., 0.)
            else:
                tree.links.new(value, sock)
    return next(s for s in node.outputs if s.enabled)


def _source_layer(tree, source, key, y, scale, angle, space, target, notices, private, nested, cached):
    if not source:
        return _fallback(tree, key, y, scale, angle)
    if source not in cached:
        cached[source] = _snapshot(source, space, target, notices, private, nested)
    group = cached[source]
    n = tree.nodes.new('ShaderNodeGroup')
    n.node_tree = group
    n.location, n.label = (-640, y), key.title() + ' • ' + source.name
    for field, port in ((scale, 'tsg_xy_port'), (angle, 'tsg_angle_port')):
        tree.links.new(field, next(s for s in n.inputs if s.identifier == group[port]))
    shader = next(s for s in n.outputs if s.identifier == group['tsg_surface_port'])
    offset = next((s for s in n.outputs if s.identifier == group.get('tsg_relief_port')), None)
    return shader, offset


def attach_outcrop(context, mat, settings, notices):
    """Add/update a final blend on a private material copy. Keep the artist's base graph."""
    tree = mat.node_tree
    if not tree:
        raise ValueError('Choose a node material for the terrain surface')
    outputs = {tree.get_output_node(engine) for engine in ('CYCLES', 'EEVEE')}
    outputs.discard(None)
    if not outputs or any(not out.inputs['Surface'].is_linked for out in outputs):
        raise ValueError('Connect a terrain shader to each active Material Output / Surface')
    group = bpy.data.node_groups.new('TSG • Rock Outcrop', 'ShaderNodeTree')
    group['tsg_outcrop_wrapper'] = True
    private = [group]
    cached = {}
    try:
        for io, name, kind in [('INPUT','Base','Shader'), ('INPUT','Base Relief','Vector'),
                ('INPUT','Layer Scale','Vector'), ('INPUT','Layer Angle','Float'), ('INPUT','Layer Strength','Float'),
                ('OUTPUT','Surface','Shader'), ('OUTPUT','Relief','Vector')]:
            port = group.interface.new_socket(name=name, in_out=io, socket_type='NodeSocket'+kind)
            if name == 'Layer Scale': port.default_value = (1.,1.,1.)
            if name == 'Layer Strength': port.default_value = 1.
        inlet = group.nodes.new('NodeGroupInput')
        inlet.location = (-2400, 550)
        xy, strength, turn = _controls(group, 'outcrop', settings, 0)
        scale = layer_mapping.multiply(group, inlet.outputs['Layer Scale'], xy, 'Outcrop scale', (-1820,120))
        size = group.nodes.new('ShaderNodeMath')
        size.operation = 'MAXIMUM'
        size.name, size.label, size.location = 'TSG Outcrop Tile Size', 'Relative tile size', (-2350,-370)
        size.inputs[0].default_value = settings.outcrop_texture_size
        size.inputs[1].default_value = .001
        tile = group.nodes.new('ShaderNodeVectorMath')
        tile.operation = 'DIVIDE'
        tile.label, tile.location = 'Tiling / rock texture size', (-1590,120)
        group.links.new(scale, tile.inputs[0])
        group.links.new(size.outputs[0], tile.inputs[1])
        angle = group.nodes.new('ShaderNodeMath')
        angle.operation, angle.location = 'ADD', (-1820,-180)
        group.links.new(inlet.outputs['Layer Angle'], angle.inputs[0])
        group.links.new(turn, angle.inputs[1])
        source = settings.outcrop or settings.rock
        nested = {}
        with _shader_editor(context) as space:
            shader, offset = _source_layer(group, source, 'outcrop', 0, tile.outputs['Vector'], angle.outputs[0], space,
                                           'CYCLES', notices, private, nested, cached)
            mat['tsg_has_offset_outcrop'] = offset is not None
            offset = _scale_relief(group, offset, strength, -400, -300)
            face_shader, face_offset = shader, offset
            for i, ((key, title), mask) in enumerate(zip(ROCK_LAYERS[1:], (outcrop.FOOT_MIX, outcrop.SUMMIT_MIX))):
                y = -900 * (i + 1)
                xy, local_strength, rotation = _controls(group, key, settings, y)
                source = getattr(settings, key)
                if source:
                    scale = layer_mapping.multiply(group, inlet.outputs['Layer Scale'], xy, title + ' scale', (-1820, y))
                    rot = group.nodes.new('ShaderNodeMath')
                    rot.operation, rot.label, rot.location = 'ADD', title + ' rotation', (-1820, y - 220)
                    group.links.new(inlet.outputs['Layer Angle'], rot.inputs[0])
                    group.links.new(rotation, rot.inputs[1])
                    local, disp = _source_layer(group, source, key, y, scale, rot.outputs[0], space,
                                                'CYCLES', notices, private, nested, cached)
                    mat['tsg_has_offset_' + key] = disp is not None
                    disp = _scale_relief(group, disp, local_strength, -400, y - 240)
                else:
                    mat['tsg_has_offset_' + key] = False
                    if key == 'outcrop_foot' or not settings.outcrop_foot:
                        continue
                    local, disp = face_shader, face_offset
                x = -200 + i * 270
                weight = group.nodes.new('ShaderNodeAttribute')
                weight.attribute_name, weight.label, weight.location = mask, title, (x, y + 260)
                blend = group.nodes.new('ShaderNodeMixShader')
                blend.label, blend.location = title, (x + 180, y)
                group.links.new(weight.outputs['Fac'], blend.inputs[0])
                group.links.new(shader, blend.inputs[1])
                group.links.new(local, blend.inputs[2])
                shader = blend.outputs[0]
                offset = _mix_relief(group, offset, disp, weight.outputs['Fac'], (x + 180, y - 260))
        has_height = offset is not None
        offset = _scale_relief(group, offset, inlet.outputs['Layer Strength'], 410, -320)
        attr = group.nodes.new('ShaderNodeAttribute')
        attr.attribute_name, attr.location = outcrop.SHADER, (420, 320)
        mix = group.nodes.new('ShaderNodeMixShader')
        mix.label, mix.location = 'Blend existing terrain and outcrop', (670,180)
        group.links.new(attr.outputs['Fac'], mix.inputs[0])
        group.links.new(inlet.outputs['Base'], mix.inputs[1])
        group.links.new(shader, mix.inputs[2])
        relief = _mix_relief(group, inlet.outputs['Base Relief'], offset, attr.outputs['Fac'], (670,-160))
        result = group.nodes.new('NodeGroupOutput')
        result.location = (930,120)
        group.links.new(mix.outputs[0], result.inputs['Surface'])
        group.links.new(relief, result.inputs['Relief'])

        for private_tree in [*private, *cached.values()]:
            wet_shoreline.prepare(private_tree)
        prev = set()
        for out in outputs:
            surface, disp = out.inputs['Surface'], out.inputs['Displacement']
            base = surface.links[0].from_socket
            n = base.node
            if n.type == 'GROUP' and n.node_tree and n.node_tree.get('tsg_outcrop_wrapper'):
                prev.add(n.node_tree)
                n.node_tree = group
            else:
                n = tree.nodes.new('ShaderNodeGroup')
                n.node_tree = group
                n.label, n.location = 'Rock Outcrop', out.location.copy()
                out.location.x += 240
                tree.links.new(base, n.inputs['Base'])
                if disp.is_linked:
                    tree.links.new(disp.links[0].from_socket, n.inputs['Base Relief'])
                tree.links.new(n.outputs['Surface'], surface)
            master, master_strength = control_nodes(mat, 'all')
            master_turn = rotation_node(mat, 'all')
            for control, key in ((master,'Layer Scale'),(master_strength,'Layer Strength'),(master_turn,'Layer Angle')):
                if control:
                    tree.links.new(control.outputs[0], n.inputs[key])
            if has_height or n.inputs['Base Relief'].is_linked:
                tree.links.new(n.outputs['Relief'], disp)
            elif disp.is_linked and disp.links[0].from_node == n:
                tree.links.remove(disp.links[0])
        mat['tsg_outcrop_surface'] = True
        layer_mapping.remove_unused_groups(prev)
    except Exception:
        layer_mapping.remove_unused_groups([*private, *cached.values()])
        raise


ROCK_MIX_CONTROLS = (
    ('TSG Rock Patch Size', 'Patch size (local units)', 3.),
    ('TSG Rock B Amount', 'Rock B strength', 1.),
)


ROAD_MIX_CONTROLS = (
    ('TSG Road Patch Size', 'Patch size (local units)', 1.2),
    ('TSG Road B Amount', 'Road B strength', 1.),
    ('TSG Road Shoulder Bias', 'Favor shoulders', .65),
)


def _blend_variants(tree, settings, shaders, offsets, key, controls):
    secondary = key + '_b'
    title = key.title()
    frame = tree.nodes.new('NodeFrame')
    frame.label = title + ' surface variation'
    frame.location = (0, -10400 if key == 'road' else -9000)

    def new(kind):
        node = tree.nodes.new(kind)
        node.parent = frame
        return node

    old = settings.id_data.active_material
    old_nodes = old.node_tree.nodes if old and old.node_tree else {}
    values = []
    for i, (name, label, default) in enumerate(controls):
        node = new('ShaderNodeValue')
        node.name, node.label, node.location = name, label, (-1600, 0 - i * 160)
        previous = old_nodes.get(name)
        node.outputs[0].default_value = previous.outputs[0].default_value if previous else default
        values.append(node.outputs[0])

    def math_node(operation, label, position, left, right):
        node = new('ShaderNodeMath')
        node.operation, node.label, node.location = operation, label, position
        for i, value in enumerate((left, right)):
            if isinstance(value, float):
                node.inputs[i].default_value = value
            else:
                tree.links.new(value, node.inputs[i])
        return node

    size = math_node('MAXIMUM', 'Minimum patch size', (-1400, 0), values[0], .01)
    frequency = math_node('DIVIDE', 'Inverse patch size', (-1200, 0), 1., size.outputs[0])
    coord = new('ShaderNodeTexCoord')
    coord.location = (-1200, -250)
    noise = new('ShaderNodeTexNoise')
    noise.location = (-1000, 0)
    tree.links.new(coord.outputs['Object'], noise.inputs['Vector'])
    tree.links.new(frequency.outputs[0], noise.inputs['Scale'])
    noise.inputs['Detail'].default_value = 3.
    ramp = new('ShaderNodeMapRange')
    ramp.location = (-780, 0)
    ramp.interpolation_type = 'SMOOTHSTEP'
    ramp.inputs['From Min'].default_value = .32
    ramp.inputs['From Max'].default_value = .68
    tree.links.new(noise.outputs['Fac'], ramp.inputs['Value'])
    pattern = ramp.outputs['Result']
    if key == 'road':
        edge = new('ShaderNodeAttribute')
        edge.attribute_name = masks.ROAD_EDGE
        edge.location = (-780, -300)
        blend = new('ShaderNodeMixRGB')
        blend.label, blend.location = 'Patches to shoulders', (-560, -250)
        tree.links.new(values[2], blend.inputs[0])
        tree.links.new(pattern, blend.inputs[1])
        tree.links.new(edge.outputs['Fac'], blend.inputs[2])
        pattern = blend.outputs[0]
    amount = math_node('MULTIPLY', title + ' B coverage', (-320, 0), pattern, values[1])
    amount.use_clamp = True
    factor = amount.outputs[0]
    mix = new('ShaderNodeMixShader')
    mix.label, mix.location = title + ' A / ' + title + ' B', (-100, 0)
    for i, value in enumerate((factor, shaders[key], shaders[secondary])):
        tree.links.new(value, mix.inputs[i])
    shaders[key] = mix.outputs[0]
    offsets[key] = _mix_relief(tree, offsets[key], offsets[secondary], factor, (-320, -250))


def build(context, settings: TSG_PG_landscape, *, with_outcrop=False) -> tuple[bpy.types.Material, set[str]]:
    mat = bpy.data.materials.new('TSG Landscape Layers')
    mat['tsg_layered'] = True
    mat['tsg_relief'] = True
    notices = set()
    target = 'CYCLES' if context.scene.render.engine == 'CYCLES' else 'EEVEE'
    tree = mat.node_tree
    tree.nodes.clear()
    cached, shaders, offsets, nested = {}, {}, {}, {}
    private = []
    try:
        master_xy, master_strength, master_angle = _controls(tree, 'all', settings, 800)
        native = any(getattr(settings, key) for key, _ in LAYERS if not key.startswith('outcrop'))
        with (_shader_editor(context) if native else nullcontext()) as space:
            for index, (key, title) in enumerate(LAYERS):
                if key.startswith('outcrop'):
                    continue
                source = getattr(settings, key)
                y = -index * 640
                xy, strength, local_angle = _controls(tree, key, settings, y)
                if not source and key in {'low', 'high', 'scree', 'painted', 'rock_b', 'road_b', 'runoff'}:
                    continue
                scale = layer_mapping.multiply(tree, master_xy, xy, title + ' scale', (-1850, y))
                angle = tree.nodes.new('ShaderNodeMath')
                angle.operation = 'ADD'
                angle.label, angle.location = title + ' rotation', (-1850, y - 200)
                tree.links.new(master_angle, angle.inputs[0])
                tree.links.new(local_angle, angle.inputs[1])
                shaders[key], offset = _source_layer(tree, source, key, y, scale, angle.outputs[0], space,
                                                     target, notices, private, nested, cached)
                offsets[key] = _scale_relief(tree, offset, strength, -420, y - 180)
                mat['tsg_has_offset_' + key] = offset is not None
        if 'rock_b' in shaders:
            _blend_variants(tree, settings, shaders, offsets, 'rock', ROCK_MIX_CONTROLS)
        if 'road_b' in shaders:
            _blend_variants(tree, settings, shaders, offsets, 'road', ROAD_MIX_CONTROLS)
        masks_data = custom_materials.prepare_masks(tree, settings)
        volume = None
        previous = shaders['ground']
        offset = offsets['ground']
        for i, (key, mask) in enumerate((('low', masks.SHADER[masks.LOW]), ('lowground', custom_materials.LOWGROUND),
                                         ('high', masks.SHADER[masks.HIGH]), ('rock', masks.SHADER[masks.ROCK]),
                                         ('scree', masks.process.SCREE_SHADER), ('runoff', 'tsg_layer_runoff'),
                                         ('bed', masks.SHADER[masks.BED]), ('beach', masks.SHADER[masks.TRANSITION]),
                                         ('road', masks.ROAD_SHADER), ('painted', masks.paint_masks.OVERLAY))):
            stack = getattr(settings, key + '_stack', None)
            regional = stack is not None and any(layer.material for layer in stack.layers)
            if key not in shaders and not regional:
                continue
            x, y = -280 + i * 330, -i * 220
            if key == 'lowground':
                region = masks_data[2]
            else:
                attr = tree.nodes.new('ShaderNodeAttribute')
                attr.location = (x, y + 245)
                attr.attribute_name = mask
                attr.label = mask
                region = attr.outputs['Fac']
            # Compose variants before applying the region exactly once. Optional
            # zones inherit the incoming surface wherever their stack is transparent.
            base = shaders.get(key, previous)
            relief = offsets.get(key, offset)
            local_volume = None if key in shaders else volume
            if regional:
                # Masked cliff and shore textures should expose the actual soil
                # beneath them. Respect any deliberately assigned legacy base.
                if (key == 'rock' and not settings.rock and not settings.rock_b) or (
                        key == 'beach' and not settings.beach):
                    base, local_volume, relief = previous, volume, offset
                fill = key == 'low' and not settings.ground and not settings.low
                (base, local_volume, relief), underlay = custom_materials.blend_stack(
                    tree, stack, private, masks_data, (base, local_volume, relief), region, fill, zone=key)
                if underlay is not None:
                    previous, volume, offset = underlay
            if volume is not None or local_volume is not None:
                volume_mix = tree.nodes.new('ShaderNodeMixShader')
                volume_mix.label, volume_mix.location = 'Volume ' + key, (x, y - 350)
                tree.links.new(region, volume_mix.inputs[0])
                if volume is not None:
                    tree.links.new(volume, volume_mix.inputs[1])
                if local_volume is not None:
                    tree.links.new(local_volume, volume_mix.inputs[2])
                volume = volume_mix.outputs[0]
            mix = tree.nodes.new('ShaderNodeMixShader')
            mix.label = 'Blend ' + key
            mix.location = (x, y)
            tree.links.new(region, mix.inputs[0])
            tree.links.new(previous, mix.inputs[1])
            tree.links.new(base, mix.inputs[2])
            previous = mix.outputs[0]
            offset = _mix_relief(tree, offset, relief, region, (x, y - 650))
        out = tree.nodes.new('ShaderNodeOutputMaterial')
        out.location = (1450, -640)
        tree.links.new(previous, out.inputs['Surface'])
        offset = _scale_relief(tree, offset, master_strength, 825, -1100)
        if offset is not None:
            tree.links.new(offset, out.inputs['Displacement'])
        mat['tsg_custom_owner'] = settings.id_data
        custom_materials.finish_layers(settings.id_data, mat, out, private, masks_data, volume)
        for private_tree in [tree, *private, *cached.values()]:
            wet_shoreline.prepare(private_tree)
        mat['tsg_wet_ready'] = True
        mat['tsg_stack_key'] = custom_materials.stack_key(settings)
        mat['tsg_native_height'] = True
        mat['tsg_lowground_ready'] = True
        if with_outcrop:
            attach_outcrop(context, mat, settings, notices)
        return mat, notices
    except Exception:
        groups = list(cached.values())
        bpy.data.materials.remove(mat)
        layer_mapping.remove_unused_groups([*groups, *private])
        raise
```

## material_presets.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reusable, local material sets. A .blend contains one data-only collection
per region, so appending Rock alone never imports the other regions' assets.
No scene objects are linked and no code is evaluated from a preset.
"""
import json
import os
import re
from pathlib import Path
from uuid import uuid4

import bpy
from bpy.props import StringProperty, BoolProperty, EnumProperty
from . import operators as ops, custom_materials as cm, layer_materials as lm
from . import landscape_masks, vegetation

PREFIX = 'TSG_Materials_1_'
EXT = '.tsg.blend'
SLOTS = {
    'rock': ('rock','rock_b','scree'), 'beach': ('beach','bed'),
    'low': ('low','ground','runoff'), 'lowground': (), 'high': ('high',),
    'road': ('road','road_b'), 'outcrop': tuple(k for k,_ in lm.ROCK_LAYERS),
    'water': (), 'global': ('painted',),
}
SCOPE = [('all','Entire Set','All regions including shared mapping and surface mode'),
         ('rock','Rock','Rock and Scree'), ('beach','Beach','Beach and Seabed'),
         ('low','Lowlands','Lowlands including Ground and Runoff'),
         ('lowground','LowGround','Low elevations and the transition to slopes'),
         ('high','Highlands','Highlands'), ('road','Road','Both materials and their blend'),
         ('outcrop','Rock Outcrop','Wall, base and summit'),
         ('water','Water','Water material only')]
FIELDS = {
    'rock': ('Rock Slope Start','Rock Slope Fade','Deposit Start','Deposit Fade'),
    'beach': ('Beach Width','Beach Rise',landscape_masks.BEACH_BLEND,'Shallow Depth','Bed Start Depth','Bed Fade Depth'),
    'low': tuple(k for k,*_ in landscape_masks.TEXTURE_LOWLAND)+('Runoff Texture Strength',),
    'high': ('Highland Start','Highland Fade'),
    'outcrop': ('Outcrop Texture Fade','Outcrop Foot End','Outcrop Summit Start',
                'Outcrop Zone Fade','Outcrop Wall Slope'),
    'global': ('UV Scale X','UV Scale Y','UV Rotation Z'),
    'water': ('Water Material',),
}
EXTRA = {'rock': ('fill_rock',), 'low': ('fill_ground',), 'outcrop': ('outcrop_texture_size',),
         'global': ('surface_method',)}
GROUND = ('lowground_height','lowground_fade','lowground_slope','lowground_slope_fade')
MIX = {'rock': lm.ROCK_MIX_CONTROLS, 'road': lm.ROAD_MIX_CONTROLS}
# Vertex group names belong to the terrain, not to the reusable material set.
LAYER_KEYS = tuple(k for k in cm.TSG_Custom_MaterialLayer.__annotations__ if k != 'scatter_group')


def directory(create=False):
    base = bpy.utils.user_resource('DATAFILES', path='terrain_styles/material_presets', create=create)
    if not base:
        raise OSError('The Blender user data folder is unavailable.')
    return Path(base)


def names():
    try:
        return sorted((p.name[:-len(EXT)] for p in directory().glob('*'+EXT)
                       if p.is_file() and not p.is_symlink()), key=str.casefold)
    except OSError:
        return []


def validate_name(name):
    name=name.strip()
    if (not name or name.startswith('.') or name.endswith('.') or len(name)>70
        or re.search(r'[<>:"/\\|?*\x00-\x1f]',name)
        or re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]',name.split('.')[0],re.I)):
        raise ValueError('Use a name of up to 70 characters without slashes.')
    return name


def file_for(name, create=False):
    path=directory(create)/(validate_name(name)+EXT)
    if path.is_symlink():
        raise ValueError('A symbolic link cannot be used as a preset.')
    return path


def settings_keys(zone, transitions):
    keys=list(SLOTS[zone])+list(EXTRA.get(zone,()))
    if zone=='lowground' and transitions:
        keys.extend(GROUND)
    for k in SLOTS[zone]+(('all',) if zone=='global' else ()):
        keys.extend(('xy_'+k,'rotation_'+k,'strength_'+k))
    return keys


def snapshot(obj):
    mod=ops.modifier(obj)
    ids=ops.nodes_builder.input_ids(mod.node_group)
    s=obj.tsg_landscape
    mat=obj.active_material
    lm.remember_controls(s,mat)
    nodes=mat.node_tree.nodes if mat and mat.node_tree else {}
    result={}
    for zone in SLOTS:
        props={k: getattr(s,k) for k in settings_keys(zone,True)}
        for k in props:
            if k.startswith('xy_'): props[k]=list(props[k])
        inputs={k: ops.socket(mod,k).value for k in FIELDS.get(zone,()) if k in ids}
        mix={k: nodes[k].outputs[0].default_value if k in nodes else default
             for k,_,default in MIX.get(zone,())}
        data=result[zone]=dict(props=props,inputs=inputs,mix=mix)
        if zone in (*cm.ZONES,'global'):
            stack=cm.stack_for(s,zone)
            data.update(enabled=getattr(stack,'enabled',True),index=stack.active_index,
                        solo=getattr(stack,'solo_uid',''),layers=[])
            for layer in stack.layers:
                values={k:getattr(layer,k) for k in LAYER_KEYS}
                values['_4d']=bool(layer.get('tsg_noise_4d'))
                data['layers'].append(values)
    if mat:
        if mat.get('tsg_layered') or mat.get('tsg_outcrop_surface'):
            result['global']['props']['surface_method']=mat.displacement_method
        if not mat.get('tsg_layered') and not mat.get('tsg_outcrop_surface') and not (
            any(getattr(s,k) for k,_ in lm.LAYERS) or any(l.material for _,_,l in cm.all_layers(s))):
            result['global']['direct']=mat
    return result


def encode(block, data):
    refs={}
    def ref(item):
        if isinstance(item,bpy.types.Object):
            return {'object_name':item.name}
        if not isinstance(item,(bpy.types.Material,bpy.types.Image)):
            raise TypeError('Unsupported type in preset.')
        if item not in refs:
            key='asset_'+str(len(refs))
            refs[item]=key
            block[key]=item
        return {'asset_id':refs[item]}
    block['tsg_material_set']=json.dumps(data,default=ref,ensure_ascii=False,allow_nan=False)


def save_set(obj,path,overwrite=False):
    if path.exists() and not overwrite:
        raise ValueError('This name already exists. Choose another or use Overwrite.')
    if overwrite and not path.is_file():
        raise ValueError('The selected preset no longer exists.')
    if bpy.data.filepath and path.resolve()==Path(bpy.data.filepath).resolve():
        raise ValueError('Cannot overwrite the currently open file.')
    state=snapshot(obj)
    if not (state['global'].get('direct') or obj.active_material or
            any(getattr(obj.tsg_landscape,k) for k,_ in lm.LAYERS) or
            any(l.material for _,_,l in cm.all_layers(obj.tsg_landscape))):
        raise ValueError('Add a terrain material first.')
    created=[]
    temporary=path.with_name(uuid4().hex+'.blend')
    try:
        for zone,data in state.items():
            block=bpy.data.collections.new(PREFIX+zone+'_'+uuid4().hex[:8])
            created.append(block)
            data.pop('solo',None)
            encode(block,data)
        bpy.data.libraries.write(str(temporary),set(created),path_remap='ABSOLUTE',compress=True)
        with bpy.data.libraries.load(str(temporary)) as (lib,_):
            if not all(b.name in lib.collections for b in created):
                raise ValueError('Could not save the preset. The original file is intact.')
        os.replace(temporary,path)
    finally:
        for block in created:
            bpy.data.collections.remove(block)
        temporary.unlink(missing_ok=True)


def decode(block,scene,notices):
    def rebind(item):
        if 'asset_id' in item:
            ref=block.get(item['asset_id'])
            if not isinstance(ref,(bpy.types.Material,bpy.types.Image)):
                raise ValueError('A material or image is missing from the preset.')
            return ref
        if 'object_name' in item:
            obj=scene.objects.get(item['object_name'])
            if not obj:
                notices.add('Reselect the mask center “'+item['object_name']+'”.')
            return obj
        return item
    return json.loads(block['tsg_material_set'],object_hook=rebind)


def read_set(path,scope,scene,notices):
    if not path.is_file():
        raise ValueError('The selected preset no longer exists.')
    zones=list(SLOTS) if scope=='all' else [scope]
    with bpy.data.libraries.load(str(path),link=False) as (source,dest):
        names=[]
        for zone in zones:
            matches=[n for n in source.collections if n.startswith(PREFIX+zone+'_')]
            if len(matches)!=1:
                raise ValueError('Invalid material preset format.')
            names.extend(matches)
        dest.collections=names
    try:
        if not all(dest.collections):
            raise ValueError('Part of the preset is missing.')
        return {zone:decode(block,scene,notices) for zone,block in zip(zones,dest.collections)}
    finally:
        for block in dest.collections:
            if block: bpy.data.collections.remove(block)


def assign(obj,values,transitions,notices,rollback=False,*,mesh=False):
    s=obj.tsg_landscape
    mod=ops.modifier(obj)
    available={} if mesh else ops.nodes_builder.input_ids(mod.node_group)
    mix={}
    cm._restoring.add(obj.session_uid)
    try:
        if not rollback and any(k!='water' for k in values):
            s.preview_mask=False
        for zone,data in values.items():
            for key in settings_keys(zone,transitions):
                value = data['props'].get(key, False) if key == 'fill_rock' else data['props'][key]
                setattr(s,key,value)
            if zone in (*cm.ZONES,'global'):
                stack=cm.stack_for(s,zone)
                stack.layers.clear()
                if zone!='global':
                    stack.enabled=data['enabled']
                    stack.solo_uid=data.get('solo','') if rollback else ''
                for row in data['layers']:
                    layer=stack.layers.add()
                    for key in LAYER_KEYS:
                        if key!='uid':
                            setattr(layer,key,row[key])
                    layer['tsg_noise_4d']=row['_4d']
                    layer.uid=row['uid'] if rollback else uuid4().hex
                stack.active_index=min(data['index'],max(len(stack.layers)-1,0))
            for key,_,default in MIX.get(zone,()):
                mix[key]=float(data['mix'].get(key,default))
            if not mesh and (transitions or zone in ('water','global')):
                for key in FIELDS.get(zone,()):
                    if key not in data['inputs']: continue
                    if key in available: ops.set_input(mod,key,data['inputs'][key])
                    else: notices.add('Some settings require Upgrade Terrain.')
    finally:
        cm._restoring.discard(obj.session_uid)
    return mix


# Only track newly appended, local data for this session. Never purge unrelated
# orphans, user-created materials, fake users, or dirty texture edits.
_appended=set()


def imported_data():
    for db in (bpy.data.materials,bpy.data.node_groups,bpy.data.images):
        for item in db:
            if not item.library:
                yield item


def release_unused(candidates):
    for db in (bpy.data.materials,bpy.data.node_groups,bpy.data.images):
        while True:
            unused=[item for item in db if item.session_uid in candidates
                    and not item.library and not item.users and not item.use_fake_user
                    and not getattr(item,'is_dirty',False)]
            if not unused: break
            for item in unused:
                _appended.discard(item.session_uid)
                db.remove(item,do_unlink=False)



def apply_set(context,path,scope,transitions):
    existing={a.session_uid for a in imported_data()}
    _appended.intersection_update(existing)
    replaceable={a.session_uid for a in imported_data()
                 if a.session_uid in _appended and a.users}
    new=set()
    notices=set()
    try:
        try:
            data=read_set(path,scope,context.scene,notices)
        finally:
            new.update(a.session_uid for a in imported_data() if a.session_uid not in existing)
        missing=[bpy.path.abspath(im.filepath) for im in bpy.data.images
                 if im.session_uid in new and im.source=='FILE' and not im.packed_file
                 and im.filepath and not os.path.isfile(bpy.path.abspath(im.filepath))]
        if missing:
            raise ValueError('Missing external texture “'+missing[0]+'”. Restore the file at its original path.')
        restore_set(context,data,scope,transitions,notices)
    except Exception:
        release_unused(new)
        raise
    _appended.update(new)
    release_unused(replaceable)
    return notices


def restore_set(context,data,scope,transitions,notices):
    obj=context.active_object
    mod=ops.modifier(obj)
    s=obj.tsg_landscape
    old=obj.active_material
    previous=s.previous_surface
    preview=s.preview_mask
    method=s.surface_method
    before=snapshot(obj)
    masks = {layer.uid: layer.scatter_group for zone, _, layer in cm.all_layers(s)
             if zone in data and layer.scatter_group}
    if scope not in ('all','water'):
        entry=data[scope]
        if not any(entry['props'][k] for k in SLOTS[scope]) and not any(
                layer['material'] for layer in entry.get('layers',())):
            raise ValueError('The selected preset region contains no material.')
    original_link=obj.material_slots[obj.active_material_index].link if obj.material_slots else None
    try:
        mix=assign(obj,data,transitions,notices)
        if scope!='water':
            if scope!='all' and old and (old.get('tsg_layered') or old.get('tsg_outcrop_surface')):
                s.surface_method=old.displacement_method
            if original_link=='DATA' and obj.data.users>1:
                obj.material_slots[obj.active_material_index].link='OBJECT'
                obj.active_material=old
            direct=data.get('global',{}).get('direct')
            if direct:
                obj.active_material=direct
                ops.set_input(mod,'Material',direct)
                cm.clear_refresh(obj)
            else:
                notices.update(ops.rebuild_layers(context,mix=mix))
        obj.update_tag(refresh={'OBJECT','DATA'})
    except Exception:
        assign(obj,{k:before[k] for k in data},True,set(),rollback=True)
        for _, _, layer in cm.all_layers(s):
            if layer.uid in masks:
                layer.scatter_group = masks[layer.uid]
        s.surface_method=method
        s.previous_surface=previous
        if original_link:
            slot=obj.material_slots[obj.active_material_index]
            if slot.link!=original_link: slot.link=original_link
        obj.active_material=old
        ops.set_input(mod,'Material',old)
        s.preview_mask=preview
        obj.update_tag(refresh={'OBJECT','DATA'})
        raise
    if masks:
        from . import material_scatter
        for uid, name in masks.items():
            material_scatter.remove(obj, uid, name)
    if scope!='water' and vegetation.preview_name(mod):
        vegetation.stop_preview(obj)



class TSG_OT_material_set_files(bpy.types.Operator):
    bl_idname='object.tsg_material_set_files'
    bl_label='Material Presets'
    action: EnumProperty(items=[
        ('SAVE','Save as New','Save the entire set including layer order and settings'),
        ('REPLACE','Overwrite','Replace the entire saved set with the current materials'),
        ('RENAME','Rename','Rename the selected set'),
        ('REMOVE','Remove','Move the set to the archive subfolder'),
        ('PICK','Select','Only select the preset in the menu'),
        ('FOLDER','Open Folder','Preset files for backup and transfer')])
    title: StringProperty(name='Name',maxlen=71,options={'SKIP_SAVE'})

    @classmethod
    def description(cls,context,props):
        return cls.bl_rna.properties['action'].enum_items[props.action].description

    def invoke(self,context,event):
        wm=context.window_manager
        if self.action in {'PICK','FOLDER'}:
            return self.execute(context)
        self.title='' if self.action=='SAVE' else wm.tsg_material_set
        labels={'SAVE':'Save Entire Set','RENAME':'Rename Preset',
                'REPLACE':'Overwrite Entire Set','REMOVE':'Move to Archive'}
        return wm.invoke_props_dialog(self,width=345,title=labels[self.action],
                                      confirm_text=labels[self.action])

    def draw(self,context):
        layout=self.layout
        if self.action in {'SAVE','RENAME'}:
            layout.prop(self,'title')
        else:
            layout.label(text=self.title,icon='MATERIAL')
        if self.action in {'SAVE','REPLACE'}:
            layout.label(text='Materials from all regions will be saved.')
            layout.label(text='Keep external textures on disk.',icon='INFO')

    def execute(self,context):
        wm=context.window_manager
        obj=context.active_object
        name=self.title.strip()
        try:
            if self.action=='FOLDER':
                return bpy.ops.wm.path_open(filepath=str(directory(True)))
            if self.action in {'SAVE','REPLACE'}:
                if not ops.has_landscape(obj):
                    raise ValueError('Select a generated terrain.')
                path=file_for(name,True)
                save_set(obj,path,self.action=='REPLACE')
                self.report({'INFO'},'Saved set “'+name+'”.')
            elif self.action=='RENAME':
                old=file_for(wm.tsg_material_set)
                new=file_for(name)
                if new.exists():
                    raise ValueError('This name already exists.')
                old.rename(new)
            elif self.action=='REMOVE':
                source=file_for(name)
                archive=source.parent/'Archive'
                archive.mkdir(exist_ok=True)
                source.rename(archive/(name+'_'+uuid4().hex[:8]+EXT))
                name=''
            elif not file_for(name).is_file():
                raise ValueError('The set no longer exists.')
            wm.tsg_material_set=name
            if context.area: context.area.tag_redraw()
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}


class TSG_OT_apply_material_set(bpy.types.Operator):
    bl_idname='object.tsg_apply_material_set'
    bl_label='Apply Preset'
    bl_description='Load the selected part onto the active terrain. Press Ctrl+Z to undo'
    bl_options={'UNDO'}

    @classmethod
    def poll(cls,context):
        o=context.active_object
        return bool(ops.has_landscape(o) and o.mode=='OBJECT' and o.is_editable)

    def execute(self,context):
        wm=context.window_manager
        try:
            notices=apply_set(context,file_for(wm.tsg_material_set),
                              wm.tsg_material_scope,wm.tsg_material_transitions)
        except Exception as exc:
            self.report({'ERROR'},'Could not load the preset. '+str(exc))
            return {'CANCELLED'}
        if notices:
            self.report({'WARNING'},' '.join(sorted(notices)))
        else:
            self.report({'INFO'},'Applied set “'+wm.tsg_material_set+'”.')
        return {'FINISHED'}


class TSG_MT_material_sets(bpy.types.Menu):
    bl_label='Material Presets'
    bl_idname='TSG_MT_material_sets'

    def draw(self,context):
        selected=context.window_manager.tsg_material_set
        items=names()
        if not items:
            self.layout.label(text='No sets yet.')
        for name in items:
            op=self.layout.operator('object.tsg_material_set_files',text=name,
                                    icon='CHECKMARK' if name==selected else 'MATERIAL',translate=False)
            op.action='PICK'
            op.title=name


class TSG_PT_material_sets(bpy.types.Panel):
    bl_idname='TSG_PT_material_sets'
    bl_parent_id='TSG_PT_panel'
    bl_region_type='UI'
    bl_space_type='VIEW_3D'
    bl_category='Terrain'
    bl_label='Material Presets'
    bl_options={'DEFAULT_CLOSED'}
    bl_order=15

    @classmethod
    def poll(cls,context):
        return ops.has_landscape(context.active_object)

    def draw_header(self,context):
        self.layout.label(text='',icon='PRESET')

    def draw(self,context):
        layout=self.layout
        wm=context.window_manager
        selected=wm.tsg_material_set
        def file_button(row,action,text,icon):
            row.operator('object.tsg_material_set_files',text=text,icon=icon).action=action
        row=layout.row(align=True)
        row.menu('TSG_MT_material_sets',text=selected or 'Select Set…',icon='MATERIAL',translate=False)
        file_button(row,'FOLDER','','FILE_FOLDER')
        if selected:
            box=layout.box()
            box.prop(wm,'tsg_material_scope',text='Load')
            if wm.tsg_material_scope not in {'water','road'}:
                box.prop(wm,'tsg_material_transitions')
            row=box.row()
            row.scale_y=1.2
            row.operator('object.tsg_apply_material_set',icon='IMPORT')
        row=layout.row(align=True)
        file_button(row,'SAVE','Save as New','ADD')
        if selected:
            file_button(row,'REPLACE','Overwrite','FILE_REFRESH')
            file_button(row,'RENAME','','GREASEPENCIL')
            file_button(row,'REMOVE','','TRASH')


def register_properties():
    wm=bpy.types.WindowManager
    wm.tsg_material_set=StringProperty(options={'SKIP_SAVE'})
    wm.tsg_material_scope=EnumProperty(name='Load',items=SCOPE,default='all',options={'SKIP_SAVE'})
    wm.tsg_material_transitions=BoolProperty(name='Include Region Boundaries',default=True,
        description='Restore material heights, slopes and transitions. Disable to keep the target terrain’s boundaries',
        options={'SKIP_SAVE'})


def unregister_properties():
    wm=bpy.types.WindowManager
    _appended.clear()
    del wm.tsg_material_set
    del wm.tsg_material_scope
    del wm.tsg_material_transitions


CLASSES=(TSG_OT_material_set_files,TSG_OT_apply_material_set,TSG_MT_material_sets,TSG_PT_material_sets)
```

## material_scatter.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Live vertex weights for individual Custom Materials previews."""
import bpy

from . import custom_materials as cm, operators, terrain_layers

KEY = 'tsg_material_scatter'
PREFIX = 'GeoScatter_Mat_'
TITLES = {'rock': 'Rock', 'beach': 'Beach', 'low': 'Lowlands', 'lowground': 'LowGround',
          'high': 'Highlands', 'global': 'Global'}


def _build(tree, zone):
    """Sample the material's inputs at displaced vertices, before joining water."""
    for direction in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    link = tree.links.new

    def node(kind, role):
        return cm._node(tree, kind, role, label=role.replace('_', ' ').title())

    def attribute(role, name, kind='FLOAT'):
        n = node('GeometryNodeInputNamedAttribute', role)
        n.data_type = kind
        n.inputs['Name'].default_value = name
        return n.outputs['Attribute']

    source = node('NodeGroupInput', 'surface')
    result = node('NodeGroupOutput', 'output')
    position = node('GeometryNodeInputPosition', 'position').outputs[0]
    normal = node('GeometryNodeInputNormal', 'normal')
    split = node('ShaderNodeSeparateXYZ', 'direction')
    link(normal.outputs[0], split.inputs[0])
    absolute = cm._math(tree, 'ABSOLUTE', 'slope_abs', -1, split.outputs['Z'])
    clamp = cm._math(tree, 'MINIMUM', 'slope_clamp', -1, absolute.outputs[0], 1.)
    angle = cm._math(tree, 'ARCCOSINE', 'slope_angle', -1, clamp.outputs[0])
    cm._math(tree, 'DEGREES', 'slope_degrees', -1, angle.outputs[0])

    # Relative transforms include the terrain transform, rotation and non-uniform scale.
    center = node('GeometryNodeObjectInfo', 'center')
    center.transform_space = 'RELATIVE'
    inverse = node('FunctionNodeInvertMatrix', 'inverse')
    link(center.outputs['Transform'], inverse.inputs[0])
    local = node('FunctionNodeTransformPoint', 'relative_position')
    link(position, local.inputs['Vector'])
    link(inverse.outputs[0], local.inputs['Transform'])
    axes = node('ShaderNodeVectorMath', 'mask_axes')
    axes.operation = 'MULTIPLY'
    link(local.outputs[0], axes.inputs[0])
    distance = node('ShaderNodeVectorMath', 'mask_distance')
    distance.operation = 'LENGTH'
    link(axes.outputs[0], distance.inputs[0])

    image = node('GeometryNodeImageTexture', 'mask_image')
    image.extension = 'EXTEND'
    link(attribute('uv', 'UVMap', 'FLOAT_VECTOR'), image.inputs['Vector'])
    channels = node('FunctionNodeSeparateColor', 'mask_rgb')
    link(image.outputs['Color'], channels.inputs['Color'])
    brightness = node('ShaderNodeVectorMath', 'brightness')
    brightness.operation = 'DOT_PRODUCT'
    brightness.inputs[1].default_value = (.2126, .7152, .0722)
    link(image.outputs['Color'], brightness.inputs[0])
    attribute('mask_attribute', '')
    terrain = attribute('terrain_mask', '')
    lowground = cm.lowground_graph(tree)
    value = cm.mask_curve(tree, -1, position, terrain)
    if zone != 'global':
        region = lowground if zone == 'lowground' else attribute('region', cm.ZONE_MASK[zone])
        regional = cm._math(tree, 'MULTIPLY', 'regional_factor', -1, value, region)
        if zone == 'low':
            base = cm._math(tree, 'MULTIPLY', 'ground_factor', -1, value, 0.)
            regional = cm._math(tree, 'MAXIMUM', 'ground_preview', -1, regional.outputs[0], base.outputs[0])
        value = regional.outputs[0]
    limit = node('ShaderNodeClamp', 'weights')
    link(value, limit.inputs['Value'])
    store = node('GeometryNodeStoreNamedAttribute', 'store')
    store.data_type, store.domain = 'FLOAT', 'POINT'
    link(source.outputs[0], store.inputs['Geometry'])
    link(limit.outputs[0], store.inputs['Value'])
    link(store.outputs['Geometry'], result.inputs[0])

    # Keep the optional sources readable when inspecting the generated graph.
    nodes = cm._roles(tree, -1)
    columns = (
        ('normal', 'center', 'position', 'uv'),
        ('direction', 'inverse', 'mask_position', 'mask_noise', 'mask_image'),
        ('slope_abs', 'relative_position', 'noise_center', 'mask_rgb', 'brightness'),
        ('slope_clamp', 'mask_axes', 'noise_amount', 'mask_attribute'),
        ('slope_angle', 'mask_distance'), ('slope_degrees',),
        ('mask_primary', 'terrain_mask'), ('mask_range',), ('mask_invert',),
        ('combine_masks', 'region'), ('layer_factor',), ('regional_factor', 'ground_factor'),
        ('ground_preview',), ('weights', 'surface'), ('store',), ('output',),
    )
    for col, roles in enumerate(columns):
        y = 1600
        for role in roles:
            if role in nodes:
                nodes[role].location = (col * 230 - 3000, y)
                y -= 600 if role in {'mask_noise', 'mask_image'} else 360


def _configure(tree, settings, zone, layer, name):
    nodes = cm._roles(tree, -1)
    mode = layer.mask_mode
    nodes['store'].inputs['Name'].default_value = name
    nodes['center'].inputs['Object'].default_value = layer.center if mode == 'DISTANCE' else None
    nodes['mask_axes'].inputs[1].default_value = (1., 1., 0. if layer.planar else 1.)
    nodes['mask_image'].inputs['Image'].default_value = layer.mask_image if mode == 'IMAGE' else None
    nodes['mask_attribute'].inputs['Name'].default_value = layer.mask_name
    nodes['terrain_mask'].inputs['Name'].default_value = layer.terrain_mask
    cm.update_lowground(nodes, settings)
    terrain = nodes['lg_region'] if layer.terrain_mask == cm.LOWGROUND else nodes['terrain_mask']
    cm._connect(tree, nodes['combine_masks'].inputs[1], terrain.outputs[0])
    if mode == 'IMAGE':
        if layer.channel == 'Color':
            signal = nodes['brightness'].outputs['Value']
        elif layer.channel == 'Alpha':
            signal = nodes['mask_image'].outputs['Alpha']
        else:
            signal = nodes['mask_rgb'].outputs[layer.channel]
    else:
        signal = {'FULL': None, 'HEIGHT': nodes['mask_position'].outputs['Z'],
                  'SLOPE': nodes['slope_degrees'].outputs[0], 'NOISE': nodes['mask_noise'].outputs['Fac'],
                  'ATTRIBUTE': nodes['mask_attribute'].outputs['Attribute'],
                  'DISTANCE': nodes['mask_distance'].outputs['Value']}[mode]
    first = next((item.uid for item in settings.low_stack.layers if item.material), None)
    underlay = not settings.ground and not settings.low and first == layer.uid
    rock = next((item.uid for item in settings.rock_stack.layers
                 if item.enabled and item.material), None) if settings.fill_rock else None
    cm.configure_mask(tree, nodes, layer, settings, zone, cm.ZONE_MASK.get(zone),
                      rock, signal, underlay=underlay)


def _node(tree, uid):
    node = tree.nodes.get(KEY + uid)
    if node and node.get(KEY) == uid and node.type == 'GROUP':
        return node
    return next((n for n in tree.nodes if n.get(KEY) == uid and n.type == 'GROUP'), None)


def _refresh(node, settings, zone, layer):
    graph = node.node_tree
    if graph.users > 1 or graph.library:
        graph = node.node_tree = graph.copy()
    _configure(graph, settings, zone, layer, layer.scatter_group)


def sync(obj, uid=None):
    """Control callbacks can change the active layer and its siblings (Solo/base)."""
    settings = obj.tsg_landscape
    linked = [(zone, layer) for zone, _, layer in cm.all_layers(settings)
              if layer.scatter_group and (uid is None or uid == layer.uid)]
    if not linked or not obj.is_editable or not operators.modifier(obj):
        return
    tree = terrain_layers._private_tree(obj)
    for zone, layer in linked:
        node = _node(tree, layer.uid)
        if node:
            _refresh(node, settings, zone, layer)
    obj.update_tag()


def create(obj, zone, layer):
    if not layer.material or not layer.uid:
        raise ValueError('Choose a material for this layer first.')
    tree = terrain_layers._private_tree(obj)
    node = _node(tree, layer.uid)
    group = obj.vertex_groups.get(layer.scatter_group) if layer.scatter_group else None
    if node and group:
        _refresh(node, obj.tsg_landscape, zone, layer)
        obj.vertex_groups.active_index = group.index
        return group.name
    target = next((n for n in tree.nodes if n.type == 'SET_SHADE_SMOOTH'
                   and n.label == 'Smooth normals'), None)
    if not target or not target.inputs['Geometry'].is_linked:
        raise ValueError('The terrain surface is disconnected. Check the Smooth normals node.')
    port = target.inputs['Geometry']
    source = port.links[0].from_socket
    created = group is None
    if created:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        title = '_'.join(layer.material.name.split())
        group = obj.vertex_groups.new(name=layer.scatter_group or PREFIX + TITLES[zone] + '_' + title)
    graph = None
    added = None
    try:
        if not node:
            graph = bpy.data.node_groups.new('TSG • ' + group.name, 'GeometryNodeTree')
            _build(graph, zone)
            _configure(graph, obj.tsg_landscape, zone, layer, group.name)
            added = tree.nodes.new('GeometryNodeGroup')
            added.node_tree = graph
            added.name = KEY + layer.uid
            added[KEY] = layer.uid
            added.label = group.name
            added.location = (source.node.location.x + 260 if source.node.get(KEY) else -1100, 8900)
            tree.links.new(source, added.inputs['Geometry'])
            tree.links.new(added.outputs['Geometry'], port)
        else:
            _refresh(node, obj.tsg_landscape, zone, layer)
        layer.scatter_group = group.name
        obj.vertex_groups.active_index = group.index
        obj.update_tag()
        return group.name
    except Exception:
        if added:
            tree.nodes.remove(added)
            tree.links.new(source, port)
        if graph and not graph.users:
            bpy.data.node_groups.remove(graph)
        if created:
            obj.vertex_groups.remove(group)
        raise


def remove(obj, uid, name):
    if not name:
        return
    tree = terrain_layers._private_tree(obj)
    node = _node(tree, uid)
    if node:
        port = node.inputs['Geometry']
        if not port.is_linked and node.outputs['Geometry'].is_linked:
            raise ValueError('Reconnect the material mask input before removing it.')
        for link in list(node.outputs['Geometry'].links):
            tree.links.new(port.links[0].from_socket, link.to_socket)
        graph = node.node_tree
        tree.nodes.remove(node)
        if graph and not graph.users and not graph.library:
            bpy.data.node_groups.remove(graph)
    if name.startswith(PREFIX) and name in obj.vertex_groups and not obj.data.vertices:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.vertex_groups.remove(obj.vertex_groups[name])
    obj.update_tag()
```

## materials.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-terrain procedural shader; tsg_height is in object-space units."""
import bpy
from .terrain_processes import SCREE_SHADER
from . import wet_shoreline

PALETTES = {
 'REALISTIC': [(0.,(.035,.12,.17,1)),(.18,(.52,.42,.25,1)),(.30,(.13,.28,.07,1)),(.58,(.28,.27,.23,1)),(.82,(.88,.91,.94,1))],
 'DESERT': [(0.,(.20,.08,.035,1)),(.24,(.42,.19,.065,1)),(.48,(.68,.38,.14,1)),(.75,(.83,.58,.29,1)),(1.,(.93,.76,.46,1))],
 'SCIFI': [(0.,(.008,.015,.03,1)),(.3,(.018,.035,.065,1)),(.6,(.06,.08,.13,1)),(1.,(.20,.25,.31,1))],
}

# Original palettes in scene-linear color; the scree tint follows transported material.
LANDFORM_SURFACES = {
    'ALPINE_SCREE': ([(0., (.047,.064,.032)), (.34,(.14,.18,.09)), (.57,(.25,.25,.22)),
                       (.82,(.49,.50,.47)), (1.,(.84,.88,.91))], (.22,.24,.25), (.39,.37,.32)),
    'OCHRE_BADLANDS': ([(0.,(.19,.075,.035)), (.28,(.42,.16,.068)), (.52,(.69,.34,.13)),
                         (.74,(.49,.20,.09)), (1.,(.77,.53,.29))], (.39,.16,.067), (.68,.43,.22)),
    'BASALT_COAST': ([(0.,(.047,.059,.06)), (.27,(.09,.10,.088)), (.50,(.15,.19,.10)),
                      (.78,(.19,.21,.16)), (1.,(.32,.33,.29))], (.067,.076,.081), (.21,.22,.21)),
}

def create_material(style: str, preset: str = '') -> bpy.types.Material:
    mat=bpy.data.materials.new('TSG '+style.title())
    mat.diffuse_color=PALETTES[style][1][1]
    nt=mat.node_tree; nt.nodes.clear(); n=nt.nodes; l=nt.links
    def make(typ,label,x,y):
        a=n.new(typ); a.label=label; a.location=(x,y); return a
    out=make('ShaderNodeOutputMaterial','Surface',900,100)
    shader=make('ShaderNodeBsdfPrincipled','Terrain surface',650,100)
    shader.inputs['Roughness'].default_value=.82 if style != 'SCIFI' else .38
    l.new(shader.outputs['BSDF'],out.inputs['Surface'])
    height=make('ShaderNodeAttribute','Stored terrain height',-900,400); height.attribute_name='tsg_height'
    slope=make('ShaderNodeAttribute','Stored slope',-900,-150); slope.attribute_name='tsg_slope'
    remap=make('ShaderNodeMapRange','Height range in metres',-680,400); remap.inputs['From Min'].default_value=-1.4; remap.inputs['From Max'].default_value=3.; remap.clamp=True
    l.new(height.outputs['Fac'],remap.inputs['Value'])
    ramp=make('ShaderNodeValToRGB','Height bands - adjustable',-440,400); ramp.name='TSG Height Bands'
    elements=ramp.color_ramp.elements
    while len(elements)>2: elements.remove(elements[-1])
    palette=PALETTES[style]
    look = LANDFORM_SURFACES.get(preset)
    if look:
        palette = [(position, (*rgb, 1.)) for position, rgb in look[0]]
        mat.name = 'TSG ' + preset.replace('_', ' ').title()
        mat.diffuse_color = palette[2][1]
    if style=='DESERT' and preset=='DUNES':
        # Sand colors vary gently; light and shadow reveal the ridge profiles.
        palette=[(0.,(.38,.21,.105,1)),(.35,(.52,.31,.16,1)),(.7,(.64,.42,.24,1)),(1.,(.74,.53,.32,1))]
    elements[0].position=palette[0][0]; elements[0].color=palette[0][1]
    elements[1].position=palette[-1][0]; elements[1].color=palette[-1][1]
    for position,color in palette[1:-1]: elements.new(position).color=color
    l.new(remap.outputs['Result'],ramp.inputs['Fac'])
    # Blend a rock color onto steep slopes.
    rock=make('ShaderNodeMixRGB','Steep slopes',-60,300); rock.blend_type='MIX'; rock.inputs[2].default_value=(.18,.16,.14,1) if style!='DESERT' else (.31,.13,.055,1)
    mult=make('ShaderNodeMath','Slope influence',-300,-120); mult.name='TSG Slope Influence'; mult.operation='MULTIPLY'; mult.inputs[1].default_value=2.0; mult.use_clamp=True
    if style=='DESERT' and preset=='DUNES':
        rock.inputs[2].default_value=(.42,.25,.13,1); mult.inputs[1].default_value=.12
    l.new(slope.outputs['Fac'],mult.inputs[0]); l.new(mult.outputs[0],rock.inputs[0]); l.new(ramp.outputs['Color'],rock.inputs[1]); l.new(rock.outputs[0],shader.inputs['Base Color'])
    if look:
        rock.inputs[2].default_value = (*look[1], 1.)
        deposit = make('ShaderNodeAttribute', 'Thermally deposited scree', -60, 620)
        deposit.attribute_name = SCREE_SHADER
        tint = make('ShaderNodeMixRGB', 'Scree on depositional slopes', 260, 430)
        tint.inputs[2].default_value = (*look[2], 1.)
        l.new(deposit.outputs['Fac'], tint.inputs[0])
        l.new(rock.outputs[0], tint.inputs[1])
        l.new(tint.outputs[0], shader.inputs['Base Color'])
    # Sand and rock get subtle procedural grain without image textures.
    tex=make('ShaderNodeTexNoise','Fine grain',-430,-440); tex.inputs['Scale'].default_value=65.; tex.inputs['Detail'].default_value=2.
    bump=make('ShaderNodeBump','Micro surface',150,-220); bump.name='TSG Surface Detail'; bump.inputs['Strength'].default_value=.16; bump.inputs['Distance'].default_value=.025
    l.new(tex.outputs['Fac'],bump.inputs['Height']); l.new(bump.outputs[0],shader.inputs['Normal'])
    if style=='DESERT' and preset=='DUNES':
        coords=make('ShaderNodeTexCoord','Object coordinates for sand',-1100,-700)
        wind=make('ShaderNodeAttribute','Terrain wind direction',-1100,-950); wind.attribute_name='tsg_wind_direction'
        rotate=make('ShaderNodeVectorRotate','Align ripples with wind',-850,-700); rotate.rotation_type='Z_AXIS'
        l.new(coords.outputs['Object'],rotate.inputs['Vector']); l.new(wind.outputs['Fac'],rotate.inputs['Angle'])
        ripple=make('ShaderNodeTexWave','Wind ripples',-650,-700); ripple.wave_type='BANDS'; ripple.bands_direction='X'
        ripple.inputs['Scale'].default_value=1.5; ripple.inputs['Distortion'].default_value=.7; ripple.inputs['Detail'].default_value=2.
        l.new(rotate.outputs[0],ripple.inputs['Vector'])
        rip_strength=make('ShaderNodeMath','Ripple strength',-350,-700); rip_strength.name='TSG Ripple Strength'; rip_strength.operation='MULTIPLY'; rip_strength.inputs[1].default_value=.35
        l.new(ripple.outputs['Fac'],rip_strength.inputs[0])
        grain=make('ShaderNodeMath','Add fine sand grain',-100,-500); grain.operation='MULTIPLY_ADD'; grain.inputs[1].default_value=.15
        l.new(tex.outputs['Fac'],grain.inputs[0]); l.new(rip_strength.outputs[0],grain.inputs[2]); l.new(grain.outputs[0],bump.inputs['Height'])
    if style=='SCIFI':
        # Contours follow the saved height; no lighting or rendering setting is changed.
        scale=make('ShaderNodeMath','Contour spacing',-400,-700); scale.operation='MULTIPLY'; scale.inputs[1].default_value=6.2831853
        sine=make('ShaderNodeMath','Contour waves',-200,-700); sine.operation='SINE'
        threshold=make('ShaderNodeMath','Thin emissive contours',20,-700); threshold.operation='GREATER_THAN'; threshold.inputs[1].default_value=.96
        strength=make('ShaderNodeMath','Emission intensity',480,-700); strength.name='TSG Emission Strength'; strength.operation='MULTIPLY'; strength.inputs[1].default_value=3.
        l.new(height.outputs['Fac'],scale.inputs[0]); l.new(scale.outputs[0],sine.inputs[0]); l.new(sine.outputs[0],threshold.inputs[0])
        # Exact regular hexagonal lattice formed by two interleaved triangular grids.
        # Distance to the nearest hexagonal boundary drives the emissive lines.
        def op(kind,a,b=None,label=''):
            nd=make('ShaderNodeMath',label or kind,-600,-1100); nd.operation=kind
            for i,value in enumerate((a,b)):
                if value is None: continue
                if isinstance(value,(int,float)): nd.inputs[i].default_value=value
                else: l.new(value,nd.inputs[i])
            return nd.outputs[0]
        coord=make('ShaderNodeTexCoord','Object coordinates',-1200,-1050)
        sep=make('ShaderNodeSeparateXYZ','XY coordinates',-1000,-1050); l.new(coord.outputs['Object'],sep.inputs[0])
        freq=make('ShaderNodeValue','Hex scale',-950,-1300); freq.name='TSG Hex Scale'; freq.outputs[0].default_value=.55
        y=op('MULTIPLY',sep.outputs['Y'],freq.outputs[0]); x=op('MULTIPLY',sep.outputs['X'],freq.outputs[0])
        def cell(v,period,shift):
            return op('SUBTRACT',op('FLOORED_MODULO',op('SUBTRACT',v,shift),period),period*.5)
        ax=cell(x,1.,0.); ay=cell(y,1.7320508076,0.)
        bx=cell(x,1.,.5); by=cell(y,1.7320508076,.8660254038)
        da=op('ADD',op('MULTIPLY',ax,ax),op('MULTIPLY',ay,ay)); db=op('ADD',op('MULTIPLY',bx,bx),op('MULTIPLY',by,by))
        choose=op('LESS_THAN',da,db)
        def select(a,b): return op('ADD',op('MULTIPLY',a,choose),op('MULTIPLY',b,op('SUBTRACT',1.,choose)))
        ux=op('ABSOLUTE',select(ax,bx)); uy=op('ABSOLUTE',select(ay,by))
        dist=op('MAXIMUM',ux,op('ADD',op('MULTIPLY',ux,.5),op('MULTIPLY',uy,.8660254038)))
        hexline=make('ShaderNodeMath','Hex line threshold',20,-1250); hexline.name='TSG Hex Line Width'; hexline.operation='GREATER_THAN'; hexline.inputs[1].default_value=.47; l.new(dist,hexline.inputs[0])
        union=make('ShaderNodeMath','Contours and hex grid',250,-850); union.operation='MAXIMUM'; l.new(hexline.outputs[0],union.inputs[0]); l.new(threshold.outputs[0],union.inputs[1])
        l.new(union.outputs[0],strength.inputs[0]); l.new(strength.outputs[0],shader.inputs['Emission Strength'])
        shader.inputs['Emission Color'].default_value=(.005,.65,1.,1.)
    wet_shoreline.prepare(nt)
    mat['tsg_wet_ready'] = True
    return mat

def create_water_material() -> bpy.types.Material:
    """Transparent water surface; Eevee refraction depends on render settings."""
    mat=bpy.data.materials.new('TSG Water')
    mat.diffuse_color=(.025,.22,.27,.65)
    shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value=(.12,.44,.49,1.)
    shader.inputs['Roughness'].default_value=.08
    shader.inputs['IOR'].default_value=1.333
    shader.inputs['Transmission Weight'].default_value=1.
    return mat
```

## mesh_detail.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-resolution mesh conversion and signed Cycles displacement sampling."""
import bpy
import numpy as np


def output_for(mat):
    if mat and mat.node_tree:
        return mat.node_tree.get_output_node('CYCLES')


def has_offset(mat):
    out = output_for(mat)
    return bool(out and out.inputs['Displacement'].is_linked)


def _subdivide(context, obj, levels):
    if not levels:
        return
    sub = obj.modifiers.new('Fixed terrain resolution', 'SUBSURF')
    sub.subdivision_type = 'SIMPLE'
    sub.levels = levels
    sub.render_levels = levels
    sub.uv_smooth = 'NONE'
    sub.use_adaptive_subdivision = False
    context.view_layer.update()
    deps = context.evaluated_depsgraph_get()
    old = obj.data
    dense = bpy.data.meshes.new_from_object(obj.evaluated_get(deps),
        preserve_all_data_layers=True, depsgraph=deps)
    obj.modifiers.remove(sub)
    obj.data = dense
    if not old.users:
        bpy.data.meshes.remove(old)


def _emission(mat, offset):
    nt = mat.node_tree
    out = output_for(mat)
    emit = nt.nodes.new('ShaderNodeEmission')
    emit.inputs['Color'].default_value = (0., 0., 0., 1.)
    if offset:
        link = out.inputs['Displacement'].links[0]
        nt.links.new(link.from_socket, emit.inputs['Color'])
        nt.links.remove(link)
    for link in list(out.inputs['Volume'].links):
        nt.links.remove(link)
    nt.links.new(emit.outputs[0], out.inputs['Surface'])
    mat.displacement_method = 'BUMP'


def _sample(context, obj, surface):
    """Sample the final mixed shader on the fixed mesh, never the source.
    Float point colors preserve signed RGB and values beyond one, unlike PNG.
    The displacement socket delivers world-space offsets, not positions.
    """
    mesh = obj.data
    slots = list(mesh.materials)
    saved_color = mesh.color_attributes.active_color
    saved_name = saved_color.name if saved_color else None
    render_index = mesh.color_attributes.render_color_index
    scratch = bpy.data.scenes.new('TSG • Sample terrain displacement')
    sample = zero = attr = None
    try:
        scratch.render.engine = 'CYCLES'
        scratch.cycles.samples = 1
        scratch.cycles.use_denoising = False
        scratch.cycles.device = 'CPU'
        scratch.frame_set(context.scene.frame_current, subframe=context.scene.frame_subframe)
        scratch.render.bake.target = 'VERTEX_COLORS'
        scratch.collection.objects.link(obj)
        vl = scratch.view_layers[0]
        vl.objects.active = obj
        obj.select_set(True, view_layer=vl)
        sample = surface.copy()
        sample.use_fake_user = False
        _emission(sample, True)
        zero = bpy.data.materials.new('TSG • No offset')
        _emission(zero, False)
        for i, mat in enumerate(slots):
            mesh.materials[i] = sample if mat == surface else zero
        attr = mesh.color_attributes.new(name='TSG • Offset', type='FLOAT_COLOR', domain='POINT')
        mesh.color_attributes.active_color = attr
        with context.temp_override(scene=scratch, view_layer=vl, active_object=obj,
                                   object=obj, selected_objects=[obj], selected_editable_objects=[obj]):
            vl.update()
            result = bpy.ops.object.bake(type='EMIT', target='VERTEX_COLORS', use_clear=True,
                                         use_selected_to_active=False, use_cage=False)
        if 'FINISHED' not in result:
            raise RuntimeError('Cycles did not finish calculating displacement.')
        pixels = np.empty((len(mesh.vertices), 4), dtype=np.float32)
        attr.data.foreach_get('color', pixels.ravel())
        inv = np.array(obj.matrix_world.to_3x3().inverted(), dtype=np.float32)
        delta = pixels[:, :3] @ inv.T
        if not np.isfinite(delta).all():
            raise ValueError('The material returned invalid displacement values.')
        return delta
    finally:
        if attr is not None:
            mesh.color_attributes.remove(attr)
        if saved_name:
            mesh.color_attributes.active_color = mesh.color_attributes[saved_name]
        if render_index >= 0 and render_index < len(mesh.color_attributes):
            mesh.color_attributes.render_color_index = render_index
        for i, mat in enumerate(slots):
            mesh.materials[i] = mat
        bpy.data.scenes.remove(scratch)
        for mat in (sample, zero):
            if mat and not mat.users:
                bpy.data.materials.remove(mat)


def _weights(obj, original, names):
    # GN attributes use the same names as scatter groups. Transfer them only
    # after Cycles sampling so the shader reads the original float values.
    mesh = obj.data
    for source in original.vertex_groups:
        group = obj.vertex_groups.get(source.name) or obj.vertex_groups.new(name=source.name)
        group.lock_weight = source.lock_weight
    for name in names:
        attr = mesh.attributes.get(name)
        if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT':
            continue
        data = np.empty(len(attr.data), dtype=np.float32)
        attr.data.foreach_get('value', data)
        mesh.attributes.remove(attr)
        group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
        values = np.rint(np.clip(data, 0., 1.) * 1024).astype(np.int32)
        indices = np.flatnonzero(values)
        if len(indices):
            order = indices[np.argsort(values[indices], kind='stable')]
            for block in np.split(order, np.flatnonzero(np.diff(values[order])) + 1):
                group.add(block.tolist(), float(values[block[0]]) / 1024., 'REPLACE')


def convert(context, original, mode, levels, hide_source):
    from . import operators as ops, custom_materials as custom
    surface = original.active_material
    if mode == 'RELIEF' and not has_offset(surface):
        raise ValueError('Missing Displacement output. Connect a height source or enable relief.')
    if mode == 'ADAPTIVE' and not (
            original.modifiers[-1].type == 'SUBSURF' and original.modifiers[-1].use_adaptive_subdivision):
        raise ValueError('Enable Adaptive Subdivision first.')
    if original.tsg_landscape.preview_mask:
        raise ValueError('Exit mask preview first.')
    if custom.needs_refresh(original):
        raise ValueError('Update the layers with Apply Materials first.')
    last = original.modifiers[-1]
    adaptive = last if last.type == 'SUBSURF' and last.use_adaptive_subdivision else None
    obj = mesh = copy = None
    selected = list(context.selected_objects)
    visibility = original.hide_get(), original.hide_render
    try:
        from . import preview
        with preview.render_grid(original):
            mesh = ops._mesh_before_adaptive(original, context, adaptive)
        if not mesh.polygons:
            raise ValueError('The terrain has no faces.')
        obj = bpy.data.objects.new(original.name + ' Mesh', mesh)
        context.collection.objects.link(obj)
        obj.matrix_world = original.matrix_world.copy()
        obj['tsg_mesh_copy'] = True
        obj['tsg_source_object'] = original
        obj['tsg_original_render_hidden'] = visibility[1]
        if mode == 'RELIEF':
            _subdivide(context, obj, levels)
        mesh = obj.data
        uv = mesh.uv_layers.get('UVMap')
        if uv:
            mesh.uv_layers.active = uv
            uv.active_render = True
        if surface:
            ids = [i for i, mat in enumerate(mesh.materials) if mat == surface]
            if not ids:
                raise ValueError('The output geometry is missing the terrain material.')
            obj.active_material_index = ids[0]
            copy = surface.copy()
            copy.name = surface.name + ' • Mesh'
            copy.use_fake_user = False
            if 'tsg_custom_owner' in copy:
                del copy['tsg_custom_owner']
            for i in ids:
                mesh.materials[i] = copy
        if mode == 'RELIEF':
            delta = _sample(context, obj, copy)
            co = np.empty_like(delta)
            mesh.vertices.foreach_get('co', co.ravel())
            co += delta
            mesh.vertices.foreach_set('co', co.ravel())
            mesh.update()
            obj['tsg_baked_peak'] = float(np.linalg.norm(delta, axis=1).max())
            # Retain normals and explicit Bump nodes but never displace twice.
            for out in copy.node_tree.nodes:
                if out.type == 'OUTPUT_MATERIAL':
                    for link in list(out.inputs['Displacement'].links):
                        copy.node_tree.links.remove(link)
            copy.displacement_method = 'BUMP'
        # Keep older groups only on projects that already use them.
        legacy = tuple(n for n in ops.LEGACY_MASKS if original.vertex_groups.get(n) is not None)
        layers = (layer.scatter_group for layer in original.tsg_relief.layers
                  if layer.scatter_group and original.vertex_groups.get(layer.scatter_group))
        materials = (layer.scatter_group for _, _, layer in custom.all_layers(original.tsg_landscape)
                     if layer.scatter_group and original.vertex_groups.get(layer.scatter_group))
        _weights(obj, original, (*ops.MASK_NAMES, *legacy, *layers, *materials))
        if mode in {'ADAPTIVE', 'KEEP'} and adaptive:
            ops._copy_adaptive(adaptive, obj)
            obj['tsg_adaptive_uid'] = obj.modifiers[-1].persistent_uid
        for item in selected:
            item.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        if hide_source:
            original.hide_set(True)
            original.hide_render = True
        return obj
    except Exception:
        if obj:
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
        if mesh and not mesh.users:
            bpy.data.meshes.remove(mesh)
        if copy and not copy.users:
            bpy.data.materials.remove(copy)
        original.hide_set(visibility[0])
        original.hide_render = visibility[1]
        for item in selected:
            item.select_set(True)
        context.view_layer.objects.active = original
        raise


class TSG_OT_convert_mesh(bpy.types.Operator):
    bl_idname = 'object.tsg_convert_mesh'
    bl_label = 'Convert Terrain to Mesh'
    bl_description = 'Create a separate mesh and keep the original generator as a backup'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from .operators import modifier
        return bool(modifier(context.active_object) and context.active_object.mode == 'OBJECT')

    def execute(self, context):
        original = context.active_object
        s = original.tsg_landscape
        try:
            obj = convert(context, original, s.mesh_mode, s.mesh_levels, s.mesh_hide_source)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if obj.get('tsg_baked_peak', 1.) < 1e-8:
            self.report({'WARNING'}, 'Mesh created. Displacement is zero at the sampled points.')
        else:
            self.report({'INFO'}, f'{obj.name} • {len(obj.data.vertices):,} vertices')
        return {'FINISHED'}


class TSG_OT_return_generator(bpy.types.Operator):
    bl_idname = 'object.tsg_return_generator'
    bl_label = 'Back to Generator'
    bl_description = 'Hide the copy and show the original editable terrain again'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        source = obj.get('tsg_source_object') if obj else None
        if not source or source.name not in context.view_layer.objects or obj.mode != 'OBJECT':
            return {'CANCELLED'}
        source.hide_set(False)
        source.hide_render = obj.get('tsg_original_render_hidden', False)
        obj.select_set(False)
        obj.hide_set(True)
        obj.hide_render = True
        source.select_set(True)
        context.view_layer.objects.active = source
        return {'FINISHED'}
```

## mesh_presets.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from math import radians
from bpy.props import BoolProperty, FloatProperty, EnumProperty, IntProperty
from . import material_presets as p, custom_materials as cm, layer_materials as lm
from . import landscape_masks as masks, operators as ops, triplanar

class MeshStyle(bpy.types.PropertyGroup):
    mode: EnumProperty(name='Mode',items=[('AUTO','Auto Landscape','Divide by local height and slope'),('ZONE','Single Region','Apply one region’s layers to the entire object'),('ONE','Single Material','Use one source material')])
    zone: EnumProperty(name='Region',items=[x for x in p.SCOPE if x[0] in cm.ZONES or x[0]=='road'])
    scale: FloatProperty(name='Texture Repeats',default=1,min=.001,soft_max=20)
    tri: BoolProperty(name='Triplanar Without UVs',default=True)
    slope: FloatProperty(name='Rock Start',subtype='ANGLE',default=radians(30),min=0,max=radians(90))
    fade: FloatProperty(name='Rock Transition',subtype='ANGLE',default=radians(10),min=.001,max=radians(90))
    high: FloatProperty(name='Highlands Above Z',default=1.3,subtype='DISTANCE')
    low: FloatProperty(name='Lowlands Below Z',default=.5,subtype='DISTANCE')
    blend: FloatProperty(name='Height Transition',default=.5,min=.0001,subtype='DISTANCE')
    shore: BoolProperty(name='Virtual Water Level')
    water: FloatProperty(name='Water Level Z',subtype='DISTANCE')
    width: FloatProperty(name='Beach Band Height',default=.3,min=.001,subtype='DISTANCE')

def eligible(o):
    return o and o.type=='MESH' and o.is_editable and o.mode=='OBJECT' and not ops.modifier(o)

def modifier(o):
    return next((m for m in o.modifiers if m.type=='NODES' and m.node_group and m.node_group.get('tsg_mesh_style')),None)

def graph(g,mat,s,active):
    g['tsg_mesh_style']=True
    for io in ('INPUT','OUTPUT'):
        g.interface.new_socket(name='Geometry',in_out=io,socket_type='NodeSocketGeometry')
    def node(kind,x,y):
        n=g.nodes.new(kind)
        n.location=(x,y)
        return n
    link=g.links.new
    geo=node('NodeGroupInput',-300,300).outputs[0]
    pos=node('GeometryNodeInputPosition',-1350,-100).outputs[0]
    normal=node('GeometryNodeInputNormal',-1350,-400).outputs[0]
    def z(v,y):
        n=node('ShaderNodeSeparateXYZ',-1150,y)
        link(v,n.inputs[0])
        return n.outputs[2]
    h=z(pos,-100)
    nz=z(normal,-400)
    def calc(op,a,b,x,y):
        n=node('ShaderNodeMath',x,y)
        n.operation=op
        for i,v in enumerate((a,b)):
            if isinstance(v,(int,float)): n.inputs[i].default_value=v
            else: link(v,n.inputs[i])
        return n.outputs[0]
    angle=calc('ARCCOSINE',calc('ABSOLUTE',nz,0,-950,-450),0,-750,-450)
    def ramp(v,start,width,y,reverse=False):
        n=node('ShaderNodeMapRange',-450,y)
        n.clamp=True
        n.interpolation_type='SMOOTHSTEP'
        link(v,n.inputs[0])
        for i,a in enumerate((start,start+width,float(reverse),float(not reverse)),1):
            n.inputs[i].default_value=a
        return n.outputs[0]
    def store(name,value,domain='POINT',kind='FLOAT'):
        nonlocal geo
        n=node('GeometryNodeStoreNamedAttribute',geo.node.location.x+210,300)
        n.domain=domain
        n.data_type=kind
        n.inputs['Name'].default_value=name
        link(geo,n.inputs['Geometry'])
        link(value,n.inputs['Value'])
        geo=n.outputs[0]
    store('tsg_height',h)
    store('tsg_slope',calc('SUBTRACT',1,calc('ABSOLUTE',nz,0,-950,-700),-750,-700),'FACE')
    store(triplanar.REST_POSITION,pos,'POINT','FLOAT_VECTOR')
    store(triplanar.REST_NORMAL,normal,'CORNER','FLOAT_VECTOR')
    fields={masks.ROCK:ramp(angle,s.slope,s.fade,-350),masks.HIGH:ramp(h,s.high,s.blend,-700),
            masks.LOW:ramp(h,s.low,s.blend,-1050,True)}
    if s.shore:
        fields[masks.TRANSITION]=ramp(calc('ABSOLUTE',calc('SUBTRACT',h,s.water,-1000,-1400),0,-750,-1400),0,s.width,-1400,True)
        fields[masks.BED]=ramp(h,s.water-s.width,s.width,-1750,True)
    keys={masks.ROCK:'rock',masks.LOW:'low',masks.HIGH:'high',masks.TRANSITION:'beach',masks.BED:'bed'}
    for key,v in fields.items():
        domain='FACE' if key==masks.ROCK else 'POINT'
        store(key,v,domain)
        if keys[key] in active: store(masks.SHADER[key],v,domain)
    n=node('GeometryNodeSetMaterial',geo.node.location.x+240,300)
    n.inputs['Material'].default_value=mat
    link(geo,n.inputs[0])
    link(n.outputs[0],node('NodeGroupOutput',n.location.x+220,300).inputs[0])

def sources(data):
    for zone,d in data.items():
        for key in p.SLOTS[zone]:
            if d['props'].get(key): yield zone+' / '+key,d['props'][key]
        for i,row in enumerate(d.get('layers',[])):
            if row['material']: yield zone+' / '+str(i+1),row['material']
        if d.get('direct'): yield 'Surface',d['direct']
        if d['inputs'].get('Water Material'): yield 'Water',d['inputs']['Water Material']

def compose(ctx,o,tmp,data,index,notes):
    s=o.tsg_mesh_style
    t=tmp.tsg_landscape
    span=max(.001,max(max(v[i] for v in o.bound_box)-min(v[i] for v in o.bound_box) for i in range(3)))
    tmp['tsg_mesh_span']=[span,span]
    active=set()
    direct=data.get('global',{}).get('direct')
    if s.mode=='ONE': direct=list(sources(data))[index][1]
    if not direct:
        p.assign(tmp,{k:d for k,d in data.items() if k in cm.ZONES or k=='global'},True,notes,mesh=True)
    cm._restoring.add(tmp.session_uid)
    try:
        def add(stack,material):
            l=stack.layers.add()
            l.uid=p.uuid4().hex
            l.material=material
            l.mask_mode='FULL'
            l.combine='NONE'
            return l
        if direct:
            add(t,direct)
        elif s.mode=='ZONE':
            # Move the chosen stack to the unrestricted surface, preserving layer masks.
            for k in p.SLOTS[s.zone]:
                if k in ('scree','bed','runoff'): continue
                m=data[s.zone]['props'].get(k)
                if m:
                    l=add(t,m)
                    if k.endswith('_b'): l.strength=.5
            if s.zone in cm.ZONES:
                st=cm.stack_for(t,s.zone)
                for src in st.layers:
                    if not src.material or not src.enabled: continue
                    l=add(t,src.material)
                    for key in p.LAYER_KEYS:
                        if key!='uid': setattr(l,key,getattr(src,key))
                    l['tsg_noise_4d']=bool(src.get('tsg_noise_4d'))
                st.layers.clear()
            if not t.layers: raise ValueError('The region has no active material.')
            first=t.layers[0]
            first.mask_mode='FULL'
            first.combine='NONE'
            first.strength=1.
        else:
            for zone in cm.ZONES:
                st=cm.stack_for(t,zone)
                if st.enabled and any(l.enabled and l.material for l in st.layers): active.add(zone)
            if 'low' in active:
                t.fill_ground=True
            if not active and not t.layers and not any(getattr(t,k) for k in ('ground','low','rock','high','beach','bed')):
                raise ValueError('The set has no landscape layers. Try Single Material.')
        # Convert base slots into ordinary layers for the same UV-free projection.
        for key,_ in lm.LAYERS:
            m=getattr(t,key)
            setattr(t,key,None)
            if not m or direct or s.mode!='AUTO': continue
            if key=='ground':
                st=t.low_stack
                add(st,m)
                st.layers.move(len(st.layers)-1,0)
                t.fill_ground=True
                active.add('low')
            elif key in ('low','rock','rock_b','high','beach'):
                zone=key.split('_')[0]
                st=cm.stack_for(t,zone)
                l=add(st,m)
                if key=='rock_b': l.strength=.5
                st.layers.move(len(st.layers)-1,int(key=='low' and bool(data['low']['props']['ground'])))
                active.add(zone)
        if s.mode=='AUTO' and not direct:
            if s.shore and data['beach']['props'].get('bed'):
                bed=add(t,data['beach']['props']['bed'])
                bed.mask_mode='ATTRIBUTE'
                bed.mask_name=masks.BED
                bed.mask_min=0.
                bed.mask_max=1.
                t.layers.move(len(t.layers)-1,0)
            if t.fill_ground and t.low_stack.enabled:
                soil=next((l for l in t.low_stack.layers if l.material and l.enabled),None)
                if soil:
                    soil.mask_mode='FULL'
                    soil.combine='NONE'
                    soil.strength=1.
        for zone,_,l in cm.all_layers(t):
            if s.tri: l.projection='TRIPLANAR'
            l.scale_x*=s.scale
            l.scale_y*=s.scale
    finally:
        cm._restoring.discard(tmp.session_uid)
    mat,warnings=lm.build(ctx,t)
    notes.update(warnings)
    del mat['tsg_custom_owner']
    mat.name='TSG Mesh • '+ctx.window_manager.tsg_material_set
    mat.displacement_method=t.surface_method
    return mat,active

def read(ctx,scope,notes):
    return p.read_set(p.file_for(ctx.window_manager.tsg_material_set),scope,ctx.scene,notes)

def cleanup(before):
    p.release_unused({x.session_uid for x in p.imported_data()}-before)

class ApplyMesh(bpy.types.Operator):
    bl_idname='object.tsg_apply_mesh_style'
    bl_label='Apply to Selected Mesh'
    bl_options={'REGISTER','UNDO'}
    index: IntProperty(default=-1)
    remove: BoolProperty(default=False)

    def invoke(self,ctx,event):
        if self.remove or self.index>=0 or ctx.object.tsg_mesh_style.mode!='ONE': return self.execute(ctx)
        before={x.session_uid for x in p.imported_data()}
        try:
            choices=[(label,m.name) for label,m in sources(read(ctx,'all',set()))]
            if not choices: raise ValueError('Empty set.')
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        finally:
            cleanup(before)
        def draw(menu,context):
            menu.layout.operator_context='EXEC_DEFAULT'
            for i,(label,name) in enumerate(choices):
                menu.layout.operator('object.tsg_apply_mesh_style',text=label+' • '+name,icon='MATERIAL').index=i
        ctx.window_manager.popup_menu(draw,title='Select Material')
        return {'FINISHED'}

    def execute(self,ctx):
        o=ctx.object
        if not eligible(o): return {'CANCELLED'}
        s=o.tsg_mesh_style
        mod=modifier(o)
        old=mod.node_group if mod else None
        before={x.session_uid for x in p.imported_data()}
        tmp=g=None
        notes=set()
        try:
            if self.remove:
                if mod: o.modifiers.remove(mod)
            else:
                if s.mode=='ONE' and self.index<0: raise ValueError('Select a material.')
                data=read(ctx,s.zone if s.mode=='ZONE' else 'all',notes)
                for im in bpy.data.images:
                    if (im.session_uid not in before and im.source=='FILE' and im.filepath and
                            not im.packed_file and not p.os.path.isfile(bpy.path.abspath(im.filepath))):
                        notes.add('Missing texture: '+im.name)
                tmp=bpy.data.objects.new('TSG Mesh staging',None)
                mat,active=compose(ctx,o,tmp,data,self.index,notes)
                g=bpy.data.node_groups.new('TSG • Mesh Materials','GeometryNodeTree')
                graph(g,mat,s,active)
                if not mod: mod=o.modifiers.new('TSG • Mesh Materials','NODES')
                mod.node_group=g
                mod.show_viewport=True
                if notes: self.report({'WARNING'},' '.join(sorted(notes))[:500])
            if old and not old.users:
                prior=next((n.inputs['Material'].default_value for n in old.nodes if n.type=='SET_MATERIAL'),None)
                bpy.data.node_groups.remove(old)
                if prior and not prior.users and prior.get('tsg_layered'): lm.discard_composite(prior)
            return {'FINISHED'}
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        finally:
            if tmp: bpy.data.objects.remove(tmp)
            if g and not g.users: bpy.data.node_groups.remove(g)
            cleanup(before)

class MeshPanel(bpy.types.Panel):
    bl_idname='TSG_PT_mesh_presets'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Terrain'
    bl_label='Material Presets • Mesh'
    bl_order=0
    @classmethod
    def poll(cls,ctx): return bool(eligible(ctx.object))
    def draw(self,ctx):
        layout=self.layout
        o=ctx.object
        s=o.tsg_mesh_style
        name=ctx.window_manager.tsg_material_set
        layout.menu('TSG_MT_material_sets',text=name or 'Select Set…',icon='PRESET')
        if name:
            layout.prop(s,'mode')
            if s.mode=='ZONE': layout.prop(s,'zone')
            if s.mode=='AUTO':
                b=layout.box()
                b.label(text='Local object coordinates')
                for k in ('slope','fade','low','high','blend','shore'): b.prop(s,k)
                if s.shore:
                    b.prop(s,'water')
                    b.prop(s,'width')
            layout.prop(s,'tri')
            layout.prop(s,'scale')
            layout.operator(ApplyMesh.bl_idname,text='Select Material…' if s.mode=='ONE' else 'Apply to Selected Mesh',icon='MATERIAL')
        m=modifier(o)
        if m:
            layout.prop(m,'show_viewport',text='Show in Viewport')
            layout.operator(ApplyMesh.bl_idname,text='Remove from Object',icon='X').remove=True

CLASSES=(MeshStyle,ApplyMesh,MeshPanel)
```

## nodes_builder.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Construct one self-contained Geometry Nodes graph per terrain object."""
import bpy
from . import presets, wet_shoreline, dune_field, landscape_masks, outcrop, terrain_processes, paint_masks, adaptive_topology, vegetation_edges

GRASS_GROUP = landscape_masks.GRASS
STONE_GROUP = 'GeoScatter_Shore_Stones'
SOCKETS = [
 ('Size X','NodeSocketFloat',presets.DEFAULT_SIZE,1.,10000.), ('Size Y','NodeSocketFloat',presets.DEFAULT_SIZE,1.,10000.),
 ('UV Scale X','NodeSocketFloat',1.,.001,1000.), ('UV Scale Y','NodeSocketFloat',1.,.001,1000.),
 ('Vertices X','NodeSocketInt',presets.DEFAULT_VERTICES,2,dune_field.MAX_RESOLUTION), ('Vertices Y','NodeSocketInt',presets.DEFAULT_VERTICES,2,dune_field.MAX_RESOLUTION),
 ('Seed','NodeSocketFloat',1.,-10000.,10000.), ('Scale','NodeSocketFloat',presets.MOUNTAINS['Scale'],.001,5.),
 ('Height','NodeSocketFloat',presets.MOUNTAINS['Height'],0.,1000.), ('Detail','NodeSocketFloat',5.,0.,15.),
 ('Roughness','NodeSocketFloat',.52,0.,1.), ('Lacunarity','NodeSocketFloat',2.,1.,5.),
 ('Warp','NodeSocketFloat',1.5,0.,20.),
 ('Wind Direction','NodeSocketFloat',0.,-6.2832,6.2832),
 ('Offset','NodeSocketFloat',0.,-1000.,1000.), ('Ridges','NodeSocketFloat',.65,0.,1.),
 ('Style Intensity','NodeSocketFloat',.65,0.,1.), ('Island','NodeSocketFloat',presets.MOUNTAINS['Island'],0.,1.),
 ('Coast Irregularity','NodeSocketFloat',.35,0.,1.),
 ('Terraces','NodeSocketFloat',0.,0.,1.), ('Terrace Step','NodeSocketFloat',1.,0.,100.),
 ('Erosion Detail','NodeSocketFloat',.24,0.,2.), ('Smooth','NodeSocketFloat',.2,0.,1.),
 ('Clamp Min','NodeSocketFloat',-12.,-10000.,10000.), ('Clamp Max','NodeSocketFloat',15.,-10000.,10000.),
 ('Style Index','NodeSocketInt',0,0,2), ('Material','NodeSocketMaterial',None,None,None),
 ('Show Water','NodeSocketBool',False,None,None), ('Water Level','NodeSocketFloat',0.,-1000.,1000.),
 ('Grass Shore Fade','NodeSocketFloat',.3,0.,20.),
 ('Water Material','NodeSocketMaterial',None,None,None),
 ('Stone Band Width','NodeSocketFloat',2.,.05,100.), ('Stone Band Fade','NodeSocketFloat',.6,0.,100.),
 ('Water Scale X','NodeSocketFloat',1.,.01,100.), ('Water Scale Y','NodeSocketFloat',1.,.01,100.),
 ('Dune Realism','NodeSocketFloat',0.,0.,1.), ('Dune Bend','NodeSocketFloat',1.8,0.,10.), ('Dune Asymmetry','NodeSocketFloat',.64,.2,.85),
 ('Dune Sharpness','NodeSocketFloat',1.1,.5,3.)] + landscape_masks.SOCKETS + [
 ('UV Rotation Z', 'NodeSocketFloat', 0., -62.832, 62.832)] + outcrop.SOCKETS + terrain_processes.SOCKETS + paint_masks.SOCKETS + landscape_masks.TEXTURE_LOWLAND + [
 ('Runoff Image', 'NodeSocketImage', None, None, None),
 ('Runoff Texture Strength', 'NodeSocketFloat', 1., 0., 1.),
 ('Runoff Scatter Strength', 'NodeSocketFloat', 1., 0., 1.)] + landscape_masks.VEGETATION_SOCKETS + adaptive_topology.SOCKETS + vegetation_edges.SOCKETS + dune_field.SOCKETS + wet_shoreline.SOCKETS + landscape_masks.TRANSITIONS

def input_ids(tree: bpy.types.NodeTree) -> dict[str, str]:
    return {s.name: s.identifier for s in tree.interface.items_tree if s.item_type == 'SOCKET' and s.in_out == 'INPUT'}

def _add_inputs(tree, specs):
    for name, typ, default, low, high in specs:
        s = tree.interface.new_socket(name=name, in_out='INPUT', socket_type=typ)
        if name in {dune_field.ENABLED, 'Grass Uses Lowlands', landscape_masks.PREVIEW_ON, landscape_masks.PREVIEW_MAT}:
            s.hide_in_modifier = True
        if default is not None: s.default_value = default
        if low is not None: s.min_value, s.max_value = low, high
        if name in {landscape_masks.WATER_FADE, landscape_masks.ROAD_FADE}:
            s.subtype = 'DISTANCE'
            s.description = 'Distance to full grass density from the water or road edge. Zero keeps a hard edge'
        if name == landscape_masks.EXCLUDE_BEACH:
            s.description = 'Keep All Dry Land grass off the beach defined by Custom Material Beach'
        if name == landscape_masks.FOLLOW_BEACH_BLEND:
            s.description = 'Allow grass in the transition in proportion to the terrain visible through the sand'
        if name == landscape_masks.BEACH_BLEND:
            s.subtype = 'FACTOR'
            s.description = 'Fraction of beach width and rise that blends into the terrain. Zero gives a sharp edge'
        if name in {'Wet Width', 'Patch Size'}:
            s.subtype = 'DISTANCE'
        if name in {'Wetness', 'Softness', 'Edge Variation', 'Darkening', 'Sheen'}:
            s.subtype = 'FACTOR'
        if name == adaptive_topology.ROUNDING:
            s.subtype = 'FACTOR'
            s.description = 'Smooth subdivided slopes using neighboring heights. Zero preserves the original geometry'
        if name == adaptive_topology.SHADE:
            s.description = 'Smooth terrain shading without moving vertices. Works without subdivision'
        if name in {'Grass Density', 'Vegetation Density', 'Grass Noise Strength', 'Vegetation Noise Strength'}:
            s.subtype = 'FACTOR'
        if name.endswith('Rock Reach'):
            s.description = 'Vegetation reach. Positive values extend into rock and negative values leave a gap'
        if name.endswith('Rock Fade'):
            s.description = 'Width of the band where density gradually drops to zero'
        if name == adaptive_topology.TARGET or name.endswith(('Rock Reach','Rock Fade')): s.subtype = 'DISTANCE'
        if name in {adaptive_topology.ANGLE, 'Wind Direction', 'UV Rotation Z', 'Outcrop Rotation', 'Talus Angle'} or name in landscape_masks.ANGLE_CONTROLS: s.subtype = 'ANGLE'


def _upgrade_dune_field(tree, control, existing):
    """Some version 23 terrains have water but no Dune Field inputs."""
    missing = [spec for spec in dune_field.SOCKETS if spec[0] not in existing]
    if not missing:
        return
    switch = next((n for n in tree.nodes if n.type == 'SWITCH' and n.label == 'Dune Field'), None)
    if switch:
        _add_inputs(tree, missing)
        if dune_field.ENABLED not in existing and not switch.inputs['Switch'].is_linked:
            tree.links.new(control.outputs[dune_field.ENABLED], switch.inputs['Switch'])
        return

    # Only insert a new shape branch at an unambiguous height multiplier.
    # A custom height graph must not block an independent shoreline upgrade.
    height = control.outputs.get('Height')
    targets = [link.to_node.inputs[0] for link in height.links
               if link.to_node.type == 'MATH' and link.to_node.operation == 'MULTIPLY'
               and link.to_socket == link.to_node.inputs[1] and link.to_node.inputs[0].is_linked] if height else []
    if len(targets) != 1:
        return
    _add_inputs(tree, missing)
    for axis in 'XY':
        tree.interface.items_tree['Vertices ' + axis].max_value = dune_field.MAX_RESOLUTION
    port = targets[0]
    shape = dune_field.select_shape(tree, control.outputs, port.links[0].from_socket)
    tree.links.new(shape, port)


def upgraded_group(old):
    """Preserve edits and socket identifiers on the preceding generator."""
    if old.get('tsg_version') not in {19, 20, 21, 22, 23, 24, 25, 26}:
        return create_group()
    tree = old.copy()
    try:
        target = next((n for n in tree.nodes if n.bl_idname == 'GeometryNodeStoreNamedAttribute'
                       and n.inputs['Name'].default_value == 'tsg_height' and n.label == 'tsg_height'), None)
        control = next((n for n in tree.nodes if n.type == 'GROUP_INPUT'), None)
        if not target or not control or not target.inputs['Geometry'].is_linked:
            raise ValueError('Missing terrain input or tsg_height node. The original mesh is intact.')
        port = target.inputs['Geometry']
        existing = input_ids(tree)
        _add_inputs(tree, [spec for spec in landscape_masks.TRANSITIONS if spec[0] not in existing])
        if old.get('tsg_version') >= 24:
            # Keep existing wet shoreline, terrain layers and custom nodes.
            vegetation_edges.attach_dry_grass(tree)
            landscape_masks.attach_transitions(tree, control.outputs)
            return tree
        _add_inputs(tree, [spec for spec in adaptive_topology.SOCKETS if spec[0] not in existing])
        if old.get('tsg_version') < 21:
            base = refined = port.links[0].from_socket
            if adaptive_topology.ON in existing:
                branch = next(n for n in tree.nodes if n.label == 'Adaptive topology' and n.type == 'SWITCH')
                base = branch.inputs['False'].links[0].from_socket
            else:
                refined = adaptive_topology.build(tree, base, control.outputs)
            tree.links.new(adaptive_topology.round_slopes(tree, base, refined, control.outputs), port)
            shade = next(n for n in tree.nodes if n.label == 'Smooth normals' and n.bl_idname == 'GeometryNodeSetShadeSmooth')
            shade.domain = 'FACE'
            tree.links.new(control.outputs[adaptive_topology.SHADE], shade.inputs['Shade Smooth'])
        if old.get('tsg_version') < 22:
            _add_inputs(tree, vegetation_edges.SOCKETS)
            vegetation_edges.attach(tree, control.outputs)
        _upgrade_dune_field(tree, control, existing)
        _add_inputs(tree, [spec for spec in wet_shoreline.SOCKETS if spec[0] not in existing])
        vegetation_edges.attach_dry_grass(tree)
        landscape_masks.attach_transitions(tree, control.outputs)
        wet_shoreline.attach(tree, control.outputs)
        return tree
    except Exception:
        if tree.users == 0:
            bpy.data.node_groups.remove(tree)
        raise


def create_group() -> bpy.types.NodeTree:
    tree = bpy.data.node_groups.new('TSG Terrain', 'GeometryNodeTree')
    tree.is_modifier = True
    tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    _add_inputs(tree, SOCKETS)
    nodes, links = tree.nodes, tree.links
    def node(typ, label, x, y):
        try: n = nodes.new(typ)
        except RuntimeError as exc:
            raise RuntimeError(f'Blender 5.3 node {typ} unavailable: {exc}') from exc
        n.label = label; n.location = (x,y)
        return n
    def link(a,b):
        try: links.new(a,b)
        except (TypeError, RuntimeError) as exc: raise RuntimeError(f'Node socket changed in Blender: {exc}') from exc
    def math(op, a, b=None, label='', x=0, y=0):
        n=node('ShaderNodeMath',label or op,x,y); n.operation=op
        for i,v in enumerate((a,b)):
            if v is None: continue
            if isinstance(v,(int,float)): n.inputs[i].default_value=v
            else: link(v,n.inputs[i])
        return n.outputs[0]
    def mix(a,b,f, x=0,y=0):
        return math('ADD', math('MULTIPLY',a,math('SUBTRACT',1.,f,x=x,y=y),x=x,y=y-50), math('MULTIPLY',b,f,x=x,y=y-100),x=x,y=y-150)
    inp=node('NodeGroupInput','Controls',-2100,700); out=node('NodeGroupOutput','Output',2200,500)
    water_x=math('MULTIPLY',inp.outputs['Size X'],inp.outputs['Water Scale X'],x=1500,y=200)
    water_y=math('MULTIPLY',inp.outputs['Size Y'],inp.outputs['Water Scale Y'],x=1500,y=100)
    grid=node('GeometryNodeMeshGrid','Terrain grid',-1850,1100)
    for k in ('Size X','Size Y','Vertices X','Vertices Y'): link(inp.outputs[k],grid.inputs[k])
    # Grid's UV output is a face-corner field. Save it explicitly, otherwise
    # image textures that rely on the active UV map render with flat colors.
    uv_scale=node('ShaderNodeCombineXYZ','UV tiling',-1850,1350)
    link(inp.outputs['UV Scale X'],uv_scale.inputs['X']); link(inp.outputs['UV Scale Y'],uv_scale.inputs['Y']); uv_scale.inputs['Z'].default_value=1.
    uv_vector=node('ShaderNodeVectorMath','Terrain UV coordinates',-1650,1350); uv_vector.operation='MULTIPLY'
    uv_rotate=node('ShaderNodeVectorRotate','Terrain UV rotation',-1850,1650)
    uv_rotate.rotation_type='Z_AXIS'; uv_rotate.invert=True
    uv_rotate.inputs['Center'].default_value=(.5,.5,0.)
    link(grid.outputs['UV Map'],uv_rotate.inputs['Vector']); link(inp.outputs['UV Rotation Z'],uv_rotate.inputs['Angle'])
    link(uv_rotate.outputs['Vector'],uv_vector.inputs[0]); link(uv_scale.outputs[0],uv_vector.inputs[1])
    uv_store=node('GeometryNodeStoreNamedAttribute','UVMap',-1450,1250); uv_store.domain='CORNER'; uv_store.data_type='FLOAT2'; uv_store.inputs['Name'].default_value='UVMap'
    link(grid.outputs['Mesh'],uv_store.inputs['Geometry']); link(uv_vector.outputs[0],uv_store.inputs['Value'])
    pos=node('GeometryNodeInputPosition','Terrain coordinates',-2100,0)
    seed=node('ShaderNodeCombineXYZ','Seed offset',-1900,-100)
    link(inp.outputs['Seed'],seed.inputs['X']); link(inp.outputs['Seed'],seed.inputs['Y'])
    coords=node('ShaderNodeVectorMath','Seeded position',-1700,-40); coords.operation='ADD'
    link(pos.outputs['Position'],coords.inputs[0]); link(seed.outputs[0],coords.inputs[1])
    # A low-frequency vector field bends the sampling coordinates, while
    # the grid and final displacements remain completely procedural.
    warp_noise=node('ShaderNodeTexNoise','Domain warp',-1650,-1600)
    warp_noise.inputs['Scale'].default_value=.075; warp_noise.inputs['Detail'].default_value=2.
    link(coords.outputs[0],warp_noise.inputs['Vector'])
    warp_center=node('ShaderNodeVectorMath','Center warp',-1420,-1600); warp_center.operation='SUBTRACT'; warp_center.inputs[1].default_value=(.5,.5,.5)
    link(warp_noise.outputs['Color'],warp_center.inputs[0])
    warp_scale=node('ShaderNodeVectorMath','Warp intensity',-1200,-1600); warp_scale.operation='SCALE'
    link(warp_center.outputs[0],warp_scale.inputs[0]); link(inp.outputs['Warp'],warp_scale.inputs['Scale'])
    warped=node('ShaderNodeVectorMath','Warped coordinates',-980,-1600); warped.operation='ADD'
    link(coords.outputs[0],warped.inputs[0]); link(warp_scale.outputs[0],warped.inputs[1])
    def noise(label,x,y,vector=None,scale=None):
        n=node('ShaderNodeTexNoise',label,x,y)
        # Blender 5.3 exposes fBM through noise_type; older 5.x builds can differ.
        if hasattr(n,'noise_type'): n.noise_type='FBM'
        link(vector or warped.outputs[0],n.inputs['Vector'])
        link(scale or inp.outputs['Scale'],n.inputs['Scale'])
        for k in ('Detail','Roughness','Lacunarity'):
            if k in n.inputs: link(inp.outputs[k],n.inputs[k])
            else: print('Terrain Styles warning: Noise socket missing:',k)
        return n.outputs['Fac']
    base=noise('fBm mountains',-1450,400)
    centered=math('SUBTRACT',base,.5,x=-1200,y=400)
    ridge=math('SUBTRACT',1.,math('MULTIPLY',math('ABSOLUTE',centered,x=-1200,y=250),2.,x=-1000,y=250),x=-800,y=250)
    ridge=math('SUBTRACT',ridge,.5,x=-600,y=250)
    realistic=mix(centered,ridge,inp.outputs['Ridges'],-400,400)
    # Desert: stretch coordinates so wave ridges run in a consistent direction.
    wind=node('ShaderNodeVectorRotate','Wind direction',-1680,-250); wind.rotation_type='Z_AXIS'
    link(warped.outputs[0],wind.inputs['Vector']); link(inp.outputs['Wind Direction'],wind.inputs['Angle'])
    stretch=node('ShaderNodeVectorMath','Stretch dune coordinates',-1500,-250); stretch.operation='MULTIPLY'; stretch.inputs[1].default_value=(1.0,.18,1.0); link(wind.outputs[0],stretch.inputs[0])
    dunes=noise('Directional dunes',-1250,-300,stretch.outputs[0])
    # Preserve the older dune field for upgraded terrain until explicitly
    # choosing the updated Dunes preset or adjusting Dune Realism.
    legacy_wave=node('ShaderNodeTexWave','Legacy dune waves',-1450,-500); legacy_wave.wave_type='BANDS'; legacy_wave.bands_direction='X'
    legacy_wave.inputs['Distortion'].default_value=2.2; legacy_wave.inputs['Detail'].default_value=2.; legacy_wave.inputs['Detail Scale'].default_value=.7
    link(stretch.outputs[0],legacy_wave.inputs['Vector']); link(inp.outputs['Scale'],legacy_wave.inputs['Scale'])
    old_dune=mix(math('SUBTRACT',dunes,.5,x=-1000,y=-300),math('SUBTRACT',legacy_wave.outputs['Fac'],.5,x=-800,y=-250),.38,-700,-300)
    # Warped, asymmetric ridges: a long windward slope and a short slip face.
    # The low-frequency bend varies in both axes and breaks up straight bands.
    dune_xyz=node('ShaderNodeSeparateXYZ','Wind-aligned dune coordinates',-1200,-100); link(wind.outputs[0],dune_xyz.inputs[0])
    bend_scale=math('MULTIPLY',inp.outputs['Scale'],.6,x=-1200,y=-700)
    bend_noise=noise('Broad irregular dune curves',-950,-650,vector=wind.outputs[0],scale=bend_scale)
    bend=math('MULTIPLY',math('SUBTRACT',bend_noise,.5,x=-750,y=-650),inp.outputs['Dune Bend'],x=-550,y=-650)
    phase=math('ADD',math('MULTIPLY',dune_xyz.outputs['X'],inp.outputs['Scale'],x=-1050,y=50),bend,x=-750,y=50)
    cycle=math('FRACT',phase,x=-550,y=50)
    rising=math('DIVIDE',cycle,inp.outputs['Dune Asymmetry'],x=-350,y=100)
    falling=math('DIVIDE',math('SUBTRACT',1.,cycle,x=-350,y=-50),math('SUBTRACT',1.,inp.outputs['Dune Asymmetry'],x=-350,y=-150),x=-150,y=-50)
    ridge_shape=math('MAXIMUM',math('MINIMUM',rising,falling,x=50,y=50),0.,x=250,y=50)
    rounded=node('ShaderNodeMapRange','Soft dune crest',260,-160); rounded.interpolation_type='SMOOTHSTEP'; rounded.clamp=True
    link(ridge_shape,rounded.inputs['Value'])
    crest=math('POWER',mix(ridge_shape,rounded.outputs['Result'],.35,300,-160),inp.outputs['Dune Sharpness'],x=450,y=50)
    broad=math('SUBTRACT',crest,.45,x=650,y=50)
    new_dune=math('ADD',broad,math('MULTIPLY',math('SUBTRACT',dunes,.5,x=-950,y=-300),.24,x=-750,y=-300),x=-500,y=-300)
    dune=mix(old_dune,new_dune,inp.outputs['Dune Realism'],-400,-250)
    mesa=math('POWER',math('MAXIMUM',math('MULTIPLY',base,1.35,x=-1000,y=-500),0.,x=-800,y=-500),3.,x=-600,y=-500)
    mesa=math('SUBTRACT',mesa,.5,x=-400,y=-500)
    desert=mix(dune,mesa,inp.outputs['Style Intensity'],-200,-300)
    vor=node('ShaderNodeTexVoronoi','Angular crater cells',-1450,-800)
    vor.distance='CHEBYCHEV'; link(warped.outputs[0],vor.inputs['Vector']); link(inp.outputs['Scale'],vor.inputs['Scale'])
    crater=math('SUBTRACT',math('MULTIPLY',vor.outputs['Distance'],1.5,x=-1150,y=-800),.5,x=-950,y=-800)
    scifi=mix(centered,crater,inp.outputs['Style Intensity'],-600,-800)
    is_desert=math('COMPARE',inp.outputs['Style Index'],1.,x=-400,y=-1100)
    is_scifi=math('COMPARE',inp.outputs['Style Index'],2.,x=-400,y=-1200)
    # Compare has a third epsilon input; default 0.5 is sufficient for integers.
    shape=mix(mix(realistic,desert,is_desert,0,350),scifi,is_scifi,200,350)
    shape = dune_field.select_shape(tree, inp.outputs, shape)
    h=math('MULTIPLY',shape,inp.outputs['Height'],x=400,y=350)
    # Elliptical radial falloff normalized separately by X and Y dimensions.
    sep=node('ShaderNodeSeparateXYZ','Radial coordinates',-1000,-1450); link(pos.outputs[0],sep.inputs[0])
    nx=math('DIVIDE',sep.outputs['X'],math('MULTIPLY',inp.outputs['Size X'],.5,x=-800,y=-1400),x=-600,y=-1400)
    ny=math('DIVIDE',sep.outputs['Y'],math('MULTIPLY',inp.outputs['Size Y'],.5,x=-800,y=-1500),x=-600,y=-1500)
    radius=math('SQRT',math('ADD',math('MULTIPLY',nx,nx,x=-400,y=-1400),math('MULTIPLY',ny,ny,x=-400,y=-1500),x=-200,y=-1450),x=0,y=-1450)
    fall=node('ShaderNodeMapRange','Smooth island falloff',200,-1450); fall.interpolation_type='SMOOTHERSTEP'; fall.clamp=True
    uneven=math('ADD',radius,math('MULTIPLY',centered,inp.outputs['Coast Irregularity'],x=0,y=-1600),x=100,y=-1600)
    link(uneven,fall.inputs['Value']); fall.inputs['From Min'].default_value=.2; fall.inputs['From Max'].default_value=1.; fall.inputs['To Min'].default_value=1.; fall.inputs['To Max'].default_value=0.
    island=mix(1.,fall.outputs['Result'],inp.outputs['Island'],400,-1400); h=math('MULTIPLY',h,island,x=600,y=350)
    # A zero step disables terraces, even if the strength is raised later.
    raw_step=inp.outputs['Terrace Step']
    step=math('MAXIMUM',raw_step,.0001,x=400,y=100)
    enabled=math('GREATER_THAN',raw_step,0.,x=400,y=-100)
    strength=math('MULTIPLY',inp.outputs['Terraces'],enabled,x=600,y=-100)
    terr=math('MULTIPLY',math('FLOOR',math('DIVIDE',h,step,x=600,y=100),x=800,y=100),step,x=1000,y=100)
    h=mix(h,terr,strength,900,350)
    h=math('ADD',h,inp.outputs['Offset'],x=1100,y=350)
    h=math('MINIMUM',math('MAXIMUM',h,inp.outputs['Clamp Min'],x=1250,y=350),inp.outputs['Clamp Max'],x=1400,y=350)
    blur=node('GeometryNodeBlurAttribute','Smooth main height',1450,-100); blur.data_type='FLOAT'; blur.inputs['Iterations'].default_value=4
    link(h,blur.inputs['Value']); h=mix(h,blur.outputs['Value'],inp.outputs['Smooth'],1550,-100)
    vec=node('ShaderNodeCombineXYZ','Height displacement',1450,150); link(h,vec.inputs['Z'])
    setpos=node('GeometryNodeSetPosition','Primary displacement',-350,1100); link(uv_store.outputs['Geometry'],setpos.inputs['Geometry']); link(vec.outputs[0],setpos.inputs['Offset'])
    # Evaluate Normal on the already displaced geometry, then add slope-dependent small-scale detail.
    normal=node('GeometryNodeInputNormal','Displaced normal',-100,1500)
    split=node('ShaderNodeSeparateXYZ','Normal Z',100,1500); link(normal.outputs[0],split.inputs[0])
    slope=math('SUBTRACT',1.,split.outputs['Z'],x=300,y=1500)
    fine_scale=math('MULTIPLY',inp.outputs['Scale'],6.,x=-1200,y=-1100)
    fine=noise('Fine weathering',-900,-1100,scale=fine_scale)
    detail=math('MULTIPLY',math('MULTIPLY',math('SUBTRACT',fine,.5,x=500,y=1450),slope,x=700,y=1450),inp.outputs['Erosion Detail'],x=900,y=1450)
    dv=node('ShaderNodeCombineXYZ','Weathering displacement',1100,1450); link(detail,dv.inputs['Z'])
    finalpos=node('GeometryNodeSetPosition','Slope weathering',200,1100); link(setpos.outputs[0],finalpos.inputs['Geometry']); link(dv.outputs[0],finalpos.inputs['Offset'])
    # Store attributes on the final surface. Values are object-space height and 1-normal.z.
    finalcoord=node('GeometryNodeInputPosition','Final position',500,900); finalxyz=node('ShaderNodeSeparateXYZ','Final height',700,900); link(finalcoord.outputs[0],finalxyz.inputs[0])
    norm2=node('GeometryNodeInputNormal','Final normal',500,650); nxyz=node('ShaderNodeSeparateXYZ','Final slope',700,650); link(norm2.outputs[0],nxyz.inputs[0]); sl=math('SUBTRACT',1.,nxyz.outputs['Z'],x=900,y=650)
    relaxed = terrain_processes.build(tree, finalpos.outputs['Geometry'], inp.outputs)
    surface, outcrop_tex, outcrop_scatter, outcrop_profile, outcrop_margin = outcrop.build(
        tree, relaxed, inp.outputs)
    prev=adaptive_topology.build(tree, surface, inp.outputs)
    prev=adaptive_topology.round_slopes(tree, surface, prev, inp.outputs)
    for label,value,y in [('tsg_height',finalxyz.outputs['Z'],1100),('tsg_slope',sl,950),('tsg_wind_direction',inp.outputs['Wind Direction'],800)]:
        store=node('GeometryNodeStoreNamedAttribute',label,1100,y); store.domain='POINT'; store.data_type='FLOAT'; store.inputs['Name'].default_value=label; link(prev,store.inputs['Geometry']); link(value,store.inputs['Value']); prev=store.outputs[0]
    # On the *terrain*, keep any vertex touching a flooded face at zero.
    # This prevents interpolated scatter density on triangles crossing the waterline.
    # A reduced water surface covers only its own rectangle: low terrain
    # outside that footprint is not flooded and remains available for grass.
    xinside=math('LESS_THAN',math('ABSOLUTE',finalxyz.outputs['X'],x=0,y=500),math('ADD',math('MULTIPLY',water_x,.5,x=0,y=400),.0001,x=200,y=400),x=400,y=500)
    yinside=math('LESS_THAN',math('ABSOLUTE',finalxyz.outputs['Y'],x=0,y=300),math('ADD',math('MULTIPLY',water_y,.5,x=0,y=200),.0001,x=200,y=200),x=400,y=300)
    inside=math('MULTIPLY',xinside,yinside,x=600,y=450)
    below=math('LESS_THAN',finalxyz.outputs['Z'],math('ADD',inp.outputs['Water Level'],.0001,x=600,y=350),x=800,y=350)
    wet=math('MULTIPLY',below,inside,x=850,y=250)
    wet_neighbours=node('GeometryNodeBlurAttribute','Flooded neighbours',950,350); wet_neighbours.data_type='FLOAT'; wet_neighbours.inputs['Iterations'].default_value=2
    link(wet,wet_neighbours.inputs['Value'])
    dry=math('LESS_THAN',wet_neighbours.outputs['Value'],.00000001,x=1150,y=350)
    fade=node('ShaderNodeMapRange','Grass shoreline fade',900,100); fade.interpolation_type='SMOOTHSTEP'; fade.clamp=True
    link(finalxyz.outputs['Z'],fade.inputs['Value']); link(inp.outputs['Water Level'],fade.inputs['From Min'])
    end=math('ADD',inp.outputs['Water Level'],math('MAXIMUM',inp.outputs['Grass Shore Fade'],.001,x=500,y=100),x=700,y=100)
    link(end,fade.inputs['From Max']); fade.inputs['To Min'].default_value=0.; fade.inputs['To Max'].default_value=1.
    shore_factor=mix(1.,fade.outputs['Result'],inside,1150,100)
    grass=math('MULTIPLY',shore_factor,dry,x=1350,y=150)
    mask_switch=node('GeometryNodeSwitch','Grass without water',1450,150); mask_switch.input_type='FLOAT'; mask_switch.inputs['False'].default_value=1.
    link(inp.outputs['Show Water'],mask_switch.inputs['Switch']); link(grass,mask_switch.inputs['True'])
    # Horizontal distance to the nearest flooded terrain vertex, measured in
    # local XY rather than elevation, makes a useful band on gentle and steep shores.
    underwater=node('GeometryNodeSeparateGeometry','Flooded terrain vertices',900,-2000); underwater.domain='POINT'
    link(surface,underwater.inputs['Geometry']); link(wet,underwater.inputs['Selection'])
    xy=node('ShaderNodeCombineXYZ','Horizontal terrain position',1100,-2300)
    link(finalxyz.outputs['X'],xy.inputs['X']); link(finalxyz.outputs['Y'],xy.inputs['Y'])
    flatten=node('GeometryNodeSetPosition','Project flood to XY',1200,-2000)
    link(underwater.outputs['Selection'],flatten.inputs['Geometry']); link(xy.outputs[0],flatten.inputs['Position'])
    proximity=node('GeometryNodeProximity','Distance to shoreline',1450,-2000); proximity.target_element='POINTS'
    link(flatten.outputs['Geometry'],proximity.inputs['Geometry']); link(xy.outputs[0],proximity.inputs['Sample Position'])
    # A full-weight interior and soft outer edge; zero width/fade divisions avoided.
    maxfade=math('MINIMUM',inp.outputs['Stone Band Width'],math('MAXIMUM',inp.outputs['Stone Band Fade'],.001,x=1600,y=-2300),x=1800,y=-2300)
    start=math('MAXIMUM',math('SUBTRACT',inp.outputs['Stone Band Width'],maxfade,x=1950,y=-2300),0.,x=2100,y=-2300)
    band=node('ShaderNodeMapRange','Stone band falloff',1700,-2000); band.interpolation_type='SMOOTHSTEP'; band.clamp=True
    link(proximity.outputs['Distance'],band.inputs['Value']); link(start,band.inputs['From Min']); link(inp.outputs['Stone Band Width'],band.inputs['From Max'])
    band.inputs['To Min'].default_value=1.; band.inputs['To Max'].default_value=0.
    stone=math('MULTIPLY',math('MULTIPLY',band.outputs['Result'],dry,x=1950,y=-1950),proximity.outputs['Is Valid'],x=2100,y=-1950)
    stone_switch=node('GeometryNodeSwitch','Stones require water',2250,-1950); stone_switch.input_type='FLOAT'; stone_switch.inputs['False'].default_value=0.
    link(inp.outputs['Show Water'],stone_switch.inputs['Switch']); link(stone,stone_switch.inputs['True'])
    stone_attr=node('GeometryNodeStoreNamedAttribute','Geo-Scatter shoreline stones',1550,900); stone_attr.domain='POINT'; stone_attr.data_type='FLOAT'; stone_attr.inputs['Name'].default_value=STONE_GROUP
    link(prev,stone_attr.inputs['Geometry']); link(stone_switch.outputs[0],stone_attr.inputs['Value']); prev=stone_attr.outputs[0]
    prev = landscape_masks.store_landscape_masks(tree, prev, inp.outputs, finalxyz.outputs['Z'],
            nxyz.outputs['Z'], inside, proximity.outputs['Distance'], proximity.outputs['Is Valid'], dry,
            mask_switch.outputs[0], outcrop_tex, outcrop_scatter, outcrop_profile, outcrop_margin)
    smooth=node('GeometryNodeSetShadeSmooth','Smooth normals',1450,1100); link(prev,smooth.inputs[0])
    smooth.domain='FACE'
    link(inp.outputs[adaptive_topology.SHADE],smooth.inputs['Shade Smooth'])
    mat=node('GeometryNodeSetMaterial','Style material',1700,1100); link(smooth.outputs[0],mat.inputs['Geometry']); link(inp.outputs['Material'],mat.inputs['Material'])
    water_grid=node('GeometryNodeMeshGrid','Optional water plane',1700,450)
    link(water_x,water_grid.inputs['Size X']); link(water_y,water_grid.inputs['Size Y'])
    water_grid.inputs['Vertices X'].default_value=2; water_grid.inputs['Vertices Y'].default_value=2
    water_z=node('ShaderNodeCombineXYZ','Water level',1700,200); link(inp.outputs['Water Level'],water_z.inputs['Z'])
    water_uv=node('GeometryNodeStoreNamedAttribute','Water UVMap',1850,200); water_uv.domain='CORNER'; water_uv.data_type='FLOAT2'; water_uv.inputs['Name'].default_value='UVMap'
    link(water_grid.outputs['Mesh'],water_uv.inputs['Geometry']); link(water_grid.outputs['UV Map'],water_uv.inputs['Value'])
    water_pos=node('GeometryNodeSetPosition','Water elevation',1900,450); link(water_uv.outputs['Geometry'],water_pos.inputs['Geometry']); link(water_z.outputs[0],water_pos.inputs['Offset'])
    water_mat=node('GeometryNodeSetMaterial','Water material',2100,450); link(water_pos.outputs[0],water_mat.inputs['Geometry']); link(inp.outputs['Water Material'],water_mat.inputs['Material'])
    water_switch=node('GeometryNodeSwitch','Water on or off',2300,450); water_switch.input_type='GEOMETRY'
    link(inp.outputs['Show Water'],water_switch.inputs['Switch']); link(water_mat.outputs[0],water_switch.inputs['True'])
    join=node('GeometryNodeJoinGeometry','Terrain and water',2500,1050); link(mat.outputs[0],join.inputs['Geometry']); link(water_switch.outputs[0],join.inputs['Geometry'])
    # Preview reads the actual evaluated weights. Keep the surface slot,
    # material stack and final render untouched.
    viewport = node('GeometryNodeIsViewport', 'Only in viewport', 2500, 650)
    gate = node('FunctionNodeBooleanMath', 'Show scatter weights', 2730, 600)
    gate.operation = 'AND'
    link(viewport.outputs[0], gate.inputs[0])
    link(inp.outputs[landscape_masks.PREVIEW_ON], gate.inputs[1])
    preview = node('GeometryNodeSetMaterial', 'Scatter mask preview', 2770, 940)
    link(join.outputs[0], preview.inputs['Geometry'])
    link(inp.outputs[landscape_masks.PREVIEW_MAT], preview.inputs['Material'])
    display = node('GeometryNodeSwitch', 'Viewport material override', 3040, 1050)
    display.input_type = 'GEOMETRY'
    link(gate.outputs[0], display.inputs['Switch'])
    link(join.outputs[0], display.inputs['False'])
    link(preview.outputs['Geometry'], display.inputs['True'])
    link(display.outputs[0], out.inputs[0])
    out.location=(3300,1050)
    # Smooth also reduces the separate high-frequency weathering displacement.
    damp=math('SUBTRACT',1.,math('MULTIPLY',inp.outputs['Smooth'],.9,x=700,y=1300),x=900,y=1300)
    for l in list(dv.inputs['Z'].links): links.remove(l)
    link(math('MULTIPLY',detail,damp,x=1000,y=1350),dv.inputs['Z'])
    # Frames make the principal stages easy to locate while editing the node tree.
    groups={
      '01  Grid and coordinates': ('Terrain grid','Terrain coordinates','Seed offset','Seeded position'),
      '02  Style fields': ('fBm mountains','Stretch dune coordinates','Directional dunes','Angular crater cells'),
      '03  Terrain surface': ('Primary displacement','Slope weathering','Displaced normal','Final normal'),
      '04  Attributes and material': ('tsg_height','tsg_slope','Smooth normals','Style material'),
    }
    for title, labels in groups.items():
        frame=nodes.new('NodeFrame'); frame.label=title; frame.name=title; frame.location=(0,0)
        for n in tuple(nodes):
            if n != frame and n.label in labels:
                location=n.location.copy(); n.parent=frame; n.location=location
    vegetation_edges.attach(tree, inp.outputs)
    vegetation_edges.attach_dry_grass(tree)
    landscape_masks.attach_transitions(tree, inp.outputs)
    wet_shoreline.attach(tree, inp.outputs)
    return tree
```

## operators.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Create terrain and apply style recipes without baking the geometry."""
import bpy
import random
from pathlib import Path
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
from . import wet_shoreline, adaptive_topology, dune_field, nodes_builder, materials, presets, landscape_masks, layer_materials, pbr_maps, mesh_detail, vegetation

def modifier(obj):
    if not obj: return None
    return next((m for m in obj.modifiers if m.type=='NODES' and m.node_group and m.node_group.get('tsg_generator')),None)

def socket(mod, name: str):
    ident=nodes_builder.input_ids(mod.node_group).get(name)
    if not ident: raise KeyError('Missing Geometry Nodes input: '+name)
    # Blender 5.3 stores modifier inputs in properties.inputs, not modifier ID properties.
    return getattr(mod.properties.inputs,ident)

def set_input(mod, name: str, value) -> None:
    socket(mod,name).value=value

def synchronize_surface_slot(obj, *, initialize: bool = False) -> None:
    """Use the standard active material slot as the source of the GN surface."""
    mod=modifier(obj)
    if not mod or not obj.is_editable or obj.type!='MESH': return
    if 'Runoff Image' in nodes_builder.input_ids(mod.node_group):
        heightmap = socket(mod, 'Heightmap Image').value
        flow = heightmap.get('tsg_runoff') if heightmap else None
        control = socket(mod, 'Runoff Image')
        if control.value != flow:
            control.value = flow
    current=socket(mod,'Material').value
    if not obj.material_slots:
        if not initialize: return
        if current: obj.active_material=current
        else: obj.data.materials.append(None)
    selected=obj.active_material
    if selected != current:
        layer_materials.remember_controls(obj.tsg_landscape, current)
        set_input(mod,'Material',selected)
        obj.update_tag(refresh={'OBJECT','DATA'})

def ensure_uv_layer(obj) -> None:
    """Expose the generated UV name in the object's data and baked copies."""
    if obj.type=='MESH' and not obj.data.uv_layers.get('UVMap'):
        obj.data.uv_layers.new(name='UVMap')

MASK_NAMES = (landscape_masks.GRASS, landscape_masks.LOWGROUND, landscape_masks.DRY_GRASS)
LEGACY_MASKS = (nodes_builder.STONE_GROUP, *landscape_masks.GROUPS)
GENERATOR_VERSION = 27

def ensure_scatter_groups(obj: bpy.types.Object) -> None:
    for name in MASK_NAMES:
        if obj.vertex_groups.get(name) is None:
            if obj.data.users > 1:
                obj.data = obj.data.copy()
            obj.vertex_groups.new(name=name)

def has_landscape(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Shallow Depth' in nodes_builder.input_ids(mod.node_group))

def has_independent_masks(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Scatter Rock Slope Start' in nodes_builder.input_ids(mod.node_group))

def has_roads(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Road Curve' in nodes_builder.input_ids(mod.node_group))

def has_outcrop(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Show Outcrop' in nodes_builder.input_ids(mod.node_group))

def has_outcrop_curve(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Outcrop Curve' in nodes_builder.input_ids(mod.node_group))

def has_rock_layers(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Outcrop Foot End' in nodes_builder.input_ids(mod.node_group))

def has_thermal(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Thermal Steps' in nodes_builder.input_ids(mod.node_group))

def has_lowland_texture(obj):
    mod = modifier(obj)
    return bool(mod and 'Lowland Coverage' in nodes_builder.input_ids(mod.node_group))

def has_paint(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Paint Guide' in nodes_builder.input_ids(mod.node_group))

def apply_recipe(obj, preset: str, reset_common: bool = True, *, keep_surface: bool = False) -> None:
    mod=modifier(obj)
    if not mod: raise ValueError('Select a Terrain Styles object first')
    style, values=presets.RECIPES[preset]
    available=nodes_builder.input_ids(mod.node_group)
    if preset == dune_field.PRESET:
        if dune_field.ENABLED not in available:
            raise ValueError('Use Upgrade Terrain before choosing Dune Field')
        # Match the original 10 m relief on a 200 m field without resizing existing terrain.
        from . import extent
        span = extent.span(mod)
        values = {**values, 'Height': span * .05}
    if preset in materials.LANDFORM_SURFACES and 'Thermal Steps' not in available:
        raise ValueError('Upgrade this terrain for heightmaps and erosion first')
    old=socket(mod,'Material').value
    mat = old if keep_surface else None
    if mat is None:
        mat=materials.create_material(style, preset='DUNES' if preset == dune_field.PRESET else preset)
        remap=next((n for n in mat.node_tree.nodes if n.bl_idname=='ShaderNodeMapRange' and n.label=='Height range in metres'),None)
        if remap:
            remap.inputs['From Min'].default_value,remap.inputs['From Max'].default_value=presets.BAND_RANGES[preset]
        layer_materials.remember_controls(obj.tsg_landscape, old)
        if 'Show Outcrop' in available and socket(mod, 'Show Outcrop').value:
            try:
                layer_materials.attach_outcrop(bpy.context, mat, obj.tsg_landscape, set())
            except Exception:
                bpy.data.materials.remove(mat)
                raise
    for k,v in (presets.COMMON if reset_common else {}).items():
        if k in available: set_input(mod,k,v)
    for k,v in values.items():
        if k in available: set_input(mod,k,v)
    if dune_field.ENABLED in available:
        set_input(mod, dune_field.ENABLED, preset == dune_field.PRESET)
    set_input(mod,'Style Index',presets.STYLE_INDEX[style])
    obj.active_material=mat
    set_input(mod,'Material',mat)
    if 'Water Material' in available and not socket(mod,'Water Material').value:
        set_input(mod,'Water Material',materials.create_water_material())
    obj['tsg_style']=style; obj['tsg_preset']=preset
    obj.update_tag(refresh={'OBJECT','DATA'})
    if old and old.users==0 and old.name.startswith('TSG '):
        if old.get('tsg_layered') or old.get('tsg_outcrop_surface'): layer_materials.discard_composite(old)
        else: bpy.data.materials.remove(old)

def create_terrain(collection, preset):
    """Create an editable generator without depending on selection or viewport state."""
    from . import template
    dunes = preset == dune_field.PRESET
    mesh = bpy.data.meshes.new('TSG Terrain Base')
    obj = group = None
    try:
        mesh.uv_layers.new(name='UVMap')
        obj = bpy.data.objects.new('Dune Field' if dunes else 'Terrain Styles', mesh)
        collection.objects.link(obj)
        ensure_scatter_groups(obj)
        group = template.create()
        group['tsg_generator'] = True
        group['tsg_version'] = GENERATOR_VERSION
        mod = obj.modifiers.new('Terrain Geometry', 'NODES')
        mod.node_group = group
        if dunes:
            for axis in 'XY':
                set_input(mod, 'Size ' + axis, dune_field.SIZE)
                set_input(mod, 'Vertices ' + axis, dune_field.RESOLUTION)
            set_input(mod, adaptive_topology.ON, False)
        apply_recipe(obj, preset)
        return obj
    except Exception:
        if obj:
            bpy.data.objects.remove(obj, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
        if group and not group.users:
            bpy.data.node_groups.remove(group)
        raise


class TSG_OT_generate(bpy.types.Operator):
    bl_idname='mesh.tsg_generate'; bl_label='Generate Terrain'; bl_description='Create a procedural Geometry Nodes terrain'; bl_options={'REGISTER','UNDO'}
    dunes: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        obj = None
        try:
            preset = dune_field.PRESET if self.dunes else presets.DEFAULT['REALISTIC']
            obj = create_terrain(context.collection, preset)
            obj.location = context.scene.cursor.location
            for item in context.selected_objects:
                item.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj
            vegetation.initialize(context, obj)
            self.report({'INFO'}, 'Procedural terrain created')
            return {'FINISHED'}
        except Exception as exc:
            if obj:
                mesh, group = obj.data, modifier(obj).node_group
                bpy.data.objects.remove(obj, do_unlink=True)
                if not mesh.users:
                    bpy.data.meshes.remove(mesh)
                if not group.users:
                    bpy.data.node_groups.remove(group)
            self.report({'ERROR'}, f'Terrain generation failed: {exc}')
            return {'CANCELLED'}


class TSG_OT_style(bpy.types.Operator):
    bl_idname='object.tsg_style'; bl_label='Apply Style'; bl_description='Apply style defaults and create its material'; bl_options={'REGISTER','UNDO'}
    style: EnumProperty(items=presets.STYLES)
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try: apply_recipe(context.active_object,presets.DEFAULT[self.style]); self.report({'INFO'},f'{self.style.title()} style applied'); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_preset(bpy.types.Operator):
    bl_idname='object.tsg_preset'; bl_label='Apply Preset'; bl_options={'REGISTER','UNDO'}
    choice: EnumProperty(items=presets.PRESETS, options={'SKIP_SAVE','HIDDEN'})
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            obj = context.active_object
            apply_recipe(obj, self.choice, keep_surface=obj.tsg_landscape.keep_preset_surface)
            if self.choice in presets.PRESET_GRIDS:
                from . import extent
                extent.apply_grid(obj, modifier(obj), *presets.PRESET_GRIDS[self.choice])
            self.report({'INFO'}, 'Terrain preset applied')
            return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_reset(bpy.types.Operator):
    bl_idname='object.tsg_reset'; bl_label='Reset to Style Defaults'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            obj = context.active_object
            default = presets.DEFAULT.get(obj.get('tsg_style'), 'MOUNTAINS')
            apply_recipe(obj, dune_field.PRESET if obj.get('tsg_preset') == dune_field.PRESET else default)
            self.report({'INFO'},'Style defaults restored; dimensions retained'); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_random_seed(bpy.types.Operator):
    bl_idname='object.tsg_random_seed'; bl_label='Randomize Seed'; bl_description='Create another variation without resetting your settings'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            obj = context.active_object
            if obj.get('tsg_preset') == dune_field.PRESET:
                set_input(modifier(obj), dune_field.PREFIX + 'Seed', random.randrange(10001))
            else:
                set_input(modifier(obj), 'Seed', float(random.randrange(-9999,10000)))
            obj.update_tag(refresh={'OBJECT','DATA'}); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_prepare_shore(bpy.types.Operator):
    bl_idname = 'object.tsg_prepare_shore'
    bl_label = 'Prepare Wet Material'
    bl_description = 'Add shoreline shading to a private copy of the active surface material'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = modifier(obj)
        return bool(mod and wet_shoreline.ENABLED in nodes_builder.input_ids(mod.node_group)
                    and obj.active_material and not obj.active_material.get('tsg_wet_ready'))

    def execute(self, context):
        obj = context.active_object
        original = obj.active_material
        try:
            mat = wet_shoreline.prepared_copy(original)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if obj.data.users > 1:
            obj.material_slots[obj.active_material_index].link = 'OBJECT'
        obj.active_material = mat
        set_input(modifier(obj), 'Material', mat)
        obj.update_tag(refresh={'OBJECT', 'DATA'})
        return {'FINISHED'}


class TSG_OT_upgrade(bpy.types.Operator):
    bl_idname='object.tsg_upgrade'; bl_label='Upgrade Terrain to Pro'; bl_description='Replace the old node group while keeping matching inputs and the existing surface material'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context):
        mod=modifier(context.active_object)
        return mod is not None and mod.node_group.get('tsg_version', 0) < GENERATOR_VERSION
    def execute(self,context):
        obj=context.active_object; mod=modifier(obj); old=mod.node_group; group=None; previous={}
        try:
            previous={name:socket(mod,name).value for name in nodes_builder.input_ids(old)}
            group=nodes_builder.upgraded_group(old); group['tsg_generator']=True; group['tsg_version']=GENERATOR_VERSION
            mod.node_group=group
            # Blender may retain values by old socket identifier across a group
            # replacement. Initialize every new input before restoring by name.
            available = nodes_builder.input_ids(group)
            for name, _typ, default, _low, _high in nodes_builder.SOCKETS:
                if name in available and name not in previous and default is not None:
                    source = landscape_masks.LEGACY_VALUES.get(name)
                    set_input(mod, name, previous.get(source, default))
            for name,value in previous.items():
                if name in available: set_input(mod,name,value)
            if 'Show Outcrop' in previous and 'Outcrop Use Curve' not in previous:
                set_input(mod, 'Outcrop Use Curve', False)
            if not socket(mod,'Water Material').value:
                set_input(mod,'Water Material',materials.create_water_material())
            ensure_scatter_groups(obj)
            ensure_uv_layer(obj)
            synchronize_surface_slot(obj,initialize=True)
            obj.update_tag(refresh={'OBJECT','DATA'})
            if any(n.get('tsg_surface_frame') for n in old.nodes):
                from . import triplanar
                triplanar.ensure_surface_frame(group)
            if 'Vegetation Height' not in previous:
                vegetation.initialize(context, obj)
            self.report({'INFO'},'Terrain upgraded; existing settings and surface material retained'); return {'FINISHED'}
        except Exception as exc:
            mod.node_group=old
            for name,value in previous.items():
                try: set_input(mod,name,value)
                except Exception: pass
            if group and group.users==0: bpy.data.node_groups.remove(group)
            self.report({'ERROR'},f'Upgrade failed: {exc}'); return {'CANCELLED'}

class TSG_OT_setup_surface_slot(bpy.types.Operator):
    bl_idname='object.tsg_setup_surface_slot'; bl_label='Enable Material Slot'; bl_description='Add the current surface material to the normal Blender material slot'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            synchronize_surface_slot(context.active_object,initialize=True)
            self.report({'INFO'},'Material slot enabled'); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_outcrop_shape(bpy.types.Operator):
    bl_idname = 'object.tsg_outcrop_shape'
    bl_label = 'Set Rock Outcrop Shape'
    bl_options = {'REGISTER', 'UNDO'}
    shape: IntProperty(min=0, max=2)

    @classmethod
    def poll(cls, context):
        return has_outcrop(context.active_object)

    def execute(self, context):
        set_input(modifier(context.active_object), 'Outcrop Shape', self.shape)
        context.active_object.update_tag()
        return {'FINISHED'}


def prepare_outcrop_material(context, terrain):
    settings = terrain.tsg_landscape
    base = terrain.active_material or socket(modifier(terrain), 'Material').value
    layer_materials.remember_controls(settings, base)
    mat = base.copy() if base else bpy.data.materials.new('TSG Terrain')
    try:
        mat.use_fake_user = False
        if not layer_materials.rotation_node(base, 'outcrop'):
            mat.name = (base.name if base else 'Terrain') + ' • Rock Outcrop'
        notices = set()
        layer_materials.attach_outcrop(context, mat, settings, notices)
        return base, mat, notices
    except Exception:
        if mat.get('tsg_outcrop_surface'):
            layer_materials.discard_composite(mat)
        else:
            bpy.data.materials.remove(mat)
        raise


def assign_outcrop_material(terrain, base, mat):
    if base and not (base.get('tsg_outcrop_surface') or base.get('tsg_layered')):
        terrain.tsg_landscape.previous_surface = base
    terrain.active_material = mat
    set_input(modifier(terrain), 'Material', mat)
    terrain.update_tag(refresh={'OBJECT','DATA'})
    if base:
        layer_materials.discard_composite(base)


class TSG_OT_apply_outcrop(bpy.types.Operator):
    bl_idname = 'object.tsg_apply_outcrop'
    bl_label = 'Apply Rock Materials'
    bl_description = 'Blend the outcrop into a local copy of the current terrain surface'
    bl_options = {'REGISTER', 'UNDO'}
    enable: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return has_outcrop(context.active_object)

    def execute(self, context):
        obj = context.active_object
        new = None
        try:
            base, new, notices = prepare_outcrop_material(context, obj)
            assign_outcrop_material(obj, base, new)
            if self.enable:
                set_input(modifier(obj), 'Show Outcrop', True)
            obj.update_tag(refresh={'OBJECT','DATA'})
            self.report({'WARNING'} if notices else {'INFO'}, '. '.join(sorted(notices)) or 'Rock material applied')
            return {'FINISHED'}
        except Exception as exc:
            if new and not new.users:
                layer_materials.discard_composite(new)
            self.report({'ERROR'}, f'Cannot apply rock material: {exc}')
            return {'CANCELLED'}


def rebuild_layers(context, *, mix=None):
    # Presets already contain the live mapping and displacement settings.
    preset = mix is not None
    obj = context.active_object
    settings = obj.tsg_landscape
    old = obj.active_material
    from . import custom_materials
    custom_materials.clear_refresh(obj)
    if not preset:
        layer_materials.remember_controls(settings, old)
    rock_active = has_outcrop(obj) and (socket(modifier(obj), 'Show Outcrop').value or
                  any(getattr(settings, key) for key, _ in layer_materials.ROCK_LAYERS)
                  or (old and old.get('tsg_outcrop_surface')))
    composite, notices = layer_materials.build(context, settings, with_outcrop=rock_active)
    try:
        # A new Ground or Lowlands base can change the first layer's coverage.
        custom_materials._sync_scatter(obj)
        if any(custom_materials._project(layer, zone)
               for zone, _, layer in custom_materials.all_layers(settings) if layer.material):
            from . import triplanar
            if not triplanar.ensure_surface_frame(modifier(obj).node_group):
                notices.add('The modified generator does not store surface coordinates. Triplanar mapping uses object coordinates')
    except Exception:
        layer_materials.discard_composite(composite)
        raise
    if not preset and old and (old.get('tsg_layered') or old.get('tsg_outcrop_surface') or
                (obj.modifiers[-1].type == 'SUBSURF' and obj.modifiers[-1].use_adaptive_subdivision)):
        composite.displacement_method = old.displacement_method
    else:
        composite.displacement_method = settings.surface_method
    if old and not (old.get('tsg_layered') or old.get('tsg_outcrop_surface')):
        settings.previous_surface = old
    if preset:
        for key, value in mix.items():
            node = composite.node_tree.nodes.get(key)
            if node:
                node.outputs[0].default_value = value
    obj.active_material = composite
    set_input(modifier(obj), 'Material', composite)
    obj.update_tag(refresh={'OBJECT','DATA'})
    if old:
        layer_materials.discard_composite(old)
    return notices


class TSG_OT_apply_layers(bpy.types.Operator):
    bl_idname = 'object.tsg_apply_layers'
    bl_label = 'Apply Materials'
    bl_description = 'Build or refresh the layered surface using the current source materials'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return has_landscape(context.active_object)

    def execute(self, context):
        try:
            notices = rebuild_layers(context)
            self.report({'WARNING'} if notices else {'INFO'},
                        '. '.join(sorted(notices)) if notices else 'Landscape layers applied')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, f'Cannot build landscape layers: {exc}')
            return {'CANCELLED'}


class TSG_OT_restore_surface(bpy.types.Operator):
    bl_idname = 'object.tsg_restore_surface'
    bl_label = 'Restore Previous Surface'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(has_landscape(obj) and obj.tsg_landscape.previous_surface and
                    obj.active_material and (obj.active_material.get('tsg_layered') or obj.active_material.get('tsg_outcrop_surface')))

    def execute(self, context):
        obj = context.active_object
        old = obj.active_material
        layer_materials.remember_controls(obj.tsg_landscape, old)
        obj.active_material = obj.tsg_landscape.previous_surface
        set_input(modifier(obj), 'Material', obj.active_material)
        obj.update_tag(refresh={'OBJECT', 'DATA'})
        layer_materials.discard_composite(old)
        self.report({'INFO'}, 'Previous surface restored')
        return {'FINISHED'}


class TSG_OT_adaptive_displacement(bpy.types.Operator):
    bl_idname = 'object.tsg_adaptive_displacement'
    bl_label = 'Enable Cycles Adaptive Displacement'
    bl_description = 'Switch this scene to Cycles and enable camera-adaptive subdivision on this terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and
                    (modifier(obj) or obj.get('tsg_mesh_copy')) and mesh_detail.output_for(obj.active_material))

    def execute(self, context):
        obj, scene = context.active_object, context.scene
        mat = obj.active_material
        out = mat.node_tree.get_output_node('CYCLES')
        has_displacement = bool(out and out.inputs['Displacement'].is_linked)
        last = obj.modifiers[-1] if obj.modifiers else None
        if last and last.type != 'SUBSURF' and last.use_pin_to_last:
            self.report({'ERROR'}, f'Unpin {last.name} from the end of the stack to allow adaptive subdivision last')
            return {'CANCELLED'}
        old_engine, old_method = scene.render.engine, mat.displacement_method
        created = None
        added = None
        moved_from = None
        flags = None
        try:
            # Cycles 5.3 reads adaptive settings on the last Subsurf modifier.
            # Keep any artist-authored subdivision type and dicing values.
            if not last or last.type != 'SUBSURF':
                managed = next((m for m in obj.modifiers if m.type == 'SUBSURF'
                                and m.persistent_uid == obj.get('tsg_adaptive_uid')), None)
                if managed:
                    moved_from = list(obj.modifiers).index(managed)
                    obj.modifiers.move(moved_from, len(obj.modifiers)-1)
                    last = managed
                else:
                    created = obj.modifiers.new('Terrain • Adaptive Displacement', 'SUBSURF')
                    last = created
                    last.subdivision_type = 'SIMPLE'
                    last.levels = 0
                    last.render_levels = 2
                    last.adaptive_pixel_size = 2.
                    obj['tsg_adaptive_uid'] = last.persistent_uid
            if obj.modifiers[-1] != last:
                raise RuntimeError('The subdivision modifier must be last in the modifier stack')
            flags = (last.use_adaptive_subdivision, last.show_render, last.show_viewport)
            last.use_adaptive_subdivision = True
            last.show_render = True
            last.show_viewport = True
            scene.render.engine = 'CYCLES'
            # The stock style already has a procedural height feeding its Bump.
            # Reuse it for physical displacement only on explicit activation.
            bump = mat.node_tree.nodes.get('TSG Surface Detail')
            if (not has_displacement and 'tsg_baked_peak' not in obj and bump and
                    bump.type == 'BUMP' and bump.inputs['Height'].is_linked):
                added = mat.node_tree.nodes.new('ShaderNodeDisplacement')
                added.name = 'TSG Style Displacement'
                added.location = (out.location.x - 250, out.location.y - 400)
                added.space = 'OBJECT'
                added.inputs['Scale'].default_value = .025
                mat.node_tree.links.new(bump.inputs['Height'].links[0].from_socket, added.inputs['Height'])
                mat.node_tree.links.new(added.outputs[0], out.inputs['Displacement'])
                has_displacement = True
            if has_displacement and mat.displacement_method != 'DISPLACEMENT':
                mat.displacement_method = 'BOTH'
            obj.update_tag(refresh={'OBJECT', 'DATA'})
            message = ('Cycles adaptive displacement enabled on this terrain' if has_displacement
                       else 'Adaptive subdivision enabled. Add a Height map for surface displacement')
            self.report({'INFO'}, message)
            return {'FINISHED'}
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if added:
                mat.node_tree.nodes.remove(added)
            if created:
                obj.modifiers.remove(created)
                if 'tsg_adaptive_uid' in obj: del obj['tsg_adaptive_uid']
            else:
                if flags:
                    last.use_adaptive_subdivision, last.show_render, last.show_viewport = flags
                if moved_from is not None:
                    obj.modifiers.move(list(obj.modifiers).index(last), moved_from)
            scene.render.engine, mat.displacement_method = old_engine, old_method
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


def _mesh_before_adaptive(obj, context, adaptive):
    """Bake the upstream stack. The final camera-dependent modifier belongs on the copy."""
    visible = adaptive is not None and adaptive.show_viewport
    mod = modifier(obj)
    preview = vegetation.preview_name(mod)
    try:
        if preview:
            set_input(mod, landscape_masks.PREVIEW_ON, False)
            obj.update_tag()
        if visible:
            adaptive.show_viewport = False
        context.view_layer.update()
        deps = context.evaluated_depsgraph_get()
        return bpy.data.meshes.new_from_object(obj.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
    finally:
        if visible:
            adaptive.show_viewport = True
        if preview:
            set_input(mod, landscape_masks.PREVIEW_ON, True)
            obj.update_tag()
        if visible or preview:
            context.view_layer.update()


def _copy_adaptive(source, baked):
    dest = baked.modifiers.new(source.name, 'SUBSURF')
    for key in ('subdivision_type', 'levels', 'render_levels', 'quality', 'uv_smooth',
                'boundary_smooth', 'use_creases', 'use_limit_surface', 'use_custom_normals', 'show_only_control_edges',
                'use_adaptive_subdivision', 'adaptive_space', 'adaptive_pixel_size',
                'adaptive_object_edge_length', 'show_viewport', 'show_render'):
        setattr(dest, key, getattr(source, key))


class TSG_OT_bake_copy(bpy.types.Operator):
    bl_idname='object.tsg_bake_copy'; bl_label='Create Mesh Copy'; bl_description='Create an independent evaluated mesh while keeping the procedural original'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            mesh_detail.convert(context, context.active_object, 'KEEP', 0, False)
            self.report({'INFO'}, 'Mesh copy created; original terrain remains editable')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, f'Cannot create mesh copy: {exc}')
            return {'CANCELLED'}


class TSG_OT_load_heightmap(bpy.types.Operator, ImportHelper):
    bl_idname = 'object.tsg_load_heightmap'
    bl_label = 'Load Heightmap'
    bl_description = 'Load a grayscale elevation raster as Non-Color data'
    bl_options = {'REGISTER', 'UNDO'}
    filter_glob: StringProperty(default='*.png;*.tif;*.tiff;*.exr;*.hdr;*.tga;*.jpg;*.jpeg',
                                options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return has_thermal(context.active_object)

    def execute(self, context):
        created = None
        try:
            path = Path(bpy.path.abspath(self.filepath)).resolve(strict=True)
            img = next((i for i in bpy.data.images if i.get('tsg_elevation_source') and
                        i.colorspace_settings.name == 'Non-Color' and
                        Path(bpy.path.abspath(i.filepath, library=i.library)).resolve() == path), None)
            if img is None:
                created = img = bpy.data.images.load(str(path), check_existing=False)
                if not img.size[0]:
                    raise ValueError('Image has no readable pixel data')
                img.colorspace_settings.name = 'Non-Color'
                img['tsg_elevation_source'] = True
            from . import extent
            mod = modifier(context.active_object)
            extent.fit_raster(mod)
            set_input(mod, 'Heightmap Image', img)
            context.active_object.update_tag()
            self.report({'INFO'}, f'Heightmap loaded: {img.name}')
            return {'FINISHED'}
        except (OSError, RuntimeError, ValueError, TypeError) as exc:
            if created and not created.users:
                bpy.data.images.remove(created)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

CLASSES=(TSG_OT_load_heightmap,TSG_OT_generate,TSG_OT_style,TSG_OT_preset,TSG_OT_reset,TSG_OT_random_seed,TSG_OT_upgrade,TSG_OT_prepare_shore,
         TSG_OT_setup_surface_slot,TSG_OT_bake_copy,mesh_detail.TSG_OT_convert_mesh,mesh_detail.TSG_OT_return_generator,TSG_OT_apply_layers,TSG_OT_restore_surface,
         TSG_OT_adaptive_displacement,TSG_OT_apply_outcrop,TSG_OT_outcrop_shape,pbr_maps.TSG_OT_import_pbr)
```

## outcrop.py

```python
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
```

## paint_masks.py

```python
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
```

## paint_tools.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Author masks with Blender's weight brushes on a persistent, UV-stable guide."""
import bpy
import numpy as np
from bpy.props import EnumProperty
from . import nodes_builder, operators, paint_masks, road_tools, performance


def guide_of(terrain):
    mod = operators.modifier(terrain)
    if mod is None:
        return None
    identifier = nodes_builder.input_ids(mod.node_group).get('Paint Guide')
    return getattr(mod.properties.inputs, identifier).value if identifier else None


def owner(context):
    guide = context.active_object
    if not guide or not guide.get('tsg_weight_guide'):
        return None
    return next((obj for obj in context.view_layer.objects if guide_of(obj) == guide), None)


def terrain_heights(context, terrain):
    """Evaluate only the generator at the current frame, before adaptive subdivision or scatter."""
    deps = context.evaluated_depsgraph_get()
    evaluated = terrain.evaluated_get(deps)
    original = operators.modifier(evaluated)
    mesh = bpy.data.meshes.new('TSG sampling base')
    probe = bpy.data.objects.new('TSG sampling surface', mesh)
    try:
        probe.matrix_world = evaluated.matrix_world.copy()
        mod = probe.modifiers.new('Sample terrain', 'NODES')
        mod.node_group = original.node_group.original
        ids = nodes_builder.input_ids(mod.node_group)
        for name, identifier in ids.items():
            value = getattr(original.properties.inputs, identifier).value
            if isinstance(value, bpy.types.ID):
                value = value.original
            if name in (performance.VIEW, performance.EDIT):
                value = 100
            elif name in ('Show Water', 'Adaptive Terrain Topology'):
                value = False
            elif name == 'Paint Guide':
                value = None
            getattr(mod.properties.inputs, identifier).value = value
        nx, ny = [int(operators.socket(mod, 'Vertices ' + a).value) for a in 'XY']
        size = [operators.socket(mod, 'Size ' + a).value for a in 'XY']
        context.scene.collection.objects.link(probe)
        deps = context.evaluated_depsgraph_get()
        data = probe.evaluated_get(deps).data
        height = data.attributes.get('tsg_height')
        if height is None or len(height.data) != nx * ny:
            raise ValueError('Could not read the regular terrain surface for painting')
        z = np.empty(nx * ny, dtype=np.float32)
        height.data.foreach_get('value', z)
        return z.reshape(nx, ny), size
    finally:
        bpy.data.objects.remove(probe, do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def guide_coordinates(z, size, nx, ny):
    u, v = np.meshgrid(np.linspace(0., 1., nx), np.linspace(0., 1., ny), indexing='ij')
    x, y = u * (z.shape[0] - 1), v * (z.shape[1] - 1)
    i, j = np.minimum(x.astype(int), z.shape[0]-2), np.minimum(y.astype(int), z.shape[1]-2)
    fx, fy = x-i, y-j
    low = z[i,j] * (1.-fy) + z[i,j+1] * fy
    high = z[i+1,j] * (1.-fy) + z[i+1,j+1] * fy
    coordinates = np.stack(((u-.5)*size[0], (v-.5)*size[1], low*(1.-fx)+high*fx), axis=-1)
    return coordinates.reshape(-1,3).astype('f'), np.stack((u, v), axis=-1).reshape(-1,2).astype('f')


def make_guide(context, terrain, z, size):
    resolution = terrain.tsg_landscape.paint_resolution
    nx, ny = [max(3, 1 + round((resolution-1)*s/max(size))) for s in size]
    coords, uv = guide_coordinates(z, size, nx, ny)
    ids = np.arange(nx*ny).reshape(nx,ny)
    faces = np.stack((ids[:-1,:-1], ids[1:,:-1], ids[1:,1:], ids[:-1,1:]), axis=-1).reshape(-1,4)
    mesh = bpy.data.meshes.new(terrain.name + ' • paint weights')
    guide = None
    try:
        mesh.from_pydata(coords.tolist(), [], faces.tolist())
        mesh.update()
        layout = mesh.uv_layers.new(name=paint_masks.UV_NAME)
        layout.uv.foreach_set('vector', uv[faces.ravel()].ravel())
        mesh['tsg_grid'] = (nx, ny)
        guide = bpy.data.objects.new(terrain.name + ' • Paint Guide', mesh)
        guide['tsg_weight_guide'] = True
        for key, _ in paint_masks.CHANNELS:
            guide.vertex_groups.new(name=key)
        context.collection.objects.link(guide)
        guide.hide_render = True
        guide.show_in_front = True
        return guide
    except Exception:
        if guide:
            bpy.data.objects.remove(guide, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
        raise


class TSG_OT_paint_weights(bpy.types.Operator):
    bl_idname = 'object.tsg_paint_weights'
    bl_label = 'Edit Painted Mask'
    bl_options = {'REGISTER', 'UNDO'}
    channel: EnumProperty(items=[(k, title, '') for k, title in paint_masks.CHANNELS])

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and operators.has_paint(context.active_object)

    def execute(self, context):
        terrain = context.active_object
        mod = operators.modifier(terrain)
        previous = guide_of(terrain)
        guide = None
        created = False
        try:
            z, size = terrain_heights(context, terrain)
            if previous is None:
                guide = make_guide(context, terrain, z, size)
                created = True
            else:
                if not previous.get('tsg_weight_guide') or previous.type != 'MESH':
                    raise ValueError('The assigned Paint Guide was not created by this terrain tool')
                nx, ny = previous.data.get('tsg_grid', (0,0))
                if len(previous.data.vertices) != nx*ny or not previous.data.uv_layers.get(paint_masks.UV_NAME):
                    raise ValueError('The paint guide topology or its UV map has been edited')
                guide = previous
                # A duplicated terrain initially references the same guide. Fork it on edit.
                if any(guide_of(obj) == previous for obj in bpy.data.objects if obj != terrain):
                    guide = previous.copy()
                    guide.data = previous.data.copy()
                    context.collection.objects.link(guide)
                    created = True
                coords, _ = guide_coordinates(z, size, nx, ny)
                guide.data.vertices.foreach_set('co', coords.ravel())
                guide.data.update()
            guide.matrix_world = terrain.matrix_world.copy()
            operators.set_input(mod, 'Paint Guide', guide)
            terrain.update_tag()
            if context.area and context.area.type == 'VIEW_3D' and context.space_data.local_view:
                guide.local_view_set(context.space_data, True)
            guide.hide_set(False)
            group = guide.vertex_groups.get(self.channel) or guide.vertex_groups.new(name=self.channel)
            guide.vertex_groups.active_index = group.index
            road_tools.activate(context, guide)
            if bpy.ops.object.mode_set(mode='WEIGHT_PAINT') != {'FINISHED'}:
                raise RuntimeError('Blender could not enter Weight Paint mode')
            return {'FINISHED'}
        except Exception as exc:
            if context.mode == 'PAINT_WEIGHT':
                bpy.ops.object.mode_set(mode='OBJECT')
            operators.set_input(mod, 'Paint Guide', previous)
            if guide:
                if created:
                    mesh = guide.data
                    bpy.data.objects.remove(guide, do_unlink=True)
                    if not mesh.users:
                        bpy.data.meshes.remove(mesh)
                else:
                    guide.hide_set(True)
            road_tools.activate(context, terrain)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TSG_OT_finish_paint(bpy.types.Operator):
    bl_idname = 'object.tsg_finish_paint'
    bl_label = 'Back to Terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return owner(context) is not None and context.mode in {'OBJECT', 'PAINT_WEIGHT'}

    def execute(self, context):
        terrain, guide = owner(context), context.active_object
        try:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            guide.hide_set(True)
            road_tools.activate(context, terrain)
            terrain.update_tag()
            return {'FINISHED'}
        except RuntimeError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


CLASSES = (TSG_OT_paint_weights, TSG_OT_finish_paint)
```

## pbr_maps.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a layer source from a local set of tileable PBR images."""
import os
import re
from pathlib import Path

import bpy
from bpy.props import CollectionProperty, EnumProperty, FloatProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from . import layer_materials


def identify(path: Path) -> str:
    tokens = set(re.findall(r'[a-z]+', path.stem.lower()))
    if tokens & {'dx', 'directx', 'arm', 'orm', 'rma', 'preview', 'thumb', 'ao', 'metallicroughness'}:
        return ''
    if tokens & {'normal', 'normalgl', 'norgl', 'nor', 'nrm', 'norm'}:
        return 'normal'
    if tokens & {'roughness', 'rough', 'rgh'}:
        return 'rough'
    if tokens & {'height', 'disp', 'displacement', 'displ', 'bump'}:
        return 'height'
    if tokens & {'basecolor', 'albedo', 'diffuse', 'diff', 'color', 'colour', 'col'}:
        return 'color'
    return ''


def read_maps(paths: list[Path]) -> dict[str, Path]:
    maps = {}
    for path in paths:
        kind = identify(path)
        if not kind:
            continue
        if kind in maps:
            raise ValueError(f'Two {kind} maps selected. Choose one set and one resolution.')
        maps[kind] = path
    if 'color' not in maps:
        raise ValueError('Select a BaseColor, Diffuse or Albedo file (and optional Roughness, NormalGL, Height)')
    return maps


def load_image(path: Path, colorspace: str, created: list) -> bpy.types.Image:
    # A single file may already serve a different role elsewhere in the user's scene.
    target = os.path.normcase(os.path.realpath(path))
    for img in bpy.data.images:
        if img.source == 'FILE' and img.colorspace_settings.name == colorspace:
            existing = bpy.path.abspath(img.filepath, library=img.library)
            if os.path.normcase(os.path.realpath(existing)) == target:
                return img
    img = bpy.data.images.load(str(path), check_existing=False)
    created.append(img)
    img.colorspace_settings.name = colorspace
    return img


def make_material(paths, projection: str, size: float, dimensions: tuple[float, float], title: str):
    maps = read_maps(paths)
    if projection == 'AUTO':
        projection = 'UV' if 'normal' in maps and 'height' not in maps else 'BOX'
    if projection == 'BOX' and 'normal' in maps and 'height' not in maps:
        raise ValueError('Use UV for a tangent normal, or supply a Height map for box-projected relief')
    mat = bpy.data.materials.new('TSG PBR • ' + title)
    images = []
    try:
        tree = mat.node_tree
        shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
        shader.location = (500, 140)
        tree.get_output_node('ALL').location = (850, 140)
        uv = projection == 'UV'
        coords = tree.nodes.new('ShaderNodeTexCoord')
        coords.location = (-850, 260)
        scale = tree.nodes.new('ShaderNodeVectorMath')
        scale.operation = 'MULTIPLY'
        scale.location = (-640, 260)
        scale.label = f'Tile size {size:g} m'
        scale.inputs[1].default_value = (dimensions[0]/size, dimensions[1]/size, 1.) if uv else (1./size,)*3
        tree.links.new(coords.outputs['UV' if uv else 'Object'], scale.inputs[0])
        outputs = {}
        for i, (kind, path) in enumerate(maps.items()):
            if kind == 'normal' and not uv:
                continue
            tex = tree.nodes.new('ShaderNodeTexImage')
            tex.image = load_image(path, 'sRGB' if kind == 'color' else 'Non-Color', images)
            tex.projection = 'FLAT' if uv else 'BOX'
            tex.projection_blend = .22
            if kind == 'height':
                tex.interpolation = 'Cubic'
            tex.label, tex.location = kind.title(), (-370, 360 - i * 335)
            tree.links.new(scale.outputs['Vector'], tex.inputs['Vector'])
            outputs[kind] = tex.outputs['Color']
        tree.links.new(outputs['color'], shader.inputs['Base Color'])
        shader.inputs['Roughness'].default_value = .76
        if 'rough' in outputs:
            tree.links.new(outputs['rough'], shader.inputs['Roughness'])
        normal = None
        if 'normal' in outputs:
            n = tree.nodes.new('ShaderNodeNormalMap')
            n.location = (-80, -410)
            n.uv_map = 'UVMap'
            tree.links.new(outputs['normal'], n.inputs['Color'])
            normal = n.outputs['Normal']
        if 'height' in outputs:
            disp = tree.nodes.new('ShaderNodeDisplacement')
            disp.location = (170, -260)
            disp.inputs['Scale'].default_value = .025 * size
            disp.inputs['Midlevel'].default_value = .5
            tree.links.new(outputs['height'], disp.inputs['Height'])
            tree.links.new(disp.outputs['Displacement'], tree.get_output_node('ALL').inputs['Displacement'])
        if normal is not None:
            tree.links.new(normal, shader.inputs['Normal'])
        return mat, projection
    except Exception:
        bpy.data.materials.remove(mat)
        for img in images:
            if not img.users:
                bpy.data.images.remove(img)
        raise


PBR_LAYERS = (*layer_materials.LAYERS, ('lowground', 'LowGround'))


class TSG_OT_import_pbr(bpy.types.Operator, ImportHelper):
    bl_idname = 'object.tsg_import_layer_maps'
    bl_label = 'Import PBR Maps'
    bl_description = 'Select the albedo and companion maps for this layer'
    bl_options = {'REGISTER', 'UNDO'}
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={'HIDDEN', 'SKIP_SAVE'})
    directory: StringProperty(subtype='DIR_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.exr;*.tga;*.bmp;*.webp', options={'HIDDEN'})
    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    layer: EnumProperty(items=[(key, title, '') for key, title in PBR_LAYERS])
    projection: EnumProperty(name='Projection', default='AUTO', items=[
        ('AUTO', 'Automatic', 'Box projection with height, UV projection for tangent normals without height'),
        ('BOX', 'Box / height', 'Object-space color and height across cliffs, with blended projections'),
        ('UV', 'UV / Normal GL', 'Use UVMap, including tangent-space OpenGL normals')])
    tile_size: FloatProperty(name='Tile size (m)', default=2., min=.001, max=10000.)

    @classmethod
    def poll(cls, context):
        from .operators import has_landscape
        return has_landscape(context.active_object)

    def execute(self, context):
        from .operators import modifier, socket
        try:
            obj = context.active_object
            mod = modifier(obj)
            paths = [Path(self.directory) / item.name for item in self.files] or [Path(self.filepath)]
            dims = tuple(socket(mod, n).value for n in ('Size X', 'Size Y'))
            target = obj.tsg_landscape
            key = self.layer
            if key == 'lowground' and not self.target_uid:
                raise ValueError('Select a LowGround layer.')
            if self.target_uid:
                stack = getattr(target, key + '_stack', None)
                if stack is None:
                    raise ValueError('Choose a regional material layer')
                target = next((item for item in stack.layers if item.uid == self.target_uid), None)
                if target is None:
                    raise ValueError('Material layer no longer exists')
                key = 'material'
            mat, mode = make_material(paths, self.projection, self.tile_size, dims, dict(PBR_LAYERS)[self.layer])
            setattr(target, key, mat)
            action = 'Apply Rock Materials' if self.layer.startswith('outcrop') else 'Apply Materials'
            message = f'{mat.name} ({mode})'
            self.report({'INFO'}, message if self.target_uid else f'{message}. Press {action}.')
            return {'FINISHED'}
        except (OSError, ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
```

## performance.py

```python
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
```

## presets.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Style recipes and starting grids for the Styles & Presets menu."""
from math import radians
from . import dune_field

STYLES = [('REALISTIC', 'Realistic', 'Mountains, valleys and elevation bands'),
          ('DESERT', 'Desert', 'Dunes and mesas'),
          ('SCIFI', 'Sci-fi', 'Terraces, craters and luminous lines')]
PRESETS = [('MOUNTAINS', 'Mountains', ''), ('HILLS', 'Hills', ''),
           ('ISLANDS', 'Islands', ''), ('MESAS', 'Mesas', ''),
           ('ALPINE_SCREE', 'Alpine Scree', 'Broken alpine ridges and talus fans'),
           ('OCHRE_BADLANDS', 'Ochre Badlands', 'Weathered ochre terraces and pale deposits'),
           ('BASALT_COAST', 'Basalt Coast', 'Dark stepped sea cliffs and shingle banks'),
           (dune_field.PRESET, 'Dune Field', 'Wind-shaped sand dunes with editable crests and ripples')]
PRESET_LABELS = {key: label for key, label, _ in PRESETS}
STYLE_INDEX = {'REALISTIC': 0, 'DESERT': 1, 'SCIFI': 2}
DEFAULT = {'REALISTIC': 'MOUNTAINS', 'DESERT': 'DUNES', 'SCIFI': 'PLATEAUS'}
DEFAULT_SIZE = 40.
DEFAULT_VERTICES = 240
# Side length in metres and vertex count per axis. Dune Field uses the current grid.
DEFAULT_GRID = (DEFAULT_SIZE, DEFAULT_VERTICES)
PRESET_GRIDS = {
    'MOUNTAINS': DEFAULT_GRID, 'HILLS': DEFAULT_GRID, 'ISLANDS': DEFAULT_GRID, 'MESAS': DEFAULT_GRID,
    'ALPINE_SCREE': (90., 540), 'BASALT_COAST': (90., 540), 'OCHRE_BADLANDS': (60., 62),
}
MOUNTAINS = {'Scale': .021, 'Height': 15.49, 'Detail': 5., 'Ridges': .65, 'Island': .19,
             'Erosion Detail': .24, 'Terraces': 0., 'Style Intensity': .65}
RECIPES = {
    dune_field.PRESET: ('DESERT', {**dune_field.DEFAULTS, 'Seed': 0., 'Scale': .12,
        'Island': 0., 'Smooth': 0., 'Erosion Detail': 0., 'Clamp Min': -1000., 'Clamp Max': 1000.}),
    'MOUNTAINS': ('REALISTIC', MOUNTAINS),
    'HILLS': ('REALISTIC', {'Height': 6.5, 'Scale': .05, 'Detail': 2.57, 'Roughness': .86,
        'Lacunarity': 1.52, 'Warp': .08, 'Ridges': 0., 'Island': 0., 'Erosion Detail': .08,
        'Style Intensity': .3}),
    'ISLANDS': ('REALISTIC', {'Height': 12.95, 'Scale': .03, 'Detail': 5.9, 'Roughness': .63,
        'Lacunarity': 1.73, 'Warp': 0., 'Ridges': .4, 'Island': 1., 'Coast Irregularity': .64,
        'Terrace Step': 0., 'Erosion Detail': .18, 'Smooth': .98, 'Style Intensity': .55,
        'Show Water': True, 'Water Level': .18}),
    'DUNES': ('DESERT', {'Scale': .075, 'Height': 3.8, 'Detail': 2., 'Ridges': .0, 'Island': 0., 'Erosion Detail': .02, 'Terraces': 0., 'Style Intensity': .04, 'Warp': .7, 'Dune Realism': 1., 'Dune Bend': 1.8, 'Dune Asymmetry': .64, 'Dune Sharpness': 1.1}),
    'MESAS': ('DESERT', {'Height': 7.31, 'Scale': .035, 'Detail': 3., 'Lacunarity': 1.91,
        'Warp': 18.34, 'Ridges': .25, 'Island': 0., 'Coast Irregularity': .29, 'Terraces': .23,
        'Terrace Step': .49, 'Erosion Detail': 2., 'Smooth': 1., 'Style Intensity': .95}),
    'PLATEAUS': ('SCIFI', {'Scale': .12, 'Height': 5., 'Detail': 2., 'Ridges': .2, 'Island': 0., 'Erosion Detail': .05, 'Terraces': .8, 'Style Intensity': .25}),
    'CRATERS': ('SCIFI', {'Scale': .11, 'Height': 6., 'Detail': 2., 'Ridges': .1, 'Island': 0., 'Erosion Detail': .05, 'Terraces': .5, 'Style Intensity': 1.}),
    'ALPINE_SCREE': ('REALISTIC', {'Height': 37.22, 'Offset': -7.19, 'Seed': 3.15, 'Scale': .008,
        'Detail': 15., 'Roughness': .45, 'Lacunarity': 2.08, 'Warp': 11.33, 'Ridges': 1.,
        'Island': .18, 'Erosion Detail': 2., 'Smooth': 0.,
        'Thermal Steps': 14, 'Talus Angle': radians(30), 'Transport Rate': .86}),
    'OCHRE_BADLANDS': ('DESERT', {'Height': 18.38, 'Offset': 4.13, 'Seed': 34., 'Scale': .008,
        'Detail': 13.52, 'Roughness': .58, 'Lacunarity': 1.73, 'Warp': 0., 'Ridges': 1.,
        'Island': .08, 'Terraces': .57, 'Terrace Step': .65, 'Style Intensity': .96,
        'Thermal Steps': 9, 'Talus Angle': radians(24), 'Transport Rate': .75}),
    'BASALT_COAST': ('REALISTIC', {'Height': 31.11, 'Seed': 18.66, 'Scale': .01, 'Detail': 4.3,
        'Roughness': 1., 'Lacunarity': 2.08, 'Ridges': .71, 'Island': .87,
        'Coast Irregularity': .8, 'Terrace Step': .84,
        'Thermal Steps': 11, 'Talus Angle': radians(35), 'Transport Rate': .78,
        'Show Water': True, 'Water Level': 1.25}),
}
COMMON = {'Detail': 4., 'Roughness': .52, 'Lacunarity': 2., 'Seed': 1., 'Offset': 0.,
          'Erosion Detail': .24, 'Terraces': 0., 'Ridges': .65, 'Style Intensity': .65,
          'Thermal Steps': 0, 'Talus Angle': radians(32), 'Transport Rate': .8,
          'Terrace Step': 1., 'Clamp Min': -12., 'Clamp Max': 15., 'Smooth': .2,
          'Warp': 1.5, 'Wind Direction': 0., 'Coast Irregularity': .35, 'Show Water': False, 'Water Level': 0., 'Grass Shore Fade': .3,
          'Stone Band Width': 2., 'Stone Band Fade': .6, 'Dune Realism': 0., 'Dune Bend': 1.8, 'Dune Asymmetry': .64, 'Dune Sharpness': 1.1}

# These are local-height ranges for the initial color palette, not geometry limits.
BAND_RANGES = {dune_field.PRESET: (-5., 5.),
               'MOUNTAINS': (0., 4.6), 'HILLS': (-.6, 1.1), 'ISLANDS': (-.2, 1.5),
               'DUNES': (-2.5, 3.), 'MESAS': (-3., 3.5),
               'PLATEAUS': (-1.8, 1.4), 'CRATERS': (-3., 3.5),
               'ALPINE_SCREE': (.8, 6.5), 'OCHRE_BADLANDS': (-3., 4.),
               'BASALT_COAST': (.6, 3.8)}
```

## preview.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Interactive viewport quality. Never change base vertex counts or render settings."""
from contextlib import contextmanager
from time import monotonic

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import operators as ops, performance as grid

# Store plain numbers, never RNA pointers that may become stale after undo.
_pending = {}
_last = None
_busy = False


def supported(mod):
    return bool(mod and mod.node_group.get('tsg_performance') == 1)


def _set(obj, mod, key, value):
    port = ops.socket(mod, key)
    if port.value != value:
        port.value = value
        obj.update_tag()


def finish(obj):
    _pending.pop(obj.session_uid, None)
    mod = ops.modifier(obj)
    if supported(mod) and obj.is_editable:
        _set(obj, mod, grid.EDIT, 100)


def _restore():
    if _busy or bpy.app.is_job_running('RENDER'):
        return .1
    now = monotonic()
    expired = {uid for uid, deadline in _pending.items() if deadline <= now}
    if expired:
        for uid in expired:
            del _pending[uid]
        for obj in bpy.data.objects:
            if obj.session_uid in expired:
                finish(obj)
    return max(.02, min(_pending.values()) - now) if _pending else None


def _interactive():
    screen = bpy.context.screen
    return (not bpy.app.background and screen and not screen.is_animation_playing
            and not bpy.app.is_job_running('RENDER'))


def touch(obj):
    if _busy or not _interactive() or not obj.is_editable or obj.mode != 'OBJECT':
        return
    settings = obj.tsg_performance
    mod = ops.modifier(obj)
    if settings.auto and supported(mod):
        _set(obj, mod, grid.EDIT, settings.edit_percent)
        _pending[obj.session_uid] = monotonic() + settings.delay
        if not bpy.app.timers.is_registered(_restore):
            bpy.app.timers.register(_restore, first_interval=settings.delay)


@persistent
def _watch(scene, depsgraph):
    # The panel exposes native modifier sockets. Inspect only the active
    # terrain before evaluation, ignoring unrelated scene and camera edits.
    global _last
    if _busy or not _interactive() or (depsgraph and depsgraph.mode != 'VIEWPORT'):
        return
    obj = bpy.context.active_object
    mod = ops.modifier(obj)
    if not supported(mod) or not obj.tsg_performance.auto or obj.mode != 'OBJECT':
        _last = None
        return
    values = mod.properties.inputs
    signature = tuple(getattr(values, port.identifier).value for port in mod.node_group.interface.items_tree
                      if port.item_type == 'SOCKET' and port.in_out == 'INPUT'
                      and port.name not in (grid.VIEW, grid.RENDER, grid.EDIT)
                      and port.socket_type in {'NodeSocketInt', 'NodeSocketFloat'})
    identity = (obj.session_uid, mod.node_group.session_uid)
    previous = _last
    _last = identity, signature
    if previous and previous[0] == identity and previous[1] != signature:
        touch(obj)
    elif obj.session_uid not in _pending and ops.socket(mod, grid.EDIT).value != 100:
        finish(obj)


@persistent
def reset(*_):
    global _last
    _last = None
    if bpy.app.timers.is_registered(_restore):
        bpy.app.timers.unregister(_restore)
    _pending.clear()
    for obj in bpy.data.objects:
        if supported(ops.modifier(obj)):
            finish(obj)


def register():
    bpy.app.handlers.depsgraph_update_pre.append(_watch)
    for handlers in (bpy.app.handlers.save_pre, bpy.app.handlers.load_post,
                     bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        handlers.append(reset)


def unregister():
    for handlers, callback in ((bpy.app.handlers.depsgraph_update_pre, _watch),
                               (bpy.app.handlers.save_pre, reset),
                               (bpy.app.handlers.load_post, reset),
                               (bpy.app.handlers.undo_post, reset),
                               (bpy.app.handlers.redo_post, reset)):
        if callback in handlers:
            handlers.remove(callback)
    reset()


@contextmanager
def render_grid(obj):
    """Mesh conversion and final height export use a viewport depsgraph."""
    global _busy
    mod = ops.modifier(obj)
    if not supported(mod):
        yield
        return
    old = ops.socket(mod, grid.VIEW).value
    before, _busy = _busy, True
    try:
        finish(obj)
        _set(obj, mod, grid.VIEW, ops.socket(mod, grid.RENDER).value)
        yield
    finally:
        _set(obj, mod, grid.VIEW, old)
        _busy = before


class TSG_PG_performance(bpy.types.PropertyGroup):
    auto: BoolProperty(name='Auto Preview', default=True, options=set(),
                       description='Reduce viewport density while editing terrain and layer controls',
                       update=lambda s, c: finish(s.id_data))
    edit_percent: IntProperty(name='While Editing', subtype='PERCENTAGE', min=10, max=95,
                              default=50, options=set(), description='Percentage of viewport vertices per axis')
    delay: FloatProperty(name='Restore Delay', default=.5, min=.1, max=5.,
                         precision=2, options=set(), description='Seconds of inactivity before restoring viewport resolution')


class TSG_OT_enable_performance(bpy.types.Operator):
    bl_idname = 'object.tsg_enable_performance'
    bl_label = 'Enable Performance Controls'
    bl_description = 'Add viewport and render settings to a private copy of this terrain graph'
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = ops.modifier(obj)
        return bool(mod and obj.is_editable and obj.mode == 'OBJECT'
                    and mod.node_group.get('tsg_version', 0) >= 24 and not supported(mod))

    def execute(self, context):
        mod = ops.modifier(context.active_object)
        copy = mod.node_group.copy()
        try:
            grid.attach(copy)
            mod.node_group = copy
        except Exception as exc:
            if not copy.users:
                bpy.data.node_groups.remove(copy)
            self.report({'ERROR'}, 'Could not add performance controls. ' + str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def counts(mod, percent):
    return tuple(min(grid.LIMIT, max(2, int(ops.socket(mod, 'Vertices ' + axis).value
                                         * percent / 100 + .5))) for axis in 'XY')


def draw(body, obj, mod):
    if not supported(mod):
        if mod.node_group.get('tsg_version', 0) >= 24:
            body.operator('object.tsg_enable_performance', icon='GEOMETRY_NODES')
        else:
            body.label(text='Upgrade Terrain first.', icon='INFO')
        return
    s = obj.tsg_performance
    for name in (grid.VIEW, grid.RENDER):
        port = ops.socket(mod, name)
        body.prop(port, 'value', text=name, slider=True)
        pct = port.value
        if name == grid.VIEW:
            pct *= ops.socket(mod, grid.EDIT).value / 100
        x, y = counts(mod, pct)
        body.label(text=f'{x:,} × {y:,}  •  {x*y:,} base vertices')
    body.prop(s, 'auto')
    if s.auto:
        body.prop(s, 'edit_percent', slider=True)
        body.prop(s, 'delay', text='Restore Delay (s)')
    body.label(text='Mesh and height exports use Render.', icon='INFO')
```

## relief_nodes.py

```python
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
```

## road_tools.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Author a centreline using Blender's native curve Draw tool and edit handles."""
import bpy
from bpy.props import EnumProperty
from . import layer_materials, operators


def curve_owner(context):
    curve = context.active_object
    if not curve or curve.type != 'CURVE':
        return None
    def uses_curve(obj):
        mod = operators.modifier(obj)
        if not mod:
            return False
        ids = operators.nodes_builder.input_ids(mod.node_group)
        return curve in (obj.tsg_heightmap.guide, obj.tsg_heightmap.ridge_guide) or any(name in ids and operators.socket(mod, name).value == curve
                   for name in ('Road Curve', 'Outcrop Curve'))
    last = context.scene.tsg_road_edit_terrain
    if last and context.view_layer.objects.get(last.name) and uses_curve(last):
        return last
    return next((obj for obj in context.view_layer.objects if uses_curve(obj)), None)


def activate(context, obj: bpy.types.Object) -> None:
    for selected in context.selected_objects:
        selected.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj


def curve_tool_property():
    return EnumProperty(name='Tool', items=(
        ('DRAW', 'Draw', 'Trace a freehand Bézier spline on the visible surface'),
        ('PEN', 'Curve Pen', 'Place or edit curve points and drag their handles')), default='DRAW')


class _DrawCentreline:
    @classmethod
    def poll(cls, context):
        if cls.curve_input == 'Valley':
            return bool(context.mode == 'OBJECT' and operators.has_thermal(context.active_object)
                        and context.area and context.area.type == 'VIEW_3D')
        supported = operators.has_outcrop_curve if cls.curve_input == 'Outcrop Curve' else operators.has_roads
        return bool(context.mode == 'OBJECT' and supported(context.active_object)
                    and context.area and context.area.type == 'VIEW_3D')

    def execute(self, context):
        terrain = context.active_object
        mod = operators.modifier(terrain)
        is_rock = self.curve_input == 'Outcrop Curve'
        is_valley = self.curve_input == 'Valley'
        guide_key = 'ridge_guide' if terrain.tsg_heightmap.terrain_type == 'ALPINE' else 'guide'
        def assign_curve(value):
            if is_valley:
                setattr(terrain.tsg_heightmap, guide_key, value)
            else:
                operators.set_input(mod, self.curve_input, value)
        curve = getattr(terrain.tsg_heightmap, guide_key) if is_valley else operators.socket(mod, self.curve_input).value
        if curve and (curve.type != 'CURVE' or not curve.is_editable or not curve.data.is_editable
                      or not curve.visible_get(view_layer=context.view_layer) or curve.hide_select):
            self.report({'ERROR'}, 'Choose a visible, selectable, editable Curve as the centreline')
            return {'CANCELLED'}
        created = curve is None
        prepared = None
        try:
            if is_rock and not layer_materials.rotation_node(terrain.active_material, 'outcrop'):
                prepared = operators.prepare_outcrop_material(context, terrain)
            if created:
                data = bpy.data.curves.new(terrain.name + (' Alpine Ridge' if is_valley and guide_key == 'ridge_guide' else ' Valley' if is_valley else ' Rock Ridge' if is_rock else ' Road'), 'CURVE')
                data.dimensions = '3D'
                data.resolution_u = 16
                curve = bpy.data.objects.new(data.name, data)
                context.collection.objects.link(curve)
                if is_rock or is_valley:
                    curve.parent = terrain
                else:
                    curve.matrix_world = terrain.matrix_world.copy()
                assign_curve(curve)
                terrain.update_tag()
            activate(context, curve)
            bpy.ops.object.mode_set(mode='EDIT')
            region = next(r for r in context.area.regions if r.type == 'WINDOW')
            name = 'builtin.draw' if self.tool == 'DRAW' else 'builtin.pen'
            with context.temp_override(region=region):
                if bpy.ops.wm.tool_set_by_id(name=name, space_type='VIEW_3D') != {'FINISHED'}:
                    raise RuntimeError('Could not activate the curve tool')
            if self.tool == 'DRAW':
                paint = context.tool_settings.curve_paint_settings
                paint.curve_type = 'BEZIER'
                paint.depth_mode = 'SURFACE'
            if is_rock:
                if prepared:
                    operators.assign_outcrop_material(terrain, prepared[0], prepared[1])
                operators.set_input(mod, 'Outcrop Use Curve', True)
                operators.set_input(mod, 'Show Outcrop', True)
                terrain.update_tag(refresh={'OBJECT','DATA'})
            context.scene.tsg_road_edit_terrain = terrain
            message = 'Drag on the terrain to draw' if self.tool == 'DRAW' else 'Place curve points in top view'
            notices = prepared[2] if prepared else set()
            self.report({'WARNING'} if notices else {'INFO'}, '. '.join(sorted(notices) + [message + '. Use Back to Terrain when finished']))
            return {'FINISHED'}
        except Exception as exc:
            if context.mode == 'EDIT_CURVE':
                bpy.ops.object.mode_set(mode='OBJECT')
            activate(context, terrain)
            if created and curve:
                assign_curve(None)
                bpy.data.objects.remove(curve, do_unlink=True)
                if data.users == 0:
                    bpy.data.curves.remove(data)
            if prepared and not prepared[1].users:
                layer_materials.discard_composite(prepared[1])
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TSG_OT_draw_valley(_DrawCentreline, bpy.types.Operator):
    bl_idname = 'object.tsg_draw_valley'
    bl_label = 'Draw Valley'
    bl_options = {'REGISTER', 'UNDO'}
    curve_input = 'Valley'
    tool: curve_tool_property()


class TSG_OT_draw_road(_DrawCentreline, bpy.types.Operator):
    bl_idname = 'object.tsg_draw_road'
    bl_label = 'Draw Road'
    bl_description = 'Draw or edit the road centreline on this terrain'
    bl_options = {'REGISTER', 'UNDO'}
    curve_input = 'Road Curve'
    tool: curve_tool_property()


class TSG_OT_draw_outcrop(_DrawCentreline, bpy.types.Operator):
    bl_idname = 'object.tsg_draw_outcrop'
    bl_label = 'Draw Rock Ridge'
    bl_description = 'Draw the centreline of the rock formation on this terrain'
    bl_options = {'REGISTER', 'UNDO'}
    curve_input = 'Outcrop Curve'
    tool: curve_tool_property()


class TSG_OT_finish_road(bpy.types.Operator):
    bl_idname = 'object.tsg_finish_road'
    bl_label = 'Back to Terrain'
    bl_description = 'Finish editing this path and select its terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode in {'OBJECT', 'EDIT_CURVE'} and curve_owner(context) is not None

    def execute(self, context):
        terrain = curve_owner(context)
        if context.mode == 'EDIT_CURVE':
            bpy.ops.object.mode_set(mode='OBJECT')
        if context.active_object in (terrain.tsg_heightmap.guide, terrain.tsg_heightmap.ridge_guide) and terrain.tsg_heightmap.terrain_type in {'VALLEY', 'ALPINE'}:
            from . import heightmaps
            heightmaps.refresh(terrain.tsg_heightmap, context)
        activate(context, terrain)
        context.scene.tsg_road_edit_terrain = None
        terrain.update_tag()
        return {'FINISHED'}


CLASSES = (TSG_OT_draw_valley, TSG_OT_draw_road, TSG_OT_draw_outcrop, TSG_OT_finish_road)
```

## template.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Load a private generator per terrain, with a source fallback."""
from hashlib import sha256
from pathlib import Path
import bpy
from . import nodes_builder, performance

FILE = Path(__file__).with_name('terrain.blend')
GROUP = 'TSG Terrain'


def signature():
    # Keep the shipped template in sync with all generator construction code.
    digest = sha256()
    for module in ('nodes_builder', 'adaptive_topology', 'curve_fields', 'dune_field', 'extent',
                   'landscape_masks', 'outcrop', 'paint_masks', 'performance',
                   'presets', 'terrain_processes', 'vegetation_edges', 'wet_shoreline'):
        digest.update(FILE.with_name(module + '.py').read_text(encoding='utf-8').encode())
    return digest.hexdigest()


def build():
    tree = nodes_builder.create_group()
    performance.attach(tree)
    tree['tsg_template'] = signature()
    return tree


def load():
    with bpy.data.libraries.load(str(FILE), link=False) as (source, target):
        if GROUP not in source.node_groups:
            raise ValueError('Missing terrain template')
        target.node_groups = [GROUP]
    tree = target.node_groups[0]
    if not tree or tree.get('tsg_template') != signature() or not tree.get('tsg_performance'):
        if tree and not tree.users:
            bpy.data.node_groups.remove(tree)
        raise ValueError('Outdated terrain template')
    return tree


def create():
    try:
        return load()
    except (OSError, RuntimeError, ValueError) as exc:
        print('Terrain Styles: building the generator from source.', exc)
        return build()
```

## terrain_layers.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Editable terrain layers. Only changes to the list rewire the generator."""
from math import radians
from uuid import uuid4
import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       IntProperty, PointerProperty, StringProperty)
from . import operators, relief_nodes as core, vegetation, extent

KEY = 'tsg_relief_uid'
SCATTER_KEY = 'tsg_relief_scatter'
SCATTER_PREFIX = 'GeoScatter_Layer_'
MODE_KEYS = tuple(dict.fromkeys(key for keys in core.MODES.values() for key in keys))


def _private_tree(obj):
    mod = operators.modifier(obj)
    if not mod:
        raise ValueError('Select a terrain generator.')
    tree = mod.node_group
    # Shift+D shares the modifier tree until the first independent edit.
    if tree.users > 1 or tree.library:
        mod.node_group = tree.copy()
    return mod.node_group


def _enabled(stack, layer):
    return layer.uid == stack.solo if stack.solo else layer.enabled


def _write(node, layer, stack):
    # The interface keeps the same geometry and control socket identifiers
    # across variants, including groups saved by 2.32.1 and 2.32.2.
    template = core.build(layer, node.node_tree)
    if node.node_tree != template:
        node.node_tree = template
        for port in list(node.inputs)[1:]:
            port.hide = True
    node.label = layer.name
    node.inputs['Enabled'].default_value = _enabled(stack, layer)
    for key in core.INPUTS:
        value = getattr(layer, key)
        if key in core.ENUMS:
            value = next(i for i, item in enumerate(core.ENUMS[key]) if item[0] == value)
        node.inputs[key].default_value = value
    for key in core.STACK_INPUTS:
        node.inputs[key].default_value = getattr(stack, key)
    if layer.source in core.MODES and layer.use_warp:
        for axis in ('x', 'y'):
            sub = getattr(layer, 'warp_' + axis)
            for key in core.SUB_INPUTS:
                node.inputs[axis + '_' + key].default_value = getattr(sub, key)
    node.inputs['Mask Attribute'].default_value = core.MASK_PREFIX + layer.uid


def _update(layer, context):
    obj = layer.id_data
    if not obj or not obj.is_editable or not operators.modifier(obj):
        return
    if isinstance(layer, TSG_PG_subnoise):
        layer = next((item for item in obj.tsg_relief.layers
                      if item.warp_x == layer or item.warp_y == layer), None)
    if not layer or not layer.uid:
        return
    tree = _private_tree(obj)
    node = tree.nodes.get(core.MASK_PREFIX + layer.uid)
    if not node or node.get(KEY) != layer.uid:
        node = next((n for n in tree.nodes if n.get(KEY) == layer.uid), None)
    if node:
        from . import preview
        preview.touch(obj)
        _write(node, layer, obj.tsg_relief)
        if not _enabled(obj.tsg_relief, layer):
            _stop_if_previewed(obj, layer)
        obj.update_tag()


def _float(name, default, low, high, **kw):
    return FloatProperty(name=name, default=default, min=low, max=high,
                         options=set(), update=_update, **kw)


def _toggle(name, default=False):
    return BoolProperty(name=name, default=default, options=set(), update=_update)


def _mode(name, items, default=None):
    return EnumProperty(name=name, items=[(key, label, '') for key, label in items],
                        default=default or items[0][0], options=set(), update=_update)


DIMENSIONS = [('1D', '1D'), ('2D', '2D'), ('3D', '3D'), ('4D', '4D')]


class _TextureSettings:
    scale_x: _float('Scale X', 1., .0001, 1000., soft_max=5.)
    scale_y: _float('Scale Y', 1., .0001, 1000., soft_max=5.)
    roughness: _float('Roughness', .5, 0., 1.)
    fractal: _mode('Fractal', [('FBM', 'fBM'), ('MULTIFRACTAL', 'Multifractal'),
                               ('RIDGED_MULTIFRACTAL', 'Ridged Multifractal'),
                               ('HYBRID_MULTIFRACTAL', 'Hybrid Multifractal'),
                               ('HETERO_TERRAIN', 'Hetero Terrain')])
    normalize: _toggle('Normalize', True)
    lacunarity: _float('Lacunarity', 2., .01, 10.)
    distortion: _float('Distortion', 0., -100., 100., soft_min=-5., soft_max=5.)
    fractal_offset: _float('Offset', 1., -10., 10.)
    gain: _float('Gain', 1., 0., 10.)
    depth: IntProperty(name='Depth', default=2, min=0, max=10, options=set(), update=_update)
    magic_distortion: _float('Distortion', 1., -100., 100., soft_min=-5., soft_max=5.)
    feature: _mode('Feature', [('F1', 'F1'), ('F2', 'F2'), ('SMOOTH_F1', 'Smooth F1'),
                               ('DISTANCE_TO_EDGE', 'Distance to Edge'), ('N_SPHERE_RADIUS', 'N-Sphere Radius')])
    metric: _mode('Distance', [('EUCLIDEAN', 'Euclidean'), ('MANHATTAN', 'Manhattan'),
                               ('CHEBYCHEV', 'Chebychev'), ('MINKOWSKI', 'Minkowski')])
    randomness: _float('Randomness', 1., 0., 1.)
    smoothness: _float('Smoothness', .5, 0., 1.)
    exponent: _float('Exponent', 2., .1, 32.)
    wave_type: _mode('Pattern', [('BANDS', 'Bands'), ('RINGS', 'Rings')])
    direction: _mode('Direction', [('X', 'X'), ('Y', 'Y'), ('DIAGONAL', 'Diagonal')])
    profile: _mode('Profile', [('SIN', 'Sine'), ('SAW', 'Saw'), ('TRI', 'Triangle')])
    detail_scale: _float('Detail Scale', 1., .001, 1000., soft_max=10.)
    phase: _float('Phase Offset', 0., -1000., 1000., subtype='ANGLE')
    rotation: _float('Rotation', 0., radians(-360), radians(360), subtype='ANGLE')
    offset_x: _float('Offset X', 0., -100000., 100000., unit='LENGTH')
    offset_y: _float('Offset Y', 0., -100000., 100000., unit='LENGTH')


class TSG_PG_subnoise(_TextureSettings, bpy.types.PropertyGroup):
    source: EnumProperty(name='Type', items=[v for v in core.SOURCES if v[0] in core.MODES],
                         options=set(), update=_update)
    dimensions: _mode('Dimensions', DIMENSIONS, '2D')
    scale: _float('Scale', 1., .001, 1000., soft_max=10.)
    detail: _float('Detail', 15., 0., 15.)
    seed: IntProperty(name='Seed', default=0, min=0, max=100000, options=set(), update=_update)


class TSG_PG_relief_layer(_TextureSettings, bpy.types.PropertyGroup):
    uid: StringProperty(options={'HIDDEN'})
    scatter_group: StringProperty(options={'HIDDEN'})
    name: StringProperty(name='Name', default='Layer', options=set(), update=_update)
    enabled: _toggle('Enabled', True)
    source: EnumProperty(name='Source', items=core.SOURCES, options=set(), update=_update)
    blend: EnumProperty(name='Blend', items=core.BLENDS, options=set(), update=_update)
    opacity: _float('Opacity', 1., 0., 1., subtype='FACTOR')
    height: _float('Height', 1., -100000., 100000., unit='LENGTH')
    bias: _float('Bias', 0., -100000., 100000., unit='LENGTH')
    scale: _float('Scale', .15, .00001, 1000., soft_max=1., precision=4)
    detail: _float('Detail', 4., 0., 15.)
    dimensions: _mode('Dimensions', DIMENSIONS, '4D')
    seed: IntProperty(name='Seed', default=1, min=0, max=100000, options=set(), update=_update)
    use_warp: _toggle('Domain Warping')
    warp_x: PointerProperty(type=TSG_PG_subnoise)
    warp_y: PointerProperty(type=TSG_PG_subnoise)
    warp_size: _float('Warp Size', 10., .001, 1000., soft_max=25.,
                      description='Domain size in multiples of the shorter terrain side')
    main_scale: _float('Main Scale', 5., .001, 1000., soft_max=20.)
    height_mode: _mode('Height Mode', [('CLASSIC', 'Classic'), ('SCALED', 'Scaled')])
    height_multiplier: _float('Height Multiplier', 5., -1000., 1000., soft_min=-10., soft_max=10.)
    height_offset: _float('Midlevel', 0., -100000., 100000., unit='LENGTH',
                          description='Vertical offset after applying the height multipliers')
    mix_factor: _float('Mix Factor', 1., 0., 1., subtype='FACTOR')
    rounding: _float('Smoothness', .5, .00001, 100000., unit='LENGTH')
    remap: _toggle('Remap Values')
    from_min: _float('From Min', -1., -100000., 100000., unit='LENGTH')
    from_max: _float('From Max', 1., -100000., 100000., unit='LENGTH')
    to_min: _float('To Min', 0., -100000., 100000., unit='LENGTH')
    to_max: _float('To Max', 1., -100000., 100000., unit='LENGTH')
    curve: _toggle('Curve')
    power: _float('Power', 1.5, .1, 4.)
    curve_range: _float('Reference Height', 5., .001, 100000., unit='LENGTH')
    terrace: _toggle('Terracing')
    step_height: _float('Step Height', .5, .0001, 100000., unit='LENGTH')
    step_softness: _float('Softness', .25, .0001, 1., subtype='FACTOR')
    blur: _toggle('Blur')
    iterations: IntProperty(name='Iterations', default=3, min=1, max=100, options=set(), update=_update)
    flatten: _toggle('Flatten Area')
    flat_level: _float('Level', 0., -100000., 100000., unit='LENGTH')
    flat_x: _float('Center X', 0., -100000., 100000., unit='LENGTH')
    flat_y: _float('Center Y', 0., -100000., 100000., unit='LENGTH')
    flat_radius: _float('Radius', 3., 0., 100000., unit='LENGTH')
    flat_fade: _float('Fade', 2., .0001, 100000., unit='LENGTH')
    inflate: _toggle('Inflate / Deflate')
    distance: _float('Distance', .1, -1000., 1000., unit='LENGTH')
    elevation: PointerProperty(name='Heightmap', type=bpy.types.Image, update=_update)
    midlevel: _float('Midlevel', .5, 0., 1.)
    flip_y: _toggle('Flip Y')
    use_height: _toggle('Height mask')
    low: _float('Min height', 0., -100000., 100000., unit='LENGTH')
    high: _float('Max height', 5., -100000., 100000., unit='LENGTH')
    height_fade: _float('Fade', 1., .0001, 100000., unit='LENGTH')
    use_slope: _toggle('Slope mask')
    min_slope: _float('Min slope', radians(20), 0., radians(90), subtype='ANGLE')
    max_slope: _float('Max slope', radians(90), 0., radians(90), subtype='ANGLE')
    slope_fade: _float('Fade', radians(6), radians(.01), radians(90), subtype='ANGLE')
    use_radius: _toggle('Radial mask')
    center_x: _float('Center X', 0., -100000., 100000., unit='LENGTH')
    center_y: _float('Center Y', 0., -100000., 100000., unit='LENGTH')
    radius: _float('Radius', 3., 0., 100000., unit='LENGTH')
    edge: _float('Fade', 2., .0001, 100000., unit='LENGTH')
    use_noise: _toggle('Noise mask')
    noise_scale: _float('Scale', .12, .00001, 1000., soft_max=1., precision=4)
    noise_seed: IntProperty(name='Mask seed', default=12, min=0, max=100000, options=set(), update=_update)
    threshold: _float('Threshold', .5, 0., 1.)
    noise_fade: _float('Fade', .12, .0001, 1.)
    use_image: _toggle('Image mask')
    mask_image: PointerProperty(name='Mask', type=bpy.types.Image, update=_update)
    paint: EnumProperty(name='Paint channel', items=core.PAINT, options=set(), update=_update)
    invert: _toggle('Invert mask')


def _update_height(stack, context):
    for layer in stack.layers:
        if layer.source in core.MODES and layer.height_mode == 'SCALED':
            _update(layer, context)


class TSG_PG_relief_stack(bpy.types.PropertyGroup):
    tab: EnumProperty(items=[('LAYER', 'Layer', ''), ('BLEND', 'Blending', ''),
                             ('MODS', 'Modifiers', '')], options=set())
    auto_height: BoolProperty(name='Auto Height', default=True, options=set(), update=_update_height,
                              description='Set the global height to 20% of the shorter terrain side')
    global_height: FloatProperty(name='Global Height', default=200., min=0., max=100000.,
                                 unit='LENGTH', options=set(), update=_update_height)

    layers: CollectionProperty(type=TSG_PG_relief_layer)
    active: IntProperty(default=0, min=0, options=set())
    solo: StringProperty(options={'HIDDEN'})


def _endpoints(tree):
    # In 2.31 the runoff store receives the raster result. Follow only nodes
    # owned by this stack, preserving any custom nodes before it.
    end = next((n for n in tree.nodes if n.bl_idname == 'GeometryNodeStoreNamedAttribute'
                and n.inputs['Name'].default_value == 'tsg_flow'), None)
    controls = next((n for n in tree.nodes if n.type == 'GROUP_INPUT'
                     and all(n.outputs.get(k) for k in core.CONTROLS)), None)
    if not end or not controls:
        raise ValueError('Missing terrain layer input. Check the generator graph or use Upgrade Terrain.')
    target = end.inputs['Geometry']
    port, existing = target, {}
    while port.is_linked:
        src = port.links[0].from_socket
        node = src.node
        key = node.get(KEY)
        if not key:
            if any(n.get(KEY) and n.get(KEY) not in existing for n in tree.nodes):
                raise ValueError('Restore the original terrain layer links before changing the stack.')
            return src, target, controls, existing
        if key in existing or len(src.links) != 1:
            break
        existing[key] = node
        port = node.inputs['Geometry']
    raise ValueError('A terrain layer connection is broken or branched.')


def _wire(obj, tree, endpoints):
    stack = obj.tsg_relief
    incoming, target, ctrl, existing = endpoints
    for index, layer in enumerate(stack.layers):
        node = existing.pop(layer.uid, None)
        if not node:
            node = tree.nodes.new('GeometryNodeGroup')
            node[KEY] = layer.uid
            node.name = core.MASK_PREFIX + layer.uid
            node.width = 205
        _write(node, layer, stack)
        for key in core.CONTROLS:
            if not node.inputs[key].is_linked:
                anchor = tree.nodes.get(extent.ANCHOR + key[-1]) if key.startswith('Size ') else None
                tree.links.new(anchor.outputs[0] if anchor else ctrl.outputs[key], node.inputs[key])
        node.location = (index * 270 - 1100, 7700)
        tree.links.new(incoming, node.inputs['Geometry'])
        incoming = node.outputs['Geometry']
    tree.links.new(incoming, target)
    for node in existing.values():
        tree.nodes.remove(node)
    obj.update_tag()


def _scatter_store(tree, layer):
    return next((n for n in tree.nodes if n.get(SCATTER_KEY) == layer.uid
                 and n.bl_idname == 'GeometryNodeStoreNamedAttribute'), None)


def _scatter_mask(obj, tree, layer):
    """Expose the evaluated preview field under a stable, artist-facing name."""
    store = _scatter_store(tree, layer)
    output = next((n for n in tree.nodes if n.type == 'GROUP_OUTPUT' and n.is_active_output), None)
    if not output or not output.inputs[0].is_linked:
        raise ValueError('The terrain output is disconnected.')
    group = obj.vertex_groups.get(layer.scatter_group) if layer.scatter_group else None
    if not group:
        # Blender assigns .001 etc. for duplicates, including user-owned groups.
        title = '_'.join(layer.name.split()) or 'Layer'
        name = layer.scatter_group or SCATTER_PREFIX + title
        # Blender stores the vertex-group list on the mesh, including on an
        # empty procedural base. Keep linked duplicates independent.
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        group = obj.vertex_groups.new(name=name)
        layer.scatter_group = group.name
    if not store:
        # Copy the final field after refinement and the water join. A bypassed
        # layer has no preview attribute, so Named Attribute returns zero.
        source = output.inputs[0].links[0].from_socket
        read = tree.nodes.new('GeometryNodeInputNamedAttribute')
        read.data_type = 'FLOAT'
        read.inputs['Name'].default_value = core.MASK_PREFIX + layer.uid
        read[SCATTER_KEY] = layer.uid
        store = tree.nodes.new('GeometryNodeStoreNamedAttribute')
        store.data_type, store.domain = 'FLOAT', 'POINT'
        store[SCATTER_KEY] = layer.uid
        store.location = (source.node.location.x + 260, source.node.location.y)
        # Smootherstep can overshoot zero by a few floating-point units.
        clamp = tree.nodes.new('ShaderNodeClamp')
        clamp[SCATTER_KEY] = layer.uid
        clamp.location = (store.location.x, store.location.y - 340)
        read.location = (store.location.x, store.location.y - 560)
        tree.links.new(read.outputs['Attribute'], clamp.inputs['Value'])
        tree.links.new(clamp.outputs['Result'], store.inputs['Value'])
        tree.links.new(source, store.inputs['Geometry'])
        tree.links.new(store.outputs['Geometry'], output.inputs[0])
        output.location.x = max(output.location.x, store.location.x + 260)
    store.label = group.name
    store.inputs['Name'].default_value = group.name
    obj.vertex_groups.active_index = group.index
    obj.update_tag()
    return group.name


def _remove_scatter_mask(obj, tree, layer):
    name = layer.scatter_group
    if not name:
        return
    store = _scatter_store(tree, layer)
    if store:
        incoming = store.inputs['Geometry']
        if not incoming.is_linked and store.outputs['Geometry'].is_linked:
            raise ValueError('Reconnect the Geo-Scatter mask input before removing it.')
        value = store.inputs['Value']
        clamp = value.links[0].from_node if value.is_linked else None
        for link in list(store.outputs['Geometry'].links):
            tree.links.new(incoming.links[0].from_socket, link.to_socket)
        tree.nodes.remove(store)
        if clamp and clamp.get(SCATTER_KEY) == layer.uid and not clamp.outputs[0].is_linked:
            source = clamp.inputs[0]
            read = source.links[0].from_node if source.is_linked else None
            tree.nodes.remove(clamp)
            if read and read.get(SCATTER_KEY) == layer.uid and not any(p.is_linked for p in read.outputs):
                tree.nodes.remove(read)
    # Never discard painted weights from an artist-authored source mesh.
    if name.startswith(SCATTER_PREFIX) and name in obj.vertex_groups and not obj.data.vertices:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.vertex_groups.remove(obj.vertex_groups[name])
    layer.scatter_group = ''
    obj.update_tag()


def _stop_if_previewed(obj, layer):
    if vegetation.preview_name(operators.modifier(obj)) == core.MASK_PREFIX + layer.uid:
        vegetation.stop_preview(obj)


def _append(stack, name, copy_from=None, **values):
    item = stack.layers.add()
    item.name = name
    for key, value in values.items():
        setattr(item, key, value)
    if copy_from is not None:
        for source, target in ((copy_from.warp_x, item.warp_x), (copy_from.warp_y, item.warp_y)):
            for key in ('source', *core.SUB_INPUTS, *MODE_KEYS):
                setattr(target, key, getattr(source, key))
    item.uid = uuid4().hex[:12]
    return item


def _example(obj):
    stack, mod = obj.tsg_relief, operators.modifier(obj)
    span = min(operators.socket(mod, k).value for k in ('Size X', 'Size Y'))
    _append(stack, '01 • Ridges', source='RIDGES', seed=17, height=span * .095,
            scale=3.1 / span, detail=4., use_noise=True, noise_scale=2.3 / span)
    _append(stack, '02 • Rock detail', source='NOISE', seed=52, scale=12. / span,
            height=span * .028, detail=3., use_slope=True)
    _append(stack, '03 • Plateau', source='FLAT', blend='REPLACE', height=span * .075,
            use_radius=True, center_x=-span * .12, radius=span * .115, edge=span * .12)
    stack.active = 2


class TSG_OT_relief(bpy.types.Operator):
    bl_idname = 'object.tsg_relief'
    bl_label = 'Terrain Layers'
    bl_options = {'UNDO'}
    action: EnumProperty(items=[
        ('ADD', 'Add layer', 'Insert after the selected terrain layer'),
        ('WARP', 'Warped Noise', 'Use two textures as coordinates for a third, with scaled height'),
        ('COPY', 'Duplicate', 'Copy this layer and all its mask settings'),
        ('REMOVE', 'Remove', 'Remove the selected terrain layer'),
        ('UP', 'Move up', 'Apply this layer earlier'), ('DOWN', 'Move down', 'Apply this layer later'),
        ('SOLO', 'Solo', 'Show only this layer on top of the base terrain'),
        ('PREVIEW', 'Preview mask', 'Show the combined mask including layer opacity'),
        ('SCATTER', 'Geo-Scatter Mask', 'Create or select a live vertex group using the layer preview weights'),
        ('UNLINK', 'Remove Geo-Scatter Mask', 'Remove this layer’s live mask without removing the layer'),
        ('EXAMPLE', 'Example', 'Add mountain ridges, rocky slopes and a flat plateau'),
    ])
    source: EnumProperty(items=core.SOURCES, name='Source', options={'SKIP_SAVE'})
    index: IntProperty(default=-1, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        return props.bl_rna.properties['action'].enum_items[props.action].description

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = operators.modifier(obj)
        return bool(mod and mod.node_group.get('tsg_version', 0) >= 22
                    and obj.mode == 'OBJECT' and obj.is_editable)

    def execute(self, context):
        obj = context.active_object
        stack = obj.tsg_relief
        layers = stack.layers
        count = len(layers)
        index = self.index if self.index >= 0 else min(stack.active, count - 1)
        action = self.action
        if action == 'EXAMPLE' and count:
            return {'CANCELLED'}
        if action not in {'ADD', 'WARP', 'EXAMPLE'} and not 0 <= index < count:
            return {'CANCELLED'}
        if action == 'PREVIEW':
            layer = layers[index]
            if not _enabled(stack, layer):
                self.report({'WARNING'}, 'Enable this layer or end Solo first.')
                return {'CANCELLED'}
            vegetation.toggle_preview(context, obj, core.MASK_PREFIX + layer.uid)
            return {'FINISHED'}
        try:
            tree = _private_tree(obj)
            endpoints = _endpoints(tree)
            if action == 'SCATTER':
                name = _scatter_mask(obj, tree, layers[index])
                stack.active = index
                self.report({'INFO'}, 'Geo-Scatter mask: ' + name)
                return {'FINISHED'}
            if action == 'UNLINK':
                _remove_scatter_mask(obj, tree, layers[index])
                return {'FINISHED'}
            if action == 'REMOVE':
                _remove_scatter_mask(obj, tree, layers[index])
        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if action == 'EXAMPLE':
            _example(obj)
        elif action in {'ADD', 'WARP', 'COPY'}:
            if action == 'COPY':
                source = layers[index]
                _append(stack, source.name + ' • copy', enabled=source.enabled, copy_from=source,
                        use_warp=source.use_warp, height_mode=source.height_mode,
                        **{k: getattr(source, k) for k in (*core.INPUTS, *MODE_KEYS)})
            elif action == 'WARP':
                _append(stack, 'Warped Noise ' + str(count + 1), source='NOISE', seed=count * 13,
                        dimensions='2D', detail=5., use_warp=True, height_mode='SCALED')
            else:
                title = next(title for key, title, _ in core.SOURCES if key == self.source)
                defaults = dict(source=self.source, seed=1 + count * 13, dimensions='2D')
                if self.source == 'NOISE':
                    defaults.update(detail=5.)
                elif self.source == 'VORONOI':
                    defaults.update(detail=0.)
                elif self.source == 'FLAT':
                    span = min(operators.socket(operators.modifier(obj), k).value for k in ('Size X', 'Size Y'))
                    defaults.update(blend='REPLACE', use_radius=True, radius=span * .12, edge=span * .08)
                _append(stack, title + ' ' + str(count + 1), **defaults)
            stack.tab = 'LAYER'
            stack.active = index + 1
            layers.move(count, stack.active)
            stack.solo = ''
        elif action == 'REMOVE':
            _stop_if_previewed(obj, layers[index])
            if layers[index].uid == stack.solo:
                stack.solo = ''
            layers.remove(index)
            stack.active = max(0, min(index, count - 2))
        elif action in {'UP', 'DOWN'}:
            dest = index + (-1 if action == 'UP' else 1)
            if not 0 <= dest < count:
                return {'CANCELLED'}
            layers.move(index, dest)
            stack.active = dest
        elif action == 'SOLO':
            stack.solo = '' if stack.solo == layers[index].uid else layers[index].uid
            stack.active = index
            for layer in layers:
                if not _enabled(stack, layer):
                    _stop_if_previewed(obj, layer)
        _wire(obj, tree, endpoints)
        return {'FINISHED'}


ICONS = {'NOISE': 'MOD_NOISE', 'RIDGES': 'RNDCURVE', 'WAVES': 'MOD_WAVE',
         'FLAT': 'MESH_PLANE', 'IMAGE': 'IMAGE_DATA',
         'MAGIC': 'SHADERFX', 'VORONOI': 'TEXTURE', 'WAVE': 'MOD_OCEAN'}


def _button(layout, action, icon, text='', **kw):
    op = layout.operator('object.tsg_relief', text=text, icon=icon, **kw)
    op.action = action
    return op


class TSG_MT_relief_add(bpy.types.Menu):
    bl_label = 'Add terrain layer'
    bl_idname = 'TSG_MT_relief_add'

    def draw(self, context):
        _button(self.layout, 'WARP', 'MOD_DISPLACE', 'Warped Noise')
        self.layout.separator()
        for key, title, _ in core.SOURCES:
            _button(self.layout, 'ADD', ICONS[key], title).source = key


class TSG_UL_relief(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, 'enabled', text='', emboss=False,
                 icon='HIDE_OFF' if item.enabled else 'HIDE_ON')
        solo = data.solo == item.uid
        _button(row, 'SOLO', 'SOLO_ON' if solo else 'SOLO_OFF',
                emboss=False, depress=solo).index = index
        name = row.row(align=True)
        name.active = _enabled(data, item)
        name.prop(item, 'name', text='', emboss=False, icon=ICONS[item.source])
        name.label(text=f'{item.opacity:.0%}')
        _button(row, 'SCATTER', 'GROUP_VERTEX', depress=bool(item.scatter_group)).index = index


def _draw_image(layout, layer, key):
    layout.template_ID(layer, key, open='image.open')
    image = getattr(layer, key)
    if not image:
        layout.label(text='Choose an image to activate this layer.', icon='INFO')
    elif image.colorspace_settings.name != 'Non-Color':
        layout.prop(image.colorspace_settings, 'name', text='Color Space')
        layout.label(text='Use Non-Color for heights and masks.', icon='INFO')


def _texture_controls(col, layer, warped=False):
    source = layer.source
    if source in {'NOISE', 'VORONOI'}:
        col.prop(layer, 'dimensions')
    if source == 'NOISE':
        col.prop(layer, 'fractal')
        if layer.fractal == 'FBM':
            col.prop(layer, 'normalize')
    elif source == 'VORONOI':
        col.prop(layer, 'feature')
        metric = layer.dimensions != '1D' and layer.feature in {'F1', 'F2', 'SMOOTH_F1'}
        if metric:
            col.prop(layer, 'metric')
            if layer.metric == 'MINKOWSKI':
                col.prop(layer, 'exponent')
        if layer.feature != 'N_SPHERE_RADIUS':
            col.prop(layer, 'normalize')
        if layer.feature == 'SMOOTH_F1':
            col.prop(layer, 'smoothness')
    elif source == 'WAVE':
        col.prop(layer, 'wave_type')
        if layer.wave_type == 'BANDS':
            col.prop(layer, 'direction')
        col.prop(layer, 'profile')
        col.prop(layer, 'phase')
    col.prop(layer, 'main_scale' if warped else 'scale')
    col.prop(layer, 'seed')
    if source == 'MAGIC':
        col.prop(layer, 'depth')
        col.prop(layer, 'magic_distortion')
        return
    if source == 'WAVE':
        col.prop(layer, 'distortion')
        if not layer.distortion:
            return
        col.prop(layer, 'detail_scale')
    if source == 'VORONOI':
        col.prop(layer, 'randomness')
        if layer.feature == 'N_SPHERE_RADIUS':
            return
    col.prop(layer, 'detail')
    col.prop(layer, 'roughness')
    if source in {'NOISE', 'VORONOI'}:
        col.prop(layer, 'lacunarity')
    if source == 'NOISE':
        if layer.fractal in {'RIDGED_MULTIFRACTAL', 'HYBRID_MULTIFRACTAL', 'HETERO_TERRAIN'}:
            col.prop(layer, 'fractal_offset')
        if layer.fractal in {'RIDGED_MULTIFRACTAL', 'HYBRID_MULTIFRACTAL'}:
            col.prop(layer, 'gain')
        col.prop(layer, 'distortion')


def _transform(col, settings):
    for key in ('offset_x', 'offset_y', 'rotation', 'scale_x', 'scale_y'):
        col.prop(settings, key)


def _draw_layer(body, layer, stack, mod):
    col = body.column(align=True)
    col.prop(layer, 'source')
    procedural = layer.source in core.MODES
    if procedural:
        col.prop(layer, 'height_mode')
    if procedural and layer.height_mode == 'SCALED':
        col.prop(layer, 'height_multiplier')
        col.prop(layer, 'height_offset')
        box = body.box().column(align=True)
        if stack.auto_height:
            span = extent.span(mod)
            box.prop(stack, 'auto_height', text=f'Auto Height  •  {span * .2:g} m')
        else:
            box.prop(stack, 'auto_height')
            box.prop(stack, 'global_height')
    else:
        label = 'Height Multiplier' if procedural else 'Level' if layer.source == 'FLAT' else 'Height'
        col.prop(layer, 'height', text=label)
        if procedural:
            col.prop(layer, 'midlevel')
        col.prop(layer, 'bias')
    if layer.source == 'FLAT':
        return
    if layer.source == 'IMAGE':
        _draw_image(body, layer, 'elevation')
        body.prop(layer, 'midlevel')
        body.prop(layer, 'flip_y')
    else:
        warped = procedural and layer.use_warp
        if procedural:
            body.prop(layer, 'use_warp')
        if warped:
            body.prop(layer, 'warp_size')
            body.label(text='Main Texture', icon=ICONS[layer.source])
        _texture_controls(body.column(align=True), layer, warped)
    head, transform = body.panel('tsg_relief_transform', default_closed=True)
    head.label(text='Transform', icon='ORIENTATION_LOCAL')
    if transform:
        _transform(transform.column(align=True), layer)
    if procedural and layer.use_warp:
        for axis, title, sub in [('x', 'SubNoise 1 • X', layer.warp_x), ('y', 'SubNoise 2 • Y', layer.warp_y)]:
            head, panel = body.panel('tsg_subnoise_' + axis, default_closed=True)
            head.label(text=title, icon=ICONS[sub.source])
            if panel:
                col = panel.column(align=True)
                col.prop(sub, 'source')
                _texture_controls(col, sub)
                _transform(panel.column(align=True), sub)


def _modifiers(body, layer):
    for toggle, props in (
        ('remap', ('from_min', 'from_max', 'to_min', 'to_max')),
        ('curve', ('power', 'curve_range')),
        ('terrace', ('step_height', 'step_softness')),
        ('blur', ('iterations',)),
        ('flatten', ('flat_level', 'flat_x', 'flat_y', 'flat_radius', 'flat_fade')),
        ('inflate', ('distance',)),
    ):
        body.prop(layer, toggle)
        if getattr(layer, toggle):
            col = body.box().column(align=True)
            if toggle == 'remap' and layer.from_min == layer.from_max:
                col.label(text='Choose two different input heights.', icon='ERROR')
            for key in props:
                col.prop(layer, key)


def _mask_controls(layout, layer, obj):
    for key, controls in (
        ('height', ('low', 'high', 'height_fade')),
        ('slope', ('min_slope', 'max_slope', 'slope_fade')),
        ('radius', ('center_x', 'center_y', 'radius', 'edge')),
        ('noise', ('noise_scale', 'threshold', 'noise_fade', 'noise_seed')),
        ('image', ()),
    ):
        layout.prop(layer, 'use_' + key)
        if not getattr(layer, 'use_' + key):
            continue
        box = layout.box().column(align=True)
        if key == 'image':
            _draw_image(box, layer, 'mask_image')
            continue
        if key in {'height', 'slope'} and getattr(layer, controls[0]) > getattr(layer, controls[1]):
            box.label(text='The lower limit exceeds the upper limit.', icon='ERROR')
        for prop in controls:
            box.prop(layer, prop)
    layout.prop(layer, 'paint')
    if layer.paint != 'NONE':
        mod = operators.modifier(obj)
        if not operators.socket(mod, 'Paint Guide').value:
            layout.label(text='Create a guide in Paint & Scatter first.', icon='INFO')
        elif not operators.socket(mod, 'Use Painted Masks').value:
            layout.prop(operators.socket(mod, 'Use Painted Masks'), 'value', text='Use Painted Masks')
    layout.prop(layer, 'invert')


def draw(layout, obj, mod, preview):
    stack = obj.tsg_relief
    count = len(stack.layers)
    header, body = layout.panel('tsg_terrain_layers', default_closed=False)
    header.label(text='Terrain Layers' + (f'  ({count})' if count else ''), icon='MOD_DISPLACE')
    if not body:
        return
    if mod.node_group.get('tsg_version', 0) < 22:
        body.operator('object.tsg_upgrade', text='Upgrade Terrain', icon='FILE_REFRESH')
        return
    body.enabled = obj.mode == 'OBJECT' and obj.is_editable
    row = body.row(align=True)
    row.menu('TSG_MT_relief_add', text='Add Layer', icon='ADD')
    if not count:
        _button(row, 'EXAMPLE', 'PRESET', 'Example • 3 Layers')
        return
    _button(row, 'COPY', 'DUPLICATE')
    _button(row, 'REMOVE', 'REMOVE')
    index = min(stack.active, count - 1)
    layer = stack.layers[index]
    row = body.row()
    row.template_list('TSG_UL_relief', '', stack, 'layers', stack, 'active',
                      rows=min(max(2, count), 5), sort_lock=True)
    col = row.column(align=True)
    for action, icon, can_move in [('UP', 'TRIA_UP', index > 0), ('DOWN', 'TRIA_DOWN', index + 1 < count)]:
        r = col.row()
        r.enabled = can_move
        _button(r, action, icon)
    if stack.solo:
        solo_index = next((i for i, x in enumerate(stack.layers) if x.uid == stack.solo), -1)
        if solo_index >= 0:
            _button(body, 'SOLO', 'SOLO_ON', 'End Solo • ' + stack.layers[solo_index].name,
                    depress=True).index = solo_index
    body.prop(stack, 'tab', expand=True)
    body.prop(layer, 'opacity', slider=True)
    if stack.tab == 'LAYER':
        _draw_layer(body, layer, stack, mod)
    elif stack.tab == 'BLEND':
        col = body.column(align=True)
        col.prop(layer, 'blend')
        col.prop(layer, 'mix_factor', slider=True)
        if layer.blend in {'SMOOTH_MIN', 'SMOOTH_MAX'}:
            col.prop(layer, 'rounding')
    else:
        _modifiers(body, layer)
    body.separator()
    active = preview == core.MASK_PREFIX + layer.uid
    row = body.row()
    row.enabled = active or _enabled(stack, layer)
    _button(row, 'PREVIEW', 'HIDE_OFF', 'End Mask Preview' if active else 'Preview Mask', depress=active)
    row = body.row(align=True)
    name = layer.scatter_group
    label = name if name and obj.vertex_groups.get(name) else 'Create Geo-Scatter Mask'
    _button(row, 'SCATTER', 'GROUP_VERTEX', label, depress=bool(name))
    if name:
        _button(row, 'UNLINK', 'X')
    if stack.tab == 'BLEND':
        head, masks = body.panel('tsg_relief_masks', default_closed=False)
        head.label(text='Layer Masks', icon='MOD_MASK')
        if masks:
            _mask_controls(masks, layer, obj)
    else:
        body.prop_enum(stack, 'tab', 'BLEND', text='Blending & Layer Masks', icon='MOD_MASK')


CLASSES = (TSG_PG_subnoise, TSG_PG_relief_layer, TSG_PG_relief_stack, TSG_OT_relief, TSG_MT_relief_add, TSG_UL_relief)
```

## terrain_presets.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local terrain presets saved as independent Blender collections."""
from pathlib import Path
from uuid import uuid4
import os

import bpy
from bpy.props import EnumProperty, StringProperty

from . import asset_scatter, custom_materials, material_presets, operators as ops
from . import generator_settings, preview, road_tools, vegetation

PREFIX = 'TSG_Terrain_1_'
SETTINGS_PREFIX = PREFIX + 'Settings_'
EXT = '.terrain.blend'


def directory(create=False):
    base = bpy.utils.user_resource('DATAFILES', path='terrain_styles/terrain_presets', create=create)
    if not base:
        raise OSError('The Blender user data folder is unavailable.')
    return Path(base)


def file_for(name, create=False):
    path = directory(create) / (material_presets.validate_name(name) + EXT)
    if path.is_symlink():
        raise ValueError('A symbolic link cannot be used as a preset.')
    if bpy.data.filepath and path.resolve() == Path(bpy.data.filepath).resolve():
        raise ValueError('Close the preset file before using it as a library.')
    return path


def names():
    try:
        return sorted((p.name[:-len(EXT)] for p in directory().glob('*' + EXT)
                       if p.is_file() and not p.is_symlink()), key=str.casefold)
    except OSError:
        return []


def _members(obj):
    mod = ops.modifier(obj)
    ids = ops.nodes_builder.input_ids(mod.node_group)
    members = {obj, obj.tsg_heightmap.guide, obj.tsg_heightmap.ridge_guide}
    for key in ('Road Curve', 'Outcrop Curve', 'Paint Guide'):
        if key in ids:
            members.add(ops.socket(mod, key).value)
    for _, _, layer in custom_materials.all_layers(obj.tsg_landscape):
        members.add(layer.center)
    for child in obj.children:
        scatter = asset_scatter.scatter_modifier(child)
        if scatter and ops.socket(scatter, 'Terrain').value == obj:
            members.add(child)
    members.discard(None)
    return members


def _generator_only(path):
    # Read just the library catalog, without appending any assets.
    with bpy.data.libraries.load(str(path)) as (source, _):
        return any(name.startswith(SETTINGS_PREFIX) for name in source.collections)


def save(obj, path, overwrite=False, *, generator_only=False):
    if not ops.modifier(obj) or obj.mode != 'OBJECT':
        raise ValueError('Select a procedural terrain in Object Mode.')
    if vegetation.preview_name(ops.modifier(obj)) or obj.tsg_landscape.preview_mask:
        raise ValueError('End Mask Preview before saving a terrain preset.')
    if overwrite and not path.is_file():
        raise ValueError('The selected preset no longer exists.')
    if not overwrite and path.exists():
        raise ValueError('This name is in use. Choose another or use Overwrite.')
    temp = path.with_name(uuid4().hex + '.blend')
    prefix = SETTINGS_PREFIX if generator_only else PREFIX
    collection = bpy.data.collections.new(prefix + uuid4().hex)
    try:
        if generator_only:
            # Linking even the base mesh would pull in packed textures.
            collection['tsg_settings'] = generator_settings.encode(obj)
        else:
            preview.finish(obj)
            collection['tsg_terrain'] = obj
            for member in _members(obj):
                collection.objects.link(member)
        bpy.data.libraries.write(str(temp), {collection}, path_remap='ABSOLUTE', compress=True)
        with bpy.data.libraries.load(str(temp)) as (source, _):
            if generator_only and (source.images or source.materials or source.objects):
                raise ValueError('Unexpected assets in the generator preset.')
            if collection.name not in source.collections:
                raise ValueError('The saved terrain collection could not be verified.')
        os.replace(temp, path)
    finally:
        bpy.data.collections.remove(collection)
        temp.unlink(missing_ok=True)


def load(context, path):
    if context.mode != 'OBJECT' or not context.collection or not context.collection.is_editable:
        raise ValueError('Select an editable collection in Object Mode.')
    if not path.is_file():
        raise ValueError('Select a saved terrain preset.')
    before = {item.session_uid for item in bpy.data.objects}
    with bpy.data.libraries.load(str(path), link=False, reuse_local_id=False) as (source, target):
        roots = [name for name in source.collections if name.startswith(PREFIX)]
        if len(roots) != 1:
            raise ValueError('This file does not contain a Terrain Styles preset.')
        target.collections = roots
    collection = target.collections[0]
    if not collection:
        raise ValueError('Could not read the terrain collection.')
    try:
        if collection.name.startswith(SETTINGS_PREFIX):
            if collection.objects or collection.children:
                raise ValueError('Unexpected assets in a generator preset.')
            obj = generator_settings.create(collection, collection['tsg_settings'])
            del collection['tsg_settings']
        else:
            obj = collection['tsg_terrain']
            del collection['tsg_terrain']
        if not (isinstance(obj, bpy.types.Object) and obj.type == 'MESH'
                and obj.name in collection.objects and ops.modifier(obj)):
            raise ValueError('Missing editable terrain in this preset.')
        if any(m.session_uid in before or not m.is_editable for m in collection.objects):
            raise ValueError('This preset contains linked objects. Make them local before saving.')
        collection.name = path.name[:-len(EXT)]
        context.collection.children.link(collection)
        context.view_layer.update()
        # Only move the roots. Child curves and scatter objects follow their parent.
        offset = context.scene.cursor.location - obj.matrix_world.translation
        for member in collection.objects:
            if member.parent is None or member.parent.name not in collection.objects:
                world = member.matrix_world.copy()
                member.parent = None
                world.translation += offset
                member.matrix_world = world
            if context.area and context.area.type == 'VIEW_3D' and context.space_data.local_view:
                member.local_view_set(context.space_data, True)
            if member.get('tsg_weight_guide'):
                member.hide_set(True)
        preview.finish(obj)
        context.view_layer.update()
        road_tools.activate(context, obj)
        return obj
    except Exception:
        bpy.data.collections.remove(collection)
        for item in list(bpy.data.objects):
            if item.session_uid not in before and not item.users_collection and not item.library:
                bpy.data.objects.remove(item, do_unlink=True)
        raise


class TSG_OT_terrain_preset(bpy.types.Operator):
    bl_idname = 'object.tsg_terrain_preset'
    bl_label = 'Terrain Presets'
    bl_options = {'UNDO'}
    action: EnumProperty(items=[
        ('SAVE', 'Save as New', 'Save generator settings or the complete editable terrain'),
        ('REPLACE', 'Overwrite', 'Replace the selected terrain preset on disk'),
        ('PICK', 'Select', 'Select a preset'),
        ('LOAD', 'Create from Preset', 'Create an independent editable landscape at the 3D cursor'),
        ('ARCHIVE', 'Archive', 'Move the preset to the Archive folder'),
        ('FOLDER', 'Open Folder', 'Open the local terrain preset library')])
    title: StringProperty(name='Name', maxlen=71, options={'SKIP_SAVE'})

    contents: EnumProperty(name='Contents', options={'SKIP_SAVE'}, items=[
        ('GENERATOR', 'Generator Only', 'Save the procedural settings without materials, images or objects'),
        ('FULL', 'Full Terrain', 'Include materials, packed images, guides, paint and scatter objects')],
        default='FULL')

    @classmethod
    def description(cls, context, props):
        return props.bl_rna.properties['action'].enum_items[props.action].description

    def invoke(self, context, event):
        if self.action in {'PICK', 'LOAD', 'FOLDER'}:
            return self.execute(context)
        wm = context.window_manager
        self.title = '' if self.action == 'SAVE' else wm.tsg_terrain_preset
        if self.action == 'SAVE':
            self.contents = 'GENERATOR'
        elif self.action == 'REPLACE':
            try:
                self.contents = 'GENERATOR' if _generator_only(file_for(self.title)) else 'FULL'
            except (OSError, RuntimeError, ValueError) as exc:
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
        return wm.invoke_props_dialog(self, width=385, title='Terrain Presets',
            confirm_text={'SAVE': 'Save Terrain', 'REPLACE': 'Overwrite Preset', 'ARCHIVE': 'Move to Archive'}[self.action])

    def draw(self, context):
        if self.action == 'SAVE':
            self.layout.prop(self, 'title')
        else:
            self.layout.label(text=self.title, icon='PRESET')
        if self.action in {'SAVE', 'REPLACE'}:
            self.layout.row().prop(self, 'contents', expand=True)
            if self.contents == 'GENERATOR':
                self.layout.label(text='No materials, textures or image masks.', icon='INFO')
                self.layout.label(text='Guides, paint and scatter objects are omitted.')
            else:
                self.layout.label(text='Includes packed images. Keep external files.', icon='INFO')
        if self.action != 'SAVE':
            self.layout.label(text='File changes cannot be undone with Ctrl+Z.')

    def execute(self, context):
        wm = context.window_manager
        try:
            if self.action == 'FOLDER':
                return bpy.ops.wm.path_open(filepath=str(directory(True)))
            name = self.title.strip() or wm.tsg_terrain_preset
            if self.action == 'SAVE':
                name = self.title.strip()
            path = file_for(name, self.action == 'SAVE')
            if self.action in {'SAVE', 'REPLACE'}:
                if self.action == 'REPLACE' and not self.properties.is_property_set('contents'):
                    self.contents = 'GENERATOR' if _generator_only(path) else 'FULL'
                save(context.active_object, path, self.action == 'REPLACE',
                     generator_only=self.contents == 'GENERATOR')
                size = path.stat().st_size
                label = f'{size / 1024:.0f} KiB' if size < 1048576 else f'{size / 1048576:.1f} MiB'
                self.report({'INFO'}, f'Saved terrain preset “{name}” ({label}).')
            elif self.action == 'LOAD':
                load(context, path)
            elif self.action == 'ARCHIVE':
                archive = path.parent / 'Archive'
                archive.mkdir(exist_ok=True)
                path.rename(archive / (name + '_' + uuid4().hex[:8] + EXT))
                name = ''
            elif not path.is_file():
                raise ValueError('The selected preset no longer exists.')
            wm.tsg_terrain_preset = name
            return {'FINISHED'}
        except (ValueError, RuntimeError, TypeError, OSError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


def button(layout, action, text, icon):
    op = layout.operator('object.tsg_terrain_preset', text=text, icon=icon, translate=False)
    op.action = action
    return op


class TSG_MT_terrain_presets(bpy.types.Menu):
    bl_idname = 'TSG_MT_terrain_presets'
    bl_label = 'Terrain Presets'

    def draw(self, context):
        selected = context.window_manager.tsg_terrain_preset
        items = names()
        if not items:
            self.layout.label(text='No saved terrains yet.')
        for name in items:
            button(self.layout, 'PICK', name, 'CHECKMARK' if name == selected else 'PRESET').title = name


def draw(layout, context, mod):
    head, body = layout.panel('tsg_terrain_presets', default_closed=True)
    head.label(text='Terrain Presets', icon='PRESET')
    if not body:
        return
    selected = context.window_manager.tsg_terrain_preset
    row = body.row(align=True)
    row.menu(TSG_MT_terrain_presets.bl_idname, text=selected or 'Select Terrain…', translate=False)
    button(row, 'FOLDER', '', 'FILE_FOLDER')
    if selected:
        row = body.row(align=True)
        row.enabled = context.mode == 'OBJECT'
        button(row, 'LOAD', 'Create from Preset', 'IMPORT')
        button(row, 'ARCHIVE', '', 'TRASH')
    if mod:
        row = body.row(align=True)
        row.enabled = context.mode == 'OBJECT'
        button(row, 'SAVE', 'Save as New', 'ADD')
        if selected:
            button(row, 'REPLACE', 'Overwrite', 'FILE_REFRESH')


CLASSES = (TSG_OT_terrain_preset, TSG_MT_terrain_presets)
```

## terrain_processes.py

```python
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
```

## triplanar.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Project tiled images on three object-space planes inside a private shader copy."""

from .layer_mapping import map_coordinates


# Capture the undisplaced frame *after* all terrain deformation. These are
# interpolated vertex attributes, not frozen snapshots of an earlier terrain.
REST_POSITION = 'tsg_surface_position'
REST_NORMAL = 'tsg_surface_normal'


def ensure_surface_frame(tree):
    """Upgrade the surface branch in place, keeping user nodes and water intact."""
    if not tree or not tree.is_editable:
        return False
    target = next((n for n in tree.nodes if n.type == 'SET_MATERIAL' and n.label == 'Style material'), None)
    if not target or not target.inputs['Geometry'].is_linked:
        return False
    port = target.inputs['Geometry']
    original = port.links[0].from_socket
    if original.node.get('tsg_surface_frame') == 1:
        return True
    new = []
    try:
        prev = original
        for i, (name, kind) in enumerate(((REST_POSITION, 'Position'), (REST_NORMAL, 'Normal'))):
            source = tree.nodes.new('GeometryNodeInput' + kind)
            new.append(source)
            record = tree.nodes.new('GeometryNodeStoreNamedAttribute')
            new.append(record)
            record.domain = 'POINT'
            record.data_type = 'FLOAT_VECTOR'
            record.label = name
            record.inputs['Name'].default_value = name
            record.location = (1400 + 225*i, 1650)
            source.location = (1400 + 225*i, 1280)
            tree.links.new(prev, record.inputs['Geometry'])
            tree.links.new(source.outputs[0], record.inputs['Value'])
            prev = record.outputs['Geometry']
        prev.node['tsg_surface_frame'] = 1
        tree.links.new(prev, port)
        return True
    except Exception:
        for node in reversed(new):
            tree.nodes.remove(node)
        if not port.is_linked:
            tree.links.new(original, port)
        raise


def surface_frame(tree, position, normal, origin=(-3550, -900)):
    """Use one continuous frame for every evaluation, including Cycles bump.
    A non-terrain object may use the material without the two attributes.
    In that case the existing object-space inputs remain valid.
    """
    def node(kind, x, y):
        n = tree.nodes.new('ShaderNode' + kind)
        n.location = (origin[0]+x, origin[1]+y)
        return n

    pos = node('Attribute', 0, 0)
    pos.attribute_name = REST_POSITION
    nrm = node('Attribute', 0, -250)
    nrm.attribute_name = REST_NORMAL
    length = node('VectorMath', 200, -250)
    length.operation = 'LENGTH'
    tree.links.new(nrm.outputs['Vector'], length.inputs[0])
    valid = node('Math', 400, -250)
    valid.operation = 'GREATER_THAN'
    valid.inputs[1].default_value = .00001
    tree.links.new(length.outputs['Value'], valid.inputs[0])

    def choose(original, attr, y):
        mix = node('Mix', 620, y)
        mix.data_type = 'VECTOR'
        ports = {p.identifier: p for p in mix.inputs if p.enabled}
        tree.links.new(valid.outputs[0], ports['Factor_Float'])
        tree.links.new(original, ports['A_Vector'])
        tree.links.new(attr.outputs['Vector'], ports['B_Vector'])
        return next(v for v in mix.outputs if v.enabled)

    unit = node('VectorMath', 820, -300)
    unit.operation = 'NORMALIZE'
    tree.links.new(choose(normal, nrm, -300), unit.inputs[0])
    return choose(position, pos, 0), unit.outputs['Vector']



def candidates(tree):
    """Snapshot supported coordinate chains before the usual UV controls are inserted."""
    result = []
    for image in tree.nodes:
        if (image.type != 'TEX_IMAGE' or image.projection != 'FLAT' or image.mute
                or image.extension != 'REPEAT' or (image.image and image.image.source == 'TILED')):
            continue
        vector = image.inputs['Vector']
        chain, seen = [], set()
        while vector.is_linked:
            output = vector.links[0].from_socket
            node = output.node
            if node in seen:
                break
            seen.add(node)
            if node.type == 'UVMAP' or (node.type == 'TEX_COORD' and output.name in {'UV', 'Generated'}):
                result.append((image, tuple(reversed(chain))))
                break
            if node.type == 'MAPPING' or (node.type == 'VECT_MATH' and node.operation in {
                    'MULTIPLY', 'ADD', 'SUBTRACT', 'DIVIDE', 'SCALE'}):
                chain.append(node)
            elif node.type != 'REROUTE':
                break  # Preserve intentionally authored coordinate fields.
            vector = node.inputs[0]
        else:
            if not seen:  # Image Texture with implicit UVs
                result.append((image, ()))
    return result


class Planes:
    """One shared frame and blend per layer. UV rotation acts *within* each plane."""

    def __init__(self, tree, scale, angle, dimensions, origin=(-2800, -900)):
        self.tree, self.link = tree, tree.links.new
        self.x, self.y = origin
        self.count = 0
        self.angle = angle
        self.cache = {}
        coords = self.node('TexCoord')
        self.normal = coords.outputs['Normal']
        self.position, self.reference = surface_frame(
            tree, coords.outputs['Object'], self.normal, (self.x - 1100, self.y))
        normal = self.split(self.reference)
        # Polynomial weights suppress the edge-on projections. Using two
        # conditional mixes also preserves the alpha channel as a scalar.
        weights = [self.math('POWER', self.math('ABSOLUTE', n), 8.) for n in normal]
        xy = self.math('ADD', *weights[:2])
        self.factors = (self.math('DIVIDE', weights[1], xy),
                        self.math('DIVIDE', weights[2], self.math('ADD', xy, weights[2])))
        pos = self.split(self.position)
        self.sign = [self.math('SIGN', v) for v in normal]
        self.sign[1] = self.math('MULTIPLY', self.sign[1], -1.)
        self.uv = []
        # U cross V points outwards, including on the opposite side of the cliff.
        for i, (u, v) in enumerate(((1, 2), (0, 2), (0, 1))):
            plane = self.combine(self.math('MULTIPLY', pos[u], self.sign[i]), pos[v], 0.)
            unit = self.vector('MULTIPLY', plane, (1./dimensions[0], 1./dimensions[1], 1.))
            centered = self.vector('ADD', unit, (.5, .5, 0.))
            self.uv.append(map_coordinates(tree, centered, scale, angle, 'Triplanar ' + 'XYZ'[i],
                                           (self.x + 1500, self.y - 340*i)))

    def node(self, kind):
        node = self.tree.nodes.new('ShaderNode' + kind)
        node.location = (self.x + 180*(self.count // 6), self.y - 220*(self.count % 6))
        self.count += 1
        return node

    def feed(self, port, value):
        if hasattr(value, 'node'):
            self.link(value, port)
        else:
            port.default_value = value

    def math(self, op, a, b=None):
        n = self.node('Math')
        n.operation = op
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs[1], b)
        return n.outputs[0]

    def vector(self, op, a, b=None):
        n = self.node('VectorMath')
        n.operation = op
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs['Scale'] if op == 'SCALE' else n.inputs[1], b)
        return n.outputs['Value' if op == 'DOT_PRODUCT' else 'Vector']

    def split(self, value):
        n = self.node('SeparateXYZ')
        self.link(value, n.inputs[0])
        return tuple(n.outputs)

    def combine(self, *values):
        n = self.node('CombineXYZ')
        for port, val in zip(n.inputs, values):
            self.feed(port, val)
        return n.outputs[0]

    def mix(self, values, scalar=False):
        out = values[0]
        for factor, val in zip(self.factors, values[1:]):
            n = self.node('Mix')
            n.data_type = 'FLOAT' if scalar else 'VECTOR'
            self.link(factor, n.inputs[0])
            a, b = [v for v in n.inputs if v.enabled and v.name in ('A', 'B')]
            self.link(out, a)
            self.link(val, b)
            out = next(v for v in n.outputs if v.enabled)
        return out

    def mapping(self, chain, copy_properties):
        if chain in self.cache:
            return self.cache[chain]
        uv = self.uv
        for source in chain:
            mapped = []
            for coord in uv:
                n = self.tree.nodes.new(source.bl_idname)
                copy_properties(source, n)
                n.location = (coord.node.location.x + 200, coord.node.location.y)
                self.link(coord, n.inputs[0])
                for old, new in zip(list(source.inputs)[1:], list(n.inputs)[1:]):
                    if old.is_linked:
                        self.link(old.links[0].from_socket, new)
                    elif old.enabled and hasattr(old, 'default_value'):
                        new.default_value = old.default_value
                mapped.append(n.outputs['Vector'])
            uv = mapped
        self.cache[chain] = uv
        return uv

    def tangent_normal(self, colors, normal, chain):
        # Decode each tangent perturbation in its own signed object basis.
        # Removing the component along N keeps a flat normal map neutral on slopes.
        slopes = []
        for i, color in enumerate(colors):
            delta = self.vector('SUBTRACT', color, (.5, .5, .5))
            for mapping in reversed(chain):
                if mapping.type == 'MAPPING':
                    turn = self.node('VectorRotate')
                    turn.rotation_type = 'EULER_XYZ'
                    turn.invert = mapping.vector_type != 'TEXTURE'
                    self.link(delta, turn.inputs['Vector'])
                    rot = mapping.inputs['Rotation']
                    self.feed(turn.inputs['Rotation'], rot.links[0].from_socket if rot.is_linked else rot.default_value)
                    delta = turn.outputs[0]
            turn = self.node('VectorRotate')
            turn.rotation_type = 'Z_AXIS'
            self.link(delta, turn.inputs['Vector'])
            self.link(self.angle, turn.inputs['Angle'])
            x, y, z = self.split(turn.outputs[0])
            x = self.math('MULTIPLY', x, self.sign[i])
            axis = self.combine(*((0., x, y), (x, 0., y), (x, y, 0.))[i])
            slopes.append(self.vector('SCALE', axis, self.math('DIVIDE', 1., self.math('MAXIMUM', z, .01))))
        d = self.mix(slopes)
        along = self.vector('SCALE', self.normal, self.vector('DOT_PRODUCT', d, self.normal))
        tangent = self.vector('SUBTRACT', d, along)
        strength = normal.inputs['Strength']
        amount = strength.links[0].from_socket if strength.is_linked else strength.default_value
        result = self.vector('ADD', self.normal, self.vector('SCALE', tangent, amount))
        transform = self.node('VectorTransform')
        transform.vector_type = 'NORMAL'
        transform.convert_from, transform.convert_to = 'OBJECT', 'WORLD'
        self.link(result, transform.inputs['Vector'])
        return self.vector('NORMALIZE', transform.outputs[0])

    def images(self, image, chain, copy_properties):
        coords = self.mapping(chain, copy_properties)
        images = [image]
        for i in (1, 2):
            other = self.node('TexImage')
            copy_properties(image, other)
            for prop in ('image_user', 'texture_mapping', 'color_mapping'):
                copy_properties(getattr(image, prop), getattr(other, prop))
            other.location = (image.location.x, image.location.y - i*330)
            images.append(other)
        for i, (tex, uv) in enumerate(zip(images, coords)):
            tex['tsg_plane'] = 'XYZ'[i]
            self.link(uv, tex.inputs['Vector'])
        return images

    def project(self, image, chain, copy_properties):
        samples = self.images(image, chain, copy_properties)
        for port in ('Color', 'Alpha'):
            destinations = [link.to_socket for link in image.outputs[port].links]
            if not destinations:
                continue
            values = [tex.outputs[port] for tex in samples]
            mixed = None
            for dest in destinations:
                n = dest.node
                if (port == 'Color' and n.type == 'NORMAL_MAP' and n.space == 'TANGENT'
                        and not n.mute and dest.name == 'Color' and n.outputs[0].is_linked):
                    result = self.tangent_normal(values, n, chain)
                    for target in [link.to_socket for link in n.outputs[0].links]:
                        self.link(result, target)
                    continue
                if mixed is None:
                    mixed = self.mix(values, port == 'Alpha')
                self.link(mixed, dest)
```

## ui.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Viewport panel directly exposes modifier inputs."""
import bpy
from . import adaptive_topology as topo
from . import presets, dune_field, wet_shoreline, terrain_layers, extent, preview as performance_ui, terrain_presets
from . import vegetation, mesh_detail, custom_materials, operators, nodes_builder, landscape_masks, layer_materials, road_tools, outcrop, paint_tools, paint_masks, asset_scatter


def draw_dune_controls(layout, mod, *, standalone=False):
    """Also expose the original inputs on Dune Field 1.0.0 objects."""
    ids = nodes_builder.input_ids(mod.node_group)
    sections = [
        ('Dune Field', ('Scale', 'Seed', 'Direction', 'Stretch', 'Bend', 'Crest Smoothness', 'Variation')),
        ('Fine Geometry', ('Ripples', 'Ripple Scale', 'Surface Detail')),
    ]
    if standalone:
        sections.insert(0, ('Terrain', ('Size', 'Resolution', 'Height')))
    for title, names in sections:
        head, body = layout.panel('tsg_dunes_' + names[0], default_closed=False)
        head.label(text=title)
        if body is None:
            continue
        for name in names:
            key = name
            if not standalone:
                key = 'Wind Direction' if name == 'Direction' else dune_field.PREFIX + name
            if key in ids:
                body.prop(getattr(mod.properties.inputs, ids[key]), 'value', text=name)
        if title == 'Fine Geometry':
            body.label(text='Ripples need a dense grid', icon='INFO')


class TSG_PT_panel(bpy.types.Panel):
    bl_label='Terrain Styles'; bl_idname='TSG_PT_panel'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='Terrain'
    def draw(self,context):
        layout=self.layout; obj=context.active_object; mod=operators.modifier(obj)
        if paint_tools.owner(context):
            layout.label(text='Weight Paint')
            layout.template_list('MESH_UL_vgroups', 'tsg_paint_channels', obj, 'vertex_groups',
                                 obj.vertex_groups, 'active_index', rows=4)
            layout.operator('object.tsg_finish_paint', icon='LOOP_BACK')
            return
        scatter = asset_scatter.scatter_modifier(obj)
        if scatter:
            layout.label(text=obj.name, icon='OUTLINER_OB_POINTCLOUD')
            layout.prop(operators.socket(scatter,'Asset'), 'value', text='Asset')
            mask = operators.socket(scatter, 'Mask').value
            layout.operator_menu_enum('object.tsg_scatter_mask','mask',text=mask.removeprefix('GeoScatter_').replace('_',' '))
            draw_inputs(layout, scatter, [('Density','Density / local m²'), ('Size Min','Minimum scale'),
                                          ('Size Max','Maximum scale'), ('Seed','Seed'), ('Follow Slope','Follow slope')])
            layout.operator('object.tsg_scatter_terrain', icon='LOOP_BACK')
            return
        if road_tools.curve_owner(context):
            layout.label(text='Draw on the terrain or edit the curve handles.')
            layout.operator('object.tsg_finish_road', icon='LOOP_BACK')
            return
        layout.operator('mesh.tsg_generate', icon='MESH_GRID')
        terrain_presets.draw(layout, context, mod)
        if not mod and obj and obj.get('tsg_mesh_copy'):
            layout.label(text=obj.name, icon='MESH_DATA')
            if 'tsg_baked_peak' in obj:
                layout.label(text='Displacement is baked into the vertices.')
            if obj.get('tsg_source_object'):
                layout.operator('object.tsg_return_generator', icon='LOOP_BACK')
            return
        if not mod:
            if obj:
                for candidate in obj.modifiers:
                    if candidate.type == 'NODES' and candidate.node_group and candidate.node_group.get('dune_field'):
                        draw_dune_controls(layout, candidate, standalone=True)
                        break
            return
        layout.label(text=obj.name, icon='OBJECT_DATA')
        if operators.TSG_OT_upgrade.poll(context):
            layout.operator('object.tsg_upgrade', text='Upgrade Terrain', icon='FILE_REFRESH')
        preview = vegetation.preview_name(mod)
        if preview:
            title = next((layer.name for layer in obj.tsg_relief.layers
                          if preview == terrain_layers.core.MASK_PREFIX + layer.uid),
                         preview.removeprefix('GeoScatter_'))
            layout.operator('object.tsg_vegetation', text='End Topology Preview' if preview == topo.LEVEL else 'End Mask Preview • ' + title, icon='HIDE_OFF').action = 'END'
        if obj.tsg_landscape.preview_mask:
            layout.prop(obj.tsg_landscape, 'preview_mask', text='Mask Preview', toggle=True, icon='HIDE_OFF')
        header, body = layout.panel('tsg_style_presets', default_closed=True)
        header.label(text='Styles & Presets', icon='PRESET')
        if body:
            label = presets.PRESET_LABELS.get(obj.get('tsg_preset'), 'Select Preset')
            body.operator_menu_enum('object.tsg_preset', 'choice', text=label)
        ids=nodes_builder.input_ids(mod.node_group)
        for title,names in [('Shape',('Size X','Size Y','Vertices X','Vertices Y','Height','Offset')),
                            ('Noise',('Seed','Scale','Detail','Roughness','Lacunarity','Warp','Wind Direction','Ridges')),
                            ('Adjustments',('Island','Coast Irregularity','Terraces','Terrace Step','Erosion Detail','Smooth','Clamp Min','Clamp Max'))]:
            if title == 'Noise' and dune_field.ENABLED in ids and operators.socket(mod, dune_field.ENABLED).value:
                draw_dune_controls(layout, mod)
                continue
            head, box = layout.panel('tsg_shape_' + names[0], default_closed=title != 'Shape')
            head.label(text=title)
            if box is None:
                continue
            if title == 'Shape' and mod.node_group.get('tsg_version', 0) >= 22:
                extent.draw(box, obj)
                if obj.tsg_extent.extend:
                    names = names[4:]
            for name in names:
                ident=ids.get(name)
                if ident: box.prop(getattr(mod.properties.inputs,ident),'value',text=name)
        head, body = layout.panel('tsg_performance', default_closed=True)
        head.label(text='Performance', icon='TIME')
        if body:
            performance_ui.draw(body, obj, mod)
        terrain_layers.draw(layout, obj, mod, preview)
        if topo.ON in ids:
            head, box = layout.panel('tsg_topology', default_closed=True)
            toggle = operators.socket(mod, topo.ON)
            head.prop(toggle, 'value', text=topo.ON)
            if box:
                if topo.SHADE in ids:
                    box.prop(operators.socket(mod, topo.SHADE), 'value', text='Shade Smooth')
                settings = box.column(align=True)
                settings.enabled = toggle.value
                if topo.ROUNDING in ids:
                    settings.prop(operators.socket(mod, topo.ROUNDING), 'value', text='Slope Rounding', slider=True)
                settings.prop(operators.socket(mod, topo.ANGLE), 'value', text='Minimum Edge Slope')
                target = operators.socket(mod, topo.TARGET)
                settings.prop(target, 'value', text='Target Length')
                if target.value == 0:
                    step = max(operators.socket(mod, 'Size ' + k).value /
                               max(1, operators.socket(mod, 'Vertices ' + k).value - 1) for k in 'XY')
                    settings.label(text=f'Auto • {1.5 * step:.4g} terrain units')
                settings.prop(operators.socket(mod, topo.STEPS), 'value', text='Pass Count')
                settings.prop(operators.socket(mod, topo.BUDGET), 'value', text='Max New Vertices')
                settings.label(text='The entire pass is skipped if it exceeds the limit.', icon='INFO')
                active = preview == topo.LEVEL
                row = box.row()
                row.enabled = toggle.value or active
                row.operator('object.tsg_vegetation', text='End Topology Preview' if active else 'Preview Topology',
                             depress=active, icon='MESH_GRID').action = 'TOPOLOGY'
                if active:
                    box.label(text='Blue • original mesh')
                    box.label(text='Turquoise → green → yellow • 1–3')
                    box.label(text='Red → purple • 4–5')
        if not operators.has_landscape(obj):
            draw_surface_settings(layout, obj, mod)


def draw_surface_settings(layout, obj, mod):
    ids = nodes_builder.input_ids(mod.node_group)
    header, mapping = layout.panel('tsg_uv_settings', default_closed=True)
    header.label(text='Terrain UV Mapping')
    if mapping:
        for name in ('UV Scale X', 'UV Scale Y', 'UV Rotation Z'):
            if name in ids:
                mapping.prop(operators.socket(mod, name), 'value', text=name)
    head, box = layout.panel('tsg_surface_settings', default_closed=True)
    head.label(text='Surface Material')
    if box is None:
        return
    key=ids.get('Material'); mat=operators.socket(mod,'Material').value if key else None
    if not obj.material_slots:
        box.operator('object.tsg_setup_surface_slot',icon='MATERIAL')
    else:
        box.template_ID(obj,'active_material',new='material.new')
    if mat and mat.node_tree:
        ramp=mat.node_tree.nodes.get('TSG Height Bands')
        if ramp: box.template_color_ramp(ramp,'color_ramp',expand=True)
        remap=next((n for n in mat.node_tree.nodes if n.bl_idname=='ShaderNodeMapRange' and n.label=='Height range in metres'),None)
        if remap:
            box.prop(remap.inputs['From Min'],'default_value',text='Band min (m)')
            box.prop(remap.inputs['From Max'],'default_value',text='Band max (m)')
        freq=mat.node_tree.nodes.get('TSG Hex Scale')
        width=mat.node_tree.nodes.get('TSG Hex Line Width')
        emission=mat.node_tree.nodes.get('TSG Emission Strength')
        if freq: box.prop(freq.outputs[0],'default_value',text='Hex scale')
        if width: box.prop(width.inputs[1],'default_value',text='Hex threshold')
        if emission: box.prop(emission.inputs[1],'default_value',text='Emission')
        slope=mat.node_tree.nodes.get('TSG Slope Influence'); bump=mat.node_tree.nodes.get('TSG Surface Detail')
        if slope: box.prop(slope.inputs[1],'default_value',text='Slope influence')
        if bump: box.prop(bump.inputs['Strength'],'default_value',text='Surface detail')
        ripple=mat.node_tree.nodes.get('TSG Ripple Strength')
        if ripple: box.prop(ripple.inputs[1],'default_value',text='Sand ripples')


class TSG_PT_water(bpy.types.Panel):
    bl_order = 40
    def draw_header(self, context):
        self.layout.label(text='', icon='MOD_FLUID')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Water'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.modifier(context.active_object) is not None

    def draw(self, context):
        mod = operators.modifier(context.active_object)
        ids = nodes_builder.input_ids(mod.node_group)
        box = self.layout
        names = ['Show Water', 'Water Level', 'Water Scale X', 'Water Scale Y', 'Water Material']
        if not operators.has_independent_masks(context.active_object):
            names.extend(('Grass Shore Fade', 'Stone Band Width', 'Stone Band Fade'))
        draw_inputs(box, mod, [(name, name) for name in names if name in ids])
        if ids.get('Water Material'):
            water=operators.socket(mod,'Water Material').value
            if water and water.node_tree:
                shader=next((n for n in water.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
                if shader:
                    box.label(text='Water surface')
                    box.prop(shader.inputs['Base Color'],'default_value',text='Color')
                    box.prop(shader.inputs['Roughness'],'default_value',text='Roughness')

        if wet_shoreline.ENABLED not in ids:
            box.operator('object.tsg_upgrade', text='Upgrade Terrain for Wet Shoreline', icon='FILE_REFRESH')
            return
        head, body = box.panel('tsg_wet_shoreline', default_closed=True)
        head.label(text='Wet Shoreline', icon='MOD_FLUID')
        if body is None:
            return
        toggle = operators.socket(mod, wet_shoreline.ENABLED)
        body.prop(toggle, 'value', text=wet_shoreline.ENABLED)
        if not operators.socket(mod, 'Show Water').value:
            body.label(text='Turn on Show Water to see wet banks.', icon='INFO')
        mat = context.active_object.active_material
        if toggle.value and mat and not mat.get('tsg_wet_ready'):
            body.operator('object.tsg_prepare_shore', icon='MATERIAL')
        settings = body.column(align=True)
        settings.enabled = toggle.value
        for key, *_ in wet_shoreline.SOCKETS[1:]:
            settings.prop(getattr(mod.properties.inputs, ids[key]), 'value', text=key,
                          slider=key not in {'Wet Width', 'Patch Size'})


def menu_func(self, context):
    self.layout.operator('mesh.tsg_generate', text='Terrain Styles', icon='MESH_GRID')
    self.layout.operator('mesh.tsg_generate', text='Dune Field', icon='MESH_GRID').dunes = True

def material_slot(layout, obj, key, title):
    row = layout.row(align=True)
    row.prop(obj.tsg_landscape, key, text=title)
    row.operator('object.tsg_import_layer_maps', text='', icon='FILE_FOLDER').layer = key
    head, body = layout.panel('tsg_mapping_' + key, default_closed=True)
    head.label(text=title + ' · Mapping', icon='ORIENTATION_LOCAL')
    if body:
        draw_mapping(body, obj.tsg_landscape, obj.active_material, key)


def draw_mapping(layout, settings, mat, key):
    xy, strength = layer_materials.control_nodes(mat, key)
    if key.startswith('outcrop'):
        layout.prop(settings, key + '_size_x')
        layout.prop(settings, key + '_size_y')
    else:
        row = layout.row(align=True)
        for index, axis in enumerate(('X', 'Y')):
            if xy:
                row.prop(xy.inputs[index], 'default_value', text='Scale ' + axis)
            else:
                row.prop(settings, 'xy_' + key, index=index, text='Scale ' + axis)
    rotation = layer_materials.rotation_node(mat, key)
    if rotation:
        layout.prop(rotation.inputs[0], 'default_value', text='Rotation Z (°)')
    else:
        layout.prop(settings, 'rotation_' + key, text='Rotation Z (°)')
        if mat and mat.get('tsg_layered'):
            layout.label(text='Apply Materials to enable rotation', icon='INFO')
    if strength:
        layout.prop(strength.outputs[0], 'default_value', text='Displacement Strength')
        if key != 'all' and not mat.get('tsg_has_offset_' + key):
            layout.label(text='No height source in this layer', icon='INFO')
    else:
        layout.prop(settings, 'strength_' + key, text='Displacement Strength')


def draw_adaptive(layout, context):
    obj = context.active_object
    mat = obj.active_material
    last = obj.modifiers[-1] if obj.modifiers else None
    active = bool(last and last.type == 'SUBSURF' and last.use_adaptive_subdivision)
    if not mesh_detail.output_for(mat):
        layout.label(text='Select a terrain material.', icon='INFO')
        return
    relief = mesh_detail.has_offset(mat)
    if (not active or context.scene.render.engine != 'CYCLES' or not last.show_render
            or not last.show_viewport or (relief and mat.displacement_method == 'BUMP')):
        layout.operator('object.tsg_adaptive_displacement', text='Enable Adaptive Subdivision • Cycles', icon='MOD_SUBSURF')
    if last and last.type == 'SUBSURF':
        layout.prop(last, 'use_adaptive_subdivision', text='Adaptive Subdivision')
    if active:
        layout.prop(last, 'adaptive_space', text='Adaptive Space')
        prop = 'adaptive_pixel_size' if last.adaptive_space == 'PIXEL' else 'adaptive_object_edge_length'
        layout.prop(last, prop)
        layout.prop(last, 'levels', text='Viewport Levels')
        if prop == 'adaptive_pixel_size' and last.adaptive_pixel_size < 1:
            layout.label(text='Memory use rises sharply below 1 px.', icon='ERROR')
        if prop == 'adaptive_pixel_size' and relief and mat.displacement_method != 'BUMP':
            scene = context.scene.cycles
            preview = last.adaptive_pixel_size * scene.preview_dicing_rate
            final = last.adaptive_pixel_size * scene.dicing_rate
            layout.label(text=f'Viewport {preview:g} px  •  Render {final:g} px')
            if max(preview, final) > 4:
                layout.label(text='Try 2–4 px for detailed rocks.', icon='INFO')
        head, limits = layout.panel('tsg_scene_dicing', default_closed=True)
        head.label(text='Cycles • entire scene')
        if limits:
            limits.prop(context.scene.cycles, 'max_subdivisions')
            limits.prop(context.scene.cycles, 'preview_dicing_rate')
            limits.prop(context.scene.cycles, 'dicing_rate')
    box = layout.box()
    box.label(text='Bump & Displacement', icon='MATERIAL')
    box.prop(mat, 'displacement_method', text='Cycles')
    _, strength = layer_materials.control_nodes(mat, 'all')
    if strength and relief:
        box.prop(strength.outputs[0], 'default_value', text='Displacement • Overall Strength')
    style = mat.node_tree.nodes.get('TSG Style Displacement')
    if style and relief:
        box.prop(style.inputs['Scale'], 'default_value', text='Displacement Scale')
        box.prop(style.inputs['Midlevel'], 'default_value', text='Midlevel')
    bump = mat.node_tree.nodes.get('TSG Surface Detail')
    if bump:
        box.prop(bump.inputs['Strength'], 'default_value', text='Bump Strength')
        box.prop(bump.inputs['Distance'], 'default_value', text='Bump Distance')
    if 'tsg_baked_peak' in obj and not relief:
        box.label(text='Relief is already baked into the geometry.', icon='CHECKMARK')
    elif not relief:
        box.label(text='The Displacement output is disconnected.', icon='INFO')
    elif mat.displacement_method == 'BUMP':
        box.label(text='Bump affects shading only.', icon='INFO')
    elif context.scene.render.engine != 'CYCLES':
        box.label(text='Enable Cycles for true displacement.', icon='INFO')


class TSG_PT_detail_mesh(bpy.types.Panel):
    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Surface Detail & Mesh'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_order = 30
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(operators.modifier(obj) or (obj and obj.get('tsg_mesh_copy')))

    def draw_header(self, context):
        self.layout.label(text='', icon='MOD_SUBSURF')

    def draw(self, context):
        obj, layout = context.active_object, self.layout
        layout.enabled = obj.mode == 'OBJECT'
        draw_adaptive(layout, context)
        if not operators.modifier(obj):
            return
        s = obj.tsg_landscape
        box = layout.box()
        box.label(text='Convert Terrain to Mesh', icon='MESH_DATA')
        box.prop(s, 'mesh_mode')
        ready = True
        if s.mesh_mode == 'RELIEF':
            box.prop(s, 'mesh_levels')
            mod = operators.modifier(obj)
            percent = operators.socket(mod, performance_ui.grid.RENDER).value if performance_ui.supported(mod) else 100
            nx, ny = performance_ui.counts(mod, percent)
            factor = 2 ** s.mesh_levels
            count = ((nx - 1) * factor + 1) * ((ny - 1) * factor + 1)
            box.label(text=f'Before subdivision ≈ {count:,} vertices', icon='ERROR' if count > 2000000 else 'INFO')
            box.label(text='Material height will be baked into the vertices.')
            if not mesh_detail.has_offset(obj.active_material):
                ready = False
                box.label(text='Connect Displacement first.', icon='ERROR')
        elif s.mesh_mode == 'ADAPTIVE':
            last = obj.modifiers[-1]
            ready = last.type == 'SUBSURF' and last.use_adaptive_subdivision
            if not ready:
                box.label(text='Enable Adaptive Subdivision first.', icon='INFO')
        else:
            box.label(text='Relief stays in the material.', icon='INFO')
        box.prop(s, 'mesh_hide_source')
        if custom_materials.needs_refresh(obj):
            box.operator('object.tsg_apply_layers', icon='FILE_REFRESH')
            ready = False
        row = box.row()
        row.enabled = ready
        row.operator('object.tsg_convert_mesh', icon='MESH_DATA')



def draw_inputs(layout, mod, names, prefix=''):
    for key, label in names:
        layout.prop(operators.socket(mod, prefix + key), 'value', text=label)


ROCK_INPUTS = [('Rock Slope Start', 'Start slope'), ('Rock Slope Fade', 'Slope fade')]
HIGH_INPUTS = [('Highland Start', 'Start height (m)'), ('Highland Fade', 'Height fade (m)')]
SHORE_INPUTS = [('Beach Width', 'Width on land (m)'), ('Beach Rise', 'Rise above water (m)'),
                ('Shallow Depth', 'Shallow depth (m)')]
BED_INPUTS = [('Bed Start Depth', 'Start depth (m)'), ('Bed Fade Depth', 'Depth fade (m)')]


LOW_INPUTS = [('Lowland Coverage', 'Strength'), ('Lowland Ceiling', 'Full below (m)'),
              ('Lowland Blend Distance', 'Height fade (m)'), ('Lowland Slope Start', 'Full up to slope'),
              ('Lowland Slope Blend', 'Slope fade'), ('Lowland Edge Variation', 'Edge variation (m)'),
              ('Lowland Patch Size', 'Patch size (m)')]


class RegionPanel:
    bl_parent_id = 'TSG_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_landscape(context.active_object)

    def draw_header(self, context):
        self.layout.label(text='', icon='MATERIAL')

    def draw(self, context):
        obj = context.active_object
        layout = self.layout
        mod = operators.modifier(obj)
        if self.zone == 'low' and not operators.has_lowland_texture(obj):
            layout.operator('object.tsg_upgrade', text='Upgrade Terrain')
            return
        settings = obj.tsg_landscape
        if self.zone == 'lowground':
            box = layout.box()
            box.label(text='Lowland to Hill Transition', icon='MOD_MASK')
            fit = box.operator('object.tsg_custom_layer', text='Fit to Terrain', icon='FILE_REFRESH')
            fit.action, fit.zone = 'FIT_GROUND', 'lowground'
            box.prop(settings, 'lowground_height')
            box.prop(settings, 'lowground_fade')
            top = settings.lowground_height + settings.lowground_fade
            box.label(text=f'Mask is zero at and above {top:.2f} m.')
            head, slope = box.panel('tsg_lowground_angle', default_closed=True)
            head.label(text='Slope Limit')
            if slope:
                slope.prop(settings, 'lowground_slope')
                slope.prop(settings, 'lowground_slope_fade')
        if self.zone == 'rock':
            box = layout.box()
            box.prop(settings, 'fill_rock')
            if settings.fill_rock:
                base = next((l.material for l in settings.rock_stack.layers if l.enabled and l.material), None)
                if base:
                    box.label(text='Base • ' + base.name, icon='MATERIAL')
                    box.label(text='No layer mask, 100% strength')
                else:
                    box.label(text='Add and enable a Rock material', icon='INFO')
            draw_inputs(box, mod, [('Rock Slope Start', 'Rock Start'), ('Rock Slope Fade', 'Transition Width')])
        if self.zone == 'low' and not settings.ground and not settings.low and settings.low_stack.layers:
            layout.prop(settings, 'fill_ground')
        custom_materials.draw_material_layers(layout, obj, self.zone)
        layout.operator('object.tsg_apply_layers', icon='FILE_REFRESH')
        # Keep older base slots editable only on terrains that already use them.
        if getattr(settings, self.zone, None) or (self.zone == 'rock' and settings.rock_b):
            head, legacy = layout.panel('tsg_legacy_' + self.zone, default_closed=True)
            head.label(text='Original Base')
            if legacy:
                material_slot(legacy, obj, self.zone, self.base_title)
                if self.zone == 'rock' and settings.rock_b:
                    material_slot(legacy, obj, 'rock_b', 'Rock B')
                    mat = obj.active_material
                    if mat and mat.get('tsg_layered'):
                        for name, label, _ in layer_materials.ROCK_MIX_CONTROLS:
                            node = mat.node_tree.nodes.get(name)
                            if node:
                                legacy.prop(node.outputs[0], 'default_value', text=label)
        if not self.fields or self.zone == 'rock':
            return
        head, body = layout.panel('tsg_distribution_' + self.zone, default_closed=True)
        head.label(text='Coverage & Transitions', icon='MOD_MASK')
        if body:
            body.use_property_split = True
            draw_inputs(body, mod, self.fields)
            if self.zone == 'beach':
                if landscape_masks.BEACH_BLEND in nodes_builder.input_ids(mod.node_group):
                    body.prop(operators.socket(mod, landscape_masks.BEACH_BLEND), 'value',
                              text='Terrain Blend', slider=True)
                else:
                    body.operator('object.tsg_upgrade', text='Upgrade Terrain for Terrain Blend')


class TSG_PT_custom_rock(RegionPanel, bpy.types.Panel):
    bl_order = 20
    bl_label = 'Custom Material Rock'
    zone, base_title, fields = 'rock', 'Rock A', ROCK_INPUTS

    def draw(self, context):
        super().draw(context)
        if operators.has_thermal(context.active_object):
            head, body = self.layout.panel('tsg_scree_surface', default_closed=True)
            head.label(text='Thermal Scree')
            if body:
                material_slot(body, context.active_object, 'scree', 'Scree')
                draw_inputs(body, operators.modifier(context.active_object),
                            [('Deposit Start', 'Threshold (m)'), ('Deposit Fade', 'Fade (m)')])
                body.operator('object.tsg_apply_layers')


class TSG_PT_custom_beach(RegionPanel, bpy.types.Panel):
    bl_order = 21
    bl_label = 'Custom Material Beach'
    zone, base_title, fields = 'beach', 'Beach', SHORE_INPUTS

    @classmethod
    def poll(cls, context):
        return (super().poll(context) and
                operators.socket(operators.modifier(context.active_object), 'Show Water').value)

    def draw(self, context):
        super().draw(context)
        head, body = self.layout.panel('tsg_submerged_surface', default_closed=True)
        head.label(text='Underwater Bed')
        if body:
            material_slot(body, context.active_object, 'bed', 'Bed')
            draw_inputs(body, operators.modifier(context.active_object), BED_INPUTS)
            body.operator('object.tsg_apply_layers')


class TSG_PT_custom_lowlands(RegionPanel, bpy.types.Panel):
    bl_order = 22
    bl_label = 'Custom Materials Lowlands'
    zone, base_title, fields = 'low', 'Lowlands', LOW_INPUTS

    def draw(self, context):
        obj, layout = context.active_object, self.layout
        mod = operators.modifier(obj)
        super().draw(context)
        if 'Runoff Texture Strength' in nodes_builder.input_ids(mod.node_group):
            head, body = layout.panel('tsg_runoff_material', default_closed=True)
            head.label(text='Runoff Channels')
            if body:
                material_slot(body, obj, 'runoff', 'Runoff')
                draw_inputs(body, mod, [('Runoff Texture Strength', 'Coverage')])
                body.operator('object.tsg_apply_layers')
        head, body = layout.panel('tsg_shared_ground', default_closed=True)
        head.label(text='Ground & Shared Settings', icon='WORLD')
        if body:
            material_slot(body, obj, 'ground', 'Ground')
            draw_mapping(body, obj.tsg_landscape, obj.active_material, 'all')
            draw_surface_settings(body, obj, mod)
            body.operator('object.tsg_apply_layers')
            if operators.TSG_OT_restore_surface.poll(context):
                body.operator('object.tsg_restore_surface', icon='LOOP_BACK')
        if obj.tsg_landscape.layers:
            head, body = layout.panel('tsg_old_layers', default_closed=True)
            head.label(text='Existing Global Materials')
            if body:
                custom_materials.draw_material_layers(body, obj, 'global')
                body.operator('object.tsg_apply_layers')


class TSG_PT_custom_lowground(RegionPanel, bpy.types.Panel):
    bl_order = 23
    bl_label = 'Custom Material LowGround'
    zone, base_title, fields = 'lowground', 'LowGround', ()


class TSG_PT_custom_highlands(RegionPanel, bpy.types.Panel):
    bl_order = 24
    bl_label = 'Custom Materials Highlands'
    zone, base_title, fields = 'high', 'Highlands', HIGH_INPUTS


class TSG_PT_scatter_masks(bpy.types.Panel):
    bl_order = 80
    def draw_header(self, context):
        self.layout.label(text='', icon='GROUP_VERTEX')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Geo-Scatter Vertex Groups'
    bl_idname = 'TSG_PT_scatter_masks'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_independent_masks(context.active_object)

    def draw(self, context):
        obj = context.active_object
        layout = self.layout
        mod = operators.modifier(obj)
        updated = 'Grass Soft Rock' in nodes_builder.input_ids(mod.node_group)
        if operators.TSG_OT_upgrade.poll(context):
            layout.operator('object.tsg_upgrade', text='Upgrade Terrain for Beach Exclusion', icon='FILE_REFRESH')
        if not vegetation.ready(mod):
            return
        current = vegetation.preview_name(mod)
        if vegetation.TSG_OT_clean_vegetation_groups.poll(context):
            layout.operator('object.tsg_clean_vegetation_groups', icon='GROUP_VERTEX')

        def preview(body, key, name):
            active = current == name
            op = body.operator('object.tsg_vegetation', text='End Mask Preview' if active else 'Preview Mask',
                               depress=active, icon='HIDE_OFF')
            op.action = key

        def coverage(body, prefix):
            body.prop(operators.socket(mod, prefix + 'Density'), 'value', text='Overall Density', slider=True)
            if updated:
                body.prop(operators.socket(mod, prefix + 'Soft Rock'), 'value', text='Smooth Transition to Rock')
                if operators.socket(mod, prefix + 'Soft Rock').value:
                    col = body.column(align=True)
                    draw_inputs(col, mod, [('Rock Reach', 'Rock Overlap'), ('Rock Fade', 'Transition Width')], prefix)
                    col.label(text='Negative overlap leaves a gap.', icon='INFO')

        def noise(body, prefix):
            body.prop(operators.socket(mod, prefix + 'Noise'), 'value', text='Density Noise')
            if not operators.socket(mod, prefix + 'Noise').value:
                return
            box = body.box()
            if updated:
                box.prop(operators.socket(mod, prefix + 'Noise Strength'), 'value', text='Noise Strength', slider=True)
            draw_inputs(box, mod, [('Scale', 'Noise Scale'), ('Detail', 'Detail'), ('Seed', 'Seed')], prefix)
            header, advanced = box.panel('tsg_noise_advanced_' + prefix.strip(), default_closed=True)
            header.label(text='Noise Transition Shape')
            if advanced:
                row = advanced.row(align=True)
                draw_inputs(row, mod, [('From', 'From'), ('To', 'To')], prefix)
                draw_inputs(advanced, mod, [('Falloff', 'Transition Margin')], prefix)
                ease = operators.socket(mod, prefix + 'Ease').value
                op = 'object.tsg_grass_easing' if prefix == 'Grass ' else 'object.tsg_vegetation_easing'
                advanced.operator_menu_enum(op, 'ease', text=vegetation.EASE_ITEMS[ease][1])
                draw_inputs(advanced, mod, [('Invert', 'Invert Noise'), ('Variation', 'Irregularity')], prefix)

        shared = []
        if operators.socket(mod, 'Show Water').value:
            shared.append(('Grass Shore Fade', 'Waterline Fade (m)'))
        if operators.socket(mod, 'Road Curve').value:
            draw_inputs(layout, mod, [('Road Scatter Margin', 'Road Clearance (m)')])
        if operators.socket(mod, 'Show Outcrop').value:
            shared.append(('Outcrop Grass Clearance', 'Rock Outcrop Clearance'))
        if shared:
            box = layout.box()
            box.label(text='Grass and LowGround')
            draw_inputs(box, mod, shared)

        if mod.node_group.get('tsg_version', 0) >= 25:
            head, body = layout.panel('tsg_scatter_dry_grass', default_closed=False)
            head.label(text='Grass • All Dry Land', icon='GROUP_VERTEX')
            if body:
                body.label(text=landscape_masks.DRY_GRASS)
                preview(body, 'DRY_GRASS', landscape_masks.DRY_GRASS)
                if mod.node_group.get('tsg_version', 0) >= 26:
                    draw_inputs(body, mod, [(landscape_masks.WATER_FADE, 'Water Fade (m)'),
                                            (landscape_masks.ROAD_FADE, 'Road Fade (m)')])
                if mod.node_group.get('tsg_version', 0) >= 27:
                    exclude = operators.socket(mod, landscape_masks.EXCLUDE_BEACH)
                    body.prop(exclude, 'value', text='Exclude Beach')
                    if exclude.value:
                        body.prop(operators.socket(mod, landscape_masks.FOLLOW_BEACH_BLEND),
                                  'value', text='Follow Terrain Blend')
                        if not operators.socket(mod, 'Show Water').value:
                            body.label(text='Enable Show Water to see the beach.', icon='INFO')

        head, body = layout.panel('tsg_scatter_grass', default_closed=False)
        head.label(text='Grass', icon='GROUP_VERTEX')
        if body:
            body.label(text=landscape_masks.GRASS)
            preview(body, 'GRASS', landscape_masks.GRASS)
            if updated:
                coverage(body, 'Grass ')
                noise(body, 'Grass ')
        head, body = layout.panel('tsg_scatter_lowground', default_closed=False)
        head.label(text='LowGround', icon='GROUP_VERTEX')
        if body:
            body.label(text=landscape_masks.LOWGROUND)
            preview(body, 'LOWGROUND', landscape_masks.LOWGROUND)
            coverage(body, 'Vegetation ')
            noise(body, 'Vegetation ')
            body.separator()
            body.label(text='Height and Slope')
            body.operator('object.tsg_vegetation', text='Fit to Terrain', icon='FILE_REFRESH').action = 'FIT'
            copy = body.row()
            settings = obj.tsg_landscape
            copy.enabled = bool(settings.lowground_stack.layers or
                                any(settings.is_property_set(key) for _, key in vegetation.PROFILE))
            copy.operator('object.tsg_vegetation', text='Copy from LowGround Texture', icon='MATERIAL').action = 'COPY'
            draw_inputs(body, mod, [('Height', 'Full Coverage Up To (m)'),
                                    ('Fade', 'Uphill Fade (m)')], 'Vegetation ')
            top = sum(operators.socket(mod, 'Vegetation ' + k).value for k in ('Height', 'Fade'))
            body.label(text=f'Mask is zero at and above {top:.2f} m.')
            header, angles = body.panel('tsg_vegetation_slope', default_closed=True)
            from math import degrees
            end_angle = min(90., degrees(sum(operators.socket(mod, k).value
                                  for k in ('Vegetation Slope', 'Vegetation Slope Fade'))))
            header.label(text=f'Slope Limit • ends at {end_angle:.1f}°')
            if angles:
                draw_inputs(angles, mod, [('Slope', 'Full Strength Up to Slope'), ('Slope Fade', 'Slope Fade')], 'Vegetation ')


class TSG_PT_roads(bpy.types.Panel):
    bl_order = 50
    def draw_header(self, context):
        self.layout.label(text='', icon='CURVE_PATH')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Roads'
    bl_idname = 'TSG_PT_roads'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'

    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_roads(context.active_object)

    def draw(self, context):
        layout = self.layout
        mod = operators.modifier(context.active_object)
        source = operators.socket(mod, 'Road Curve')
        layout.prop(source, 'value', text='Road Curve')
        curve = source.value
        if curve and curve.type != 'CURVE':
            layout.label(text='Choose a Bézier, NURBS or Poly curve', icon='ERROR')
        row = layout.row(align=True)
        row.operator('object.tsg_draw_road', text='Draw Road', icon='GREASEPENCIL').tool = 'DRAW'
        row.operator('object.tsg_draw_road', text='Curve Pen', icon='CURVE_BEZCURVE').tool = 'PEN'
        draw_inputs(layout, mod, [('Road Width', 'Width (m)'), ('Road Feather', 'Edge fade (m)')])
        head, body = layout.panel('tsg_road_materials', default_closed=False)
        head.label(text='Road Surface')
        if body:
            obj = context.active_object
            for key, title in (('road', 'Road A'), ('road_b', 'Road B')):
                material_slot(body, obj, key, title)
            if mod.node_group.get('tsg_version', 0) < 16:
                body.operator('object.tsg_upgrade', text='Upgrade Terrain for Road Shoulders')
            body.operator('object.tsg_apply_layers', icon='MATERIAL')
            mat = obj.active_material
            if mat and mat.get('tsg_layered'):
                for name, label, _ in layer_materials.ROAD_MIX_CONTROLS:
                    node = mat.node_tree.nodes.get(name)
                    if node:
                        body.prop(node.outputs[0], 'default_value', text=label)
        head, body = layout.panel('tsg_road_scatter', default_closed=True)
        head.label(text='Geo-Scatter')
        if body:
            draw_inputs(body, mod, [('Road Scatter Margin', 'Extra margin (m)'),
                                    ('Road Includes Rock Slopes', 'Include rock slopes in Road')])



class TSG_PT_outcrop(bpy.types.Panel):
    bl_order = 60
    def draw_header(self, context):
        self.layout.label(text='', icon='MESH_ICOSPHERE')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Rock Outcrop'
    bl_idname = 'TSG_PT_outcrop'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'

    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_outcrop(context.active_object)

    def draw(self, context):
        obj, layout = context.active_object, self.layout
        mod = operators.modifier(obj)
        visible = operators.socket(mod, 'Show Outcrop')
        ready = layer_materials.rotation_node(obj.active_material, 'outcrop') is not None
        modern = operators.has_outcrop_curve(obj)
        follow = modern and operators.socket(mod, 'Outcrop Use Curve').value
        if modern:
            row = layout.row(align=True)
            row.operator('object.tsg_draw_outcrop', text='Draw Rock Ridge', icon='GREASEPENCIL').tool = 'DRAW'
            row.operator('object.tsg_draw_outcrop', text='Curve Pen', icon='CURVE_BEZCURVE').tool = 'PEN'
            layout.prop(operators.socket(mod, 'Outcrop Use Curve'), 'value', text='Follow Curve')
            if follow:
                source = operators.socket(mod, 'Outcrop Curve')
                layout.prop(source, 'value', text='Ridge Curve')
                if source.value and source.value.type != 'CURVE':
                    layout.label(text='Use a centreline Curve without bevel', icon='ERROR')
        if not ready and not visible.value and not follow:
            layout.operator('object.tsg_apply_outcrop', text='Add Rock Outcrop', icon='ADD').enable = True
        else:
            layout.prop(visible, 'value', text='Show Rock Outcrop')
        if not visible.value:
            return
        row = layout.row(align=True)
        style = operators.socket(mod, 'Outcrop Shape').value
        for i, name in enumerate(outcrop.SHAPES):
            row.operator('object.tsg_outcrop_shape', text=name, depress=i == style).shape = i
        if follow:
            draw_inputs(layout, mod, [('Outcrop Width','Ridge Width (m)')])
        else:
            draw_inputs(layout, mod, [('Outcrop Size X','Size X (m)'), ('Outcrop Size Y','Size Y (m)'),
                        ('Outcrop Center X','Center X (m)'), ('Outcrop Center Y','Center Y (m)'),
                        ('Outcrop Rotation','Rotation Z')])
        draw_inputs(layout, mod, [('Outcrop Height','Height (m)'),
            ('Outcrop Ruggedness','Ruggedness'), ('Outcrop Seed','Seed'),
            ('Outcrop Texture Fade','Texture edge blend'),
            ('Outcrop Grass Clearance','Extra grass margin' if operators.has_rock_layers(obj) else 'Grass exclusion')])
        layered = operators.has_rock_layers(obj)
        slots = layer_materials.ROCK_LAYERS if layered else layer_materials.ROCK_LAYERS[:1]
        for key, title in slots:
            row = layout.row(align=True)
            row.prop(obj.tsg_landscape, key, text=title)
            row.operator('object.tsg_import_layer_maps', text='', icon='FILE_FOLDER').layer = key
        layout.operator('object.tsg_apply_outcrop', text='Apply Rock Materials', icon='MATERIAL')
        if layered:
            zones = layout.box()
            draw_inputs(zones, mod, [('Outcrop Foot End','Foot ends (0–1)'),
                        ('Outcrop Summit Start','Summit starts (0–1)'), ('Outcrop Zone Fade','Height blend'),
                        ('Outcrop Wall Slope','Wall slope')])
        box = layout.box()
        if layered:
            box.prop(obj.tsg_landscape, 'rock_mapping', text='Mapping')
        draw_mapping(box, obj.tsg_landscape, obj.active_material,
                     obj.tsg_landscape.rock_mapping if layered else 'outcrop')


class TSG_PT_processes(bpy.types.Panel):
    bl_order = 10
    def draw_header(self, context):
        self.layout.label(text='', icon='IMAGE_DATA')

    bl_parent_id = 'TSG_PT_panel'
    bl_idname = 'TSG_PT_processes'
    bl_label = 'Heightmap Generator'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_thermal(context.active_object)

    def draw(self, context):
        mod = operators.modifier(context.active_object)
        layout = self.layout
        box = layout.column()
        settings = context.active_object.tsg_heightmap
        for key in ('terrain_type', 'seed', 'detail_seed', 'ridges', 'valleys', 'resolution'):
            box.prop(settings, key)
        alpine = settings.terrain_type == 'ALPINE'
        if alpine or settings.terrain_type == 'VALLEY':
            head, body = layout.panel('tsg_valley_shape', default_closed=False)
            head.label(text='Ridge Shape' if alpine else 'Valley Shape')
            if body:
                body.prop(settings, 'ridge_guide' if alpine else 'guide')
                row = body.row(align=True)
                row.operator('object.tsg_draw_valley', text='Draw Ridge' if alpine else 'Draw Valley').tool = 'DRAW'
                row.operator('object.tsg_draw_valley', text='Curve Pen').tool = 'PEN'
                for key in (('crest_height','ridge_width','sharpness') if alpine else ('floor_width','carve_depth','bank_angle')):
                    body.prop(settings, key)
            box = layout.column()
        if 'Runoff Image' in nodes_builder.input_ids(mod.node_group):
            box.prop(settings, 'erosion_depth')
        else:
            box.operator('object.tsg_upgrade', text='Upgrade Terrain for Runoff')
        box.operator('object.tsg_generate_heightmap')
        box.operator('object.tsg_export_heightmap', text='Export 16-bit PNG')
        layout.operator('object.tsg_export_final_heightmap', icon='EXPORT')
        layout.operator('object.tsg_load_heightmap', icon='FILE_FOLDER')
        source = operators.socket(mod, 'Heightmap Image')
        layout.prop(source, 'value', text='Heightmap')
        if source.value:
            if extent.needs_raster_fit(mod.node_group):
                layout.operator('object.tsg_fit_heightmap', icon='FULLSCREEN_ENTER')
            draw_inputs(layout, mod, [('Heightmap Replace', 'Replace base elevation'),
                        ('Heightmap Strength', 'Map influence'), ('Heightmap Relief', 'Height range (m)'),
                        ('Heightmap Midlevel', 'Zero level'), ('Heightmap Flip Y', 'Flip Y')])
        header, box = layout.panel('tsg_heightmap_erosion', default_closed=True)
        header.label(text='Thermal Erosion')
        if box is None:
            return
        draw_inputs(box, mod, [('Thermal Steps', 'Thermal steps')])
        if operators.socket(mod, 'Thermal Steps').value:
            draw_inputs(box, mod, [('Talus Angle', 'Talus angle'), ('Transport Rate', 'Transport rate')])
            for prefix, label in (('', 'Scree material'), ('Scatter ', 'Geo-Scatter')):
                box.label(text=label)
                draw_inputs(box, mod, [('Deposit Start', 'Threshold (m)'), ('Deposit Fade', 'Fade (m)')], prefix)

class TSG_PT_paint_scatter(bpy.types.Panel):
    bl_order = 70
    def draw_header(self, context):
        self.layout.label(text='', icon='BRUSH_DATA')

    bl_parent_id = 'TSG_PT_panel'
    bl_idname = 'TSG_PT_paint_scatter'
    bl_label = 'Paint & Scatter'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_paint(context.active_object)

    def draw(self, context):
        terrain = context.active_object
        mod, layout = operators.modifier(terrain), self.layout
        settings = terrain.tsg_landscape
        if not paint_tools.guide_of(terrain):
            layout.prop(settings, 'paint_resolution')
        draw_inputs(layout, mod, [('Use Painted Masks','Use painted masks')])
        grid = layout.grid_flow(columns=2, align=True, even_columns=True)
        for key, title in paint_masks.CHANNELS:
            grid.operator('object.tsg_paint_weights', text=title, icon='BRUSH_DATA').channel = key
        draw_inputs(layout, mod, [('Paint Surface Clears Grass','Painted surface clears grass')])
        material_slot(layout, terrain, 'painted', 'Painted Surface')
        layout.operator('object.tsg_apply_layers')
        box = layout.box()
        box.label(text='Native asset scatter')
        box.prop(settings, 'scatter_asset')
        box.prop(settings, 'asset_mask')
        box.operator('object.tsg_scatter_asset', icon='ADD')


CLASSES = (TSG_PT_panel, TSG_PT_processes, TSG_PT_custom_rock, TSG_PT_custom_beach,
           TSG_PT_custom_lowlands, TSG_PT_custom_lowground, TSG_PT_custom_highlands, TSG_PT_detail_mesh,
           TSG_PT_water, TSG_PT_roads, TSG_PT_outcrop, TSG_PT_paint_scatter, TSG_PT_scatter_masks)
```

## vegetation.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geo-Scatter LowGround controls and non-destructive viewport weight preview."""
import bpy
from . import adaptive_topology as topo
from bpy.props import EnumProperty
from . import landscape_masks as masks, nodes_builder, custom_materials

EASING = ('LINEAR', 'SMOOTHSTEP', 'SMOOTHERSTEP')
EASE_ITEMS = [(x, y, '') for x, y in zip(EASING, ('Linear', 'Smooth', 'Smoother'))]
PROFILE = (('Height', 'lowground_height'), ('Fade', 'lowground_fade'),
           ('Slope', 'lowground_slope'), ('Slope Fade', 'lowground_slope_fade'))
NOISE = (('From', 'mask_min'), ('To', 'mask_max'), ('Falloff', 'falloff'),
         ('Invert', 'invert'), ('Variation', 'noise_amount'), ('Scale', 'noise_scale'),
         ('Detail', 'noise_detail'), ('Seed', 'noise_seed'))
_views = {}


def ready(mod):
    return bool(mod and masks.PREVIEW_ON in nodes_builder.input_ids(mod.node_group))


def set_profile(context, obj, mode):
    from .operators import modifier, set_input
    mod = modifier(obj)
    settings = obj.tsg_landscape
    if mode == 'FIT':
        limits = custom_materials.lowground_range(context, obj)
        if not limits:
            return False
        for key, value in zip(('Height', 'Fade'), limits):
            set_input(mod, 'Vegetation ' + key, value)
    else:
        for key, prop in PROFILE:
            set_input(mod, 'Vegetation ' + key, getattr(settings, prop))
        stack = settings.lowground_stack
        if mode == 'COPY' and stack.layers:
            layer = stack.layers[min(stack.active_index, len(stack.layers) - 1)]
            noise = layer.mask_mode == 'NOISE'
            set_input(mod, 'Vegetation Noise', noise)
            if noise:
                for key, prop in NOISE:
                    set_input(mod, 'Vegetation ' + key, getattr(layer, prop))
                set_input(mod, 'Vegetation Ease', EASING.index(layer.easing))
    obj.update_tag(refresh={'OBJECT', 'DATA'})
    return True


def initialize(context, obj):
    settings = obj.tsg_landscape
    use_existing = any(settings.is_property_set(k) for _, k in PROFILE[:2])
    if not use_existing:
        set_profile(context, obj, 'FIT')
    else:
        set_profile(context, obj, 'PROFILE')


def preview_name(mod):
    from .operators import socket
    if not ready(mod) or not socket(mod, masks.PREVIEW_ON).value:
        return ''
    mat = socket(mod, masks.PREVIEW_MAT).value
    return mat.get('tsg_weight_preview', '') if mat else ''


def weight_material(name):
    for mat in bpy.data.materials:
        if mat.get('tsg_weight_preview') == name and mat.node_tree:
            return mat
    mat = bpy.data.materials.new('TSG • Preview • ' + name)
    mat['tsg_weight_preview'] = name
    tree = mat.node_tree
    tree.nodes.clear()
    node = tree.nodes.new('ShaderNodeAttribute')
    node.attribute_name = name
    node.attribute_type = 'GEOMETRY'
    node.location = (-480, 0)
    emit = tree.nodes.new('ShaderNodeEmission')
    emit.location = (-220, 0)
    out = tree.nodes.new('ShaderNodeOutputMaterial')
    signal = node.outputs['Fac']
    if name == topo.LEVEL:
        node.location.x = -1050
        scale = tree.nodes.new('ShaderNodeMath')
        scale.operation = 'MULTIPLY'
        scale.inputs[1].default_value = 0.2
        scale.location = (-820, 0)
        tree.links.new(signal, scale.inputs[0])
        ramp = tree.nodes.new('ShaderNodeValToRGB')
        ramp.location = (-585, 0)
        ramp.color_ramp.interpolation = 'CONSTANT'
        stops = ramp.color_ramp.elements
        stops.remove(stops[1])
        stops[0].color = (0.008, 0.035, 0.16, 1)
        for pos, rgb in ((.1, (0,.7,1)), (.3, (.05,.85,.2)), (.5, (1,.68,.01)),
                         (.7, (1,.045,.01)), (.9, (.68,.02,.95))):
            stops.new(pos).color = (*rgb, 1)
        tree.links.new(scale.outputs[0], ramp.inputs[0])
        signal = ramp.outputs['Color']
    tree.links.new(signal, emit.inputs['Color'])
    tree.links.new(emit.outputs[0], out.inputs['Surface'])
    return mat


def stop_preview(obj):
    from .operators import modifier, set_input
    mod = modifier(obj)
    if not ready(mod):
        return
    set_input(mod, masks.PREVIEW_ON, False)
    set_input(mod, masks.PREVIEW_MAT, None)
    obj.update_tag(refresh={'OBJECT', 'DATA'})
    # Only restore shading if this operator changed it and the artist has
    # not switched modes in the meantime.
    previous = _views.pop(obj.session_uid, None)
    if previous:
        ptr, mode = previous
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D' and area.as_pointer() == ptr:
                    shading = area.spaces.active.shading
                    if shading.type == 'MATERIAL':
                        shading.type = mode


def toggle_preview(context, obj, name):
    """Share the viewport override between terrain, topology and vegetation."""
    from .operators import modifier, set_input
    mod = modifier(obj)
    if not name or preview_name(mod) == name:
        stop_preview(obj)
        return
    if obj.tsg_landscape.preview_mask:
        obj.tsg_landscape.preview_mask = False
    set_input(mod, masks.PREVIEW_MAT, weight_material(name))
    set_input(mod, masks.PREVIEW_ON, True)
    obj.update_tag(refresh={'OBJECT', 'DATA'})
    if not bpy.app.background and context.area and context.area.type == 'VIEW_3D':
        shading = context.space_data.shading
        if shading.type in {'SOLID','WIREFRAME'}:
            _views[obj.session_uid] = (context.area.as_pointer(), shading.type)
            shading.type = 'MATERIAL'


class TSG_OT_vegetation(bpy.types.Operator):
    bl_idname = 'object.tsg_vegetation'
    bl_label = 'Geo-Scatter • Vegetation'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[
        ('FIT', 'Fit to Terrain', 'Recalculate the boundary and transition from terrain heights'),
        ('COPY', 'Copy from LowGround', 'Copy height, slope and optional noise from the selected LowGround layer once'),
        ('GRASS', 'Grass', 'Show actual Grass weights in the viewport'),
        ('LOWGROUND', 'LowGround', 'Show actual LowGround weights in the viewport'),
        ('END', 'End Mask Preview', 'Restore Original Material'),
        ('TOPOLOGY', 'Preview Topology', 'Show Slope Subdivision'),
        ('DRY_GRASS', 'Grass • All Dry Land', 'Show all terrain outside water and roads')])

    @classmethod
    def description(cls, context, props):
        return {'TOPOLOGY': 'Show the number of subdivision passes on slopes', 'FIT': 'Recalculate heights for vegetation only', 'COPY': 'Copy height, slope and noise from the selected LowGround layer'}.get(
            props.action, 'Toggle weight preview in the viewport')

    @classmethod
    def poll(cls, context):
        from .operators import modifier
        return ready(modifier(context.active_object))

    def execute(self, context):
        obj = context.active_object
        if self.action in {'FIT', 'COPY'}:
            if not set_profile(context, obj, self.action):
                self.report({'WARNING'}, 'Terrain height is missing.')
                return {'CANCELLED'}
            return {'FINISHED'}
        names = {'GRASS': masks.GRASS, 'LOWGROUND': masks.LOWGROUND, 'DRY_GRASS': masks.DRY_GRASS,
                 'TOPOLOGY': topo.LEVEL, 'END': ''}
        toggle_preview(context, obj, names[self.action])
        return {'FINISHED'}


class TSG_OT_vegetation_easing(bpy.types.Operator):
    bl_idname = 'object.tsg_vegetation_easing'
    bl_label = 'Mask Transition'
    bl_options = {'REGISTER','UNDO'}
    ease: EnumProperty(items=EASE_ITEMS)

    def execute(self, context):
        from .operators import modifier, set_input
        obj = context.active_object
        mod = modifier(obj)
        if not ready(mod):
            return {'CANCELLED'}
        set_input(mod, 'Vegetation Ease', EASING.index(self.ease))
        obj.update_tag()
        return {'FINISHED'}


class TSG_OT_grass_easing(bpy.types.Operator):
    bl_idname = 'object.tsg_grass_easing'
    bl_label = 'Grass Noise Transition'
    bl_options = {'REGISTER', 'UNDO'}
    ease: EnumProperty(items=EASE_ITEMS)

    def execute(self, context):
        from .operators import modifier, set_input
        obj = context.active_object
        mod = modifier(obj)
        if not ready(mod) or 'Grass Ease' not in nodes_builder.input_ids(mod.node_group):
            return {'CANCELLED'}
        set_input(mod, 'Grass Ease', EASING.index(self.ease))
        obj.update_tag()
        return {'FINISHED'}


class TSG_OT_clean_vegetation_groups(bpy.types.Operator):
    bl_idname = 'object.tsg_clean_vegetation_groups'
    bl_label = 'Remove Legacy Vertex Groups'
    bl_description = 'Remove old empty generator groups. Original Geometry Nodes named attributes remain available'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from .operators import LEGACY_MASKS, modifier
        obj = context.active_object
        # The procedural base has no authored vertices. Never prune a user mesh.
        return bool(ready(modifier(obj)) and obj.mode == 'OBJECT' and not obj.data.vertices
                    and obj.data.users == 1 and any(g.name in LEGACY_MASKS and not g.lock_weight
                                                   for g in obj.vertex_groups))

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event,
            message='Systems using the old vertex groups may need to be reassigned.')

    def execute(self, context):
        from .operators import LEGACY_MASKS
        obj = context.active_object
        for group in reversed(list(obj.vertex_groups)):
            if group.name in LEGACY_MASKS and not group.lock_weight:
                obj.vertex_groups.remove(group)
        obj.update_tag(refresh={'OBJECT', 'DATA'})
        return {'FINISHED'}


CLASSES = (TSG_OT_vegetation, TSG_OT_vegetation_easing, TSG_OT_grass_easing, TSG_OT_clean_vegetation_groups)
```

## vegetation_edges.py

```python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared rock boundary with two independent vegetation profiles."""
from . import landscape_masks as masks

GRASS = 'Grass '
LOW = 'Vegetation '
PREFIXES = (GRASS, LOW)
SOCKETS = [(name.replace(LOW, GRASS, 1), kind, 37 if name == 'Vegetation Seed' else default, lo, hi)
           for name, kind, default, lo, hi in masks.VEGETATION_SOCKETS
           if name[len(LOW):] in {'Density', 'Noise', 'From', 'To', 'Falloff', 'Ease',
                                  'Invert', 'Variation', 'Scale', 'Detail', 'Seed'}]
for prefix in PREFIXES:
    SOCKETS.extend([
        (prefix + 'Soft Rock', 'NodeSocketBool', True, None, None),
        (prefix + 'Rock Reach', 'NodeSocketFloat', .3, -1000., 1000.),
        (prefix + 'Rock Fade', 'NodeSocketFloat', .8, .001, 1000.),
        (prefix + 'Noise Strength', 'NodeSocketFloat', 1., 0., 1.),
    ])


def noise_pattern(title, lg, new, plug, calc, ramp, choose):
    pattern = new('ShaderNodeTexNoise', title + ' patches', 1)
    pattern.noise_dimensions = '4D'
    plug(new('GeometryNodeInputPosition', 'Terrain-local coordinates', 0).outputs[0], pattern.inputs['Vector'])
    plug(calc('MULTIPLY', 'Seed offset', 0, lg('Seed'), .731), pattern.inputs['W'])
    plug(lg('Scale'), pattern.inputs['Scale'])
    plug(lg('Detail'), pattern.inputs['Detail'])
    noise_value = pattern.outputs['Fac']
    offset = calc('MULTIPLY', 'Noise variation', 3, lg('Variation'),
                  calc('SUBTRACT', 'Centred noise', 2, noise_value, .5))
    value = calc('ADD', 'Noise signal', 4, noise_value, offset)
    lo = calc('SUBTRACT', 'Noise lower bound', 4,
              calc('MINIMUM', 'Noise minimum', 3, lg('From'), lg('To')), lg('Falloff'))
    hi = calc('ADD', 'Noise upper bound', 4,
              calc('MAXIMUM', 'Noise maximum', 3, lg('From'), lg('To')), lg('Falloff'))
    hi = calc('MAXIMUM', 'Nonzero interval', 5, hi, calc('ADD', 'Epsilon', 5, lo, .000001))
    smooth = ramp('Noise smooth', 6, value, lo, hi)
    smoother = ramp('Noise smoother', 6, value, lo, hi)
    smoother.node.interpolation_type = 'SMOOTHERSTEP'
    linear = ramp('Noise linear', 6, value, lo, hi)
    linear.node.interpolation_type = 'LINEAR'
    ease = choose('Smooth or smoother', 7, calc('GREATER_THAN', 'Smoother', 6, lg('Ease'), 1.5),
                  smooth, smoother)
    weight = choose('Noise interpolation', 8, calc('LESS_THAN', 'Linear', 7, lg('Ease'), .5), ease, linear)
    weight = choose('Invert noise', 9, lg('Invert'), weight, calc('SUBTRACT', 'Inverse', 8, 1., weight))
    patches = choose('Optional patches', 10, lg('Noise'), 1., weight)
    return patches


def attach_dry_grass(tree):
    """Reuse the water and road gates before any vegetation or material filters."""
    stores = {n.inputs['Name'].default_value: n for n in tree.nodes
              if n.bl_idname == 'GeometryNodeStoreNamedAttribute'}
    if masks.DRY_GRASS in stores:
        return
    gates = {n.label: n for n in tree.nodes if n.label in {'Dry neighbourhood or water off', 'Off road'}}
    grass = stores.get(masks.GRASS)
    if len(gates) != 2 or not grass or not grass.inputs['Geometry'].is_linked:
        raise ValueError('Missing grass, water or road nodes in this terrain.')
    new, plug, calc, _, _, section = masks.mask_tools(tree)
    section('Geo-Scatter • Grass on all dry land', (3500, -19200))
    # These binary fields already protect faces across the waterline and
    # road shoulders. Off road uses Road_Only, never the rock slope exclusion.
    weight = calc('MULTIPLY', 'All dry land outside roads', 0,
                  gates['Dry neighbourhood or water off'].outputs[0], gates['Off road'].outputs[0])
    store = new('GeometryNodeStoreNamedAttribute', masks.DRY_GRASS, 1)
    store.data_type, store.domain = 'FLOAT', 'POINT'
    store.inputs['Name'].default_value = masks.DRY_GRASS
    plug(weight, store.inputs['Value'])
    port = grass.inputs['Geometry']
    plug(port.links[0].from_socket, store.inputs['Geometry'])
    plug(store.outputs['Geometry'], port)


def attach(tree, controls):
    """Extend the existing branches, keeping their strict fallback and masks."""
    by_label = {n.label: n for n in tree.nodes if n.label}
    def out(label):
        return by_label[label].outputs[0]

    def attr(name):
        return next(n for n in tree.nodes if n.bl_idname == 'GeometryNodeStoreNamedAttribute'
                    and n.inputs['Name'].default_value == name)

    new, plug, calc, ramp, choose, section = masks.mask_tools(tree)
    section('Geo-Scatter • Rock boundary', (3500, -14600))
    # Midpoints of edges with exactly one rocky end. Measuring against this
    # shared set keeps distances in local units even on adaptive triangles.
    base = attr('tsg_height').inputs['Geometry'].links[0].from_socket
    point = new('GeometryNodeFieldOnDomain', 'Rock at vertices', 0)
    point.data_type, point.domain = 'FLOAT', 'POINT'
    plug(calc('GREATER_THAN', 'Rock begins', -1, out('Include visible scree'), .0001), point.inputs['Value'])
    inside = point.outputs['Value']
    border = calc('COMPARE', 'Only crossing edges', 1, inside, .5)
    border.node.inputs[2].default_value = .01
    mids = new('GeometryNodeMeshToPoints', 'Rock edge midpoints', 2)
    mids.mode = 'EDGES'
    plug(base, mids.inputs['Mesh'])
    plug(border, mids.inputs['Selection'])
    vertices = new('GeometryNodePointsToVertices', 'Boundary samples', 3)
    plug(mids.outputs[0], vertices.inputs['Points'])
    proximity = new('GeometryNodeProximity', 'Distance to rock boundary', 4)
    proximity.target_element = 'POINTS'
    plug(vertices.outputs[0], proximity.inputs['Geometry'])
    distance = proximity.outputs['Distance']
    signed = choose('Positive inside rock', 6, inside,
                    calc('MULTIPLY', 'Outside rock', 5, distance, -1.), distance)
    fallback = calc('SUBTRACT', 'Uniform terrain', 5, 1., inside)
    # Water, visible paths, manual erasing and explicit clearance have priority.
    safe = out('Grass on dry land outside roads')
    margin = by_label['Rock and optional outer margin'].inputs[1].links[0].from_socket
    for i, block in enumerate((margin, out('Optional exposed paint'))):
        safe = calc('MULTIPLY', 'Keep clearance', 2+i, safe,
                    calc('SUBTRACT', 'Outside exclusion', 1+i, 1., block))
    safe = calc('MULTIPLY', 'Preserve brush erasure', 4, safe, out('Outside brush'))
    safe = calc('MULTIPLY', 'Protect road faces', 5, safe, out('Off road'))
    strict = out('Painted grass clearance')

    def availability(prefix, col):
        reach = controls[prefix + 'Rock Reach']
        start = calc('SUBTRACT', 'Begin transition', col, reach, controls[prefix + 'Rock Fade'])
        fade = ramp('Fade into rock', col+1, signed, start, reach, True)
        fade = calc('MINIMUM', 'Bounded transition', col+1, 1., fade)
        fade = choose('Handle empty boundary', col+2, proximity.outputs['Is Valid'], fallback, fade)
        soft = calc('MULTIPLY', 'Dry protected edge', col+3, safe, fade)
        return choose(prefix + 'soft transition', col+4, controls[prefix + 'Soft Rock'], strict, soft)

    def mix_noise(prefix, patches):
        missing = calc('SUBTRACT', 'Patch gaps', 11, 1., patches)
        amount = calc('MULTIPLY', 'Gap strength', 12, missing, controls[prefix + 'Noise Strength'])
        mixed = calc('SUBTRACT', 'Coverage after noise', 13, 1., amount)
        # Exact passthrough for existing LowGround noise settings.
        partial = calc('LESS_THAN', 'Partial influence', 12, controls[prefix + 'Noise Strength'], 1.)
        return choose('Mix patches', 14, partial, patches, mixed)

    grass, low = (availability(prefix, 7) for prefix in PREFIXES)
    # Branch before grass density/noise so LowGround remains independent.
    plug(low, by_label['Grass within lowlands'].inputs[0])
    low_density = by_label['LowGround density']
    patches = low_density.inputs[0].links[0].from_socket
    plug(mix_noise(LOW, patches), low_density.inputs[0])

    section('Geo-Scatter • Grass density and patches', (3500, -17000))
    patches = noise_pattern('Grass', lambda k: controls[GRASS+k], new, plug, calc, ramp, choose)
    bounded = calc('MINIMUM', 'Bounded Grass noise', 15, 1., mix_noise(GRASS, patches))
    density = calc('MULTIPLY', 'Grass density', 16, bounded, controls['Grass Density'])
    plug(calc('MULTIPLY', 'Final Grass', 17, grass, density), attr(masks.GRASS).inputs['Value'])
```

## wet_shoreline.py

```python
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
```
