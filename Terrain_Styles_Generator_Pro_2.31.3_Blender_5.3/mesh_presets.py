# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from math import radians
from bpy.props import BoolProperty, FloatProperty, EnumProperty, IntProperty
from . import material_presets as p, custom_materials as cm, layer_materials as lm
from . import landscape_masks as masks, operators as ops, triplanar

class MeshStyle(bpy.types.PropertyGroup):
    mode: EnumProperty(name='Mode',items=[('AUTO','Auto Landscape','Divide by local height and slope'),('ZONE','Single Region','Apply one region’s layers to the entire object'),('ONE','Single Material','Use one source material')])
    zone: EnumProperty(name='Region',items=[x for x in p.SCOPE if x[0] in cm.ZONES or x[0]=='road'])
    scale: FloatProperty(name='Texture Repeats',default=1,min=.001,soft_max=20)
    tri: BoolProperty(name='Triplanar Without UVs',default=True)
    slope: FloatProperty(name='Rock Start',subtype='ANGLE',default=radians(30),min=0,max=radians(90))
    fade: FloatProperty(name='Rock Transition',subtype='ANGLE',default=radians(10),min=.001,max=radians(90))
    high: FloatProperty(name='Highlands Above Z',default=1.3,subtype='DISTANCE')
    low: FloatProperty(name='Lowlands Below Z',default=.5,subtype='DISTANCE')
    blend: FloatProperty(name='Height Transition',default=.5,min=.0001,subtype='DISTANCE')
    shore: BoolProperty(name='Virtual Water Level')
    water: FloatProperty(name='Water Level Z',subtype='DISTANCE')
    width: FloatProperty(name='Beach Band Height',default=.3,min=.001,subtype='DISTANCE')

def eligible(o):
    return o and o.type=='MESH' and o.is_editable and o.mode=='OBJECT' and not ops.modifier(o)

def modifier(o):
    return next((m for m in o.modifiers if m.type=='NODES' and m.node_group and m.node_group.get('tsg_mesh_style')),None)

def graph(g,mat,s,active):
    g['tsg_mesh_style']=True
    for io in ('INPUT','OUTPUT'):
        g.interface.new_socket(name='Geometry',in_out=io,socket_type='NodeSocketGeometry')
    def node(kind,x,y):
        n=g.nodes.new(kind)
        n.location=(x,y)
        return n
    link=g.links.new
    geo=node('NodeGroupInput',-300,300).outputs[0]
    pos=node('GeometryNodeInputPosition',-1350,-100).outputs[0]
    normal=node('GeometryNodeInputNormal',-1350,-400).outputs[0]
    def z(v,y):
        n=node('ShaderNodeSeparateXYZ',-1150,y)
        link(v,n.inputs[0])
        return n.outputs[2]
    h=z(pos,-100)
    nz=z(normal,-400)
    def calc(op,a,b,x,y):
        n=node('ShaderNodeMath',x,y)
        n.operation=op
        for i,v in enumerate((a,b)):
            if isinstance(v,(int,float)): n.inputs[i].default_value=v
            else: link(v,n.inputs[i])
        return n.outputs[0]
    angle=calc('ARCCOSINE',calc('ABSOLUTE',nz,0,-950,-450),0,-750,-450)
    def ramp(v,start,width,y,reverse=False):
        n=node('ShaderNodeMapRange',-450,y)
        n.clamp=True
        n.interpolation_type='SMOOTHSTEP'
        link(v,n.inputs[0])
        for i,a in enumerate((start,start+width,float(reverse),float(not reverse)),1):
            n.inputs[i].default_value=a
        return n.outputs[0]
    def store(name,value,domain='POINT',kind='FLOAT'):
        nonlocal geo
        n=node('GeometryNodeStoreNamedAttribute',geo.node.location.x+210,300)
        n.domain=domain
        n.data_type=kind
        n.inputs['Name'].default_value=name
        link(geo,n.inputs['Geometry'])
        link(value,n.inputs['Value'])
        geo=n.outputs[0]
    store('tsg_height',h)
    store('tsg_slope',calc('SUBTRACT',1,calc('ABSOLUTE',nz,0,-950,-700),-750,-700),'FACE')
    store(triplanar.REST_POSITION,pos,'POINT','FLOAT_VECTOR')
    store(triplanar.REST_NORMAL,normal,'CORNER','FLOAT_VECTOR')
    fields={masks.ROCK:ramp(angle,s.slope,s.fade,-350),masks.HIGH:ramp(h,s.high,s.blend,-700),
            masks.LOW:ramp(h,s.low,s.blend,-1050,True)}
    if s.shore:
        fields[masks.TRANSITION]=ramp(calc('ABSOLUTE',calc('SUBTRACT',h,s.water,-1000,-1400),0,-750,-1400),0,s.width,-1400,True)
        fields[masks.BED]=ramp(h,s.water-s.width,s.width,-1750,True)
    keys={masks.ROCK:'rock',masks.LOW:'low',masks.HIGH:'high',masks.TRANSITION:'beach',masks.BED:'bed'}
    for key,v in fields.items():
        domain='FACE' if key==masks.ROCK else 'POINT'
        store(key,v,domain)
        if keys[key] in active: store(masks.SHADER[key],v,domain)
    n=node('GeometryNodeSetMaterial',geo.node.location.x+240,300)
    n.inputs['Material'].default_value=mat
    link(geo,n.inputs[0])
    link(n.outputs[0],node('NodeGroupOutput',n.location.x+220,300).inputs[0])

def sources(data):
    for zone,d in data.items():
        for key in p.SLOTS[zone]:
            if d['props'].get(key): yield zone+' / '+key,d['props'][key]
        for i,row in enumerate(d.get('layers',[])):
            if row['material']: yield zone+' / '+str(i+1),row['material']
        if d.get('direct'): yield 'Surface',d['direct']
        if d['inputs'].get('Water Material'): yield 'Water',d['inputs']['Water Material']

def compose(ctx,o,tmp,data,index,notes):
    s=o.tsg_mesh_style
    t=tmp.tsg_landscape
    span=max(.001,max(max(v[i] for v in o.bound_box)-min(v[i] for v in o.bound_box) for i in range(3)))
    tmp['tsg_mesh_span']=[span,span]
    active=set()
    direct=data.get('global',{}).get('direct')
    if s.mode=='ONE': direct=list(sources(data))[index][1]
    if not direct:
        p.assign(tmp,{k:d for k,d in data.items() if k in cm.ZONES or k=='global'},True,notes,mesh=True)
    cm._restoring.add(tmp.session_uid)
    try:
        def add(stack,material):
            l=stack.layers.add()
            l.uid=p.uuid4().hex
            l.material=material
            l.mask_mode='FULL'
            l.combine='NONE'
            return l
        if direct:
            add(t,direct)
        elif s.mode=='ZONE':
            # Move the chosen stack to the unrestricted surface, preserving layer masks.
            for k in p.SLOTS[s.zone]:
                if k in ('scree','bed','runoff'): continue
                m=data[s.zone]['props'].get(k)
                if m:
                    l=add(t,m)
                    if k.endswith('_b'): l.strength=.5
            if s.zone in cm.ZONES:
                st=cm.stack_for(t,s.zone)
                for src in st.layers:
                    if not src.material or not src.enabled: continue
                    l=add(t,src.material)
                    for key in p.LAYER_KEYS:
                        if key!='uid': setattr(l,key,getattr(src,key))
                    l['tsg_noise_4d']=bool(src.get('tsg_noise_4d'))
                st.layers.clear()
            if not t.layers: raise ValueError('The region has no active material.')
            first=t.layers[0]
            first.mask_mode='FULL'
            first.combine='NONE'
            first.strength=1.
        else:
            for zone in cm.ZONES:
                st=cm.stack_for(t,zone)
                if st.enabled and any(l.enabled and l.material for l in st.layers): active.add(zone)
            if 'low' in active:
                t.fill_ground=True
            if not active and not t.layers and not any(getattr(t,k) for k in ('ground','low','rock','high','beach','bed')):
                raise ValueError('The set has no landscape layers. Try Single Material.')
        # Convert base slots into ordinary layers for the same UV-free projection.
        for key,_ in lm.LAYERS:
            m=getattr(t,key)
            setattr(t,key,None)
            if not m or direct or s.mode!='AUTO': continue
            if key=='ground':
                st=t.low_stack
                add(st,m)
                st.layers.move(len(st.layers)-1,0)
                t.fill_ground=True
                active.add('low')
            elif key in ('low','rock','rock_b','high','beach'):
                zone=key.split('_')[0]
                st=cm.stack_for(t,zone)
                l=add(st,m)
                if key=='rock_b': l.strength=.5
                st.layers.move(len(st.layers)-1,int(key=='low' and bool(data['low']['props']['ground'])))
                active.add(zone)
        if s.mode=='AUTO' and not direct:
            if s.shore and data['beach']['props'].get('bed'):
                bed=add(t,data['beach']['props']['bed'])
                bed.mask_mode='ATTRIBUTE'
                bed.mask_name=masks.BED
                bed.mask_min=0.
                bed.mask_max=1.
                t.layers.move(len(t.layers)-1,0)
            if t.fill_ground and t.low_stack.enabled:
                soil=next((l for l in t.low_stack.layers if l.material and l.enabled),None)
                if soil:
                    soil.mask_mode='FULL'
                    soil.combine='NONE'
                    soil.strength=1.
        for zone,_,l in cm.all_layers(t):
            if s.tri: l.projection='TRIPLANAR'
            l.scale_x*=s.scale
            l.scale_y*=s.scale
    finally:
        cm._restoring.discard(tmp.session_uid)
    mat,warnings=lm.build(ctx,t)
    notes.update(warnings)
    del mat['tsg_custom_owner']
    mat.name='TSG Mesh • '+ctx.window_manager.tsg_material_set
    mat.displacement_method=t.surface_method
    return mat,active

def read(ctx,scope,notes):
    return p.read_set(p.file_for(ctx.window_manager.tsg_material_set),scope,ctx.scene,notes)

def cleanup(before):
    p.release_unused({x.session_uid for x in p.imported_data()}-before)

class ApplyMesh(bpy.types.Operator):
    bl_idname='object.tsg_apply_mesh_style'
    bl_label='Apply to Selected Mesh'
    bl_options={'REGISTER','UNDO'}
    index: IntProperty(default=-1)
    remove: BoolProperty(default=False)

    def invoke(self,ctx,event):
        if self.remove or self.index>=0 or ctx.object.tsg_mesh_style.mode!='ONE': return self.execute(ctx)
        before={x.session_uid for x in p.imported_data()}
        try:
            choices=[(label,m.name) for label,m in sources(read(ctx,'all',set()))]
            if not choices: raise ValueError('Empty set.')
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        finally:
            cleanup(before)
        def draw(menu,context):
            menu.layout.operator_context='EXEC_DEFAULT'
            for i,(label,name) in enumerate(choices):
                menu.layout.operator('object.tsg_apply_mesh_style',text=label+' • '+name,icon='MATERIAL').index=i
        ctx.window_manager.popup_menu(draw,title='Select Material')
        return {'FINISHED'}

    def execute(self,ctx):
        o=ctx.object
        if not eligible(o): return {'CANCELLED'}
        s=o.tsg_mesh_style
        mod=modifier(o)
        old=mod.node_group if mod else None
        before={x.session_uid for x in p.imported_data()}
        tmp=g=None
        notes=set()
        try:
            if self.remove:
                if mod: o.modifiers.remove(mod)
            else:
                if s.mode=='ONE' and self.index<0: raise ValueError('Select a material.')
                data=read(ctx,s.zone if s.mode=='ZONE' else 'all',notes)
                for im in bpy.data.images:
                    if (im.session_uid not in before and im.source=='FILE' and im.filepath and
                            not im.packed_file and not p.os.path.isfile(bpy.path.abspath(im.filepath))):
                        notes.add('Missing texture: '+im.name)
                tmp=bpy.data.objects.new('TSG Mesh staging',None)
                mat,active=compose(ctx,o,tmp,data,self.index,notes)
                g=bpy.data.node_groups.new('TSG • Mesh Materials','GeometryNodeTree')
                graph(g,mat,s,active)
                if not mod: mod=o.modifiers.new('TSG • Mesh Materials','NODES')
                mod.node_group=g
                mod.show_viewport=True
                if notes: self.report({'WARNING'},' '.join(sorted(notes))[:500])
            if old and not old.users:
                prior=next((n.inputs['Material'].default_value for n in old.nodes if n.type=='SET_MATERIAL'),None)
                bpy.data.node_groups.remove(old)
                if prior and not prior.users and prior.get('tsg_layered'): lm.discard_composite(prior)
            return {'FINISHED'}
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        finally:
            if tmp: bpy.data.objects.remove(tmp)
            if g and not g.users: bpy.data.node_groups.remove(g)
            cleanup(before)

class MeshPanel(bpy.types.Panel):
    bl_idname='TSG_PT_mesh_presets'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Terrain'
    bl_label='Material Presets • Mesh'
    bl_order=0
    @classmethod
    def poll(cls,ctx): return bool(eligible(ctx.object))
    def draw(self,ctx):
        layout=self.layout
        o=ctx.object
        s=o.tsg_mesh_style
        name=ctx.window_manager.tsg_material_set
        layout.menu('TSG_MT_material_sets',text=name or 'Select Set…',icon='PRESET')
        if name:
            layout.prop(s,'mode')
            if s.mode=='ZONE': layout.prop(s,'zone')
            if s.mode=='AUTO':
                b=layout.box()
                b.label(text='Local object coordinates')
                for k in ('slope','fade','low','high','blend','shore'): b.prop(s,k)
                if s.shore:
                    b.prop(s,'water')
                    b.prop(s,'width')
            layout.prop(s,'tri')
            layout.prop(s,'scale')
            layout.operator(ApplyMesh.bl_idname,text='Select Material…' if s.mode=='ONE' else 'Apply to Selected Mesh',icon='MATERIAL')
        m=modifier(o)
        if m:
            layout.prop(m,'show_viewport',text='Show in Viewport')
            layout.operator(ApplyMesh.bl_idname,text='Remove from Object',icon='X').remove=True

CLASSES=(MeshStyle,ApplyMesh,MeshPanel)
