# SPDX-License-Identifier: GPL-3.0-or-later
"""Create terrain and apply style recipes without baking the geometry."""
import bpy
import random
from pathlib import Path
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
from . import wet_shoreline, adaptive_topology, dune_field, nodes_builder, materials, presets, landscape_masks, layer_materials, pbr_maps, mesh_detail, vegetation

def modifier(obj):
    if not obj: return None
    return next((m for m in obj.modifiers if m.type=='NODES' and m.node_group and m.node_group.get('tsg_generator')),None)

def socket(mod, name: str):
    ident=nodes_builder.input_ids(mod.node_group).get(name)
    if not ident: raise KeyError('Missing Geometry Nodes input: '+name)
    # Blender 5.3 stores modifier inputs in properties.inputs, not modifier ID properties.
    return getattr(mod.properties.inputs,ident)

def set_input(mod, name: str, value) -> None:
    socket(mod,name).value=value

def synchronize_surface_slot(obj, *, initialize: bool = False) -> None:
    """Use the standard active material slot as the source of the GN surface."""
    mod=modifier(obj)
    if not mod or not obj.is_editable or obj.type!='MESH': return
    if 'Runoff Image' in nodes_builder.input_ids(mod.node_group):
        heightmap = socket(mod, 'Heightmap Image').value
        flow = heightmap.get('tsg_runoff') if heightmap else None
        control = socket(mod, 'Runoff Image')
        if control.value != flow:
            control.value = flow
    current=socket(mod,'Material').value
    if not obj.material_slots:
        if not initialize: return
        if current: obj.active_material=current
        else: obj.data.materials.append(None)
    selected=obj.active_material
    if selected != current:
        layer_materials.remember_controls(obj.tsg_landscape, current)
        set_input(mod,'Material',selected)
        obj.update_tag(refresh={'OBJECT','DATA'})

def ensure_uv_layer(obj) -> None:
    """Expose the generated UV name in the object's data and baked copies."""
    if obj.type=='MESH' and not obj.data.uv_layers.get('UVMap'):
        obj.data.uv_layers.new(name='UVMap')

MASK_NAMES = (landscape_masks.GRASS, landscape_masks.LOWGROUND, landscape_masks.DRY_GRASS)
LEGACY_MASKS = (nodes_builder.STONE_GROUP, *landscape_masks.GROUPS)
GENERATOR_VERSION = 27

def ensure_scatter_groups(obj: bpy.types.Object) -> None:
    for name in MASK_NAMES:
        if obj.vertex_groups.get(name) is None:
            if obj.data.users > 1:
                obj.data = obj.data.copy()
            obj.vertex_groups.new(name=name)

def has_landscape(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Shallow Depth' in nodes_builder.input_ids(mod.node_group))

def has_independent_masks(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Scatter Rock Slope Start' in nodes_builder.input_ids(mod.node_group))

def has_roads(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Road Curve' in nodes_builder.input_ids(mod.node_group))

def has_outcrop(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Show Outcrop' in nodes_builder.input_ids(mod.node_group))

def has_outcrop_curve(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Outcrop Curve' in nodes_builder.input_ids(mod.node_group))

def has_rock_layers(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Outcrop Foot End' in nodes_builder.input_ids(mod.node_group))

def has_thermal(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Thermal Steps' in nodes_builder.input_ids(mod.node_group))

def has_lowland_texture(obj):
    mod = modifier(obj)
    return bool(mod and 'Lowland Coverage' in nodes_builder.input_ids(mod.node_group))

def has_paint(obj: bpy.types.Object) -> bool:
    mod = modifier(obj)
    return bool(mod and 'Paint Guide' in nodes_builder.input_ids(mod.node_group))

def apply_recipe(obj, preset: str, reset_common: bool = True, *, keep_surface: bool = False) -> None:
    mod=modifier(obj)
    if not mod: raise ValueError('Select a Terrain Styles object first')
    style, values=presets.RECIPES[preset]
    available=nodes_builder.input_ids(mod.node_group)
    if preset == dune_field.PRESET:
        if dune_field.ENABLED not in available:
            raise ValueError('Use Upgrade Terrain before choosing Dune Field')
        # Match the original 10 m relief on a 200 m field without resizing existing terrain.
        from . import extent
        span = extent.span(mod)
        values = {**values, 'Height': span * .05}
    if preset in materials.LANDFORM_SURFACES and 'Thermal Steps' not in available:
        raise ValueError('Upgrade this terrain for heightmaps and erosion first')
    old=socket(mod,'Material').value
    mat = old if keep_surface else None
    if mat is None:
        mat=materials.create_material(style, preset='DUNES' if preset == dune_field.PRESET else preset)
        remap=next((n for n in mat.node_tree.nodes if n.bl_idname=='ShaderNodeMapRange' and n.label=='Height range in metres'),None)
        if remap:
            remap.inputs['From Min'].default_value,remap.inputs['From Max'].default_value=presets.BAND_RANGES[preset]
        layer_materials.remember_controls(obj.tsg_landscape, old)
        if 'Show Outcrop' in available and socket(mod, 'Show Outcrop').value:
            try:
                layer_materials.attach_outcrop(bpy.context, mat, obj.tsg_landscape, set())
            except Exception:
                bpy.data.materials.remove(mat)
                raise
    for k,v in (presets.COMMON if reset_common else {}).items():
        if k in available: set_input(mod,k,v)
    for k,v in values.items():
        if k in available: set_input(mod,k,v)
    if dune_field.ENABLED in available:
        set_input(mod, dune_field.ENABLED, preset == dune_field.PRESET)
    set_input(mod,'Style Index',presets.STYLE_INDEX[style])
    obj.active_material=mat
    set_input(mod,'Material',mat)
    if 'Water Material' in available and not socket(mod,'Water Material').value:
        set_input(mod,'Water Material',materials.create_water_material())
    obj['tsg_style']=style; obj['tsg_preset']=preset
    obj.update_tag(refresh={'OBJECT','DATA'})
    if old and old.users==0 and old.name.startswith('TSG '):
        if old.get('tsg_layered') or old.get('tsg_outcrop_surface'): layer_materials.discard_composite(old)
        else: bpy.data.materials.remove(old)

def create_terrain(collection, preset):
    """Create an editable generator without depending on selection or viewport state."""
    from . import template
    dunes = preset == dune_field.PRESET
    mesh = bpy.data.meshes.new('TSG Terrain Base')
    obj = group = None
    try:
        mesh.uv_layers.new(name='UVMap')
        obj = bpy.data.objects.new('Dune Field' if dunes else 'Terrain Styles', mesh)
        collection.objects.link(obj)
        ensure_scatter_groups(obj)
        group = template.create()
        group['tsg_generator'] = True
        group['tsg_version'] = GENERATOR_VERSION
        mod = obj.modifiers.new('Terrain Geometry', 'NODES')
        mod.node_group = group
        if dunes:
            for axis in 'XY':
                set_input(mod, 'Size ' + axis, dune_field.SIZE)
                set_input(mod, 'Vertices ' + axis, dune_field.RESOLUTION)
            set_input(mod, adaptive_topology.ON, False)
        apply_recipe(obj, preset)
        return obj
    except Exception:
        if obj:
            bpy.data.objects.remove(obj, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
        if group and not group.users:
            bpy.data.node_groups.remove(group)
        raise


class TSG_OT_generate(bpy.types.Operator):
    bl_idname='mesh.tsg_generate'; bl_label='Generate Terrain'; bl_description='Create a procedural Geometry Nodes terrain'; bl_options={'REGISTER','UNDO'}
    dunes: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        obj = None
        try:
            preset = dune_field.PRESET if self.dunes else presets.DEFAULT['REALISTIC']
            obj = create_terrain(context.collection, preset)
            obj.location = context.scene.cursor.location
            for item in context.selected_objects:
                item.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj
            vegetation.initialize(context, obj)
            self.report({'INFO'}, 'Procedural terrain created')
            return {'FINISHED'}
        except Exception as exc:
            if obj:
                mesh, group = obj.data, modifier(obj).node_group
                bpy.data.objects.remove(obj, do_unlink=True)
                if not mesh.users:
                    bpy.data.meshes.remove(mesh)
                if not group.users:
                    bpy.data.node_groups.remove(group)
            self.report({'ERROR'}, f'Terrain generation failed: {exc}')
            return {'CANCELLED'}


class TSG_OT_style(bpy.types.Operator):
    bl_idname='object.tsg_style'; bl_label='Apply Style'; bl_description='Apply style defaults and create its material'; bl_options={'REGISTER','UNDO'}
    style: EnumProperty(items=presets.STYLES)
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try: apply_recipe(context.active_object,presets.DEFAULT[self.style]); self.report({'INFO'},f'{self.style.title()} style applied'); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_preset(bpy.types.Operator):
    bl_idname='object.tsg_preset'; bl_label='Apply Preset'; bl_options={'REGISTER','UNDO'}
    choice: EnumProperty(items=presets.PRESETS, options={'SKIP_SAVE','HIDDEN'})
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            obj = context.active_object
            apply_recipe(obj, self.choice, keep_surface=obj.tsg_landscape.keep_preset_surface)
            if self.choice in presets.PRESET_GRIDS:
                from . import extent
                extent.apply_grid(obj, modifier(obj), *presets.PRESET_GRIDS[self.choice])
            self.report({'INFO'}, 'Terrain preset applied')
            return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_reset(bpy.types.Operator):
    bl_idname='object.tsg_reset'; bl_label='Reset to Style Defaults'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            obj = context.active_object
            default = presets.DEFAULT.get(obj.get('tsg_style'), 'MOUNTAINS')
            apply_recipe(obj, dune_field.PRESET if obj.get('tsg_preset') == dune_field.PRESET else default)
            self.report({'INFO'},'Style defaults restored; dimensions retained'); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_random_seed(bpy.types.Operator):
    bl_idname='object.tsg_random_seed'; bl_label='Randomize Seed'; bl_description='Create another variation without resetting your settings'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            obj = context.active_object
            if obj.get('tsg_preset') == dune_field.PRESET:
                set_input(modifier(obj), dune_field.PREFIX + 'Seed', random.randrange(10001))
            else:
                set_input(modifier(obj), 'Seed', float(random.randrange(-9999,10000)))
            obj.update_tag(refresh={'OBJECT','DATA'}); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_prepare_shore(bpy.types.Operator):
    bl_idname = 'object.tsg_prepare_shore'
    bl_label = 'Prepare Wet Material'
    bl_description = 'Add shoreline shading to a private copy of the active surface material'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = modifier(obj)
        return bool(mod and wet_shoreline.ENABLED in nodes_builder.input_ids(mod.node_group)
                    and obj.active_material and not obj.active_material.get('tsg_wet_ready'))

    def execute(self, context):
        obj = context.active_object
        original = obj.active_material
        try:
            mat = wet_shoreline.prepared_copy(original)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if obj.data.users > 1:
            obj.material_slots[obj.active_material_index].link = 'OBJECT'
        obj.active_material = mat
        set_input(modifier(obj), 'Material', mat)
        obj.update_tag(refresh={'OBJECT', 'DATA'})
        return {'FINISHED'}


class TSG_OT_upgrade(bpy.types.Operator):
    bl_idname='object.tsg_upgrade'; bl_label='Upgrade Terrain to Pro'; bl_description='Replace the old node group while keeping matching inputs and the existing surface material'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context):
        mod=modifier(context.active_object)
        return mod is not None and mod.node_group.get('tsg_version', 0) < GENERATOR_VERSION
    def execute(self,context):
        obj=context.active_object; mod=modifier(obj); old=mod.node_group; group=None; previous={}
        try:
            previous={name:socket(mod,name).value for name in nodes_builder.input_ids(old)}
            group=nodes_builder.upgraded_group(old); group['tsg_generator']=True; group['tsg_version']=GENERATOR_VERSION
            mod.node_group=group
            # Blender may retain values by old socket identifier across a group
            # replacement. Initialize every new input before restoring by name.
            available = nodes_builder.input_ids(group)
            for name, _typ, default, _low, _high in nodes_builder.SOCKETS:
                if name in available and name not in previous and default is not None:
                    source = landscape_masks.LEGACY_VALUES.get(name)
                    set_input(mod, name, previous.get(source, default))
            for name,value in previous.items():
                if name in available: set_input(mod,name,value)
            if 'Show Outcrop' in previous and 'Outcrop Use Curve' not in previous:
                set_input(mod, 'Outcrop Use Curve', False)
            if not socket(mod,'Water Material').value:
                set_input(mod,'Water Material',materials.create_water_material())
            ensure_scatter_groups(obj)
            ensure_uv_layer(obj)
            synchronize_surface_slot(obj,initialize=True)
            obj.update_tag(refresh={'OBJECT','DATA'})
            if any(n.get('tsg_surface_frame') for n in old.nodes):
                from . import triplanar
                triplanar.ensure_surface_frame(group)
            if 'Vegetation Height' not in previous:
                vegetation.initialize(context, obj)
            self.report({'INFO'},'Terrain upgraded; existing settings and surface material retained'); return {'FINISHED'}
        except Exception as exc:
            mod.node_group=old
            for name,value in previous.items():
                try: set_input(mod,name,value)
                except Exception: pass
            if group and group.users==0: bpy.data.node_groups.remove(group)
            self.report({'ERROR'},f'Upgrade failed: {exc}'); return {'CANCELLED'}

class TSG_OT_setup_surface_slot(bpy.types.Operator):
    bl_idname='object.tsg_setup_surface_slot'; bl_label='Enable Material Slot'; bl_description='Add the current surface material to the normal Blender material slot'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            synchronize_surface_slot(context.active_object,initialize=True)
            self.report({'INFO'},'Material slot enabled'); return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)); return {'CANCELLED'}

class TSG_OT_outcrop_shape(bpy.types.Operator):
    bl_idname = 'object.tsg_outcrop_shape'
    bl_label = 'Set Rock Outcrop Shape'
    bl_options = {'REGISTER', 'UNDO'}
    shape: IntProperty(min=0, max=2)

    @classmethod
    def poll(cls, context):
        return has_outcrop(context.active_object)

    def execute(self, context):
        set_input(modifier(context.active_object), 'Outcrop Shape', self.shape)
        context.active_object.update_tag()
        return {'FINISHED'}


def prepare_outcrop_material(context, terrain):
    settings = terrain.tsg_landscape
    base = terrain.active_material or socket(modifier(terrain), 'Material').value
    layer_materials.remember_controls(settings, base)
    mat = base.copy() if base else bpy.data.materials.new('TSG Terrain')
    try:
        mat.use_fake_user = False
        if not layer_materials.rotation_node(base, 'outcrop'):
            mat.name = (base.name if base else 'Terrain') + ' • Rock Outcrop'
        notices = set()
        layer_materials.attach_outcrop(context, mat, settings, notices)
        return base, mat, notices
    except Exception:
        if mat.get('tsg_outcrop_surface'):
            layer_materials.discard_composite(mat)
        else:
            bpy.data.materials.remove(mat)
        raise


def assign_outcrop_material(terrain, base, mat):
    if base and not (base.get('tsg_outcrop_surface') or base.get('tsg_layered')):
        terrain.tsg_landscape.previous_surface = base
    terrain.active_material = mat
    set_input(modifier(terrain), 'Material', mat)
    terrain.update_tag(refresh={'OBJECT','DATA'})
    if base:
        layer_materials.discard_composite(base)


class TSG_OT_apply_outcrop(bpy.types.Operator):
    bl_idname = 'object.tsg_apply_outcrop'
    bl_label = 'Apply Rock Materials'
    bl_description = 'Blend the outcrop into a local copy of the current terrain surface'
    bl_options = {'REGISTER', 'UNDO'}
    enable: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return has_outcrop(context.active_object)

    def execute(self, context):
        obj = context.active_object
        new = None
        try:
            base, new, notices = prepare_outcrop_material(context, obj)
            assign_outcrop_material(obj, base, new)
            if self.enable:
                set_input(modifier(obj), 'Show Outcrop', True)
            obj.update_tag(refresh={'OBJECT','DATA'})
            self.report({'WARNING'} if notices else {'INFO'}, '. '.join(sorted(notices)) or 'Rock material applied')
            return {'FINISHED'}
        except Exception as exc:
            if new and not new.users:
                layer_materials.discard_composite(new)
            self.report({'ERROR'}, f'Cannot apply rock material: {exc}')
            return {'CANCELLED'}


def rebuild_layers(context, *, mix=None):
    # Presets already contain the live mapping and displacement settings.
    preset = mix is not None
    obj = context.active_object
    settings = obj.tsg_landscape
    old = obj.active_material
    from . import custom_materials
    custom_materials.clear_refresh(obj)
    if not preset:
        layer_materials.remember_controls(settings, old)
    rock_active = has_outcrop(obj) and (socket(modifier(obj), 'Show Outcrop').value or
                  any(getattr(settings, key) for key, _ in layer_materials.ROCK_LAYERS)
                  or (old and old.get('tsg_outcrop_surface')))
    composite, notices = layer_materials.build(context, settings, with_outcrop=rock_active)
    try:
        # A new Ground or Lowlands base can change the first layer's coverage.
        custom_materials._sync_scatter(obj)
        if any(custom_materials._project(layer, zone)
               for zone, _, layer in custom_materials.all_layers(settings) if layer.material):
            from . import triplanar
            if not triplanar.ensure_surface_frame(modifier(obj).node_group):
                notices.add('The modified generator does not store surface coordinates. Triplanar mapping uses object coordinates')
    except Exception:
        layer_materials.discard_composite(composite)
        raise
    if not preset and old and (old.get('tsg_layered') or old.get('tsg_outcrop_surface') or
                (obj.modifiers[-1].type == 'SUBSURF' and obj.modifiers[-1].use_adaptive_subdivision)):
        composite.displacement_method = old.displacement_method
    else:
        composite.displacement_method = settings.surface_method
    if old and not (old.get('tsg_layered') or old.get('tsg_outcrop_surface')):
        settings.previous_surface = old
    if preset:
        for key, value in mix.items():
            node = composite.node_tree.nodes.get(key)
            if node:
                node.outputs[0].default_value = value
    obj.active_material = composite
    set_input(modifier(obj), 'Material', composite)
    obj.update_tag(refresh={'OBJECT','DATA'})
    if old:
        layer_materials.discard_composite(old)
    return notices


class TSG_OT_apply_layers(bpy.types.Operator):
    bl_idname = 'object.tsg_apply_layers'
    bl_label = 'Apply Materials'
    bl_description = 'Build or refresh the layered surface using the current source materials'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return has_landscape(context.active_object)

    def execute(self, context):
        try:
            notices = rebuild_layers(context)
            self.report({'WARNING'} if notices else {'INFO'},
                        '. '.join(sorted(notices)) if notices else 'Landscape layers applied')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, f'Cannot build landscape layers: {exc}')
            return {'CANCELLED'}


class TSG_OT_restore_surface(bpy.types.Operator):
    bl_idname = 'object.tsg_restore_surface'
    bl_label = 'Restore Previous Surface'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(has_landscape(obj) and obj.tsg_landscape.previous_surface and
                    obj.active_material and (obj.active_material.get('tsg_layered') or obj.active_material.get('tsg_outcrop_surface')))

    def execute(self, context):
        obj = context.active_object
        old = obj.active_material
        layer_materials.remember_controls(obj.tsg_landscape, old)
        obj.active_material = obj.tsg_landscape.previous_surface
        set_input(modifier(obj), 'Material', obj.active_material)
        obj.update_tag(refresh={'OBJECT', 'DATA'})
        layer_materials.discard_composite(old)
        self.report({'INFO'}, 'Previous surface restored')
        return {'FINISHED'}


class TSG_OT_adaptive_displacement(bpy.types.Operator):
    bl_idname = 'object.tsg_adaptive_displacement'
    bl_label = 'Enable Cycles Adaptive Displacement'
    bl_description = 'Switch this scene to Cycles and enable camera-adaptive subdivision on this terrain'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and
                    (modifier(obj) or obj.get('tsg_mesh_copy')) and mesh_detail.output_for(obj.active_material))

    def execute(self, context):
        obj, scene = context.active_object, context.scene
        mat = obj.active_material
        out = mat.node_tree.get_output_node('CYCLES')
        has_displacement = bool(out and out.inputs['Displacement'].is_linked)
        last = obj.modifiers[-1] if obj.modifiers else None
        if last and last.type != 'SUBSURF' and last.use_pin_to_last:
            self.report({'ERROR'}, f'Unpin {last.name} from the end of the stack to allow adaptive subdivision last')
            return {'CANCELLED'}
        old_engine, old_method = scene.render.engine, mat.displacement_method
        created = None
        added = None
        moved_from = None
        flags = None
        try:
            # Cycles 5.3 reads adaptive settings on the last Subsurf modifier.
            # Keep any artist-authored subdivision type and dicing values.
            if not last or last.type != 'SUBSURF':
                managed = next((m for m in obj.modifiers if m.type == 'SUBSURF'
                                and m.persistent_uid == obj.get('tsg_adaptive_uid')), None)
                if managed:
                    moved_from = list(obj.modifiers).index(managed)
                    obj.modifiers.move(moved_from, len(obj.modifiers)-1)
                    last = managed
                else:
                    created = obj.modifiers.new('Terrain • Adaptive Displacement', 'SUBSURF')
                    last = created
                    last.subdivision_type = 'SIMPLE'
                    last.levels = 0
                    last.render_levels = 2
                    last.adaptive_pixel_size = 2.
                    obj['tsg_adaptive_uid'] = last.persistent_uid
            if obj.modifiers[-1] != last:
                raise RuntimeError('The subdivision modifier must be last in the modifier stack')
            flags = (last.use_adaptive_subdivision, last.show_render, last.show_viewport)
            last.use_adaptive_subdivision = True
            last.show_render = True
            last.show_viewport = True
            scene.render.engine = 'CYCLES'
            # The stock style already has a procedural height feeding its Bump.
            # Reuse it for physical displacement only on explicit activation.
            bump = mat.node_tree.nodes.get('TSG Surface Detail')
            if (not has_displacement and 'tsg_baked_peak' not in obj and bump and
                    bump.type == 'BUMP' and bump.inputs['Height'].is_linked):
                added = mat.node_tree.nodes.new('ShaderNodeDisplacement')
                added.name = 'TSG Style Displacement'
                added.location = (out.location.x - 250, out.location.y - 400)
                added.space = 'OBJECT'
                added.inputs['Scale'].default_value = .025
                mat.node_tree.links.new(bump.inputs['Height'].links[0].from_socket, added.inputs['Height'])
                mat.node_tree.links.new(added.outputs[0], out.inputs['Displacement'])
                has_displacement = True
            if has_displacement and mat.displacement_method != 'DISPLACEMENT':
                mat.displacement_method = 'BOTH'
            obj.update_tag(refresh={'OBJECT', 'DATA'})
            message = ('Cycles adaptive displacement enabled on this terrain' if has_displacement
                       else 'Adaptive subdivision enabled. Add a Height map for surface displacement')
            self.report({'INFO'}, message)
            return {'FINISHED'}
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if added:
                mat.node_tree.nodes.remove(added)
            if created:
                obj.modifiers.remove(created)
                if 'tsg_adaptive_uid' in obj: del obj['tsg_adaptive_uid']
            else:
                if flags:
                    last.use_adaptive_subdivision, last.show_render, last.show_viewport = flags
                if moved_from is not None:
                    obj.modifiers.move(list(obj.modifiers).index(last), moved_from)
            scene.render.engine, mat.displacement_method = old_engine, old_method
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


def _mesh_before_adaptive(obj, context, adaptive):
    """Bake the upstream stack. The final camera-dependent modifier belongs on the copy."""
    visible = adaptive is not None and adaptive.show_viewport
    mod = modifier(obj)
    preview = vegetation.preview_name(mod)
    try:
        if preview:
            set_input(mod, landscape_masks.PREVIEW_ON, False)
            obj.update_tag()
        if visible:
            adaptive.show_viewport = False
        context.view_layer.update()
        deps = context.evaluated_depsgraph_get()
        return bpy.data.meshes.new_from_object(obj.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
    finally:
        if visible:
            adaptive.show_viewport = True
        if preview:
            set_input(mod, landscape_masks.PREVIEW_ON, True)
            obj.update_tag()
        if visible or preview:
            context.view_layer.update()


def _copy_adaptive(source, baked):
    dest = baked.modifiers.new(source.name, 'SUBSURF')
    for key in ('subdivision_type', 'levels', 'render_levels', 'quality', 'uv_smooth',
                'boundary_smooth', 'use_creases', 'use_limit_surface', 'use_custom_normals', 'show_only_control_edges',
                'use_adaptive_subdivision', 'adaptive_space', 'adaptive_pixel_size',
                'adaptive_object_edge_length', 'show_viewport', 'show_render'):
        setattr(dest, key, getattr(source, key))


class TSG_OT_bake_copy(bpy.types.Operator):
    bl_idname='object.tsg_bake_copy'; bl_label='Create Mesh Copy'; bl_description='Create an independent evaluated mesh while keeping the procedural original'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return modifier(context.active_object) is not None
    def execute(self,context):
        try:
            mesh_detail.convert(context, context.active_object, 'KEEP', 0, False)
            self.report({'INFO'}, 'Mesh copy created; original terrain remains editable')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, f'Cannot create mesh copy: {exc}')
            return {'CANCELLED'}


class TSG_OT_load_heightmap(bpy.types.Operator, ImportHelper):
    bl_idname = 'object.tsg_load_heightmap'
    bl_label = 'Load Heightmap'
    bl_description = 'Load a grayscale elevation raster as Non-Color data'
    bl_options = {'REGISTER', 'UNDO'}
    filter_glob: StringProperty(default='*.png;*.tif;*.tiff;*.exr;*.hdr;*.tga;*.jpg;*.jpeg',
                                options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return has_thermal(context.active_object)

    def execute(self, context):
        created = None
        try:
            path = Path(bpy.path.abspath(self.filepath)).resolve(strict=True)
            img = next((i for i in bpy.data.images if i.get('tsg_elevation_source') and
                        i.colorspace_settings.name == 'Non-Color' and
                        Path(bpy.path.abspath(i.filepath, library=i.library)).resolve() == path), None)
            if img is None:
                created = img = bpy.data.images.load(str(path), check_existing=False)
                if not img.size[0]:
                    raise ValueError('Image has no readable pixel data')
                img.colorspace_settings.name = 'Non-Color'
                img['tsg_elevation_source'] = True
            from . import extent
            mod = modifier(context.active_object)
            extent.fit_raster(mod)
            set_input(mod, 'Heightmap Image', img)
            context.active_object.update_tag()
            self.report({'INFO'}, f'Heightmap loaded: {img.name}')
            return {'FINISHED'}
        except (OSError, RuntimeError, ValueError, TypeError) as exc:
            if created and not created.users:
                bpy.data.images.remove(created)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

CLASSES=(TSG_OT_load_heightmap,TSG_OT_generate,TSG_OT_style,TSG_OT_preset,TSG_OT_reset,TSG_OT_random_seed,TSG_OT_upgrade,TSG_OT_prepare_shore,
         TSG_OT_setup_surface_slot,TSG_OT_bake_copy,mesh_detail.TSG_OT_convert_mesh,mesh_detail.TSG_OT_return_generator,TSG_OT_apply_layers,TSG_OT_restore_surface,
         TSG_OT_adaptive_displacement,TSG_OT_apply_outcrop,TSG_OT_outcrop_shape,pbr_maps.TSG_OT_import_pbr)
