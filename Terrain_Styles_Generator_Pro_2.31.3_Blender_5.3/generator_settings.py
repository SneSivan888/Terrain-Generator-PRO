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
