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
