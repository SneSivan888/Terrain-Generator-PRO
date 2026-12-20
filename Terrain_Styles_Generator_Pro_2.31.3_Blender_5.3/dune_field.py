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
