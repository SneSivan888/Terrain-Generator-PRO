# SPDX-License-Identifier: GPL-3.0-or-later
"""Project tiled images on three object-space planes inside a private shader copy."""

from .layer_mapping import map_coordinates


# Capture the undisplaced frame *after* all terrain deformation. These are
# interpolated vertex attributes, not frozen snapshots of an earlier terrain.
REST_POSITION = 'tsg_surface_position'
REST_NORMAL = 'tsg_surface_normal'


def ensure_surface_frame(tree):
    """Upgrade the surface branch in place, keeping user nodes and water intact."""
    if not tree or not tree.is_editable:
        return False
    target = next((n for n in tree.nodes if n.type == 'SET_MATERIAL' and n.label == 'Style material'), None)
    if not target or not target.inputs['Geometry'].is_linked:
        return False
    port = target.inputs['Geometry']
    original = port.links[0].from_socket
    if original.node.get('tsg_surface_frame') == 1:
        return True
    new = []
    try:
        prev = original
        for i, (name, kind) in enumerate(((REST_POSITION, 'Position'), (REST_NORMAL, 'Normal'))):
            source = tree.nodes.new('GeometryNodeInput' + kind)
            new.append(source)
            record = tree.nodes.new('GeometryNodeStoreNamedAttribute')
            new.append(record)
            record.domain = 'POINT'
            record.data_type = 'FLOAT_VECTOR'
            record.label = name
            record.inputs['Name'].default_value = name
            record.location = (1400 + 225*i, 1650)
            source.location = (1400 + 225*i, 1280)
            tree.links.new(prev, record.inputs['Geometry'])
            tree.links.new(source.outputs[0], record.inputs['Value'])
            prev = record.outputs['Geometry']
        prev.node['tsg_surface_frame'] = 1
        tree.links.new(prev, port)
        return True
    except Exception:
        for node in reversed(new):
            tree.nodes.remove(node)
        if not port.is_linked:
            tree.links.new(original, port)
        raise


def surface_frame(tree, position, normal, origin=(-3550, -900)):
    """Use one continuous frame for every evaluation, including Cycles bump.
    A non-terrain object may use the material without the two attributes.
    In that case the existing object-space inputs remain valid.
    """
    def node(kind, x, y):
        n = tree.nodes.new('ShaderNode' + kind)
        n.location = (origin[0]+x, origin[1]+y)
        return n

    pos = node('Attribute', 0, 0)
    pos.attribute_name = REST_POSITION
    nrm = node('Attribute', 0, -250)
    nrm.attribute_name = REST_NORMAL
    length = node('VectorMath', 200, -250)
    length.operation = 'LENGTH'
    tree.links.new(nrm.outputs['Vector'], length.inputs[0])
    valid = node('Math', 400, -250)
    valid.operation = 'GREATER_THAN'
    valid.inputs[1].default_value = .00001
    tree.links.new(length.outputs['Value'], valid.inputs[0])

    def choose(original, attr, y):
        mix = node('Mix', 620, y)
        mix.data_type = 'VECTOR'
        ports = {p.identifier: p for p in mix.inputs if p.enabled}
        tree.links.new(valid.outputs[0], ports['Factor_Float'])
        tree.links.new(original, ports['A_Vector'])
        tree.links.new(attr.outputs['Vector'], ports['B_Vector'])
        return next(v for v in mix.outputs if v.enabled)

    unit = node('VectorMath', 820, -300)
    unit.operation = 'NORMALIZE'
    tree.links.new(choose(normal, nrm, -300), unit.inputs[0])
    return choose(position, pos, 0), unit.outputs['Vector']



def candidates(tree):
    """Snapshot supported coordinate chains before the usual UV controls are inserted."""
    result = []
    for image in tree.nodes:
        if (image.type != 'TEX_IMAGE' or image.projection != 'FLAT' or image.mute
                or image.extension != 'REPEAT' or (image.image and image.image.source == 'TILED')):
            continue
        vector = image.inputs['Vector']
        chain, seen = [], set()
        while vector.is_linked:
            output = vector.links[0].from_socket
            node = output.node
            if node in seen:
                break
            seen.add(node)
            if node.type == 'UVMAP' or (node.type == 'TEX_COORD' and output.name in {'UV', 'Generated'}):
                result.append((image, tuple(reversed(chain))))
                break
            if node.type == 'MAPPING' or (node.type == 'VECT_MATH' and node.operation in {
                    'MULTIPLY', 'ADD', 'SUBTRACT', 'DIVIDE', 'SCALE'}):
                chain.append(node)
            elif node.type != 'REROUTE':
                break  # Preserve intentionally authored coordinate fields.
            vector = node.inputs[0]
        else:
            if not seen:  # Image Texture with implicit UVs
                result.append((image, ()))
    return result


class Planes:
    """One shared frame and blend per layer. UV rotation acts *within* each plane."""

    def __init__(self, tree, scale, angle, dimensions, origin=(-2800, -900)):
        self.tree, self.link = tree, tree.links.new
        self.x, self.y = origin
        self.count = 0
        self.angle = angle
        self.cache = {}
        coords = self.node('TexCoord')
        self.normal = coords.outputs['Normal']
        self.position, self.reference = surface_frame(
            tree, coords.outputs['Object'], self.normal, (self.x - 1100, self.y))
        normal = self.split(self.reference)
        # Polynomial weights suppress the edge-on projections. Using two
        # conditional mixes also preserves the alpha channel as a scalar.
        weights = [self.math('POWER', self.math('ABSOLUTE', n), 8.) for n in normal]
        xy = self.math('ADD', *weights[:2])
        self.factors = (self.math('DIVIDE', weights[1], xy),
                        self.math('DIVIDE', weights[2], self.math('ADD', xy, weights[2])))
        pos = self.split(self.position)
        self.sign = [self.math('SIGN', v) for v in normal]
        self.sign[1] = self.math('MULTIPLY', self.sign[1], -1.)
        self.uv = []
        # U cross V points outwards, including on the opposite side of the cliff.
        for i, (u, v) in enumerate(((1, 2), (0, 2), (0, 1))):
            plane = self.combine(self.math('MULTIPLY', pos[u], self.sign[i]), pos[v], 0.)
            unit = self.vector('MULTIPLY', plane, (1./dimensions[0], 1./dimensions[1], 1.))
            centered = self.vector('ADD', unit, (.5, .5, 0.))
            self.uv.append(map_coordinates(tree, centered, scale, angle, 'Triplanar ' + 'XYZ'[i],
                                           (self.x + 1500, self.y - 340*i)))

    def node(self, kind):
        node = self.tree.nodes.new('ShaderNode' + kind)
        node.location = (self.x + 180*(self.count // 6), self.y - 220*(self.count % 6))
        self.count += 1
        return node

    def feed(self, port, value):
        if hasattr(value, 'node'):
            self.link(value, port)
        else:
            port.default_value = value

    def math(self, op, a, b=None):
        n = self.node('Math')
        n.operation = op
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs[1], b)
        return n.outputs[0]

    def vector(self, op, a, b=None):
        n = self.node('VectorMath')
        n.operation = op
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs['Scale'] if op == 'SCALE' else n.inputs[1], b)
        return n.outputs['Value' if op == 'DOT_PRODUCT' else 'Vector']

    def split(self, value):
        n = self.node('SeparateXYZ')
        self.link(value, n.inputs[0])
        return tuple(n.outputs)

    def combine(self, *values):
        n = self.node('CombineXYZ')
        for port, val in zip(n.inputs, values):
            self.feed(port, val)
        return n.outputs[0]

    def mix(self, values, scalar=False):
        out = values[0]
        for factor, val in zip(self.factors, values[1:]):
            n = self.node('Mix')
            n.data_type = 'FLOAT' if scalar else 'VECTOR'
            self.link(factor, n.inputs[0])
            a, b = [v for v in n.inputs if v.enabled and v.name in ('A', 'B')]
            self.link(out, a)
            self.link(val, b)
            out = next(v for v in n.outputs if v.enabled)
        return out

    def mapping(self, chain, copy_properties):
        if chain in self.cache:
            return self.cache[chain]
        uv = self.uv
        for source in chain:
            mapped = []
            for coord in uv:
                n = self.tree.nodes.new(source.bl_idname)
                copy_properties(source, n)
                n.location = (coord.node.location.x + 200, coord.node.location.y)
                self.link(coord, n.inputs[0])
                for old, new in zip(list(source.inputs)[1:], list(n.inputs)[1:]):
                    if old.is_linked:
                        self.link(old.links[0].from_socket, new)
                    elif old.enabled and hasattr(old, 'default_value'):
                        new.default_value = old.default_value
                mapped.append(n.outputs['Vector'])
            uv = mapped
        self.cache[chain] = uv
        return uv

    def tangent_normal(self, colors, normal, chain):
        # Decode each tangent perturbation in its own signed object basis.
        # Removing the component along N keeps a flat normal map neutral on slopes.
        slopes = []
        for i, color in enumerate(colors):
            delta = self.vector('SUBTRACT', color, (.5, .5, .5))
            for mapping in reversed(chain):
                if mapping.type == 'MAPPING':
                    turn = self.node('VectorRotate')
                    turn.rotation_type = 'EULER_XYZ'
                    turn.invert = mapping.vector_type != 'TEXTURE'
                    self.link(delta, turn.inputs['Vector'])
                    rot = mapping.inputs['Rotation']
                    self.feed(turn.inputs['Rotation'], rot.links[0].from_socket if rot.is_linked else rot.default_value)
                    delta = turn.outputs[0]
            turn = self.node('VectorRotate')
            turn.rotation_type = 'Z_AXIS'
            self.link(delta, turn.inputs['Vector'])
            self.link(self.angle, turn.inputs['Angle'])
            x, y, z = self.split(turn.outputs[0])
            x = self.math('MULTIPLY', x, self.sign[i])
            axis = self.combine(*((0., x, y), (x, 0., y), (x, y, 0.))[i])
            slopes.append(self.vector('SCALE', axis, self.math('DIVIDE', 1., self.math('MAXIMUM', z, .01))))
        d = self.mix(slopes)
        along = self.vector('SCALE', self.normal, self.vector('DOT_PRODUCT', d, self.normal))
        tangent = self.vector('SUBTRACT', d, along)
        strength = normal.inputs['Strength']
        amount = strength.links[0].from_socket if strength.is_linked else strength.default_value
        result = self.vector('ADD', self.normal, self.vector('SCALE', tangent, amount))
        transform = self.node('VectorTransform')
        transform.vector_type = 'NORMAL'
        transform.convert_from, transform.convert_to = 'OBJECT', 'WORLD'
        self.link(result, transform.inputs['Vector'])
        return self.vector('NORMALIZE', transform.outputs[0])

    def images(self, image, chain, copy_properties):
        coords = self.mapping(chain, copy_properties)
        images = [image]
        for i in (1, 2):
            other = self.node('TexImage')
            copy_properties(image, other)
            for prop in ('image_user', 'texture_mapping', 'color_mapping'):
                copy_properties(getattr(image, prop), getattr(other, prop))
            other.location = (image.location.x, image.location.y - i*330)
            images.append(other)
        for i, (tex, uv) in enumerate(zip(images, coords)):
            tex['tsg_plane'] = 'XYZ'[i]
            self.link(uv, tex.inputs['Vector'])
        return images

    def project(self, image, chain, copy_properties):
        samples = self.images(image, chain, copy_properties)
        for port in ('Color', 'Alpha'):
            destinations = [link.to_socket for link in image.outputs[port].links]
            if not destinations:
                continue
            values = [tex.outputs[port] for tex in samples]
            mixed = None
            for dest in destinations:
                n = dest.node
                if (port == 'Color' and n.type == 'NORMAL_MAP' and n.space == 'TANGENT'
                        and not n.mute and dest.name == 'Color' and n.outputs[0].is_linked):
                    result = self.tangent_normal(values, n, chain)
                    for target in [link.to_socket for link in n.outputs[0].links]:
                        self.link(result, target)
                    continue
                if mixed is None:
                    mixed = self.mix(values, port == 'Alpha')
                self.link(mixed, dest)

