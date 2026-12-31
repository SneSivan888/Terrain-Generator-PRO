# SPDX-License-Identifier: GPL-3.0-or-later
"""Viewport panel directly exposes modifier inputs."""
import bpy
from . import adaptive_topology as topo
from . import presets, dune_field, wet_shoreline, terrain_layers, extent, preview as performance_ui, terrain_presets
from . import vegetation, mesh_detail, custom_materials, operators, nodes_builder, landscape_masks, layer_materials, road_tools, outcrop, paint_tools, paint_masks, asset_scatter


def draw_dune_controls(layout, mod, *, standalone=False):
    """Also expose the original inputs on Dune Field 1.0.0 objects."""
    ids = nodes_builder.input_ids(mod.node_group)
    sections = [
        ('Dune Field', ('Scale', 'Seed', 'Direction', 'Stretch', 'Bend', 'Crest Smoothness', 'Variation')),
        ('Fine Geometry', ('Ripples', 'Ripple Scale', 'Surface Detail')),
    ]
    if standalone:
        sections.insert(0, ('Terrain', ('Size', 'Resolution', 'Height')))
    for title, names in sections:
        head, body = layout.panel('tsg_dunes_' + names[0], default_closed=False)
        head.label(text=title)
        if body is None:
            continue
        for name in names:
            key = name
            if not standalone:
                key = 'Wind Direction' if name == 'Direction' else dune_field.PREFIX + name
            if key in ids:
                body.prop(getattr(mod.properties.inputs, ids[key]), 'value', text=name)
        if title == 'Fine Geometry':
            body.label(text='Ripples need a dense grid', icon='INFO')


class TSG_PT_panel(bpy.types.Panel):
    bl_label='Terrain Styles'; bl_idname='TSG_PT_panel'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='Terrain'
    def draw(self,context):
        layout=self.layout; obj=context.active_object; mod=operators.modifier(obj)
        if paint_tools.owner(context):
            layout.label(text='Weight Paint')
            layout.template_list('MESH_UL_vgroups', 'tsg_paint_channels', obj, 'vertex_groups',
                                 obj.vertex_groups, 'active_index', rows=4)
            layout.operator('object.tsg_finish_paint', icon='LOOP_BACK')
            return
        scatter = asset_scatter.scatter_modifier(obj)
        if scatter:
            layout.label(text=obj.name, icon='OUTLINER_OB_POINTCLOUD')
            layout.prop(operators.socket(scatter,'Asset'), 'value', text='Asset')
            mask = operators.socket(scatter, 'Mask').value
            layout.operator_menu_enum('object.tsg_scatter_mask','mask',text=mask.removeprefix('GeoScatter_').replace('_',' '))
            draw_inputs(layout, scatter, [('Density','Density / local m²'), ('Size Min','Minimum scale'),
                                          ('Size Max','Maximum scale'), ('Seed','Seed'), ('Follow Slope','Follow slope')])
            layout.operator('object.tsg_scatter_terrain', icon='LOOP_BACK')
            return
        if road_tools.curve_owner(context):
            layout.label(text='Draw on the terrain or edit the curve handles.')
            layout.operator('object.tsg_finish_road', icon='LOOP_BACK')
            return
        layout.operator('mesh.tsg_generate', icon='MESH_GRID')
        terrain_presets.draw(layout, context, mod)
        if not mod and obj and obj.get('tsg_mesh_copy'):
            layout.label(text=obj.name, icon='MESH_DATA')
            if 'tsg_baked_peak' in obj:
                layout.label(text='Displacement is baked into the vertices.')
            if obj.get('tsg_source_object'):
                layout.operator('object.tsg_return_generator', icon='LOOP_BACK')
            return
        if not mod:
            if obj:
                for candidate in obj.modifiers:
                    if candidate.type == 'NODES' and candidate.node_group and candidate.node_group.get('dune_field'):
                        draw_dune_controls(layout, candidate, standalone=True)
                        break
            return
        layout.label(text=obj.name, icon='OBJECT_DATA')
        if operators.TSG_OT_upgrade.poll(context):
            layout.operator('object.tsg_upgrade', text='Upgrade Terrain', icon='FILE_REFRESH')
        preview = vegetation.preview_name(mod)
        if preview:
            title = next((layer.name for layer in obj.tsg_relief.layers
                          if preview == terrain_layers.core.MASK_PREFIX + layer.uid),
                         preview.removeprefix('GeoScatter_'))
            layout.operator('object.tsg_vegetation', text='End Topology Preview' if preview == topo.LEVEL else 'End Mask Preview • ' + title, icon='HIDE_OFF').action = 'END'
        if obj.tsg_landscape.preview_mask:
            layout.prop(obj.tsg_landscape, 'preview_mask', text='Mask Preview', toggle=True, icon='HIDE_OFF')
        header, body = layout.panel('tsg_style_presets', default_closed=True)
        header.label(text='Styles & Presets', icon='PRESET')
        if body:
            label = presets.PRESET_LABELS.get(obj.get('tsg_preset'), 'Select Preset')
            body.operator_menu_enum('object.tsg_preset', 'choice', text=label)
        ids=nodes_builder.input_ids(mod.node_group)
        for title,names in [('Shape',('Size X','Size Y','Vertices X','Vertices Y','Height','Offset')),
                            ('Noise',('Seed','Scale','Detail','Roughness','Lacunarity','Warp','Wind Direction','Ridges')),
                            ('Adjustments',('Island','Coast Irregularity','Terraces','Terrace Step','Erosion Detail','Smooth','Clamp Min','Clamp Max'))]:
            if title == 'Noise' and dune_field.ENABLED in ids and operators.socket(mod, dune_field.ENABLED).value:
                draw_dune_controls(layout, mod)
                continue
            head, box = layout.panel('tsg_shape_' + names[0], default_closed=title != 'Shape')
            head.label(text=title)
            if box is None:
                continue
            if title == 'Shape' and mod.node_group.get('tsg_version', 0) >= 22:
                extent.draw(box, obj)
                if obj.tsg_extent.extend:
                    names = names[4:]
            for name in names:
                ident=ids.get(name)
                if ident: box.prop(getattr(mod.properties.inputs,ident),'value',text=name)
        head, body = layout.panel('tsg_performance', default_closed=True)
        head.label(text='Performance', icon='TIME')
        if body:
            performance_ui.draw(body, obj, mod)
        terrain_layers.draw(layout, obj, mod, preview)
        if topo.ON in ids:
            head, box = layout.panel('tsg_topology', default_closed=True)
            toggle = operators.socket(mod, topo.ON)
            head.prop(toggle, 'value', text=topo.ON)
            if box:
                if topo.SHADE in ids:
                    box.prop(operators.socket(mod, topo.SHADE), 'value', text='Shade Smooth')
                settings = box.column(align=True)
                settings.enabled = toggle.value
                if topo.ROUNDING in ids:
                    settings.prop(operators.socket(mod, topo.ROUNDING), 'value', text='Slope Rounding', slider=True)
                settings.prop(operators.socket(mod, topo.ANGLE), 'value', text='Minimum Edge Slope')
                target = operators.socket(mod, topo.TARGET)
                settings.prop(target, 'value', text='Target Length')
                if target.value == 0:
                    step = max(operators.socket(mod, 'Size ' + k).value /
                               max(1, operators.socket(mod, 'Vertices ' + k).value - 1) for k in 'XY')
                    settings.label(text=f'Auto • {1.5 * step:.4g} terrain units')
                settings.prop(operators.socket(mod, topo.STEPS), 'value', text='Pass Count')
                settings.prop(operators.socket(mod, topo.BUDGET), 'value', text='Max New Vertices')
                settings.label(text='The entire pass is skipped if it exceeds the limit.', icon='INFO')
                active = preview == topo.LEVEL
                row = box.row()
                row.enabled = toggle.value or active
                row.operator('object.tsg_vegetation', text='End Topology Preview' if active else 'Preview Topology',
                             depress=active, icon='MESH_GRID').action = 'TOPOLOGY'
                if active:
                    box.label(text='Blue • original mesh')
                    box.label(text='Turquoise → green → yellow • 1–3')
                    box.label(text='Red → purple • 4–5')
        if not operators.has_landscape(obj):
            draw_surface_settings(layout, obj, mod)


def draw_surface_settings(layout, obj, mod):
    ids = nodes_builder.input_ids(mod.node_group)
    header, mapping = layout.panel('tsg_uv_settings', default_closed=True)
    header.label(text='Terrain UV Mapping')
    if mapping:
        for name in ('UV Scale X', 'UV Scale Y', 'UV Rotation Z'):
            if name in ids:
                mapping.prop(operators.socket(mod, name), 'value', text=name)
    head, box = layout.panel('tsg_surface_settings', default_closed=True)
    head.label(text='Surface Material')
    if box is None:
        return
    key=ids.get('Material'); mat=operators.socket(mod,'Material').value if key else None
    if not obj.material_slots:
        box.operator('object.tsg_setup_surface_slot',icon='MATERIAL')
    else:
        box.template_ID(obj,'active_material',new='material.new')
    if mat and mat.node_tree:
        ramp=mat.node_tree.nodes.get('TSG Height Bands')
        if ramp: box.template_color_ramp(ramp,'color_ramp',expand=True)
        remap=next((n for n in mat.node_tree.nodes if n.bl_idname=='ShaderNodeMapRange' and n.label=='Height range in metres'),None)
        if remap:
            box.prop(remap.inputs['From Min'],'default_value',text='Band min (m)')
            box.prop(remap.inputs['From Max'],'default_value',text='Band max (m)')
        freq=mat.node_tree.nodes.get('TSG Hex Scale')
        width=mat.node_tree.nodes.get('TSG Hex Line Width')
        emission=mat.node_tree.nodes.get('TSG Emission Strength')
        if freq: box.prop(freq.outputs[0],'default_value',text='Hex scale')
        if width: box.prop(width.inputs[1],'default_value',text='Hex threshold')
        if emission: box.prop(emission.inputs[1],'default_value',text='Emission')
        slope=mat.node_tree.nodes.get('TSG Slope Influence'); bump=mat.node_tree.nodes.get('TSG Surface Detail')
        if slope: box.prop(slope.inputs[1],'default_value',text='Slope influence')
        if bump: box.prop(bump.inputs['Strength'],'default_value',text='Surface detail')
        ripple=mat.node_tree.nodes.get('TSG Ripple Strength')
        if ripple: box.prop(ripple.inputs[1],'default_value',text='Sand ripples')


class TSG_PT_water(bpy.types.Panel):
    bl_order = 40
    def draw_header(self, context):
        self.layout.label(text='', icon='MOD_FLUID')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Water'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.modifier(context.active_object) is not None

    def draw(self, context):
        mod = operators.modifier(context.active_object)
        ids = nodes_builder.input_ids(mod.node_group)
        box = self.layout
        names = ['Show Water', 'Water Level', 'Water Scale X', 'Water Scale Y', 'Water Material']
        if not operators.has_independent_masks(context.active_object):
            names.extend(('Grass Shore Fade', 'Stone Band Width', 'Stone Band Fade'))
        draw_inputs(box, mod, [(name, name) for name in names if name in ids])
        if ids.get('Water Material'):
            water=operators.socket(mod,'Water Material').value
            if water and water.node_tree:
                shader=next((n for n in water.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
                if shader:
                    box.label(text='Water surface')
                    box.prop(shader.inputs['Base Color'],'default_value',text='Color')
                    box.prop(shader.inputs['Roughness'],'default_value',text='Roughness')

        if wet_shoreline.ENABLED not in ids:
            box.operator('object.tsg_upgrade', text='Upgrade Terrain for Wet Shoreline', icon='FILE_REFRESH')
            return
        head, body = box.panel('tsg_wet_shoreline', default_closed=True)
        head.label(text='Wet Shoreline', icon='MOD_FLUID')
        if body is None:
            return
        toggle = operators.socket(mod, wet_shoreline.ENABLED)
        body.prop(toggle, 'value', text=wet_shoreline.ENABLED)
        if not operators.socket(mod, 'Show Water').value:
            body.label(text='Turn on Show Water to see wet banks.', icon='INFO')
        mat = context.active_object.active_material
        if toggle.value and mat and not mat.get('tsg_wet_ready'):
            body.operator('object.tsg_prepare_shore', icon='MATERIAL')
        settings = body.column(align=True)
        settings.enabled = toggle.value
        for key, *_ in wet_shoreline.SOCKETS[1:]:
            settings.prop(getattr(mod.properties.inputs, ids[key]), 'value', text=key,
                          slider=key not in {'Wet Width', 'Patch Size'})


def menu_func(self, context):
    self.layout.operator('mesh.tsg_generate', text='Terrain Styles', icon='MESH_GRID')
    self.layout.operator('mesh.tsg_generate', text='Dune Field', icon='MESH_GRID').dunes = True

def material_slot(layout, obj, key, title):
    row = layout.row(align=True)
    row.prop(obj.tsg_landscape, key, text=title)
    row.operator('object.tsg_import_layer_maps', text='', icon='FILE_FOLDER').layer = key
    head, body = layout.panel('tsg_mapping_' + key, default_closed=True)
    head.label(text=title + ' · Mapping', icon='ORIENTATION_LOCAL')
    if body:
        draw_mapping(body, obj.tsg_landscape, obj.active_material, key)


def draw_mapping(layout, settings, mat, key):
    xy, strength = layer_materials.control_nodes(mat, key)
    if key.startswith('outcrop'):
        layout.prop(settings, key + '_size_x')
        layout.prop(settings, key + '_size_y')
    else:
        row = layout.row(align=True)
        for index, axis in enumerate(('X', 'Y')):
            if xy:
                row.prop(xy.inputs[index], 'default_value', text='Scale ' + axis)
            else:
                row.prop(settings, 'xy_' + key, index=index, text='Scale ' + axis)
    rotation = layer_materials.rotation_node(mat, key)
    if rotation:
        layout.prop(rotation.inputs[0], 'default_value', text='Rotation Z (°)')
    else:
        layout.prop(settings, 'rotation_' + key, text='Rotation Z (°)')
        if mat and mat.get('tsg_layered'):
            layout.label(text='Apply Materials to enable rotation', icon='INFO')
    if strength:
        layout.prop(strength.outputs[0], 'default_value', text='Displacement Strength')
        if key != 'all' and not mat.get('tsg_has_offset_' + key):
            layout.label(text='No height source in this layer', icon='INFO')
    else:
        layout.prop(settings, 'strength_' + key, text='Displacement Strength')


def draw_adaptive(layout, context):
    obj = context.active_object
    mat = obj.active_material
    last = obj.modifiers[-1] if obj.modifiers else None
    active = bool(last and last.type == 'SUBSURF' and last.use_adaptive_subdivision)
    if not mesh_detail.output_for(mat):
        layout.label(text='Select a terrain material.', icon='INFO')
        return
    relief = mesh_detail.has_offset(mat)
    if (not active or context.scene.render.engine != 'CYCLES' or not last.show_render
            or not last.show_viewport or (relief and mat.displacement_method == 'BUMP')):
        layout.operator('object.tsg_adaptive_displacement', text='Enable Adaptive Subdivision • Cycles', icon='MOD_SUBSURF')
    if last and last.type == 'SUBSURF':
        layout.prop(last, 'use_adaptive_subdivision', text='Adaptive Subdivision')
    if active:
        layout.prop(last, 'adaptive_space', text='Adaptive Space')
        prop = 'adaptive_pixel_size' if last.adaptive_space == 'PIXEL' else 'adaptive_object_edge_length'
        layout.prop(last, prop)
        layout.prop(last, 'levels', text='Viewport Levels')
        if prop == 'adaptive_pixel_size' and last.adaptive_pixel_size < 1:
            layout.label(text='Memory use rises sharply below 1 px.', icon='ERROR')
        if prop == 'adaptive_pixel_size' and relief and mat.displacement_method != 'BUMP':
            scene = context.scene.cycles
            preview = last.adaptive_pixel_size * scene.preview_dicing_rate
            final = last.adaptive_pixel_size * scene.dicing_rate
            layout.label(text=f'Viewport {preview:g} px  •  Render {final:g} px')
            if max(preview, final) > 4:
                layout.label(text='Try 2–4 px for detailed rocks.', icon='INFO')
        head, limits = layout.panel('tsg_scene_dicing', default_closed=True)
        head.label(text='Cycles • entire scene')
        if limits:
            limits.prop(context.scene.cycles, 'max_subdivisions')
            limits.prop(context.scene.cycles, 'preview_dicing_rate')
            limits.prop(context.scene.cycles, 'dicing_rate')
    box = layout.box()
    box.label(text='Bump & Displacement', icon='MATERIAL')
    box.prop(mat, 'displacement_method', text='Cycles')
    _, strength = layer_materials.control_nodes(mat, 'all')
    if strength and relief:
        box.prop(strength.outputs[0], 'default_value', text='Displacement • Overall Strength')
    style = mat.node_tree.nodes.get('TSG Style Displacement')
    if style and relief:
        box.prop(style.inputs['Scale'], 'default_value', text='Displacement Scale')
        box.prop(style.inputs['Midlevel'], 'default_value', text='Midlevel')
    bump = mat.node_tree.nodes.get('TSG Surface Detail')
    if bump:
        box.prop(bump.inputs['Strength'], 'default_value', text='Bump Strength')
        box.prop(bump.inputs['Distance'], 'default_value', text='Bump Distance')
    if 'tsg_baked_peak' in obj and not relief:
        box.label(text='Relief is already baked into the geometry.', icon='CHECKMARK')
    elif not relief:
        box.label(text='The Displacement output is disconnected.', icon='INFO')
    elif mat.displacement_method == 'BUMP':
        box.label(text='Bump affects shading only.', icon='INFO')
    elif context.scene.render.engine != 'CYCLES':
        box.label(text='Enable Cycles for true displacement.', icon='INFO')


class TSG_PT_detail_mesh(bpy.types.Panel):
    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Surface Detail & Mesh'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_order = 30
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(operators.modifier(obj) or (obj and obj.get('tsg_mesh_copy')))

    def draw_header(self, context):
        self.layout.label(text='', icon='MOD_SUBSURF')

    def draw(self, context):
        obj, layout = context.active_object, self.layout
        layout.enabled = obj.mode == 'OBJECT'
        draw_adaptive(layout, context)
        if not operators.modifier(obj):
            return
        s = obj.tsg_landscape
        box = layout.box()
        box.label(text='Convert Terrain to Mesh', icon='MESH_DATA')
        box.prop(s, 'mesh_mode')
        ready = True
        if s.mesh_mode == 'RELIEF':
            box.prop(s, 'mesh_levels')
            mod = operators.modifier(obj)
            percent = operators.socket(mod, performance_ui.grid.RENDER).value if performance_ui.supported(mod) else 100
            nx, ny = performance_ui.counts(mod, percent)
            factor = 2 ** s.mesh_levels
            count = ((nx - 1) * factor + 1) * ((ny - 1) * factor + 1)
            box.label(text=f'Before subdivision ≈ {count:,} vertices', icon='ERROR' if count > 2000000 else 'INFO')
            box.label(text='Material height will be baked into the vertices.')
            if not mesh_detail.has_offset(obj.active_material):
                ready = False
                box.label(text='Connect Displacement first.', icon='ERROR')
        elif s.mesh_mode == 'ADAPTIVE':
            last = obj.modifiers[-1]
            ready = last.type == 'SUBSURF' and last.use_adaptive_subdivision
            if not ready:
                box.label(text='Enable Adaptive Subdivision first.', icon='INFO')
        else:
            box.label(text='Relief stays in the material.', icon='INFO')
        box.prop(s, 'mesh_hide_source')
        if custom_materials.needs_refresh(obj):
            box.operator('object.tsg_apply_layers', icon='FILE_REFRESH')
            ready = False
        row = box.row()
        row.enabled = ready
        row.operator('object.tsg_convert_mesh', icon='MESH_DATA')



def draw_inputs(layout, mod, names, prefix=''):
    for key, label in names:
        layout.prop(operators.socket(mod, prefix + key), 'value', text=label)


ROCK_INPUTS = [('Rock Slope Start', 'Start slope'), ('Rock Slope Fade', 'Slope fade')]
HIGH_INPUTS = [('Highland Start', 'Start height (m)'), ('Highland Fade', 'Height fade (m)')]
SHORE_INPUTS = [('Beach Width', 'Width on land (m)'), ('Beach Rise', 'Rise above water (m)'),
                ('Shallow Depth', 'Shallow depth (m)')]
BED_INPUTS = [('Bed Start Depth', 'Start depth (m)'), ('Bed Fade Depth', 'Depth fade (m)')]


LOW_INPUTS = [('Lowland Coverage', 'Strength'), ('Lowland Ceiling', 'Full below (m)'),
              ('Lowland Blend Distance', 'Height fade (m)'), ('Lowland Slope Start', 'Full up to slope'),
              ('Lowland Slope Blend', 'Slope fade'), ('Lowland Edge Variation', 'Edge variation (m)'),
              ('Lowland Patch Size', 'Patch size (m)')]


class RegionPanel:
    bl_parent_id = 'TSG_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_landscape(context.active_object)

    def draw_header(self, context):
        self.layout.label(text='', icon='MATERIAL')

    def draw(self, context):
        obj = context.active_object
        layout = self.layout
        mod = operators.modifier(obj)
        if self.zone == 'low' and not operators.has_lowland_texture(obj):
            layout.operator('object.tsg_upgrade', text='Upgrade Terrain')
            return
        settings = obj.tsg_landscape
        if self.zone == 'lowground':
            box = layout.box()
            box.label(text='Lowland to Hill Transition', icon='MOD_MASK')
            fit = box.operator('object.tsg_custom_layer', text='Fit to Terrain', icon='FILE_REFRESH')
            fit.action, fit.zone = 'FIT_GROUND', 'lowground'
            box.prop(settings, 'lowground_height')
            box.prop(settings, 'lowground_fade')
            top = settings.lowground_height + settings.lowground_fade
            box.label(text=f'Mask is zero at and above {top:.2f} m.')
            head, slope = box.panel('tsg_lowground_angle', default_closed=True)
            head.label(text='Slope Limit')
            if slope:
                slope.prop(settings, 'lowground_slope')
                slope.prop(settings, 'lowground_slope_fade')
        if self.zone == 'rock':
            box = layout.box()
            box.prop(settings, 'fill_rock')
            if settings.fill_rock:
                base = next((l.material for l in settings.rock_stack.layers if l.enabled and l.material), None)
                if base:
                    box.label(text='Base • ' + base.name, icon='MATERIAL')
                    box.label(text='No layer mask, 100% strength')
                else:
                    box.label(text='Add and enable a Rock material', icon='INFO')
            draw_inputs(box, mod, [('Rock Slope Start', 'Rock Start'), ('Rock Slope Fade', 'Transition Width')])
        if self.zone == 'low' and not settings.ground and not settings.low and settings.low_stack.layers:
            layout.prop(settings, 'fill_ground')
        custom_materials.draw_material_layers(layout, obj, self.zone)
        layout.operator('object.tsg_apply_layers', icon='FILE_REFRESH')
        # Keep older base slots editable only on terrains that already use them.
        if getattr(settings, self.zone, None) or (self.zone == 'rock' and settings.rock_b):
            head, legacy = layout.panel('tsg_legacy_' + self.zone, default_closed=True)
            head.label(text='Original Base')
            if legacy:
                material_slot(legacy, obj, self.zone, self.base_title)
                if self.zone == 'rock' and settings.rock_b:
                    material_slot(legacy, obj, 'rock_b', 'Rock B')
                    mat = obj.active_material
                    if mat and mat.get('tsg_layered'):
                        for name, label, _ in layer_materials.ROCK_MIX_CONTROLS:
                            node = mat.node_tree.nodes.get(name)
                            if node:
                                legacy.prop(node.outputs[0], 'default_value', text=label)
        if not self.fields or self.zone == 'rock':
            return
        head, body = layout.panel('tsg_distribution_' + self.zone, default_closed=True)
        head.label(text='Coverage & Transitions', icon='MOD_MASK')
        if body:
            body.use_property_split = True
            draw_inputs(body, mod, self.fields)
            if self.zone == 'beach':
                if landscape_masks.BEACH_BLEND in nodes_builder.input_ids(mod.node_group):
                    body.prop(operators.socket(mod, landscape_masks.BEACH_BLEND), 'value',
                              text='Terrain Blend', slider=True)
                else:
                    body.operator('object.tsg_upgrade', text='Upgrade Terrain for Terrain Blend')


class TSG_PT_custom_rock(RegionPanel, bpy.types.Panel):
    bl_order = 20
    bl_label = 'Custom Material Rock'
    zone, base_title, fields = 'rock', 'Rock A', ROCK_INPUTS

    def draw(self, context):
        super().draw(context)
        if operators.has_thermal(context.active_object):
            head, body = self.layout.panel('tsg_scree_surface', default_closed=True)
            head.label(text='Thermal Scree')
            if body:
                material_slot(body, context.active_object, 'scree', 'Scree')
                draw_inputs(body, operators.modifier(context.active_object),
                            [('Deposit Start', 'Threshold (m)'), ('Deposit Fade', 'Fade (m)')])
                body.operator('object.tsg_apply_layers')


class TSG_PT_custom_beach(RegionPanel, bpy.types.Panel):
    bl_order = 21
    bl_label = 'Custom Material Beach'
    zone, base_title, fields = 'beach', 'Beach', SHORE_INPUTS

    @classmethod
    def poll(cls, context):
        return (super().poll(context) and
                operators.socket(operators.modifier(context.active_object), 'Show Water').value)

    def draw(self, context):
        super().draw(context)
        head, body = self.layout.panel('tsg_submerged_surface', default_closed=True)
        head.label(text='Underwater Bed')
        if body:
            material_slot(body, context.active_object, 'bed', 'Bed')
            draw_inputs(body, operators.modifier(context.active_object), BED_INPUTS)
            body.operator('object.tsg_apply_layers')


class TSG_PT_custom_lowlands(RegionPanel, bpy.types.Panel):
    bl_order = 22
    bl_label = 'Custom Materials Lowlands'
    zone, base_title, fields = 'low', 'Lowlands', LOW_INPUTS

    def draw(self, context):
        obj, layout = context.active_object, self.layout
        mod = operators.modifier(obj)
        super().draw(context)
        if 'Runoff Texture Strength' in nodes_builder.input_ids(mod.node_group):
            head, body = layout.panel('tsg_runoff_material', default_closed=True)
            head.label(text='Runoff Channels')
            if body:
                material_slot(body, obj, 'runoff', 'Runoff')
                draw_inputs(body, mod, [('Runoff Texture Strength', 'Coverage')])
                body.operator('object.tsg_apply_layers')
        head, body = layout.panel('tsg_shared_ground', default_closed=True)
        head.label(text='Ground & Shared Settings', icon='WORLD')
        if body:
            material_slot(body, obj, 'ground', 'Ground')
            draw_mapping(body, obj.tsg_landscape, obj.active_material, 'all')
            draw_surface_settings(body, obj, mod)
            body.operator('object.tsg_apply_layers')
            if operators.TSG_OT_restore_surface.poll(context):
                body.operator('object.tsg_restore_surface', icon='LOOP_BACK')
        if obj.tsg_landscape.layers:
            head, body = layout.panel('tsg_old_layers', default_closed=True)
            head.label(text='Existing Global Materials')
            if body:
                custom_materials.draw_material_layers(body, obj, 'global')
                body.operator('object.tsg_apply_layers')


class TSG_PT_custom_lowground(RegionPanel, bpy.types.Panel):
    bl_order = 23
    bl_label = 'Custom Material LowGround'
    zone, base_title, fields = 'lowground', 'LowGround', ()


class TSG_PT_custom_highlands(RegionPanel, bpy.types.Panel):
    bl_order = 24
    bl_label = 'Custom Materials Highlands'
    zone, base_title, fields = 'high', 'Highlands', HIGH_INPUTS


class TSG_PT_scatter_masks(bpy.types.Panel):
    bl_order = 80
    def draw_header(self, context):
        self.layout.label(text='', icon='GROUP_VERTEX')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Geo-Scatter Vertex Groups'
    bl_idname = 'TSG_PT_scatter_masks'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_independent_masks(context.active_object)

    def draw(self, context):
        obj = context.active_object
        layout = self.layout
        mod = operators.modifier(obj)
        updated = 'Grass Soft Rock' in nodes_builder.input_ids(mod.node_group)
        if operators.TSG_OT_upgrade.poll(context):
            layout.operator('object.tsg_upgrade', text='Upgrade Terrain for Beach Exclusion', icon='FILE_REFRESH')
        if not vegetation.ready(mod):
            return
        current = vegetation.preview_name(mod)
        if vegetation.TSG_OT_clean_vegetation_groups.poll(context):
            layout.operator('object.tsg_clean_vegetation_groups', icon='GROUP_VERTEX')

        def preview(body, key, name):
            active = current == name
            op = body.operator('object.tsg_vegetation', text='End Mask Preview' if active else 'Preview Mask',
                               depress=active, icon='HIDE_OFF')
            op.action = key

        def coverage(body, prefix):
            body.prop(operators.socket(mod, prefix + 'Density'), 'value', text='Overall Density', slider=True)
            if updated:
                body.prop(operators.socket(mod, prefix + 'Soft Rock'), 'value', text='Smooth Transition to Rock')
                if operators.socket(mod, prefix + 'Soft Rock').value:
                    col = body.column(align=True)
                    draw_inputs(col, mod, [('Rock Reach', 'Rock Overlap'), ('Rock Fade', 'Transition Width')], prefix)
                    col.label(text='Negative overlap leaves a gap.', icon='INFO')

        def noise(body, prefix):
            body.prop(operators.socket(mod, prefix + 'Noise'), 'value', text='Density Noise')
            if not operators.socket(mod, prefix + 'Noise').value:
                return
            box = body.box()
            if updated:
                box.prop(operators.socket(mod, prefix + 'Noise Strength'), 'value', text='Noise Strength', slider=True)
            draw_inputs(box, mod, [('Scale', 'Noise Scale'), ('Detail', 'Detail'), ('Seed', 'Seed')], prefix)
            header, advanced = box.panel('tsg_noise_advanced_' + prefix.strip(), default_closed=True)
            header.label(text='Noise Transition Shape')
            if advanced:
                row = advanced.row(align=True)
                draw_inputs(row, mod, [('From', 'From'), ('To', 'To')], prefix)
                draw_inputs(advanced, mod, [('Falloff', 'Transition Margin')], prefix)
                ease = operators.socket(mod, prefix + 'Ease').value
                op = 'object.tsg_grass_easing' if prefix == 'Grass ' else 'object.tsg_vegetation_easing'
                advanced.operator_menu_enum(op, 'ease', text=vegetation.EASE_ITEMS[ease][1])
                draw_inputs(advanced, mod, [('Invert', 'Invert Noise'), ('Variation', 'Irregularity')], prefix)

        shared = []
        if operators.socket(mod, 'Show Water').value:
            shared.append(('Grass Shore Fade', 'Waterline Fade (m)'))
        if operators.socket(mod, 'Road Curve').value:
            draw_inputs(layout, mod, [('Road Scatter Margin', 'Road Clearance (m)')])
        if operators.socket(mod, 'Show Outcrop').value:
            shared.append(('Outcrop Grass Clearance', 'Rock Outcrop Clearance'))
        if shared:
            box = layout.box()
            box.label(text='Grass and LowGround')
            draw_inputs(box, mod, shared)

        if mod.node_group.get('tsg_version', 0) >= 25:
            head, body = layout.panel('tsg_scatter_dry_grass', default_closed=False)
            head.label(text='Grass • All Dry Land', icon='GROUP_VERTEX')
            if body:
                body.label(text=landscape_masks.DRY_GRASS)
                preview(body, 'DRY_GRASS', landscape_masks.DRY_GRASS)
                if mod.node_group.get('tsg_version', 0) >= 26:
                    draw_inputs(body, mod, [(landscape_masks.WATER_FADE, 'Water Fade (m)'),
                                            (landscape_masks.ROAD_FADE, 'Road Fade (m)')])
                if mod.node_group.get('tsg_version', 0) >= 27:
                    exclude = operators.socket(mod, landscape_masks.EXCLUDE_BEACH)
                    body.prop(exclude, 'value', text='Exclude Beach')
                    if exclude.value:
                        body.prop(operators.socket(mod, landscape_masks.FOLLOW_BEACH_BLEND),
                                  'value', text='Follow Terrain Blend')
                        if not operators.socket(mod, 'Show Water').value:
                            body.label(text='Enable Show Water to see the beach.', icon='INFO')

        head, body = layout.panel('tsg_scatter_grass', default_closed=False)
        head.label(text='Grass', icon='GROUP_VERTEX')
        if body:
            body.label(text=landscape_masks.GRASS)
            preview(body, 'GRASS', landscape_masks.GRASS)
            if updated:
                coverage(body, 'Grass ')
                noise(body, 'Grass ')
        head, body = layout.panel('tsg_scatter_lowground', default_closed=False)
        head.label(text='LowGround', icon='GROUP_VERTEX')
        if body:
            body.label(text=landscape_masks.LOWGROUND)
            preview(body, 'LOWGROUND', landscape_masks.LOWGROUND)
            coverage(body, 'Vegetation ')
            noise(body, 'Vegetation ')
            body.separator()
            body.label(text='Height and Slope')
            body.operator('object.tsg_vegetation', text='Fit to Terrain', icon='FILE_REFRESH').action = 'FIT'
            copy = body.row()
            settings = obj.tsg_landscape
            copy.enabled = bool(settings.lowground_stack.layers or
                                any(settings.is_property_set(key) for _, key in vegetation.PROFILE))
            copy.operator('object.tsg_vegetation', text='Copy from LowGround Texture', icon='MATERIAL').action = 'COPY'
            draw_inputs(body, mod, [('Height', 'Full Coverage Up To (m)'),
                                    ('Fade', 'Uphill Fade (m)')], 'Vegetation ')
            top = sum(operators.socket(mod, 'Vegetation ' + k).value for k in ('Height', 'Fade'))
            body.label(text=f'Mask is zero at and above {top:.2f} m.')
            header, angles = body.panel('tsg_vegetation_slope', default_closed=True)
            from math import degrees
            end_angle = min(90., degrees(sum(operators.socket(mod, k).value
                                  for k in ('Vegetation Slope', 'Vegetation Slope Fade'))))
            header.label(text=f'Slope Limit • ends at {end_angle:.1f}°')
            if angles:
                draw_inputs(angles, mod, [('Slope', 'Full Strength Up to Slope'), ('Slope Fade', 'Slope Fade')], 'Vegetation ')


class TSG_PT_roads(bpy.types.Panel):
    bl_order = 50
    def draw_header(self, context):
        self.layout.label(text='', icon='CURVE_PATH')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Roads'
    bl_idname = 'TSG_PT_roads'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'

    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_roads(context.active_object)

    def draw(self, context):
        layout = self.layout
        mod = operators.modifier(context.active_object)
        source = operators.socket(mod, 'Road Curve')
        layout.prop(source, 'value', text='Road Curve')
        curve = source.value
        if curve and curve.type != 'CURVE':
            layout.label(text='Choose a Bézier, NURBS or Poly curve', icon='ERROR')
        row = layout.row(align=True)
        row.operator('object.tsg_draw_road', text='Draw Road', icon='GREASEPENCIL').tool = 'DRAW'
        row.operator('object.tsg_draw_road', text='Curve Pen', icon='CURVE_BEZCURVE').tool = 'PEN'
        draw_inputs(layout, mod, [('Road Width', 'Width (m)'), ('Road Feather', 'Edge fade (m)')])
        head, body = layout.panel('tsg_road_materials', default_closed=False)
        head.label(text='Road Surface')
        if body:
            obj = context.active_object
            for key, title in (('road', 'Road A'), ('road_b', 'Road B')):
                material_slot(body, obj, key, title)
            if mod.node_group.get('tsg_version', 0) < 16:
                body.operator('object.tsg_upgrade', text='Upgrade Terrain for Road Shoulders')
            body.operator('object.tsg_apply_layers', icon='MATERIAL')
            mat = obj.active_material
            if mat and mat.get('tsg_layered'):
                for name, label, _ in layer_materials.ROAD_MIX_CONTROLS:
                    node = mat.node_tree.nodes.get(name)
                    if node:
                        body.prop(node.outputs[0], 'default_value', text=label)
        head, body = layout.panel('tsg_road_scatter', default_closed=True)
        head.label(text='Geo-Scatter')
        if body:
            draw_inputs(body, mod, [('Road Scatter Margin', 'Extra margin (m)'),
                                    ('Road Includes Rock Slopes', 'Include rock slopes in Road')])



class TSG_PT_outcrop(bpy.types.Panel):
    bl_order = 60
    def draw_header(self, context):
        self.layout.label(text='', icon='MESH_ICOSPHERE')

    bl_parent_id = 'TSG_PT_panel'
    bl_label = 'Rock Outcrop'
    bl_idname = 'TSG_PT_outcrop'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'

    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_outcrop(context.active_object)

    def draw(self, context):
        obj, layout = context.active_object, self.layout
        mod = operators.modifier(obj)
        visible = operators.socket(mod, 'Show Outcrop')
        ready = layer_materials.rotation_node(obj.active_material, 'outcrop') is not None
        modern = operators.has_outcrop_curve(obj)
        follow = modern and operators.socket(mod, 'Outcrop Use Curve').value
        if modern:
            row = layout.row(align=True)
            row.operator('object.tsg_draw_outcrop', text='Draw Rock Ridge', icon='GREASEPENCIL').tool = 'DRAW'
            row.operator('object.tsg_draw_outcrop', text='Curve Pen', icon='CURVE_BEZCURVE').tool = 'PEN'
            layout.prop(operators.socket(mod, 'Outcrop Use Curve'), 'value', text='Follow Curve')
            if follow:
                source = operators.socket(mod, 'Outcrop Curve')
                layout.prop(source, 'value', text='Ridge Curve')
                if source.value and source.value.type != 'CURVE':
                    layout.label(text='Use a centreline Curve without bevel', icon='ERROR')
        if not ready and not visible.value and not follow:
            layout.operator('object.tsg_apply_outcrop', text='Add Rock Outcrop', icon='ADD').enable = True
        else:
            layout.prop(visible, 'value', text='Show Rock Outcrop')
        if not visible.value:
            return
        row = layout.row(align=True)
        style = operators.socket(mod, 'Outcrop Shape').value
        for i, name in enumerate(outcrop.SHAPES):
            row.operator('object.tsg_outcrop_shape', text=name, depress=i == style).shape = i
        if follow:
            draw_inputs(layout, mod, [('Outcrop Width','Ridge Width (m)')])
        else:
            draw_inputs(layout, mod, [('Outcrop Size X','Size X (m)'), ('Outcrop Size Y','Size Y (m)'),
                        ('Outcrop Center X','Center X (m)'), ('Outcrop Center Y','Center Y (m)'),
                        ('Outcrop Rotation','Rotation Z')])
        draw_inputs(layout, mod, [('Outcrop Height','Height (m)'),
            ('Outcrop Ruggedness','Ruggedness'), ('Outcrop Seed','Seed'),
            ('Outcrop Texture Fade','Texture edge blend'),
            ('Outcrop Grass Clearance','Extra grass margin' if operators.has_rock_layers(obj) else 'Grass exclusion')])
        layered = operators.has_rock_layers(obj)
        slots = layer_materials.ROCK_LAYERS if layered else layer_materials.ROCK_LAYERS[:1]
        for key, title in slots:
            row = layout.row(align=True)
            row.prop(obj.tsg_landscape, key, text=title)
            row.operator('object.tsg_import_layer_maps', text='', icon='FILE_FOLDER').layer = key
        layout.operator('object.tsg_apply_outcrop', text='Apply Rock Materials', icon='MATERIAL')
        if layered:
            zones = layout.box()
            draw_inputs(zones, mod, [('Outcrop Foot End','Foot ends (0–1)'),
                        ('Outcrop Summit Start','Summit starts (0–1)'), ('Outcrop Zone Fade','Height blend'),
                        ('Outcrop Wall Slope','Wall slope')])
        box = layout.box()
        if layered:
            box.prop(obj.tsg_landscape, 'rock_mapping', text='Mapping')
        draw_mapping(box, obj.tsg_landscape, obj.active_material,
                     obj.tsg_landscape.rock_mapping if layered else 'outcrop')


class TSG_PT_processes(bpy.types.Panel):
    bl_order = 10
    def draw_header(self, context):
        self.layout.label(text='', icon='IMAGE_DATA')

    bl_parent_id = 'TSG_PT_panel'
    bl_idname = 'TSG_PT_processes'
    bl_label = 'Heightmap Generator'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_thermal(context.active_object)

    def draw(self, context):
        mod = operators.modifier(context.active_object)
        layout = self.layout
        box = layout.column()
        settings = context.active_object.tsg_heightmap
        for key in ('terrain_type', 'seed', 'detail_seed', 'ridges', 'valleys', 'resolution'):
            box.prop(settings, key)
        alpine = settings.terrain_type == 'ALPINE'
        if alpine or settings.terrain_type == 'VALLEY':
            head, body = layout.panel('tsg_valley_shape', default_closed=False)
            head.label(text='Ridge Shape' if alpine else 'Valley Shape')
            if body:
                body.prop(settings, 'ridge_guide' if alpine else 'guide')
                row = body.row(align=True)
                row.operator('object.tsg_draw_valley', text='Draw Ridge' if alpine else 'Draw Valley').tool = 'DRAW'
                row.operator('object.tsg_draw_valley', text='Curve Pen').tool = 'PEN'
                for key in (('crest_height','ridge_width','sharpness') if alpine else ('floor_width','carve_depth','bank_angle')):
                    body.prop(settings, key)
            box = layout.column()
        if 'Runoff Image' in nodes_builder.input_ids(mod.node_group):
            box.prop(settings, 'erosion_depth')
        else:
            box.operator('object.tsg_upgrade', text='Upgrade Terrain for Runoff')
        box.operator('object.tsg_generate_heightmap')
        box.operator('object.tsg_export_heightmap', text='Export 16-bit PNG')
        layout.operator('object.tsg_export_final_heightmap', icon='EXPORT')
        layout.operator('object.tsg_load_heightmap', icon='FILE_FOLDER')
        source = operators.socket(mod, 'Heightmap Image')
        layout.prop(source, 'value', text='Heightmap')
        if source.value:
            if extent.needs_raster_fit(mod.node_group):
                layout.operator('object.tsg_fit_heightmap', icon='FULLSCREEN_ENTER')
            draw_inputs(layout, mod, [('Heightmap Replace', 'Replace base elevation'),
                        ('Heightmap Strength', 'Map influence'), ('Heightmap Relief', 'Height range (m)'),
                        ('Heightmap Midlevel', 'Zero level'), ('Heightmap Flip Y', 'Flip Y')])
        header, box = layout.panel('tsg_heightmap_erosion', default_closed=True)
        header.label(text='Thermal Erosion')
        if box is None:
            return
        draw_inputs(box, mod, [('Thermal Steps', 'Thermal steps')])
        if operators.socket(mod, 'Thermal Steps').value:
            draw_inputs(box, mod, [('Talus Angle', 'Talus angle'), ('Transport Rate', 'Transport rate')])
            for prefix, label in (('', 'Scree material'), ('Scatter ', 'Geo-Scatter')):
                box.label(text=label)
                draw_inputs(box, mod, [('Deposit Start', 'Threshold (m)'), ('Deposit Fade', 'Fade (m)')], prefix)

class TSG_PT_paint_scatter(bpy.types.Panel):
    bl_order = 70
    def draw_header(self, context):
        self.layout.label(text='', icon='BRUSH_DATA')

    bl_parent_id = 'TSG_PT_panel'
    bl_idname = 'TSG_PT_paint_scatter'
    bl_label = 'Paint & Scatter'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Terrain'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return operators.has_paint(context.active_object)

    def draw(self, context):
        terrain = context.active_object
        mod, layout = operators.modifier(terrain), self.layout
        settings = terrain.tsg_landscape
        if not paint_tools.guide_of(terrain):
            layout.prop(settings, 'paint_resolution')
        draw_inputs(layout, mod, [('Use Painted Masks','Use painted masks')])
        grid = layout.grid_flow(columns=2, align=True, even_columns=True)
        for key, title in paint_masks.CHANNELS:
            grid.operator('object.tsg_paint_weights', text=title, icon='BRUSH_DATA').channel = key
        draw_inputs(layout, mod, [('Paint Surface Clears Grass','Painted surface clears grass')])
        material_slot(layout, terrain, 'painted', 'Painted Surface')
        layout.operator('object.tsg_apply_layers')
        box = layout.box()
        box.label(text='Native asset scatter')
        box.prop(settings, 'scatter_asset')
        box.prop(settings, 'asset_mask')
        box.operator('object.tsg_scatter_asset', icon='ADD')


CLASSES = (TSG_PT_panel, TSG_PT_processes, TSG_PT_custom_rock, TSG_PT_custom_beach,
           TSG_PT_custom_lowlands, TSG_PT_custom_lowground, TSG_PT_custom_highlands, TSG_PT_detail_mesh,
           TSG_PT_water, TSG_PT_roads, TSG_PT_outcrop, TSG_PT_paint_scatter, TSG_PT_scatter_masks)
