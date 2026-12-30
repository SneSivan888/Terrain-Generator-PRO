# SPDX-License-Identifier: GPL-3.0-or-later
"""Local terrain presets saved as independent Blender collections."""
from pathlib import Path
from uuid import uuid4
import os

import bpy
from bpy.props import EnumProperty, StringProperty

from . import asset_scatter, custom_materials, material_presets, operators as ops
from . import generator_settings, preview, road_tools, vegetation

PREFIX = 'TSG_Terrain_1_'
SETTINGS_PREFIX = PREFIX + 'Settings_'
EXT = '.terrain.blend'


def directory(create=False):
    base = bpy.utils.user_resource('DATAFILES', path='terrain_styles/terrain_presets', create=create)
    if not base:
        raise OSError('The Blender user data folder is unavailable.')
    return Path(base)


def file_for(name, create=False):
    path = directory(create) / (material_presets.validate_name(name) + EXT)
    if path.is_symlink():
        raise ValueError('A symbolic link cannot be used as a preset.')
    if bpy.data.filepath and path.resolve() == Path(bpy.data.filepath).resolve():
        raise ValueError('Close the preset file before using it as a library.')
    return path


def names():
    try:
        return sorted((p.name[:-len(EXT)] for p in directory().glob('*' + EXT)
                       if p.is_file() and not p.is_symlink()), key=str.casefold)
    except OSError:
        return []


def _members(obj):
    mod = ops.modifier(obj)
    ids = ops.nodes_builder.input_ids(mod.node_group)
    members = {obj, obj.tsg_heightmap.guide, obj.tsg_heightmap.ridge_guide}
    for key in ('Road Curve', 'Outcrop Curve', 'Paint Guide'):
        if key in ids:
            members.add(ops.socket(mod, key).value)
    for _, _, layer in custom_materials.all_layers(obj.tsg_landscape):
        members.add(layer.center)
    for child in obj.children:
        scatter = asset_scatter.scatter_modifier(child)
        if scatter and ops.socket(scatter, 'Terrain').value == obj:
            members.add(child)
    members.discard(None)
    return members


def _generator_only(path):
    # Read just the library catalog, without appending any assets.
    with bpy.data.libraries.load(str(path)) as (source, _):
        return any(name.startswith(SETTINGS_PREFIX) for name in source.collections)


def save(obj, path, overwrite=False, *, generator_only=False):
    if not ops.modifier(obj) or obj.mode != 'OBJECT':
        raise ValueError('Select a procedural terrain in Object Mode.')
    if vegetation.preview_name(ops.modifier(obj)) or obj.tsg_landscape.preview_mask:
        raise ValueError('End Mask Preview before saving a terrain preset.')
    if overwrite and not path.is_file():
        raise ValueError('The selected preset no longer exists.')
    if not overwrite and path.exists():
        raise ValueError('This name is in use. Choose another or use Overwrite.')
    temp = path.with_name(uuid4().hex + '.blend')
    prefix = SETTINGS_PREFIX if generator_only else PREFIX
    collection = bpy.data.collections.new(prefix + uuid4().hex)
    try:
        if generator_only:
            # Linking even the base mesh would pull in packed textures.
            collection['tsg_settings'] = generator_settings.encode(obj)
        else:
            preview.finish(obj)
            collection['tsg_terrain'] = obj
            for member in _members(obj):
                collection.objects.link(member)
        bpy.data.libraries.write(str(temp), {collection}, path_remap='ABSOLUTE', compress=True)
        with bpy.data.libraries.load(str(temp)) as (source, _):
            if generator_only and (source.images or source.materials or source.objects):
                raise ValueError('Unexpected assets in the generator preset.')
            if collection.name not in source.collections:
                raise ValueError('The saved terrain collection could not be verified.')
        os.replace(temp, path)
    finally:
        bpy.data.collections.remove(collection)
        temp.unlink(missing_ok=True)


def load(context, path):
    if context.mode != 'OBJECT' or not context.collection or not context.collection.is_editable:
        raise ValueError('Select an editable collection in Object Mode.')
    if not path.is_file():
        raise ValueError('Select a saved terrain preset.')
    before = {item.session_uid for item in bpy.data.objects}
    with bpy.data.libraries.load(str(path), link=False, reuse_local_id=False) as (source, target):
        roots = [name for name in source.collections if name.startswith(PREFIX)]
        if len(roots) != 1:
            raise ValueError('This file does not contain a Terrain Styles preset.')
        target.collections = roots
    collection = target.collections[0]
    if not collection:
        raise ValueError('Could not read the terrain collection.')
    try:
        if collection.name.startswith(SETTINGS_PREFIX):
            if collection.objects or collection.children:
                raise ValueError('Unexpected assets in a generator preset.')
            obj = generator_settings.create(collection, collection['tsg_settings'])
            del collection['tsg_settings']
        else:
            obj = collection['tsg_terrain']
            del collection['tsg_terrain']
        if not (isinstance(obj, bpy.types.Object) and obj.type == 'MESH'
                and obj.name in collection.objects and ops.modifier(obj)):
            raise ValueError('Missing editable terrain in this preset.')
        if any(m.session_uid in before or not m.is_editable for m in collection.objects):
            raise ValueError('This preset contains linked objects. Make them local before saving.')
        collection.name = path.name[:-len(EXT)]
        context.collection.children.link(collection)
        context.view_layer.update()
        # Only move the roots. Child curves and scatter objects follow their parent.
        offset = context.scene.cursor.location - obj.matrix_world.translation
        for member in collection.objects:
            if member.parent is None or member.parent.name not in collection.objects:
                world = member.matrix_world.copy()
                member.parent = None
                world.translation += offset
                member.matrix_world = world
            if context.area and context.area.type == 'VIEW_3D' and context.space_data.local_view:
                member.local_view_set(context.space_data, True)
            if member.get('tsg_weight_guide'):
                member.hide_set(True)
        preview.finish(obj)
        context.view_layer.update()
        road_tools.activate(context, obj)
        return obj
    except Exception:
        bpy.data.collections.remove(collection)
        for item in list(bpy.data.objects):
            if item.session_uid not in before and not item.users_collection and not item.library:
                bpy.data.objects.remove(item, do_unlink=True)
        raise


class TSG_OT_terrain_preset(bpy.types.Operator):
    bl_idname = 'object.tsg_terrain_preset'
    bl_label = 'Terrain Presets'
    bl_options = {'UNDO'}
    action: EnumProperty(items=[
        ('SAVE', 'Save as New', 'Save generator settings or the complete editable terrain'),
        ('REPLACE', 'Overwrite', 'Replace the selected terrain preset on disk'),
        ('PICK', 'Select', 'Select a preset'),
        ('LOAD', 'Create from Preset', 'Create an independent editable landscape at the 3D cursor'),
        ('ARCHIVE', 'Archive', 'Move the preset to the Archive folder'),
        ('FOLDER', 'Open Folder', 'Open the local terrain preset library')])
    title: StringProperty(name='Name', maxlen=71, options={'SKIP_SAVE'})

    contents: EnumProperty(name='Contents', options={'SKIP_SAVE'}, items=[
        ('GENERATOR', 'Generator Only', 'Save the procedural settings without materials, images or objects'),
        ('FULL', 'Full Terrain', 'Include materials, packed images, guides, paint and scatter objects')],
        default='FULL')

    @classmethod
    def description(cls, context, props):
        return props.bl_rna.properties['action'].enum_items[props.action].description

    def invoke(self, context, event):
        if self.action in {'PICK', 'LOAD', 'FOLDER'}:
            return self.execute(context)
        wm = context.window_manager
        self.title = '' if self.action == 'SAVE' else wm.tsg_terrain_preset
        if self.action == 'SAVE':
            self.contents = 'GENERATOR'
        elif self.action == 'REPLACE':
            try:
                self.contents = 'GENERATOR' if _generator_only(file_for(self.title)) else 'FULL'
            except (OSError, RuntimeError, ValueError) as exc:
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
        return wm.invoke_props_dialog(self, width=385, title='Terrain Presets',
            confirm_text={'SAVE': 'Save Terrain', 'REPLACE': 'Overwrite Preset', 'ARCHIVE': 'Move to Archive'}[self.action])

    def draw(self, context):
        if self.action == 'SAVE':
            self.layout.prop(self, 'title')
        else:
            self.layout.label(text=self.title, icon='PRESET')
        if self.action in {'SAVE', 'REPLACE'}:
            self.layout.row().prop(self, 'contents', expand=True)
            if self.contents == 'GENERATOR':
                self.layout.label(text='No materials, textures or image masks.', icon='INFO')
                self.layout.label(text='Guides, paint and scatter objects are omitted.')
            else:
                self.layout.label(text='Includes packed images. Keep external files.', icon='INFO')
        if self.action != 'SAVE':
            self.layout.label(text='File changes cannot be undone with Ctrl+Z.')

    def execute(self, context):
        wm = context.window_manager
        try:
            if self.action == 'FOLDER':
                return bpy.ops.wm.path_open(filepath=str(directory(True)))
            name = self.title.strip() or wm.tsg_terrain_preset
            if self.action == 'SAVE':
                name = self.title.strip()
            path = file_for(name, self.action == 'SAVE')
            if self.action in {'SAVE', 'REPLACE'}:
                if self.action == 'REPLACE' and not self.properties.is_property_set('contents'):
                    self.contents = 'GENERATOR' if _generator_only(path) else 'FULL'
                save(context.active_object, path, self.action == 'REPLACE',
                     generator_only=self.contents == 'GENERATOR')
                size = path.stat().st_size
                label = f'{size / 1024:.0f} KiB' if size < 1048576 else f'{size / 1048576:.1f} MiB'
                self.report({'INFO'}, f'Saved terrain preset “{name}” ({label}).')
            elif self.action == 'LOAD':
                load(context, path)
            elif self.action == 'ARCHIVE':
                archive = path.parent / 'Archive'
                archive.mkdir(exist_ok=True)
                path.rename(archive / (name + '_' + uuid4().hex[:8] + EXT))
                name = ''
            elif not path.is_file():
                raise ValueError('The selected preset no longer exists.')
            wm.tsg_terrain_preset = name
            return {'FINISHED'}
        except (ValueError, RuntimeError, TypeError, OSError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


def button(layout, action, text, icon):
    op = layout.operator('object.tsg_terrain_preset', text=text, icon=icon, translate=False)
    op.action = action
    return op


class TSG_MT_terrain_presets(bpy.types.Menu):
    bl_idname = 'TSG_MT_terrain_presets'
    bl_label = 'Terrain Presets'

    def draw(self, context):
        selected = context.window_manager.tsg_terrain_preset
        items = names()
        if not items:
            self.layout.label(text='No saved terrains yet.')
        for name in items:
            button(self.layout, 'PICK', name, 'CHECKMARK' if name == selected else 'PRESET').title = name


def draw(layout, context, mod):
    head, body = layout.panel('tsg_terrain_presets', default_closed=True)
    head.label(text='Terrain Presets', icon='PRESET')
    if not body:
        return
    selected = context.window_manager.tsg_terrain_preset
    row = body.row(align=True)
    row.menu(TSG_MT_terrain_presets.bl_idname, text=selected or 'Select Terrain…', translate=False)
    button(row, 'FOLDER', '', 'FILE_FOLDER')
    if selected:
        row = body.row(align=True)
        row.enabled = context.mode == 'OBJECT'
        button(row, 'LOAD', 'Create from Preset', 'IMPORT')
        button(row, 'ARCHIVE', '', 'TRASH')
    if mod:
        row = body.row(align=True)
        row.enabled = context.mode == 'OBJECT'
        button(row, 'SAVE', 'Save as New', 'ADD')
        if selected:
            button(row, 'REPLACE', 'Overwrite', 'FILE_REFRESH')


CLASSES = (TSG_OT_terrain_preset, TSG_MT_terrain_presets)
