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
