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
