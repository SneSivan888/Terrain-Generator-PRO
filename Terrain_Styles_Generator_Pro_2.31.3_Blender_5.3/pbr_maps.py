# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a layer source from a local set of tileable PBR images."""
import os
import re
from pathlib import Path

import bpy
from bpy.props import CollectionProperty, EnumProperty, FloatProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from . import layer_materials


def identify(path: Path) -> str:
    tokens = set(re.findall(r'[a-z]+', path.stem.lower()))
    if tokens & {'dx', 'directx', 'arm', 'orm', 'rma', 'preview', 'thumb', 'ao', 'metallicroughness'}:
        return ''
    if tokens & {'normal', 'normalgl', 'norgl', 'nor', 'nrm', 'norm'}:
        return 'normal'
    if tokens & {'roughness', 'rough', 'rgh'}:
        return 'rough'
    if tokens & {'height', 'disp', 'displacement', 'displ', 'bump'}:
        return 'height'
    if tokens & {'basecolor', 'albedo', 'diffuse', 'diff', 'color', 'colour', 'col'}:
        return 'color'
    return ''


def read_maps(paths: list[Path]) -> dict[str, Path]:
    maps = {}
    for path in paths:
        kind = identify(path)
        if not kind:
            continue
        if kind in maps:
            raise ValueError(f'Two {kind} maps selected. Choose one set and one resolution.')
        maps[kind] = path
    if 'color' not in maps:
        raise ValueError('Select a BaseColor, Diffuse or Albedo file (and optional Roughness, NormalGL, Height)')
    return maps


def load_image(path: Path, colorspace: str, created: list) -> bpy.types.Image:
    # A single file may already serve a different role elsewhere in the user's scene.
    target = os.path.normcase(os.path.realpath(path))
    for img in bpy.data.images:
        if img.source == 'FILE' and img.colorspace_settings.name == colorspace:
            existing = bpy.path.abspath(img.filepath, library=img.library)
            if os.path.normcase(os.path.realpath(existing)) == target:
                return img
    img = bpy.data.images.load(str(path), check_existing=False)
    created.append(img)
    img.colorspace_settings.name = colorspace
    return img


def make_material(paths, projection: str, size: float, dimensions: tuple[float, float], title: str):
    maps = read_maps(paths)
    if projection == 'AUTO':
        projection = 'UV' if 'normal' in maps and 'height' not in maps else 'BOX'
    if projection == 'BOX' and 'normal' in maps and 'height' not in maps:
        raise ValueError('Use UV for a tangent normal, or supply a Height map for box-projected relief')
    mat = bpy.data.materials.new('TSG PBR • ' + title)
    images = []
    try:
        tree = mat.node_tree
        shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
        shader.location = (500, 140)
        tree.get_output_node('ALL').location = (850, 140)
        uv = projection == 'UV'
        coords = tree.nodes.new('ShaderNodeTexCoord')
        coords.location = (-850, 260)
        scale = tree.nodes.new('ShaderNodeVectorMath')
        scale.operation = 'MULTIPLY'
        scale.location = (-640, 260)
        scale.label = f'Tile size {size:g} m'
        scale.inputs[1].default_value = (dimensions[0]/size, dimensions[1]/size, 1.) if uv else (1./size,)*3
        tree.links.new(coords.outputs['UV' if uv else 'Object'], scale.inputs[0])
        outputs = {}
        for i, (kind, path) in enumerate(maps.items()):
            if kind == 'normal' and not uv:
                continue
            tex = tree.nodes.new('ShaderNodeTexImage')
            tex.image = load_image(path, 'sRGB' if kind == 'color' else 'Non-Color', images)
            tex.projection = 'FLAT' if uv else 'BOX'
            tex.projection_blend = .22
            if kind == 'height':
                tex.interpolation = 'Cubic'
            tex.label, tex.location = kind.title(), (-370, 360 - i * 335)
            tree.links.new(scale.outputs['Vector'], tex.inputs['Vector'])
            outputs[kind] = tex.outputs['Color']
        tree.links.new(outputs['color'], shader.inputs['Base Color'])
        shader.inputs['Roughness'].default_value = .76
        if 'rough' in outputs:
            tree.links.new(outputs['rough'], shader.inputs['Roughness'])
        normal = None
        if 'normal' in outputs:
            n = tree.nodes.new('ShaderNodeNormalMap')
            n.location = (-80, -410)
            n.uv_map = 'UVMap'
            tree.links.new(outputs['normal'], n.inputs['Color'])
            normal = n.outputs['Normal']
        if 'height' in outputs:
            disp = tree.nodes.new('ShaderNodeDisplacement')
            disp.location = (170, -260)
            disp.inputs['Scale'].default_value = .025 * size
            disp.inputs['Midlevel'].default_value = .5
            tree.links.new(outputs['height'], disp.inputs['Height'])
            tree.links.new(disp.outputs['Displacement'], tree.get_output_node('ALL').inputs['Displacement'])
        if normal is not None:
            tree.links.new(normal, shader.inputs['Normal'])
        return mat, projection
    except Exception:
        bpy.data.materials.remove(mat)
        for img in images:
            if not img.users:
                bpy.data.images.remove(img)
        raise


PBR_LAYERS = (*layer_materials.LAYERS, ('lowground', 'LowGround'))


class TSG_OT_import_pbr(bpy.types.Operator, ImportHelper):
    bl_idname = 'object.tsg_import_layer_maps'
    bl_label = 'Import PBR Maps'
    bl_description = 'Select the albedo and companion maps for this layer'
    bl_options = {'REGISTER', 'UNDO'}
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={'HIDDEN', 'SKIP_SAVE'})
    directory: StringProperty(subtype='DIR_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.exr;*.tga;*.bmp;*.webp', options={'HIDDEN'})
    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    layer: EnumProperty(items=[(key, title, '') for key, title in PBR_LAYERS])
    projection: EnumProperty(name='Projection', default='AUTO', items=[
        ('AUTO', 'Automatic', 'Box projection with height, UV projection for tangent normals without height'),
        ('BOX', 'Box / height', 'Object-space color and height across cliffs, with blended projections'),
        ('UV', 'UV / Normal GL', 'Use UVMap, including tangent-space OpenGL normals')])
    tile_size: FloatProperty(name='Tile size (m)', default=2., min=.001, max=10000.)

    @classmethod
    def poll(cls, context):
        from .operators import has_landscape
        return has_landscape(context.active_object)

    def execute(self, context):
        from .operators import modifier, socket
        try:
            obj = context.active_object
            mod = modifier(obj)
            paths = [Path(self.directory) / item.name for item in self.files] or [Path(self.filepath)]
            dims = tuple(socket(mod, n).value for n in ('Size X', 'Size Y'))
            target = obj.tsg_landscape
            key = self.layer
            if key == 'lowground' and not self.target_uid:
                raise ValueError('Vyberte vrstvu LowGround.')
            if self.target_uid:
                stack = getattr(target, key + '_stack', None)
                if stack is None:
                    raise ValueError('Choose a regional material layer')
                target = next((item for item in stack.layers if item.uid == self.target_uid), None)
                if target is None:
                    raise ValueError('Material layer no longer exists')
                key = 'material'
            mat, mode = make_material(paths, self.projection, self.tile_size, dims, dict(PBR_LAYERS)[self.layer])
            setattr(target, key, mat)
            action = 'Apply Rock Materials' if self.layer.startswith('outcrop') else 'Apply Materials'
            message = f'{mat.name} ({mode})'
            self.report({'INFO'}, message if self.target_uid else f'{message}. Press {action}.')
            return {'FINISHED'}
        except (OSError, ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
