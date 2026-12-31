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
