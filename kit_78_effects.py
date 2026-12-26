"""kit_78_effects.py (kit part, loaded with the other kit_*.py parts).

Geometry Nodes from text, grass, hair, soft bodies, shatter.
"""

# -----------------------------------------------------------------------------
# Wave 36, simulations and Geometry Nodes: grass and hair, soft bodies, breaking into
# pieces, a bake in the background (simulate --detach), node trees read back as text,
# Geometry Nodes from text, copies along a curve.

def _node_words(node, tree, owner):
    """The shortest word nodes() reads back as this node's type in this tree."""
    idname = node.bl_idname
    if idname in ("NodeGroupInput",):
        return "Input"
    try:
        if _node_type(tree, owner, "Output", 0) == idname:
            return "Output"
    except (KeyError, ValueError):
        pass
    words = [key for key, value in _NODE_ALIASES.items() if value == idname]
    words = [_NODE_SHOWN.get(word, word.capitalize()) for word in words]
    for prefix in _NODE_PREFIXES:
        rest = idname[len(prefix):]
        if idname.startswith(prefix) and rest[:1].isupper():
            words.append(rest)
            for sub in ("Tex", "Bsdf"):
                if prefix == "ShaderNode" and rest.startswith(sub) and \
                        rest[len(sub):len(sub) + 1].isupper():
                    words.append(rest[len(sub):])
            break
    for word in sorted(set(words), key=len):
        try:
            if _node_type(tree, owner, word, 0) == idname:
                return word
        except ValueError:
            continue
    return idname


# How nodes_text() writes the aliases of nodes().
_NODE_SHOWN = {"colorramp": "ColorRamp", "texcoord": "TexCoord", "groupinput": "GroupInput",
               "groupoutput": "GroupOutput"}


def _node_name(name, taken):
    """A Python name for a node name: words joined by _, unique."""
    word = re.sub(r"\W+", "_", name).strip("_") or "node"
    if word[0].isdigit():
        word = "n_" + word
    if word in ("True", "False", "None") or word in taken:
        base, number = word, 2
        while "{:s}_{:d}".format(base, number) in taken:
            number += 1
        word = "{:s}_{:d}".format(base, number)
    taken.add(word)
    return word


def _node_literal(socket_type, value):
    """A value as nodes() reads it, or None when it can not be written."""
    def num(x):
        x = round(float(x), 4)
        return int(x) if x == int(x) and abs(x) < 1e9 else x
    if isinstance(value, bool):
        return repr(value)
    if isinstance(value, (int, float)):
        return repr(num(value))
    if isinstance(value, str):
        return repr(value)
    if socket_type == 'RGBA':
        rgb = [float(c) for c in value[:3]]
        if not all(0.0 <= c <= 1.0 for c in rgb):
            return None

        def srgb(c):
            return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        shown = [num(srgb(c)) for c in rgb]
        if len(value) > 3 and abs(value[3] - 1.0) > 1e-4:
            shown.append(num(value[3]))
        return repr(tuple(shown))
    try:
        items = [float(c) for c in value]
    except TypeError:
        return None
    return repr(tuple(num(c) for c in items))


def _node_settings(node):
    """{name: value} of the settings of a node nodes() can set by a keyword."""
    common = set(bpy.types.Node.bl_rna.properties.keys())
    found = {}
    for prop in node.bl_rna.properties:
        key = prop.identifier
        if key in common or prop.is_readonly or key in _NODE_SPECIAL:
            continue
        if prop.type in ('ENUM', 'BOOLEAN', 'INT', 'FLOAT', 'STRING') and \
                getattr(prop, "array_length", 0) == 0 and not getattr(prop, "is_enum_flag", False):
            found[key] = getattr(node, key)
        elif prop.type == 'POINTER' and key in ("node_tree", "image", "object", "material"):
            value = getattr(node, key)
            if value is not None:
                found[key] = bpy.path.abspath(value.filepath) if key == "image" and \
                    getattr(value, "filepath", "") else value.name
    return found


def _node_target_tree(target):
    """(tree, owner) of what nodes_text() reads: an object's first Geometry Nodes modifier, else
    its material; a material, world, light or node group, or the name of one."""
    if isinstance(target, str):
        found = bpy.data.node_groups.get(target) or bpy.data.materials.get(target) or \
            bpy.data.objects.get(target) or bpy.data.worlds.get(target)
        if found is None:
            raise ValueError("nodes_text: no node group, material or object {!r}".format(target))
        target = found
    if isinstance(target, bpy.types.Object):
        mod = next((m for m in target.modifiers if m.type == 'NODES' and m.node_group), None)
        if mod is not None:
            return mod.node_group, "group"
        if target.active_material is None:
            raise ValueError("nodes_text: {:s} has no Geometry Nodes and no material".format(
                target.name))
        target = target.active_material
    if isinstance(target, (bpy.types.Material, bpy.types.World, bpy.types.Light)):
        if target.node_tree is None:
            raise ValueError("nodes_text: {:s} has no nodes".format(target.name))
        return target.node_tree, ("material" if isinstance(target, bpy.types.Material) else
                                  "world" if isinstance(target, bpy.types.World) else "light")
    if isinstance(target, bpy.types.NodeTree):
        return target, "group"
    raise TypeError("nodes_text: {!r} is no object, material, world or node group".format(target))


def nodes_text(target):
    """A node tree as the text nodes() builds it again, a node a line, each after those it
    takes: only settings and values that differ from a new node's, links by name. target: an
    object (its Geometry Nodes, else its material), a material, world, light or node group,
    or its name. Returns the text."""
    tree, owner = _node_target_tree(target)
    nodes_ = [n for n in tree.nodes if n.bl_idname not in ("NodeFrame",)]
    # Each after the nodes it takes, in the order of the tree otherwise.
    placed, order = set(), []
    while len(order) < len(nodes_):
        ready = [n for n in nodes_ if n.name not in placed and all(
            link.from_node.name in placed or link.from_node.bl_idname == "NodeFrame"
            for socket in n.inputs for link in socket.links)]
        if not ready:
            # A loop (a repeat zone): the rest in the order of the tree.
            ready = [n for n in nodes_ if n.name not in placed]
        node = min(ready, key=lambda n: (n.location.x, -n.location.y))
        placed.add(node.name)
        order.append(node)
    taken, names = set(), {}
    for node in order:
        names[node.name] = _node_name(node.name, taken)
    lines = []
    for node in order:
        word = _node_words(node, tree, owner)
        settings = _node_settings(node)
        # A new node of the type, with the same settings, says what is a default.
        fresh = tree.nodes.new(node.bl_idname)
        try:
            for key, value in settings.items():
                with contextlib.suppress(Exception):
                    if key in ("image", "object", "material"):
                        continue
                    if key == "node_tree":
                        fresh.node_tree = bpy.data.node_groups.get(value)
                    else:
                        setattr(fresh, key, value)
            defaults = _node_settings(fresh)
            parts = []
            for key, value in settings.items():
                if defaults.get(key) == value and key not in ("node_tree", "image"):
                    continue
                if isinstance(value, str) and node.bl_rna.properties[key].type == 'ENUM':
                    value = value.lower()
                parts.append("{:s}={!r}".format(key, value))
            if getattr(node, "image", None) is not None and \
                    node.image.colorspace_settings.name in ("Non-Color", "Raw"):
                parts.append("data=True")
            if node.bl_idname in ("ShaderNodeValToRGB", "CompositorNodeValToRGB"):
                elements = node.color_ramp.elements
                parts.append("stops=[{:s}]".format(", ".join(
                    "({!r}, {:s})".format(round(e.position, 4), _node_literal(
                        'RGBA', e.color) or "0") for e in elements)))
            fresh_inputs = [s for s in fresh.inputs if s.enabled]
            mine = [s for s in node.inputs if s.enabled]
            seen = {}
            for socket in mine:
                seen[socket.name] = seen.get(socket.name, 0) + 1
            for index, socket in enumerate(mine):
                key = socket.name.replace(" ", "_")
                if seen[socket.name] > 1 or not key.isidentifier():
                    key = socket.identifier if socket.identifier.isidentifier() else None
                if key is None:
                    continue
                if socket.is_linked:
                    refs = []
                    for link in socket.links:
                        source = link.from_node
                        if source.bl_idname == "NodeFrame" or source.name not in names:
                            continue
                        outputs = [s for s in source.outputs if s.enabled]
                        ref = names[source.name]
                        if outputs and link.from_socket != outputs[0]:
                            label = link.from_socket.name.replace(" ", "_")
                            if label.isidentifier() and sum(
                                    1 for s in outputs if s.name == link.from_socket.name) == 1:
                                ref += "." + label
                            else:
                                ref += "[{:d}]".format(outputs.index(link.from_socket))
                        refs.append(ref)
                    if refs:
                        parts.append("{:s}={:s}".format(key, refs[0] if len(refs) == 1 else
                                                        "[" + ", ".join(refs) + "]"))
                    continue
                if not hasattr(socket, "default_value"):
                    continue
                value = socket.default_value
                if isinstance(value, bpy.types.ID) or value is None:
                    if value is not None:
                        parts.append("{:s}={!r}".format(key, value.name))
                    continue
                other = fresh_inputs[index] if index < len(fresh_inputs) else None
                old = getattr(other, "default_value", None) if other is not None else None
                try:
                    same = old is not None and (
                        value == old if isinstance(value, (int, float, str, bool)) else
                        all(abs(a - b) < 1e-5 for a, b in zip(value, old)))
                except TypeError:
                    same = False
                if same:
                    continue
                text = _node_literal(socket.type, value)
                if text is not None:
                    parts.append("{:s}={:s}".format(key, text))
        finally:
            tree.nodes.remove(fresh)
        lines.append("{:s} = {:s}({:s})".format(names[node.name], word, ", ".join(parts)))
    lines += ["# red: " + problem for problem in _node_problems(tree)]
    return "\n".join(lines)


def _geo_sockets(group):
    """A Geometry input and output on the node group, as a modifier's tree needs them."""
    have = [(item.in_out, item.socket_type) for item in group.interface.items_tree
            if getattr(item, "item_type", "SOCKET") == 'SOCKET']
    for side in ('INPUT', 'OUTPUT'):
        if (side, 'NodeSocketGeometry') not in have:
            group.interface.new_socket("Geometry", in_out=side, socket_type='NodeSocketGeometry')


def geonodes(ob, text, name="Nodes"):
    """A Geometry Nodes modifier name on ob, its tree from text as nodes() reads it: Input() is
    ob as it is (its Geometry), Output(...) what it becomes; an object, collection or material
    input takes a name. A line each: i = Input(); p = DistributePointsOnFaces(i, Density=50);
    o = ObjectInfo(Object="Rock"); c = InstanceOnPoints(p, Instance=o.Geometry);
    j = JoinGeometry(Geometry=[i, c]); Output(j). Again: rebuilt. Returns {name: node}."""
    ob = _object_of(ob)
    mod = ob.modifiers.get(name)
    if mod is not None and mod.type != 'NODES':
        raise ValueError("geonodes: {:s} has a modifier {:s} that is a {:s}: another name".format(
            ob.name, name, mod.type))
    if mod is None:
        mod = ob.modifiers.new(name, 'NODES')
    group = mod.node_group
    if group is None or group.users > 1:
        group = bpy.data.node_groups.new("{:s} {:s}".format(ob.name, name), 'GeometryNodeTree')
        mod.node_group = group
    _geo_sockets(group)
    made = nodes(group, text)
    bpy.context.view_layer.update()
    return made


def _geo_set(node, key, value):
    """A setting of a node that is a property in one Blender and a menu input in another:
    resample mode, align axis."""
    if key in node.bl_rna.properties:
        setattr(node, key, value)
        return
    label = key.replace("_", " ").title()
    socket = node.inputs.get(label)
    if socket is None:
        raise ValueError("{:s} has no setting {:s}".format(node.bl_idname, key))
    items = [value, value.title(), value.replace("_", " ").title()]
    for item in items:
        try:
            socket.default_value = item
            return
        except (TypeError, ValueError):
            continue
    raise ValueError("{:s}.{:s} takes none of {!r}".format(node.bl_idname, label, items))


def _geo_group(ob, name):
    """(modifier, its empty node tree with Geometry in and out) of a new Geometry Nodes
    modifier name on ob; again: emptied."""
    mod = ob.modifiers.get(name)
    if mod is None or mod.type != 'NODES':
        if mod is not None:
            ob.modifiers.remove(mod)
        mod = ob.modifiers.new(name, 'NODES')
    group = mod.node_group
    if group is None or group.users > 1:
        group = bpy.data.node_groups.new("{:s} {:s}".format(ob.name, name), 'GeometryNodeTree')
        mod.node_group = group
    group.nodes.clear()
    _geo_sockets(group)
    return mod, group


def along(ob, path, count=None, spacing=None, align=True, base=False, name=None):
    """Copies of ob along the curve path, by Geometry Nodes: count of them from end to end, or
    one each spacing meters (neither: one a meter); align: each turned about Z to run with the
    curve, up stays up. ob keeps its shape, size and turn; its origin goes on the curve, with
    base its bottom (posts on a path on the ground). ob is hidden, change it and they change;
    so is a path without thickness. Returns the object that holds them, name (default "<ob> along <path>")."""
    ob, path = _object_of(ob), _object_of(path, "path")
    if path.type != 'CURVE':
        raise ValueError("along: {:s} is a {:s}, not a curve: curve(name, points)".format(
            path.name, path.type))
    if count is not None and spacing is not None:
        raise ValueError("along: count or spacing, not both")
    if count is not None and (isinstance(count, bool) or int(count) < 1):
        raise ValueError("along: count is 1 or more, not {!r}".format(count))
    if spacing is not None and spacing <= 0:
        raise ValueError("along: spacing is over 0 meters, not {!r}".format(spacing))
    name = name or "{:s} along {:s}".format(ob.name, path.name)
    holder = bpy.data.objects.get(name)
    if holder is None:
        holder = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.scene.collection.objects.link(holder)
    holder.matrix_world = Matrix.Identity(4)
    _mod, group = _geo_group(holder, "Along")
    new = group.nodes.new
    link = group.links.new
    out = new("NodeGroupOutput")
    curve = new("GeometryNodeObjectInfo")
    _geo_set(curve, "transform_space", "RELATIVE")
    curve.inputs["Object"].default_value = path
    points = new("GeometryNodeCurveToPoints")
    if count is not None:
        _geo_set(points, "mode", "COUNT")
        points.inputs["Count"].default_value = int(count)
    else:
        _geo_set(points, "mode", "LENGTH")
        points.inputs["Length"].default_value = float(spacing or 1.0)
    link(curve.outputs["Geometry"], points.inputs["Curve"])
    source = new("GeometryNodeObjectInfo")
    _geo_set(source, "transform_space", "RELATIVE")
    source.inputs["Object"].default_value = ob
    # Its world shape, moved back to the origin: its place does not count, its turn does.
    back = new("ShaderNodeVectorMath")
    back.operation = 'SCALE'
    link(source.outputs["Location"], back.inputs[0])
    back.inputs["Scale"].default_value = -1.0
    lift = 0.0
    if base:
        # Blender 4.2 has the scale just set not yet in matrix_world.
        bpy.context.view_layer.update()
        lift = ob.matrix_world.translation.z - min((ob.matrix_world @ Vector(c)).z
                                                   for c in ob.bound_box)
    up = new("ShaderNodeVectorMath")
    up.operation = 'ADD'
    link(back.outputs["Vector"], up.inputs[0])
    up.inputs[1].default_value = (0.0, 0.0, lift)
    shape = new("GeometryNodeTransform")
    link(source.outputs["Geometry"], shape.inputs["Geometry"])
    link(up.outputs["Vector"], shape.inputs["Translation"])
    put = new("GeometryNodeInstanceOnPoints")
    link(points.outputs["Points"], put.inputs["Points"])
    link(shape.outputs["Geometry"], put.inputs["Instance"])
    if align:
        turn = new("FunctionNodeAlignRotationToVector") if hasattr(
            bpy.types, "FunctionNodeAlignRotationToVector") else \
            new("FunctionNodeAlignEulerToVector")
        _geo_set(turn, "axis", "X")
        _geo_set(turn, "pivot_axis", "Z")
        link(points.outputs["Tangent"], turn.inputs["Vector"])
        link(turn.outputs[0], put.inputs["Rotation"])
    # Real faces: check, measure and inspect see the copies, with the materials of ob.
    real = new("GeometryNodeRealizeInstances")
    link(put.outputs["Instances"], real.inputs[0])
    link(real.outputs[0], out.inputs[0])
    holder.data.materials.clear()
    for mat in getattr(ob.data, "materials", ()):
        holder.data.materials.append(mat)
    for index, node in enumerate(group.nodes):
        node.location = (200.0 * index, 0.0)
    ob.hide_render = True
    ob.hide_set(True)
    data = path.data
    if not (data.bevel_depth or data.extrude or data.bevel_object):
        # A line without thickness is a guide: it renders nothing, check need not judge it.
        path.hide_render = True
    bpy.context.view_layer.update()
    return holder


# grass(): a blade of grass, z up, bent a little toward +Y; rows (height, half width, lean).
_BLADE = ((0.0, 0.5, 0.0), (0.35, 0.45, 0.06), (0.7, 0.3, 0.2), (1.0, 0.0, 0.42))


def _grass_blade(name, height, width, mat):
    """The mesh object of one blade, hidden: grass() puts copies of it on the surface."""
    import bmesh
    blade = bpy.data.objects.get(name)
    mesh = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    if blade is None:
        blade = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(blade)
    made = bmesh.new()
    rows = []
    for z, half, lean in _BLADE:
        if half > 0:
            rows.append((made.verts.new((-half * width, lean * height, z * height)),
                         made.verts.new((half * width, lean * height, z * height))))
        else:
            rows.append((made.verts.new((0.0, lean * height, z * height)),))
    for low, high in zip(rows, rows[1:]):
        made.faces.new(low + tuple(reversed(high)) if len(high) == 2 else low + high)
    made.to_mesh(mesh)
    made.free()
    mesh.materials.clear()
    mesh.materials.append(mat)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    blade.hide_render = True
    blade.hide_set(True)
    blade.location = (0.0, 0.0, -1e4)
    return blade


def grass(ob, height=0.15, density=300, color="#4d7a2b", seed=0, name="Grass"):
    """Grass on the faces of ob that face up: density blades a square meter, height meters
    tall (each 0.6 to 1.2 of it), turned and leaning at random, darker at the root, by
    Geometry Nodes (a modifier name; the blade "<ob> Blade" is hidden). More than 200000
    blades: fewer, it says so. Again: replaced. Returns the number of blades."""
    _name_text(name, "grass", "Grass")
    import numpy as np
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("grass: {:s} is a {:s}, grass grows on a mesh".format(ob.name, ob.type))
    if height <= 0 or density <= 0:
        raise ValueError("grass: height and density over 0, not {!r} and {!r}".format(
            height, density))
    mesh = ob.data
    matrix = ob.matrix_world
    up = 0.0
    for polygon in mesh.polygons:
        normal = (matrix.to_3x3().inverted().transposed() @ polygon.normal).normalized()
        if normal.z > 0.5:
            corners = [matrix @ mesh.vertices[i].co for i in polygon.vertices]
            area = 0.0
            for i in range(1, len(corners) - 1):
                area += (corners[i] - corners[0]).cross(corners[i + 1] - corners[0]).length / 2
            up += area
    if up <= 0:
        raise ValueError("grass: {:s} has no face that faces up".format(ob.name))
    count = int(up * density)
    if count > 200000:
        density = 200000.0 / up
        print("grass: {:d} blades would be too many, {:.0f} a square meter: 200000".format(
            count, density))
        count = 200000
    mat = bpy.data.materials.get(ob.name + " Grass") or bpy.data.materials.new(ob.name + " Grass")
    root = tuple(0.35 * c for c in col(color))
    tip = tuple(min(1.0, 1.15 * c + 0.03) for c in col(color))
    nodes(mat, '''
coords = Coords()
along = SeparateXYZ(coords.Generated)
shade = ColorRamp(along.Z, stops=[(0, {root!r}), (1, {tip!r})])
random = ObjectInfo()
some = Math(random.Random, 0.25, operation="multiply")
tint = Mix(data_type="RGBA", Factor=some, A=shade, B={dry!r})
bsdf = Principled(Base_Color=tint, Roughness=0.6)
Output(bsdf)
'''.format(root=_srgb_tuple(root), tip=_srgb_tuple(tip), dry=_srgb_tuple(
        tuple(min(1.0, c * 1.3 + 0.05) for c in col("#a7a04a")))))
    blade = _grass_blade(ob.name + " Blade", float(height), 0.012 * (height / 0.15) ** 0.5, mat)
    geonodes(ob, '''
i = Input()
normal = InputNormal()
facing = SeparateXYZ(normal)
up = Compare(facing.Z, 0.5, operation="greater_than")
points = DistributePointsOnFaces(i, Selection=up, Density={density!r}, Seed={seed!r})
turn = RandomValue(data_type="FLOAT_VECTOR", Min=(-0.3, -0.3, 0), Max=(0.3, 0.3, 6.2832),
                   Seed={seed!r})
size = RandomValue(data_type="FLOAT", Min=0.6, Max=1.2, Seed={seed2!r})
blade = ObjectInfo(Object={blade!r})
blades = InstanceOnPoints(points, Instance=blade.Geometry, Rotation=turn, Scale=size)
both = JoinGeometry(Geometry=[i, blades])
Output(both)
'''.format(density=float(density), seed=int(seed), seed2=int(seed) + 1, blade=blade.name),
        name=name)
    return count


def _srgb_tuple(linear):
    """(r, g, b) sRGB of a linear color, for the text of nodes()."""
    def one(c):
        c = max(0.0, min(1.0, c))
        return round(c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055, 4)
    return tuple(one(c) for c in linear[:3])


def hair(ob, length=0.1, count=2000, color="#3b2a1e", above=None, group=None, curl=0.0,
         clump=0.0, thickness=0.002, seed=0):
    """Hair or fur on ob: count strands length meters long out of its surface (each with 8
    children around it), color; only where z is above (meters, world) or the vertex group
    group weighs; curl 0 to 1 twists them, clump 0 to 1 draws them into tufts; thickness at the
    root in meters. Cycles and EEVEE. Again: replaced. Returns the particle settings."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("hair: {:s} is a {:s}, hair grows on a mesh".format(ob.name, ob.type))
    if length <= 0 or count < 1:
        raise ValueError("hair: length over 0 and count 1 or more, not {!r} and {!r}".format(
            length, count))
    name = ob.name + " Hair"
    for mod in [m for m in ob.modifiers if m.type == 'PARTICLE_SYSTEM' and m.name == name]:
        ob.modifiers.remove(mod)
    if above is not None:
        weights = ob.vertex_groups.get(name) or ob.vertex_groups.new(name=name)
        matrix = ob.matrix_world
        inside = [v.index for v in ob.data.vertices if (matrix @ v.co).z >= above]
        if not inside:
            raise ValueError("hair: no point of {:s} is above {!r}: it reaches {:.2f}".format(
                ob.name, above, max((matrix @ v.co).z for v in ob.data.vertices)))
        weights.remove([v.index for v in ob.data.vertices])
        weights.add(inside, 1.0, 'REPLACE')
        group = name
    elif group is not None and group not in ob.vertex_groups:
        raise ValueError("hair: no vertex group {!r} on {:s}, there are: {:s}".format(
            group, ob.name, " ".join(ob.vertex_groups.keys()) or "none"))
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nodes(mat, "Output(Principled(Base_Color={!r}, Roughness=0.45))".format(
        _srgb_tuple(col(color))))
    if mat.name not in [m.name for m in ob.data.materials if m is not None]:
        ob.data.materials.append(mat)
    mod = ob.modifiers.new(name, 'PARTICLE_SYSTEM')
    system = mod.particle_system
    system.seed = int(seed)
    settings = system.settings
    settings.name = name
    settings.type = 'HAIR'
    settings.count = int(count)
    settings.hair_length = float(length)
    settings.emit_from = 'FACE'
    settings.use_emit_random = True
    settings.child_type = 'INTERPOLATED'
    settings.child_percent = 4
    settings.rendered_child_count = 8
    settings.clump_factor = float(clump)
    if curl > 0:
        settings.kink = 'CURL'
        settings.kink_amplitude = 0.3 * length * float(curl)
        settings.kink_frequency = 2.0 + 4.0 * float(curl)
    settings.material_slot = mat.name
    settings.display_step = 3
    settings.render_step = 4
    settings.root_radius = 1.0
    settings.tip_radius = 0.1
    settings.radius_scale = float(thickness) / 2
    settings.use_close_tip = True
    if group is not None:
        system.vertex_group_density = group
    ob.show_instancer_for_render = True
    bpy.context.view_layer.update()
    return settings


def soft(ob, stiffness=0.5, mass=1.0, damping=0.5, pin=None, quality=1.0):
    """ob is soft: it falls, wobbles and squashes against colliders (collider()), springing
    back: stiffness 0 (jelly) to 1 (rubber); damping 0 to 1 calms it; pin: a vertex group whose
    vertices hold their place (weights: how firmly). quality over 1: finer steps, slower.
    Again: the settings change. Returns the Softbody modifier."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("soft: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if not 0 <= stiffness <= 1 or not 0 <= damping <= 1 or mass <= 0:
        raise ValueError("soft: stiffness and damping 0 to 1, mass over 0, not {!r}, {!r}, "
                         "{!r}".format(stiffness, damping, mass))
    if pin is not None and pin not in ob.vertex_groups:
        raise ValueError("soft: no vertex group {!r} on {:s} to pin, there are: {:s}".format(
            pin, ob.name, " ".join(ob.vertex_groups.keys()) or "none"))
    mod = next((m for m in ob.modifiers if m.type == 'SOFT_BODY'), None) or \
        ob.modifiers.new("Softbody", 'SOFT_BODY')
    body = ob.soft_body
    body.mass = float(mass)
    body.friction = 0.2 + 2.0 * float(damping)
    body.use_goal = pin is not None
    if pin is not None:
        body.vertex_group_goal = pin
        body.goal_min, body.goal_max = 0.0, 1.0
        body.goal_default = 1.0
        body.goal_spring = 0.9
        body.goal_friction = 5.0
    body.use_edges = True
    body.pull = body.push = 0.3 + 0.69 * float(stiffness)
    body.bend = 0.2 + 9.0 * float(stiffness)
    body.damping = 5.0 + 45.0 * float(damping)
    body.use_stiff_quads = True
    body.shear = 0.5 + 0.5 * float(stiffness)
    body.use_self_collision = False
    body.step_min = max(1, int(10 * quality))
    body.step_max = max(body.step_min, int(300 * quality))
    scene = bpy.context.scene
    mod.point_cache.frame_start = scene.frame_start
    mod.point_cache.frame_end = scene.frame_end
    for other in scene.objects:
        if any(m.type == 'COLLISION' for m in other.modifiers):
            other.collision.thickness_outer = max(other.collision.thickness_outer, 0.05)
    return mod


def _shatter_seeds(ob, pieces, seed):
    """pieces points inside the mesh of ob (object space): random in its box, kept when the
    nearest surface faces away from them."""
    import random as _random
    from mathutils import Vector
    rng = _random.Random(seed)
    low = Vector(tuple(min(c[i] for c in ob.bound_box) for i in range(3)))
    high = Vector(tuple(max(c[i] for c in ob.bound_box) for i in range(3)))
    found = []
    for _ in range(pieces * 60):
        point = Vector(tuple(low[i] + rng.random() * (high[i] - low[i]) for i in range(3)))
        hit, place, normal, _index = ob.closest_point_on_mesh(point)
        if hit and (place - point).dot(normal) > 0:
            found.append(point)
            if len(found) == pieces:
                break
    while len(found) < pieces:
        found.append(Vector(tuple(low[i] + rng.random() * (high[i] - low[i]) for i in range(3))))
    return found


def shatter(ob, pieces=12, seed=0, when=None, glue=None, mass=1.0, physics=True):
    """Break ob into pieces (Voronoi cells around random points inside it, each closed) that
    fall as rigid bodies (physics) of mass shared by size: at once, or when (a frame) they hold
    in place till then; glue: they stick together till a hit stronger than glue breaks them
    (rigid body constraints, 1 to 100). ob is hidden. Again: the old pieces go. Returns the
    pieces."""
    import bmesh
    from mathutils import Matrix
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("shatter: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if isinstance(pieces, bool) or not 2 <= int(pieces) <= 200:
        raise ValueError("shatter: pieces 2 to 200, not {!r}".format(pieces))
    scene = bpy.context.scene
    for old in [o for o in bpy.data.objects if o.get("aif_piece_of") == ob.name]:
        bpy.data.objects.remove(old, do_unlink=True)
    for old in [o for o in bpy.data.objects if o.get("aif_glue_of") == ob.name]:
        bpy.data.objects.remove(old, do_unlink=True)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = ob.evaluated_get(depsgraph)
    source = evaluated.to_mesh()
    seeds = _shatter_seeds(ob, int(pieces), seed)
    cells, faces_of = [], []
    try:
        for i, here in enumerate(seeds):
            made = bmesh.new()
            made.from_mesh(source)
            touching = []
            for j, there in enumerate(seeds):
                if i == j or (there - here).length < 1e-6:
                    continue
                normal = (there - here).normalized()
                middle = (here + there) / 2
                if all((v.co - middle).dot(normal) <= 1e-6 for v in made.verts):
                    continue
                cut = bmesh.ops.bisect_plane(made, geom=made.verts[:] + made.edges[:] +
                                             made.faces[:], dist=1e-6, plane_co=middle,
                                             plane_no=normal, clear_outer=True)
                edges = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
                if edges:
                    bmesh.ops.holes_fill(made, edges=edges, sides=0)
                    touching.append(j)
                if not made.verts:
                    break
            if len(made.faces) >= 4:
                cells.append((i, made))
                faces_of.append(touching)
            else:
                made.free()
    finally:
        evaluated.to_mesh_clear()
    total = sum(abs(made.calc_volume()) for _i, made in cells) or 1.0
    collection = ob.users_collection[0] if ob.users_collection else scene.collection
    made_pieces, index_of = [], {}
    for number, (i, made) in enumerate(cells):
        center = sum((v.co for v in made.verts), Vector()) / len(made.verts)
        bmesh.ops.translate(made, verts=made.verts, vec=-center)
        bmesh.ops.recalc_face_normals(made, faces=made.faces)
        name = "{:s} Piece {:d}".format(ob.name, number + 1)
        mesh = bpy.data.meshes.new(name)
        volume = abs(made.calc_volume())
        made.to_mesh(mesh)
        made.free()
        for mat in ob.data.materials:
            mesh.materials.append(mat)
        piece = bpy.data.objects.new(name, mesh)
        collection.objects.link(piece)
        piece.matrix_world = ob.matrix_world @ Matrix.Translation(center)
        piece["aif_piece_of"] = ob.name
        made_pieces.append(piece)
        index_of[i] = piece
        if physics:
            rigid(piece, "ACTIVE", mass=max(1e-3, float(mass) * volume / total),
                  shape="CONVEX_HULL", friction=0.6, bounce=0.1)
            piece.rigid_body.collision_margin = 0.001
            if when is not None:
                piece.rigid_body.kinematic = True
                piece.rigid_body.keyframe_insert("kinematic", frame=int(when) - 1)
                piece.rigid_body.kinematic = False
                piece.rigid_body.keyframe_insert("kinematic", frame=int(when))
    if physics and glue is not None:
        for (i, _made), touching in zip(cells, faces_of):
            for j in touching:
                if j < i or j not in index_of:
                    continue
                one, two = index_of[i], index_of[j]
                joint = bpy.data.objects.new("{:s} Glue {:s}-{:s}".format(
                    ob.name, one.name.split()[-1], two.name.split()[-1]), None)
                collection.objects.link(joint)
                joint.location = (one.matrix_world.translation + two.matrix_world.translation) / 2
                joint["aif_glue_of"] = ob.name
                op("rigidbody.constraint_add", joint, type='FIXED')
                constraint = joint.rigid_body_constraint
                constraint.object1, constraint.object2 = one, two
                constraint.use_breaking = True
                constraint.breaking_threshold = float(glue)
                joint.hide_render = True
    if physics and ob.rigid_body is not None:
        op("rigidbody.object_remove", ob)
    ob.hide_render = True
    ob.hide_set(True)
    return made_pieces


# simulate --detach: the scene saved for a second Blender, and its fingerprint, to know at
# simulate --apply whether it changed meanwhile.
def aif_sim_print():
    """A fingerprint of the scene for a bake: its first frame as it renders and the settings of
    every simulation."""
    import hashlib
    scene = bpy.context.scene
    now = scene.frame_current
    try:
        shown = _frame_print(scene, scene.frame_start)
    finally:
        scene.frame_set(now)
    parts = [shown, scene.frame_start, scene.frame_end]
    world = scene.rigidbody_world
    if world is not None:
        parts.append(_rna_values(world, 0))
    for ob in sorted(scene.objects, key=lambda o: o.name):
        if ob.rigid_body is not None:
            parts.append((ob.name, _rna_values(ob.rigid_body, 0)))
        for mod in ob.modifiers:
            for key in ("settings", "collision_settings"):
                if hasattr(mod, key) and getattr(mod, key) is not None:
                    parts.append((ob.name, mod.name, _rna_values(getattr(mod, key), 0)))
        if ob.soft_body is not None and any(m.type == 'SOFT_BODY' for m in ob.modifiers):
            parts.append((ob.name, _rna_values(ob.soft_body, 0)))
    return hashlib.sha1(repr(parts).encode("utf-8")).hexdigest()


def aif_sim_detach(blend):
    """The scene saved to blend for simulate --detach; {print, sims, frames}."""
    scene = bpy.context.scene
    caches = _phys_caches(scene)
    if not caches:
        raise ValueError("nothing to bake: no rigid body, cloth, soft body or particles in the "
                         "scene")
    fingerprint = aif_sim_print()
    bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
    return {"print": fingerprint, "sims": len(caches),
            "frames": [scene.frame_start, scene.frame_end]}


