# SPDX-License-Identifier: GPL-3.0-or-later
"""Interactive viewport quality. Never change base vertex counts or render settings."""
from contextlib import contextmanager
from time import monotonic

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import operators as ops, performance as grid

# Store plain numbers, never RNA pointers that may become stale after undo.
_pending = {}
_last = None
_busy = False


def supported(mod):
    return bool(mod and mod.node_group.get('tsg_performance') == 1)


def _set(obj, mod, key, value):
    port = ops.socket(mod, key)
    if port.value != value:
        port.value = value
        obj.update_tag()


def finish(obj):
    _pending.pop(obj.session_uid, None)
    mod = ops.modifier(obj)
    if supported(mod) and obj.is_editable:
        _set(obj, mod, grid.EDIT, 100)


def _restore():
    if _busy or bpy.app.is_job_running('RENDER'):
        return .1
    now = monotonic()
    expired = {uid for uid, deadline in _pending.items() if deadline <= now}
    if expired:
        for uid in expired:
            del _pending[uid]
        for obj in bpy.data.objects:
            if obj.session_uid in expired:
                finish(obj)
    return max(.02, min(_pending.values()) - now) if _pending else None


def _interactive():
    screen = bpy.context.screen
    return (not bpy.app.background and screen and not screen.is_animation_playing
            and not bpy.app.is_job_running('RENDER'))


def touch(obj):
    if _busy or not _interactive() or not obj.is_editable or obj.mode != 'OBJECT':
        return
    settings = obj.tsg_performance
    mod = ops.modifier(obj)
    if settings.auto and supported(mod):
        _set(obj, mod, grid.EDIT, settings.edit_percent)
        _pending[obj.session_uid] = monotonic() + settings.delay
        if not bpy.app.timers.is_registered(_restore):
            bpy.app.timers.register(_restore, first_interval=settings.delay)


@persistent
def _watch(scene, depsgraph):
    # The panel exposes native modifier sockets. Inspect only the active
    # terrain before evaluation, ignoring unrelated scene and camera edits.
    global _last
    if _busy or not _interactive() or (depsgraph and depsgraph.mode != 'VIEWPORT'):
        return
    obj = bpy.context.active_object
    mod = ops.modifier(obj)
    if not supported(mod) or not obj.tsg_performance.auto or obj.mode != 'OBJECT':
        _last = None
        return
    values = mod.properties.inputs
    signature = tuple(getattr(values, port.identifier).value for port in mod.node_group.interface.items_tree
                      if port.item_type == 'SOCKET' and port.in_out == 'INPUT'
                      and port.name not in (grid.VIEW, grid.RENDER, grid.EDIT)
                      and port.socket_type in {'NodeSocketInt', 'NodeSocketFloat'})
    identity = (obj.session_uid, mod.node_group.session_uid)
    previous = _last
    _last = identity, signature
    if previous and previous[0] == identity and previous[1] != signature:
        touch(obj)
    elif obj.session_uid not in _pending and ops.socket(mod, grid.EDIT).value != 100:
        finish(obj)


@persistent
def reset(*_):
    global _last
    _last = None
    if bpy.app.timers.is_registered(_restore):
        bpy.app.timers.unregister(_restore)
    _pending.clear()
    for obj in bpy.data.objects:
        if supported(ops.modifier(obj)):
            finish(obj)


def register():
    bpy.app.handlers.depsgraph_update_pre.append(_watch)
    for handlers in (bpy.app.handlers.save_pre, bpy.app.handlers.load_post,
                     bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        handlers.append(reset)


def unregister():
    for handlers, callback in ((bpy.app.handlers.depsgraph_update_pre, _watch),
                               (bpy.app.handlers.save_pre, reset),
                               (bpy.app.handlers.load_post, reset),
                               (bpy.app.handlers.undo_post, reset),
                               (bpy.app.handlers.redo_post, reset)):
        if callback in handlers:
            handlers.remove(callback)
    reset()


@contextmanager
def render_grid(obj):
    """Mesh conversion and final height export use a viewport depsgraph."""
    global _busy
    mod = ops.modifier(obj)
    if not supported(mod):
        yield
        return
    old = ops.socket(mod, grid.VIEW).value
    before, _busy = _busy, True
    try:
        finish(obj)
        _set(obj, mod, grid.VIEW, ops.socket(mod, grid.RENDER).value)
        yield
    finally:
        _set(obj, mod, grid.VIEW, old)
        _busy = before


class TSG_PG_performance(bpy.types.PropertyGroup):
    auto: BoolProperty(name='Auto Preview', default=True, options=set(),
                       description='Reduce viewport density while editing terrain and layer controls',
                       update=lambda s, c: finish(s.id_data))
    edit_percent: IntProperty(name='While Editing', subtype='PERCENTAGE', min=10, max=95,
                              default=50, options=set(), description='Percentage of viewport vertices per axis')
    delay: FloatProperty(name='Restore Delay', default=.5, min=.1, max=5.,
                         precision=2, options=set(), description='Seconds of inactivity before restoring viewport resolution')


class TSG_OT_enable_performance(bpy.types.Operator):
    bl_idname = 'object.tsg_enable_performance'
    bl_label = 'Enable Performance Controls'
    bl_description = 'Add viewport and render settings to a private copy of this terrain graph'
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        mod = ops.modifier(obj)
        return bool(mod and obj.is_editable and obj.mode == 'OBJECT'
                    and mod.node_group.get('tsg_version', 0) >= 24 and not supported(mod))

    def execute(self, context):
        mod = ops.modifier(context.active_object)
        copy = mod.node_group.copy()
        try:
            grid.attach(copy)
            mod.node_group = copy
        except Exception as exc:
            if not copy.users:
                bpy.data.node_groups.remove(copy)
            self.report({'ERROR'}, 'Could not add performance controls. ' + str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def counts(mod, percent):
    return tuple(min(grid.LIMIT, max(2, int(ops.socket(mod, 'Vertices ' + axis).value
                                         * percent / 100 + .5))) for axis in 'XY')


def draw(body, obj, mod):
    if not supported(mod):
        if mod.node_group.get('tsg_version', 0) >= 24:
            body.operator('object.tsg_enable_performance', icon='GEOMETRY_NODES')
        else:
            body.label(text='Upgrade Terrain first.', icon='INFO')
        return
    s = obj.tsg_performance
    for name in (grid.VIEW, grid.RENDER):
        port = ops.socket(mod, name)
        body.prop(port, 'value', text=name, slider=True)
        pct = port.value
        if name == grid.VIEW:
            pct *= ops.socket(mod, grid.EDIT).value / 100
        x, y = counts(mod, pct)
        body.label(text=f'{x:,} × {y:,}  •  {x*y:,} base vertices')
    body.prop(s, 'auto')
    if s.auto:
        body.prop(s, 'edit_percent', slider=True)
        body.prop(s, 'delay', text='Restore Delay (s)')
    body.label(text='Mesh and height exports use Render.', icon='INFO')
