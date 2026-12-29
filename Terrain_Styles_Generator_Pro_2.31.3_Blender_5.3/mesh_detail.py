# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-resolution mesh conversion and signed Cycles displacement sampling."""
import bpy
import numpy as np


def output_for(mat):
    if mat and mat.node_tree:
        return mat.node_tree.get_output_node('CYCLES')


def has_offset(mat):
    out = output_for(mat)
    return bool(out and out.inputs['Displacement'].is_linked)


def _subdivide(context, obj, levels):
    if not levels:
        return
    sub = obj.modifiers.new('Fixed terrain resolution', 'SUBSURF')
    sub.subdivision_type = 'SIMPLE'
    sub.levels = levels
    sub.render_levels = levels
    sub.uv_smooth = 'NONE'
    sub.use_adaptive_subdivision = False
    context.view_layer.update()
    deps = context.evaluated_depsgraph_get()
    old = obj.data
    dense = bpy.data.meshes.new_from_object(obj.evaluated_get(deps),
        preserve_all_data_layers=True, depsgraph=deps)
    obj.modifiers.remove(sub)
    obj.data = dense
    if not old.users:
        bpy.data.meshes.remove(old)


def _emission(mat, offset):
    nt = mat.node_tree
    out = output_for(mat)
    emit = nt.nodes.new('ShaderNodeEmission')
    emit.inputs['Color'].default_value = (0., 0., 0., 1.)
    if offset:
        link = out.inputs['Displacement'].links[0]
        nt.links.new(link.from_socket, emit.inputs['Color'])
        nt.links.remove(link)
    for link in list(out.inputs['Volume'].links):
        nt.links.remove(link)
    nt.links.new(emit.outputs[0], out.inputs['Surface'])
    mat.displacement_method = 'BUMP'


def _sample(context, obj, surface):
    """Sample the final mixed shader on the fixed mesh, never the source.
    Float point colors preserve signed RGB and values beyond one, unlike PNG.
    The displacement socket delivers world-space offsets, not positions.
    """
    mesh = obj.data
    slots = list(mesh.materials)
    saved_color = mesh.color_attributes.active_color
    saved_name = saved_color.name if saved_color else None
    render_index = mesh.color_attributes.render_color_index
    scratch = bpy.data.scenes.new('TSG • Sample terrain displacement')
    sample = zero = attr = None
    try:
        scratch.render.engine = 'CYCLES'
        scratch.cycles.samples = 1
        scratch.cycles.use_denoising = False
        scratch.cycles.device = 'CPU'
        scratch.frame_set(context.scene.frame_current, subframe=context.scene.frame_subframe)
        scratch.render.bake.target = 'VERTEX_COLORS'
        scratch.collection.objects.link(obj)
        vl = scratch.view_layers[0]
        vl.objects.active = obj
        obj.select_set(True, view_layer=vl)
        sample = surface.copy()
        sample.use_fake_user = False
        _emission(sample, True)
        zero = bpy.data.materials.new('TSG • No offset')
        _emission(zero, False)
        for i, mat in enumerate(slots):
            mesh.materials[i] = sample if mat == surface else zero
        attr = mesh.color_attributes.new(name='TSG • Offset', type='FLOAT_COLOR', domain='POINT')
        mesh.color_attributes.active_color = attr
        with context.temp_override(scene=scratch, view_layer=vl, active_object=obj,
                                   object=obj, selected_objects=[obj], selected_editable_objects=[obj]):
            vl.update()
            result = bpy.ops.object.bake(type='EMIT', target='VERTEX_COLORS', use_clear=True,
                                         use_selected_to_active=False, use_cage=False)
        if 'FINISHED' not in result:
            raise RuntimeError('Cycles did not finish calculating displacement.')
        pixels = np.empty((len(mesh.vertices), 4), dtype=np.float32)
        attr.data.foreach_get('color', pixels.ravel())
        inv = np.array(obj.matrix_world.to_3x3().inverted(), dtype=np.float32)
        delta = pixels[:, :3] @ inv.T
        if not np.isfinite(delta).all():
            raise ValueError('The material returned invalid displacement values.')
        return delta
    finally:
        if attr is not None:
            mesh.color_attributes.remove(attr)
        if saved_name:
            mesh.color_attributes.active_color = mesh.color_attributes[saved_name]
        if render_index >= 0 and render_index < len(mesh.color_attributes):
            mesh.color_attributes.render_color_index = render_index
        for i, mat in enumerate(slots):
            mesh.materials[i] = mat
        bpy.data.scenes.remove(scratch)
        for mat in (sample, zero):
            if mat and not mat.users:
                bpy.data.materials.remove(mat)


def _weights(obj, original, names):
    # GN attributes use the same names as scatter groups. Transfer them only
    # after Cycles sampling so the shader reads the original float values.
    mesh = obj.data
    for source in original.vertex_groups:
        group = obj.vertex_groups.get(source.name) or obj.vertex_groups.new(name=source.name)
        group.lock_weight = source.lock_weight
    for name in names:
        attr = mesh.attributes.get(name)
        if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT':
            continue
        data = np.empty(len(attr.data), dtype=np.float32)
        attr.data.foreach_get('value', data)
        mesh.attributes.remove(attr)
        group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
        values = np.rint(np.clip(data, 0., 1.) * 1024).astype(np.int32)
        indices = np.flatnonzero(values)
        if len(indices):
            order = indices[np.argsort(values[indices], kind='stable')]
            for block in np.split(order, np.flatnonzero(np.diff(values[order])) + 1):
                group.add(block.tolist(), float(values[block[0]]) / 1024., 'REPLACE')


def convert(context, original, mode, levels, hide_source):
    from . import operators as ops, custom_materials as custom
    surface = original.active_material
    if mode == 'RELIEF' and not has_offset(surface):
        raise ValueError('Missing Displacement output. Connect a height source or enable relief.')
    if mode == 'ADAPTIVE' and not (
            original.modifiers[-1].type == 'SUBSURF' and original.modifiers[-1].use_adaptive_subdivision):
        raise ValueError('Enable Adaptive Subdivision first.')
    if original.tsg_landscape.preview_mask:
        raise ValueError('Exit mask preview first.')
    if custom.needs_refresh(original):
        raise ValueError('Update the layers with Apply Materials first.')
    last = original.modifiers[-1]
    adaptive = last if last.type == 'SUBSURF' and last.use_adaptive_subdivision else None
    obj = mesh = copy = None
    selected = list(context.selected_objects)
    visibility = original.hide_get(), original.hide_render
    try:
        from . import preview
        with preview.render_grid(original):
            mesh = ops._mesh_before_adaptive(original, context, adaptive)
        if not mesh.polygons:
            raise ValueError('The terrain has no faces.')
        obj = bpy.data.objects.new(original.name + ' Mesh', mesh)
        context.collection.objects.link(obj)
        obj.matrix_world = original.matrix_world.copy()
        obj['tsg_mesh_copy'] = True
        obj['tsg_source_object'] = original
        obj['tsg_original_render_hidden'] = visibility[1]
        if mode == 'RELIEF':
            _subdivide(context, obj, levels)
        mesh = obj.data
        uv = mesh.uv_layers.get('UVMap')
        if uv:
            mesh.uv_layers.active = uv
            uv.active_render = True
        if surface:
            ids = [i for i, mat in enumerate(mesh.materials) if mat == surface]
            if not ids:
                raise ValueError('The output geometry is missing the terrain material.')
            obj.active_material_index = ids[0]
            copy = surface.copy()
            copy.name = surface.name + ' • Mesh'
            copy.use_fake_user = False
            if 'tsg_custom_owner' in copy:
                del copy['tsg_custom_owner']
            for i in ids:
                mesh.materials[i] = copy
        if mode == 'RELIEF':
            delta = _sample(context, obj, copy)
            co = np.empty_like(delta)
            mesh.vertices.foreach_get('co', co.ravel())
            co += delta
            mesh.vertices.foreach_set('co', co.ravel())
            mesh.update()
            obj['tsg_baked_peak'] = float(np.linalg.norm(delta, axis=1).max())
            # Retain normals and explicit Bump nodes but never displace twice.
            for out in copy.node_tree.nodes:
                if out.type == 'OUTPUT_MATERIAL':
                    for link in list(out.inputs['Displacement'].links):
                        copy.node_tree.links.remove(link)
            copy.displacement_method = 'BUMP'
        # Keep older groups only on projects that already use them.
        legacy = tuple(n for n in ops.LEGACY_MASKS if original.vertex_groups.get(n) is not None)
        layers = (layer.scatter_group for layer in original.tsg_relief.layers
                  if layer.scatter_group and original.vertex_groups.get(layer.scatter_group))
        materials = (layer.scatter_group for _, _, layer in custom.all_layers(original.tsg_landscape)
                     if layer.scatter_group and original.vertex_groups.get(layer.scatter_group))
        _weights(obj, original, (*ops.MASK_NAMES, *legacy, *layers, *materials))
        if mode in {'ADAPTIVE', 'KEEP'} and adaptive:
            ops._copy_adaptive(adaptive, obj)
            obj['tsg_adaptive_uid'] = obj.modifiers[-1].persistent_uid
        for item in selected:
            item.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        if hide_source:
            original.hide_set(True)
            original.hide_render = True
        return obj
    except Exception:
        if obj:
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
        if mesh and not mesh.users:
            bpy.data.meshes.remove(mesh)
        if copy and not copy.users:
            bpy.data.materials.remove(copy)
        original.hide_set(visibility[0])
        original.hide_render = visibility[1]
        for item in selected:
            item.select_set(True)
        context.view_layer.objects.active = original
        raise


class TSG_OT_convert_mesh(bpy.types.Operator):
    bl_idname = 'object.tsg_convert_mesh'
    bl_label = 'Convert Terrain to Mesh'
    bl_description = 'Create a separate mesh and keep the original generator as a backup'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from .operators import modifier
        return bool(modifier(context.active_object) and context.active_object.mode == 'OBJECT')

    def execute(self, context):
        original = context.active_object
        s = original.tsg_landscape
        try:
            obj = convert(context, original, s.mesh_mode, s.mesh_levels, s.mesh_hide_source)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if obj.get('tsg_baked_peak', 1.) < 1e-8:
            self.report({'WARNING'}, 'Mesh created. Displacement is zero at the sampled points.')
        else:
            self.report({'INFO'}, f'{obj.name} • {len(obj.data.vertices):,} vertices')
        return {'FINISHED'}


class TSG_OT_return_generator(bpy.types.Operator):
    bl_idname = 'object.tsg_return_generator'
    bl_label = 'Back to Generator'
    bl_description = 'Hide the copy and show the original editable terrain again'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        source = obj.get('tsg_source_object') if obj else None
        if not source or source.name not in context.view_layer.objects or obj.mode != 'OBJECT':
            return {'CANCELLED'}
        source.hide_set(False)
        source.hide_render = obj.get('tsg_original_render_hidden', False)
        obj.select_set(False)
        obj.hide_set(True)
        obj.hide_render = True
        source.select_set(True)
        context.view_layer.objects.active = source
        return {'FINISHED'}

