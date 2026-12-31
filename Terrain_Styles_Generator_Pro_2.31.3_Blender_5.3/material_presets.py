# SPDX-License-Identifier: GPL-3.0-or-later
"""Reusable, local material sets. A .blend contains one data-only collection
per region, so appending Rock alone never imports the other regions' assets.
No scene objects are linked and no code is evaluated from a preset.
"""
import json
import os
import re
from pathlib import Path
from uuid import uuid4

import bpy
from bpy.props import StringProperty, BoolProperty, EnumProperty
from . import operators as ops, custom_materials as cm, layer_materials as lm
from . import landscape_masks, vegetation

PREFIX = 'TSG_Materials_1_'
EXT = '.tsg.blend'
SLOTS = {
    'rock': ('rock','rock_b','scree'), 'beach': ('beach','bed'),
    'low': ('low','ground','runoff'), 'lowground': (), 'high': ('high',),
    'road': ('road','road_b'), 'outcrop': tuple(k for k,_ in lm.ROCK_LAYERS),
    'water': (), 'global': ('painted',),
}
SCOPE = [('all','Entire Set','All regions including shared mapping and surface mode'),
         ('rock','Rock','Rock and Scree'), ('beach','Beach','Beach and Seabed'),
         ('low','Lowlands','Lowlands including Ground and Runoff'),
         ('lowground','LowGround','Low elevations and the transition to slopes'),
         ('high','Highlands','Highlands'), ('road','Road','Both materials and their blend'),
         ('outcrop','Rock Outcrop','Wall, base and summit'),
         ('water','Water','Water material only')]
FIELDS = {
    'rock': ('Rock Slope Start','Rock Slope Fade','Deposit Start','Deposit Fade'),
    'beach': ('Beach Width','Beach Rise',landscape_masks.BEACH_BLEND,'Shallow Depth','Bed Start Depth','Bed Fade Depth'),
    'low': tuple(k for k,*_ in landscape_masks.TEXTURE_LOWLAND)+('Runoff Texture Strength',),
    'high': ('Highland Start','Highland Fade'),
    'outcrop': ('Outcrop Texture Fade','Outcrop Foot End','Outcrop Summit Start',
                'Outcrop Zone Fade','Outcrop Wall Slope'),
    'global': ('UV Scale X','UV Scale Y','UV Rotation Z'),
    'water': ('Water Material',),
}
EXTRA = {'rock': ('fill_rock',), 'low': ('fill_ground',), 'outcrop': ('outcrop_texture_size',),
         'global': ('surface_method',)}
GROUND = ('lowground_height','lowground_fade','lowground_slope','lowground_slope_fade')
MIX = {'rock': lm.ROCK_MIX_CONTROLS, 'road': lm.ROAD_MIX_CONTROLS}
# Vertex group names belong to the terrain, not to the reusable material set.
LAYER_KEYS = tuple(k for k in cm.TSG_Custom_MaterialLayer.__annotations__ if k != 'scatter_group')


def directory(create=False):
    base = bpy.utils.user_resource('DATAFILES', path='terrain_styles/material_presets', create=create)
    if not base:
        raise OSError('The Blender user data folder is unavailable.')
    return Path(base)


def names():
    try:
        return sorted((p.name[:-len(EXT)] for p in directory().glob('*'+EXT)
                       if p.is_file() and not p.is_symlink()), key=str.casefold)
    except OSError:
        return []


def validate_name(name):
    name=name.strip()
    if (not name or name.startswith('.') or name.endswith('.') or len(name)>70
        or re.search(r'[<>:"/\\|?*\x00-\x1f]',name)
        or re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]',name.split('.')[0],re.I)):
        raise ValueError('Use a name of up to 70 characters without slashes.')
    return name


def file_for(name, create=False):
    path=directory(create)/(validate_name(name)+EXT)
    if path.is_symlink():
        raise ValueError('A symbolic link cannot be used as a preset.')
    return path


def settings_keys(zone, transitions):
    keys=list(SLOTS[zone])+list(EXTRA.get(zone,()))
    if zone=='lowground' and transitions:
        keys.extend(GROUND)
    for k in SLOTS[zone]+(('all',) if zone=='global' else ()):
        keys.extend(('xy_'+k,'rotation_'+k,'strength_'+k))
    return keys


def snapshot(obj):
    mod=ops.modifier(obj)
    ids=ops.nodes_builder.input_ids(mod.node_group)
    s=obj.tsg_landscape
    mat=obj.active_material
    lm.remember_controls(s,mat)
    nodes=mat.node_tree.nodes if mat and mat.node_tree else {}
    result={}
    for zone in SLOTS:
        props={k: getattr(s,k) for k in settings_keys(zone,True)}
        for k in props:
            if k.startswith('xy_'): props[k]=list(props[k])
        inputs={k: ops.socket(mod,k).value for k in FIELDS.get(zone,()) if k in ids}
        mix={k: nodes[k].outputs[0].default_value if k in nodes else default
             for k,_,default in MIX.get(zone,())}
        data=result[zone]=dict(props=props,inputs=inputs,mix=mix)
        if zone in (*cm.ZONES,'global'):
            stack=cm.stack_for(s,zone)
            data.update(enabled=getattr(stack,'enabled',True),index=stack.active_index,
                        solo=getattr(stack,'solo_uid',''),layers=[])
            for layer in stack.layers:
                values={k:getattr(layer,k) for k in LAYER_KEYS}
                values['_4d']=bool(layer.get('tsg_noise_4d'))
                data['layers'].append(values)
    if mat:
        if mat.get('tsg_layered') or mat.get('tsg_outcrop_surface'):
            result['global']['props']['surface_method']=mat.displacement_method
        if not mat.get('tsg_layered') and not mat.get('tsg_outcrop_surface') and not (
            any(getattr(s,k) for k,_ in lm.LAYERS) or any(l.material for _,_,l in cm.all_layers(s))):
            result['global']['direct']=mat
    return result


def encode(block, data):
    refs={}
    def ref(item):
        if isinstance(item,bpy.types.Object):
            return {'object_name':item.name}
        if not isinstance(item,(bpy.types.Material,bpy.types.Image)):
            raise TypeError('Unsupported type in preset.')
        if item not in refs:
            key='asset_'+str(len(refs))
            refs[item]=key
            block[key]=item
        return {'asset_id':refs[item]}
    block['tsg_material_set']=json.dumps(data,default=ref,ensure_ascii=False,allow_nan=False)


def save_set(obj,path,overwrite=False):
    if path.exists() and not overwrite:
        raise ValueError('This name already exists. Choose another or use Overwrite.')
    if overwrite and not path.is_file():
        raise ValueError('The selected preset no longer exists.')
    if bpy.data.filepath and path.resolve()==Path(bpy.data.filepath).resolve():
        raise ValueError('Cannot overwrite the currently open file.')
    state=snapshot(obj)
    if not (state['global'].get('direct') or obj.active_material or
            any(getattr(obj.tsg_landscape,k) for k,_ in lm.LAYERS) or
            any(l.material for _,_,l in cm.all_layers(obj.tsg_landscape))):
        raise ValueError('Add a terrain material first.')
    created=[]
    temporary=path.with_name(uuid4().hex+'.blend')
    try:
        for zone,data in state.items():
            block=bpy.data.collections.new(PREFIX+zone+'_'+uuid4().hex[:8])
            created.append(block)
            data.pop('solo',None)
            encode(block,data)
        bpy.data.libraries.write(str(temporary),set(created),path_remap='ABSOLUTE',compress=True)
        with bpy.data.libraries.load(str(temporary)) as (lib,_):
            if not all(b.name in lib.collections for b in created):
                raise ValueError('Could not save the preset. The original file is intact.')
        os.replace(temporary,path)
    finally:
        for block in created:
            bpy.data.collections.remove(block)
        temporary.unlink(missing_ok=True)


def decode(block,scene,notices):
    def rebind(item):
        if 'asset_id' in item:
            ref=block.get(item['asset_id'])
            if not isinstance(ref,(bpy.types.Material,bpy.types.Image)):
                raise ValueError('A material or image is missing from the preset.')
            return ref
        if 'object_name' in item:
            obj=scene.objects.get(item['object_name'])
            if not obj:
                notices.add('Reselect the mask center “'+item['object_name']+'”.')
            return obj
        return item
    return json.loads(block['tsg_material_set'],object_hook=rebind)


def read_set(path,scope,scene,notices):
    if not path.is_file():
        raise ValueError('The selected preset no longer exists.')
    zones=list(SLOTS) if scope=='all' else [scope]
    with bpy.data.libraries.load(str(path),link=False) as (source,dest):
        names=[]
        for zone in zones:
            matches=[n for n in source.collections if n.startswith(PREFIX+zone+'_')]
            if len(matches)!=1:
                raise ValueError('Invalid material preset format.')
            names.extend(matches)
        dest.collections=names
    try:
        if not all(dest.collections):
            raise ValueError('Part of the preset is missing.')
        return {zone:decode(block,scene,notices) for zone,block in zip(zones,dest.collections)}
    finally:
        for block in dest.collections:
            if block: bpy.data.collections.remove(block)


def assign(obj,values,transitions,notices,rollback=False,*,mesh=False):
    s=obj.tsg_landscape
    mod=ops.modifier(obj)
    available={} if mesh else ops.nodes_builder.input_ids(mod.node_group)
    mix={}
    cm._restoring.add(obj.session_uid)
    try:
        if not rollback and any(k!='water' for k in values):
            s.preview_mask=False
        for zone,data in values.items():
            for key in settings_keys(zone,transitions):
                value = data['props'].get(key, False) if key == 'fill_rock' else data['props'][key]
                setattr(s,key,value)
            if zone in (*cm.ZONES,'global'):
                stack=cm.stack_for(s,zone)
                stack.layers.clear()
                if zone!='global':
                    stack.enabled=data['enabled']
                    stack.solo_uid=data.get('solo','') if rollback else ''
                for row in data['layers']:
                    layer=stack.layers.add()
                    for key in LAYER_KEYS:
                        if key!='uid':
                            setattr(layer,key,row[key])
                    layer['tsg_noise_4d']=row['_4d']
                    layer.uid=row['uid'] if rollback else uuid4().hex
                stack.active_index=min(data['index'],max(len(stack.layers)-1,0))
            for key,_,default in MIX.get(zone,()):
                mix[key]=float(data['mix'].get(key,default))
            if not mesh and (transitions or zone in ('water','global')):
                for key in FIELDS.get(zone,()):
                    if key not in data['inputs']: continue
                    if key in available: ops.set_input(mod,key,data['inputs'][key])
                    else: notices.add('Some settings require Upgrade Terrain.')
    finally:
        cm._restoring.discard(obj.session_uid)
    return mix


# Only track newly appended, local data for this session. Never purge unrelated
# orphans, user-created materials, fake users, or dirty texture edits.
_appended=set()


def imported_data():
    for db in (bpy.data.materials,bpy.data.node_groups,bpy.data.images):
        for item in db:
            if not item.library:
                yield item


def release_unused(candidates):
    for db in (bpy.data.materials,bpy.data.node_groups,bpy.data.images):
        while True:
            unused=[item for item in db if item.session_uid in candidates
                    and not item.library and not item.users and not item.use_fake_user
                    and not getattr(item,'is_dirty',False)]
            if not unused: break
            for item in unused:
                _appended.discard(item.session_uid)
                db.remove(item,do_unlink=False)



def apply_set(context,path,scope,transitions):
    existing={a.session_uid for a in imported_data()}
    _appended.intersection_update(existing)
    replaceable={a.session_uid for a in imported_data()
                 if a.session_uid in _appended and a.users}
    new=set()
    notices=set()
    try:
        try:
            data=read_set(path,scope,context.scene,notices)
        finally:
            new.update(a.session_uid for a in imported_data() if a.session_uid not in existing)
        missing=[bpy.path.abspath(im.filepath) for im in bpy.data.images
                 if im.session_uid in new and im.source=='FILE' and not im.packed_file
                 and im.filepath and not os.path.isfile(bpy.path.abspath(im.filepath))]
        if missing:
            raise ValueError('Missing external texture “'+missing[0]+'”. Restore the file at its original path.')
        restore_set(context,data,scope,transitions,notices)
    except Exception:
        release_unused(new)
        raise
    _appended.update(new)
    release_unused(replaceable)
    return notices


def restore_set(context,data,scope,transitions,notices):
    obj=context.active_object
    mod=ops.modifier(obj)
    s=obj.tsg_landscape
    old=obj.active_material
    previous=s.previous_surface
    preview=s.preview_mask
    method=s.surface_method
    before=snapshot(obj)
    masks = {layer.uid: layer.scatter_group for zone, _, layer in cm.all_layers(s)
             if zone in data and layer.scatter_group}
    if scope not in ('all','water'):
        entry=data[scope]
        if not any(entry['props'][k] for k in SLOTS[scope]) and not any(
                layer['material'] for layer in entry.get('layers',())):
            raise ValueError('The selected preset region contains no material.')
    original_link=obj.material_slots[obj.active_material_index].link if obj.material_slots else None
    try:
        mix=assign(obj,data,transitions,notices)
        if scope!='water':
            if scope!='all' and old and (old.get('tsg_layered') or old.get('tsg_outcrop_surface')):
                s.surface_method=old.displacement_method
            if original_link=='DATA' and obj.data.users>1:
                obj.material_slots[obj.active_material_index].link='OBJECT'
                obj.active_material=old
            direct=data.get('global',{}).get('direct')
            if direct:
                obj.active_material=direct
                ops.set_input(mod,'Material',direct)
                cm.clear_refresh(obj)
            else:
                notices.update(ops.rebuild_layers(context,mix=mix))
        obj.update_tag(refresh={'OBJECT','DATA'})
    except Exception:
        assign(obj,{k:before[k] for k in data},True,set(),rollback=True)
        for _, _, layer in cm.all_layers(s):
            if layer.uid in masks:
                layer.scatter_group = masks[layer.uid]
        s.surface_method=method
        s.previous_surface=previous
        if original_link:
            slot=obj.material_slots[obj.active_material_index]
            if slot.link!=original_link: slot.link=original_link
        obj.active_material=old
        ops.set_input(mod,'Material',old)
        s.preview_mask=preview
        obj.update_tag(refresh={'OBJECT','DATA'})
        raise
    if masks:
        from . import material_scatter
        for uid, name in masks.items():
            material_scatter.remove(obj, uid, name)
    if scope!='water' and vegetation.preview_name(mod):
        vegetation.stop_preview(obj)



class TSG_OT_material_set_files(bpy.types.Operator):
    bl_idname='object.tsg_material_set_files'
    bl_label='Material Presets'
    action: EnumProperty(items=[
        ('SAVE','Save as New','Save the entire set including layer order and settings'),
        ('REPLACE','Overwrite','Replace the entire saved set with the current materials'),
        ('RENAME','Rename','Rename the selected set'),
        ('REMOVE','Remove','Move the set to the archive subfolder'),
        ('PICK','Select','Only select the preset in the menu'),
        ('FOLDER','Open Folder','Preset files for backup and transfer')])
    title: StringProperty(name='Name',maxlen=71,options={'SKIP_SAVE'})

    @classmethod
    def description(cls,context,props):
        return cls.bl_rna.properties['action'].enum_items[props.action].description

    def invoke(self,context,event):
        wm=context.window_manager
        if self.action in {'PICK','FOLDER'}:
            return self.execute(context)
        self.title='' if self.action=='SAVE' else wm.tsg_material_set
        labels={'SAVE':'Save Entire Set','RENAME':'Rename Preset',
                'REPLACE':'Overwrite Entire Set','REMOVE':'Move to Archive'}
        return wm.invoke_props_dialog(self,width=345,title=labels[self.action],
                                      confirm_text=labels[self.action])

    def draw(self,context):
        layout=self.layout
        if self.action in {'SAVE','RENAME'}:
            layout.prop(self,'title')
        else:
            layout.label(text=self.title,icon='MATERIAL')
        if self.action in {'SAVE','REPLACE'}:
            layout.label(text='Materials from all regions will be saved.')
            layout.label(text='Keep external textures on disk.',icon='INFO')

    def execute(self,context):
        wm=context.window_manager
        obj=context.active_object
        name=self.title.strip()
        try:
            if self.action=='FOLDER':
                return bpy.ops.wm.path_open(filepath=str(directory(True)))
            if self.action in {'SAVE','REPLACE'}:
                if not ops.has_landscape(obj):
                    raise ValueError('Select a generated terrain.')
                path=file_for(name,True)
                save_set(obj,path,self.action=='REPLACE')
                self.report({'INFO'},'Saved set “'+name+'”.')
            elif self.action=='RENAME':
                old=file_for(wm.tsg_material_set)
                new=file_for(name)
                if new.exists():
                    raise ValueError('This name already exists.')
                old.rename(new)
            elif self.action=='REMOVE':
                source=file_for(name)
                archive=source.parent/'Archive'
                archive.mkdir(exist_ok=True)
                source.rename(archive/(name+'_'+uuid4().hex[:8]+EXT))
                name=''
            elif not file_for(name).is_file():
                raise ValueError('The set no longer exists.')
            wm.tsg_material_set=name
            if context.area: context.area.tag_redraw()
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}


class TSG_OT_apply_material_set(bpy.types.Operator):
    bl_idname='object.tsg_apply_material_set'
    bl_label='Apply Preset'
    bl_description='Load the selected part onto the active terrain. Press Ctrl+Z to undo'
    bl_options={'UNDO'}

    @classmethod
    def poll(cls,context):
        o=context.active_object
        return bool(ops.has_landscape(o) and o.mode=='OBJECT' and o.is_editable)

    def execute(self,context):
        wm=context.window_manager
        try:
            notices=apply_set(context,file_for(wm.tsg_material_set),
                              wm.tsg_material_scope,wm.tsg_material_transitions)
        except Exception as exc:
            self.report({'ERROR'},'Could not load the preset. '+str(exc))
            return {'CANCELLED'}
        if notices:
            self.report({'WARNING'},' '.join(sorted(notices)))
        else:
            self.report({'INFO'},'Applied set “'+wm.tsg_material_set+'”.')
        return {'FINISHED'}


class TSG_MT_material_sets(bpy.types.Menu):
    bl_label='Material Presets'
    bl_idname='TSG_MT_material_sets'

    def draw(self,context):
        selected=context.window_manager.tsg_material_set
        items=names()
        if not items:
            self.layout.label(text='No sets yet.')
        for name in items:
            op=self.layout.operator('object.tsg_material_set_files',text=name,
                                    icon='CHECKMARK' if name==selected else 'MATERIAL',translate=False)
            op.action='PICK'
            op.title=name


class TSG_PT_material_sets(bpy.types.Panel):
    bl_idname='TSG_PT_material_sets'
    bl_parent_id='TSG_PT_panel'
    bl_region_type='UI'
    bl_space_type='VIEW_3D'
    bl_category='Terrain'
    bl_label='Material Presets'
    bl_options={'DEFAULT_CLOSED'}
    bl_order=15

    @classmethod
    def poll(cls,context):
        return ops.has_landscape(context.active_object)

    def draw_header(self,context):
        self.layout.label(text='',icon='PRESET')

    def draw(self,context):
        layout=self.layout
        wm=context.window_manager
        selected=wm.tsg_material_set
        def file_button(row,action,text,icon):
            row.operator('object.tsg_material_set_files',text=text,icon=icon).action=action
        row=layout.row(align=True)
        row.menu('TSG_MT_material_sets',text=selected or 'Select Set…',icon='MATERIAL',translate=False)
        file_button(row,'FOLDER','','FILE_FOLDER')
        if selected:
            box=layout.box()
            box.prop(wm,'tsg_material_scope',text='Load')
            if wm.tsg_material_scope not in {'water','road'}:
                box.prop(wm,'tsg_material_transitions')
            row=box.row()
            row.scale_y=1.2
            row.operator('object.tsg_apply_material_set',icon='IMPORT')
        row=layout.row(align=True)
        file_button(row,'SAVE','Save as New','ADD')
        if selected:
            file_button(row,'REPLACE','Overwrite','FILE_REFRESH')
            file_button(row,'RENAME','','GREASEPENCIL')
            file_button(row,'REMOVE','','TRASH')


def register_properties():
    wm=bpy.types.WindowManager
    wm.tsg_material_set=StringProperty(options={'SKIP_SAVE'})
    wm.tsg_material_scope=EnumProperty(name='Load',items=SCOPE,default='all',options={'SKIP_SAVE'})
    wm.tsg_material_transitions=BoolProperty(name='Include Region Boundaries',default=True,
        description='Restore material heights, slopes and transitions. Disable to keep the target terrain’s boundaries',
        options={'SKIP_SAVE'})


def unregister_properties():
    wm=bpy.types.WindowManager
    _appended.clear()
    del wm.tsg_material_set
    del wm.tsg_material_scope
    del wm.tsg_material_transitions


CLASSES=(TSG_OT_material_set_files,TSG_OT_apply_material_set,TSG_MT_material_sets,TSG_PT_material_sets)
