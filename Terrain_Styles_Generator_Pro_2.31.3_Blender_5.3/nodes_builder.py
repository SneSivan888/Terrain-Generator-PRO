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
