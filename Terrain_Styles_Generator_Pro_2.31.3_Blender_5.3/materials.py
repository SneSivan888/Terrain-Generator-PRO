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
