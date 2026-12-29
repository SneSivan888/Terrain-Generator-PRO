# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedural elevation rasters for the terrain heightmap input."""
import os
import struct
import tempfile
import zlib
from pathlib import Path

import bpy
import numpy as np
from bpy.props import EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import operators, extent


def noise(x, y, cells, lattice):
    """Sample smooth value noise from a periodic random lattice."""
    x, y = x * cells, y * cells
    ix, iy = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    n = lattice.shape[0]
    left, right = ix % n, (ix + 1) % n
    bottom, top = iy % n, (iy + 1) % n
    a = lattice[bottom, left] * (1 - fx) + lattice[bottom, right] * fx
    b = lattice[top, left] * (1 - fx) + lattice[top, right] * fx
    return a * (1 - fy) + b * fy


def valley_profile(settings, size, ridge=False):
    terrain = settings.id_data
    mod = operators.modifier(terrain)
    sx, sy = (operators.socket(mod, 'Size ' + axis).value for axis in 'XY')
    half = settings.floor_width * .5
    bank = settings.carve_depth / np.tan(settings.bank_angle)
    reach = half + max(bank, .001)
    if ridge:
        reach = settings.ridge_width / 2
    curve = settings.ridge_guide if ridge else settings.guide
    if curve is None:
        segments = [((0., -sy / 2), (0., sy / 2))]
    else:
        if curve.data.bevel_depth or curve.data.bevel_object or curve.data.extrude:
            raise ValueError('Choose a centreline curve without bevel or extrusion')
        evaluated = curve.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        if mesh is None:
            return np.zeros((size, size), dtype=np.float32)
        try:
            transform = terrain.matrix_world.inverted_safe() @ evaluated.matrix_world
            points = [(transform @ v.co).to_2d() for v in mesh.vertices]
            segments = [(points[e.vertices[0]], points[e.vertices[1]]) for e in mesh.edges]
        finally:
            evaluated.to_mesh_clear()
    dist = np.full((size, size), reach, dtype=np.float32)
    xs = ((np.arange(size) + .5) / size - .5) * sx
    ys = ((np.arange(size) + .5) / size - .5) * sy
    for (ax, ay), (bx, by) in segments:
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        if length2 < 1e-14:
            continue
        x0, x1 = xs.searchsorted((min(ax,bx)-reach, max(ax,bx)+reach))
        y0, y1 = ys.searchsorted((min(ay,by)-reach, max(ay,by)+reach))
        x, y = xs[None, x0:x1] - ax, ys[y0:y1, None] - ay
        t = np.clip((x * dx + y * dy) / length2, 0., 1.)
        view = dist[y0:y1, x0:x1]
        np.minimum(view, np.hypot(x - t * dx, y - t * dy), out=view)
    if ridge:
        return np.maximum(1. - dist[::-1] / reach, 0.) ** settings.sharpness
    t = np.clip((dist[::-1] - half) / max(bank, .001), 0., 1.)
    return 1. - t * t * (3. - 2. * t)


def height_data(settings):
    size = int(settings.resolution)
    rng = np.random.default_rng(settings.seed)
    grids = rng.uniform(-1, 1, (8, 128, 128))
    if settings.detail_seed:
        detail_rng = np.random.default_rng(settings.detail_seed)
        grids[5:] = detail_rng.uniform(-1, 1, grids[5:].shape)
    valley = settings.terrain_type == 'VALLEY' and settings.carve_depth > 0
    alpine = settings.terrain_type == 'ALPINE'
    influence = valley_profile(settings, size, ridge=alpine) if valley or alpine else None
    x = (np.arange(size) + .5)[None, :] / size
    lower = max(settings.valleys, settings.carve_depth) if valley else settings.valleys
    relief = settings.ridges + lower + (settings.crest_height if alpine else 0.)
    mid = lower / relief if relief else .5
    terrain = np.empty((size, size), dtype=np.float64)
    for start in range(0, size, 64):
        y = 1 - (np.arange(start, min(start + 64, size)) + .5)[:, None] / size
        u = x + .14 * noise(x, y, 3, grids[0])
        v = y + .14 * noise(x, y, 3, grids[1])
        base = noise(u, v, 3, grids[2])
        ridged = np.zeros_like(base)
        for octave, grid in enumerate(grids[3:]):
            ridged += (1 - abs(noise(u, v, 4 * 2**octave, grid))) * .5**octave
            if octave == 1:
                coarse = ridged.copy()
        shape = np.clip(.78 * base + .65 * (ridged / 1.9375 - .58), -1, 1)
        fine = ridged - coarse
        if settings.terrain_type == 'HILLS':
            shape = np.tanh(1.2 * noise(u, v, 2, grids[2]) + .25 * base + .10 * (fine - .25))
        elif alpine:
            crest = 1 - abs(noise(u * 1.8, v * .55, 4, grids[3]))
            shape = np.clip(.45 * base + .95 * crest ** 3 - .32 + .3 * (fine - .25), -1., 1.)
        height = np.where(shape >= 0, shape * settings.ridges, shape * settings.valleys)
        if valley:
            weight = influence[start:start + len(y)]
            floor = np.minimum(height, -settings.carve_depth)
            height += weight * (floor - height)
        if alpine:
            height += settings.crest_height * influence[start:start + len(y)]
        terrain[start:start + len(y)] = height
    runoff = None
    if settings.erosion_depth:
        mod = operators.modifier(settings.id_data)
        dx, dy = (operators.socket(mod, 'Size ' + axis).value / size for axis in 'XY')
        runoff = drainage(terrain, dx, dy)
        terrain -= settings.erosion_depth * runoff
        lower += settings.erosion_depth
        relief += settings.erosion_depth
        mid = lower / relief
    return terrain, relief, mid, runoff


def drainage(height, dx, dy):
    """Route each cell down its steepest descending edge, then accumulate contributing area."""
    n = len(height)
    indices = np.arange(height.size, dtype=np.int32).reshape(height.shape)
    receiver = np.full(height.shape, -1, np.int32)
    best = np.zeros(height.shape, np.float32)
    for oy, ox in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
        rows = slice(max(0,-oy), min(n,n-oy))
        cols = slice(max(0,-ox), min(n,n-ox))
        target = (slice(rows.start+oy,rows.stop+oy), slice(cols.start+ox,cols.stop+ox))
        slope = (height[rows, cols] - height[target]) / np.hypot(dx*ox, dy*oy)
        use = slope > best[rows, cols]
        np.copyto(receiver[rows,cols], indices[target], where=use)
        np.maximum(best[rows,cols], slope, out=best[rows,cols])
    receiver = receiver.ravel()
    area = np.ones(height.size, np.int32)
    # Process all upstream leaves simultaneously, including converging tributaries.
    pending = np.bincount(receiver[receiver >= 0], minlength=height.size)
    active = np.flatnonzero(pending == 0)
    while active.size:
        active = active[receiver[active] >= 0]
        destinations = receiver[active]
        np.add.at(area, destinations, area[active])
        np.subtract.at(pending, destinations, 1)
        active = np.unique(destinations[pending[destinations] == 0])
    return np.clip(np.log1p(area.reshape(height.shape) / (.002 * n * n)) /
                   np.log(21.), 0., 1.).astype(np.float32)


def encode_png(values, metadata=None):
    height, width = values.shape
    compressor = zlib.compressobj(4)
    blocks = []
    for start in range(0, height, 64):
        pixels = np.rint(np.clip(values[start:start+64], 0., 1.) * 65535).astype('>u2')
        blocks.append(compressor.compress(b''.join(b'\0' + row.tobytes() for row in pixels)))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    header = struct.pack('>IIBBBBB', width, height, 16, 0, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
            + b''.join(chunk(b'tEXt', (k+'\0'+str(v)).encode('ascii')) for k,v in (metadata or {}).items())
            + chunk(b'IDAT', b''.join(blocks) + compressor.flush()) + chunk(b'IEND', b''))


def generate(obj, activate):
    mod = operators.modifier(obj)
    old = operators.socket(mod, 'Heightmap Image').value
    terrain, relief, mid, runoff = height_data(obj.tsg_heightmap)
    supports_flow = 'Runoff Image' in operators.nodes_builder.input_ids(mod.node_group)
    if runoff is not None and not supports_flow:
        raise ValueError('Upgrade Terrain for Runoff before enabling erosion')
    old_flow = old.get('tsg_runoff') if old else None
    created = []
    with tempfile.TemporaryDirectory() as folder:
        def pack(name, pixels):
            path = Path(folder) / (name + '.png')
            path.write_bytes(encode_png(pixels))
            img = bpy.data.images.load(str(path), check_existing=False)
            created.append(img)
            img.colorspace_settings.name = 'Non-Color'
            img.pack()
            img.filepath_raw = '//' + path.name
            return img
        try:
            img = pack('Terrain Heightmap', terrain / (relief or 1) + mid)
            img['tsg_generated_heightmap'] = True
            flow = pack('Terrain Runoff', runoff) if runoff is not None else None
            if flow:
                img['tsg_runoff'] = flow
            extent.fit_raster(mod)
            operators.set_input(mod, 'Heightmap Image', img)
            if supports_flow:
                operators.set_input(mod, 'Runoff Image', flow)
        except Exception:
            for image in created:
                bpy.data.images.remove(image)
            raise
    operators.set_input(mod, 'Heightmap Relief', relief)
    operators.set_input(mod, 'Heightmap Midlevel', mid)
    if activate:
        operators.set_input(mod, 'Heightmap Replace', True)
        operators.set_input(mod, 'Heightmap Strength', 1.)
        operators.set_input(mod, 'Heightmap Flip Y', False)
    obj.update_tag()
    if old and old.get('tsg_generated_heightmap') and not old.users:
        bpy.data.images.remove(old)
    if old_flow and not old_flow.users:
        bpy.data.images.remove(old_flow)


def refresh(self, context):
    obj = self.id_data
    if operators.has_thermal(obj):
        img = operators.socket(operators.modifier(obj), 'Heightmap Image').value
        if img and img.get('tsg_generated_heightmap'):
            generate(obj, False)


class TSG_PG_heightmap(bpy.types.PropertyGroup):
    terrain_type: EnumProperty(name='Terrain Type', items=[
        ('CLASSIC', 'Classic', 'Original terrain profile'),
        ('VALLEY', 'River Valley', 'Carve a valley along the guide'),
        ('ALPINE', 'Alpine Ridges', 'Sharp elongated mountain crests'),
        ('HILLS', 'Rolling Hills', 'Broad rounded hills')], update=refresh)
    detail_seed: IntProperty(name='Detail Seed', default=0, min=0, update=refresh,
        description='Change only the three finest noise octaves. Zero follows the original seed')
    erosion_depth: FloatProperty(name='Runoff incision', default=0., min=0., max=100.,
        unit='LENGTH', update=refresh)
    ridge_guide: PointerProperty(name='Ridge guide', type=bpy.types.Object,
        poll=lambda self, obj: obj.type == 'CURVE', update=refresh)
    crest_height: FloatProperty(name='Crest height', default=4., min=0., max=1000., unit='LENGTH', update=refresh)
    ridge_width: FloatProperty(name='Ridge width', default=10., min=.01, unit='LENGTH', update=refresh)
    sharpness: FloatProperty(name='Crest sharpness', default=1.8, min=1., max=6., update=refresh)
    guide: PointerProperty(name='Valley guide', type=bpy.types.Object,
        poll=lambda self, obj: obj.type == 'CURVE', update=refresh)
    floor_width: FloatProperty(name='Floor width', default=2., min=.01, unit='LENGTH', update=refresh)
    carve_depth: FloatProperty(name='Floor below local zero', default=2., min=0., max=5000.,
        unit='LENGTH', update=refresh)
    bank_angle: FloatProperty(name='Bank steepness', default=.45, min=.02, max=1.52,
        subtype='ANGLE', update=refresh)
    seed: IntProperty(name='Seed', default=1, min=0, update=refresh)
    ridges: FloatProperty(name='Ridge height', default=6, min=0, max=5000, unit='LENGTH', update=refresh)
    valleys: FloatProperty(name='Valley depth', default=3, min=0, max=5000, unit='LENGTH', update=refresh)
    resolution: EnumProperty(name='Map size', items=[(str(s), f'{s} × {s}', '') for s in
                            (256, 512, 1024, 2048)], default='512', update=refresh)


class TSG_OT_fit_heightmap(bpy.types.Operator):
    bl_idname = 'object.tsg_fit_heightmap'
    bl_label = 'Fit Heightmap to Terrain'
    bl_description = 'Map the current image and runoff over the full terrain without regenerating the image'
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = operators.modifier(obj)
        return bool(mod and obj.is_editable and extent.needs_raster_fit(mod.node_group)
                    and operators.socket(mod, 'Heightmap Image').value)

    def execute(self, context):
        try:
            extent.fit_raster(operators.modifier(context.active_object))
        except (ValueError, RuntimeError, TypeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class TSG_OT_generate_heightmap(bpy.types.Operator):
    bl_idname = 'object.tsg_generate_heightmap'
    bl_label = 'Generate Heightmap'
    bl_description = 'Assign a packed procedural image and use it as the terrain base elevation'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return operators.has_thermal(context.active_object)

    def execute(self, context):
        try:
            generate(context.active_object, True)
        except (ValueError, RuntimeError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class TSG_OT_export_heightmap(bpy.types.Operator, ExportHelper):
    bl_idname = 'object.tsg_export_heightmap'
    bl_label = 'Export Heightmap PNG'
    bl_description = 'Save the generated source raster before erosion, roads and other terrain layers'
    filename_ext = '.png'
    filter_glob: StringProperty(default='*.png', options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        if not operators.has_thermal(context.active_object):
            return False
        img = operators.socket(operators.modifier(context.active_object), 'Heightmap Image').value
        return bool(img and img.get('tsg_generated_heightmap') and img.packed_file)

    def execute(self, context):
        obj = context.active_object
        if obj.tsg_heightmap.terrain_type in {'VALLEY','ALPINE'}:
            try:
                generate(obj, False)
            except (ValueError, RuntimeError, OSError) as exc:
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
        img = operators.socket(operators.modifier(obj), 'Heightmap Image').value
        path = Path(bpy.path.abspath(bpy.path.ensure_ext(self.filepath, '.png')))
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temp = Path(handle.name)
                handle.write(img.packed_file.data)
            os.replace(temp, path)
        except OSError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        finally:
            if temp and temp.exists():
                temp.unlink()
        return {'FINISHED'}


def final_elevations(obj, size, context):
    """Rasterize evaluated triangles in local XY, retaining the uppermost surface."""
    mod = operators.modifier(obj)
    water = operators.socket(mod, 'Show Water')
    visible = water.value
    try:
        if visible:
            water.value = False
            obj.update_tag()
        context.view_layer.update()
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            vertices = np.empty(len(mesh.vertices) * 3, np.float32)
            indices = np.empty(len(mesh.loop_triangles) * 3, np.int32)
            mesh.vertices.foreach_get('co', vertices)
            mesh.loop_triangles.foreach_get('vertices', indices)
        finally:
            evaluated.to_mesh_clear()
    finally:
        if visible:
            water.value = True
            obj.update_tag()
            context.view_layer.update()
    vertices = vertices.reshape(-1, 3).astype(np.float64)
    if not len(indices):
        raise ValueError('No terrain faces to export')
    xmin, ymin = vertices[:, :2].min(axis=0)
    xmax, ymax = vertices[:, :2].max(axis=0)
    if xmin == xmax or ymin == ymax:
        raise ValueError('Terrain has no area in local XY')
    vertices[:, 0] = (vertices[:, 0] - xmin) * size / (xmax - xmin) - .5
    vertices[:, 1] = (ymax - vertices[:, 1]) * size / (ymax - ymin) - .5
    result = np.full((size, size), -np.inf, np.float32)
    for a,b,c in vertices[indices.reshape(-1,3)]:
        x0,y0 = np.maximum(np.ceil(np.minimum(np.minimum(a[:2],b[:2]),c[:2])),0).astype(int)
        x1,y1 = np.minimum(np.floor(np.maximum(np.maximum(a[:2],b[:2]),c[:2])),size-1).astype(int)
        ab, ac = b-a, c-a
        den = ab[0]*ac[1] - ab[1]*ac[0]
        if abs(den)<1e-12 or x1<x0 or y1<y0:
            continue
        x = np.arange(x0,x1+1)[None,:] - a[0]
        for row in range(y0,y1+1,64):
            end = min(row+64,y1+1)
            y = np.arange(row,end)[:,None] - a[1]
            u = (x*ac[1] - y*ac[0])/den
            v = (ab[0]*y - ab[1]*x)/den
            block = result[row:end,x0:x1+1]
            np.maximum(block, a[2]+u*ab[2]+v*ac[2], out=block,
                       where=(u>=-1e-8)&(v>=-1e-8)&(u+v<=1.00000001))
    valid = np.isfinite(result)
    if not valid.any():
        raise ValueError('No surface covered the export grid')
    low, high = float(result[valid].min()), float(result[valid].max())
    result[~valid] = low
    result -= low
    result /= high-low or 1.
    return result, {'MinZ': low, 'MaxZ': high, 'MinX': xmin, 'MaxX': xmax,
                    'MinY': ymin, 'MaxY': ymax}


class TSG_OT_export_final_heightmap(bpy.types.Operator, ExportHelper):
    bl_idname = 'object.tsg_export_final_heightmap'
    bl_label = 'Export Final Terrain'
    bl_description = 'Export evaluated viewport geometry in local XY with water excluded'
    filename_ext = '.png'
    filter_glob: StringProperty(default='*.png', options={'HIDDEN'})
    resolution: EnumProperty(name='Output size', items=[(str(n), str(n), '') for n in
                             (256, 512, 1024, 2048, 4096)], default='4096')

    @classmethod
    def poll(cls, context):
        return operators.modifier(context.active_object) is not None

    def execute(self, context):
        path = Path(bpy.path.abspath(bpy.path.ensure_ext(self.filepath, '.png')))
        temporary = None
        try:
            from . import preview
            with preview.render_grid(context.active_object):
                raster, metadata = final_elevations(context.active_object, int(self.resolution), context)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(encode_png(raster, metadata))
            os.replace(temporary, path)
            self.report({'INFO'}, f"Elevation range {metadata['MinZ']:.3f} to {metadata['MaxZ']:.3f}")
        except (ValueError, RuntimeError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
        return {'FINISHED'}


CLASSES = (TSG_PG_heightmap, TSG_OT_fit_heightmap, TSG_OT_generate_heightmap, TSG_OT_export_heightmap, TSG_OT_export_final_heightmap)
