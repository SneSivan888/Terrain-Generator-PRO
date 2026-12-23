# SPDX-License-Identifier: GPL-3.0-or-later
"""Style recipes. Dimensions are deliberately omitted, so edits are retained."""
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
MOUNTAINS = {'Scale': .021, 'Height': 7., 'Detail': 5., 'Ridges': .65, 'Island': .19,
             'Erosion Detail': .24, 'Terraces': 0., 'Style Intensity': .65}
RECIPES = {
    dune_field.PRESET: ('DESERT', {**dune_field.DEFAULTS, 'Seed': 0., 'Scale': .12,
        'Island': 0., 'Smooth': 0., 'Erosion Detail': 0., 'Clamp Min': -1000., 'Clamp Max': 1000.}),
    'MOUNTAINS': ('REALISTIC', MOUNTAINS),
    'HILLS': ('REALISTIC', {'Scale': .09, 'Height': 3.5, 'Detail': 3., 'Ridges': .12, 'Island': 0., 'Erosion Detail': .08, 'Terraces': 0., 'Style Intensity': .3}),
    'ISLANDS': ('REALISTIC', {'Scale': .11, 'Height': 6., 'Detail': 4., 'Ridges': .4, 'Island': 1., 'Erosion Detail': .18, 'Terraces': 0., 'Style Intensity': .55, 'Show Water': True, 'Water Level': .18}),
    'DUNES': ('DESERT', {'Scale': .075, 'Height': 3.8, 'Detail': 2., 'Ridges': .0, 'Island': 0., 'Erosion Detail': .02, 'Terraces': 0., 'Style Intensity': .04, 'Warp': .7, 'Dune Realism': 1., 'Dune Bend': 1.8, 'Dune Asymmetry': .64, 'Dune Sharpness': 1.1}),
    'MESAS': ('DESERT', {'Scale': .095, 'Height': 7., 'Detail': 3., 'Ridges': .25, 'Island': 0., 'Erosion Detail': .2, 'Terraces': .4, 'Style Intensity': .95}),
    'PLATEAUS': ('SCIFI', {'Scale': .12, 'Height': 5., 'Detail': 2., 'Ridges': .2, 'Island': 0., 'Erosion Detail': .05, 'Terraces': .8, 'Style Intensity': .25}),
    'CRATERS': ('SCIFI', {'Scale': .11, 'Height': 6., 'Detail': 2., 'Ridges': .1, 'Island': 0., 'Erosion Detail': .05, 'Terraces': .5, 'Style Intensity': 1.}),
    'ALPINE_SCREE': ('REALISTIC', {'Seed': 17., 'Scale': .16, 'Height': 15., 'Detail': 5.5, 'Ridges': .87,
        'Warp': 2.6, 'Island': .18, 'Thermal Steps': 14, 'Talus Angle': radians(30), 'Transport Rate': .86}),
    'OCHRE_BADLANDS': ('DESERT', {'Seed': 34., 'Scale': .15, 'Height': 13., 'Detail': 4.2,
        'Style Intensity': .96, 'Terraces': .57, 'Terrace Step': .65, 'Warp': 2.8, 'Island': .08,
        'Thermal Steps': 9, 'Talus Angle': radians(24), 'Transport Rate': .75}),
    'BASALT_COAST': ('REALISTIC', {'Seed': 8., 'Scale': .14, 'Height': 10., 'Ridges': .71, 'Detail': 4.3,
        'Island': .87, 'Coast Irregularity': .8, 'Terraces': .62, 'Terrace Step': .84,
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
