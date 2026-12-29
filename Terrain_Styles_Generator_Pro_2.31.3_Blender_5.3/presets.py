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
