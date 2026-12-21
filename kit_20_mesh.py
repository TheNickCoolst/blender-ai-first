"""kit_20_mesh.py (kit part, loaded with the other kit_*.py parts).

Operators that never fail on their context, edit mode, UVs, bmesh, mesh data.
"""

# -----------------------------------------------------------------------------
# Wave 6a, modelling: operators that never fail on their context, and the mesh work an agent
# does most (apply, UV, join, separate, bmesh, mesh from data, booleans, copies, placing).
#
# "poll() failed, context is incorrect" is the error LLM-written bpy code meets most: an
# operator needs an active object, a selection, a mode or an editor. ctx() sets the first three
# for real (the view layer's active object and selection, the object's mode), so every operator
# called inside sees them the way it would in Blender's window, and puts all back afterwards.

# The object mode an operator needs, by the start of its name, when op() is not told one. The
# first that fits. Adding a primitive works in object mode, though its operator is in mesh.
_OP_MODES = (
    (("mesh.primitive_", "curve.primitive_", "surface.primitive_"), 'OBJECT'),
    (("mesh.", "uv.", "curve.", "surface.", "armature.", "lattice.", "mball."), 'EDIT'),
    ("pose.", 'POSE'),
    ("sculpt.", 'SCULPT'),
    ("paint.weight", 'WEIGHT_PAINT'),
    ("paint.vertex", 'VERTEX_PAINT'),
    ("particle.", 'PARTICLE_EDIT'),
)
# The kind of object the operators of a module work on, for the line on a failed poll.
_OP_TYPES = (
    (("mesh.", "uv.", "sculpt.", "paint."), ('MESH',)),
    (("curve.", "surface."), ('CURVE', 'SURFACE')),
    (("armature.", "pose."), ('ARMATURE',)),
    ("lattice.", ('LATTICE',)),
    ("mball.", ('META',)),
)
# Modules of operators that need an editor of their own, which a Blender without a window lacks.
_OP_EDITORS = ("node.", "image.", "sequencer.", "graph.", "action.", "clip.", "text.",
               "console.", "outliner.", "file.", "info.", "nla.", "buttons.", "spreadsheet.")
# The mode names of bpy.context.mode, for the object modes that mode_set takes.
_MODE_ALIASES = {"PAINT_WEIGHT": 'WEIGHT_PAINT', "PAINT_VERTEX": 'VERTEX_PAINT',
                 "PAINT_TEXTURE": 'TEXTURE_PAINT', "PARTICLE": 'PARTICLE_EDIT'}
# What selects all elements of an object in edit mode, by its type.
_SELECT_ALL = {'MESH': "mesh", 'CURVE': "curve", 'SURFACE': "curve", 'ARMATURE': "armature",
               'LATTICE': "lattice", 'META': "mball"}
# The ways uv() unwraps, the uv operator of each.
_UV_METHODS = {"smart": "smart_project", "cube": "cube_project", "cylinder": "cylinder_project",
               "sphere": "sphere_project", "unwrap": "unwrap"}
# Vertices of an object that place_on() casts rays from, at most: the lowest half of them, the
# others spread over the object. More cost time and rarely touch first.
_PLACE_SAMPLES = 300


def _alive(item):
    """False for an object that an operator removed (join): touching it would raise."""
    try:
        item.name
        return True
    except ReferenceError:
        return False


def _name_text(name, helper, example):
    """name, when it is a text: bpy.data.objects.get(None) is a SystemError, not a word on what
    was wrong."""
    if not isinstance(name, str) or not name:
        raise TypeError("{:s}name is a text like \"{:s}\", not {!r}".format(
            helper + ": " if helper else "", example, name))
    return name


def _named(item, what="object"):
    """The object of a name, anything else as it is: for helpers whose ob may also be a scene,
    a material or None. So aim("Cam", ...) works as aim(cam, ...) does, as in most helpers."""
    return _object_of(item, what) if isinstance(item, str) else item


def _object_of(item, what="object"):
    """The object of a name, or the object itself. An armature asked for: of the pair
    (mesh, armature) that figure() returns its armature, of a mesh bound to one that one."""
    if what == "armature":
        if isinstance(item, (tuple, list)):
            rigs = [ob for ob in item if isinstance(ob, bpy.types.Object) and
                    ob.type == 'ARMATURE']
            if len(rigs) == 1:
                return rigs[0]
        elif isinstance(item, (bpy.types.Object, str)):
            ob = _object_of(item)
            bound = [mod.object for mod in getattr(ob, "modifiers", ())
                     if ob.type != 'ARMATURE' and mod.type == 'ARMATURE' and mod.object]
            return bound[0] if len(bound) == 1 else ob
    if isinstance(item, bpy.types.Object):
        return item
    if isinstance(item, str):
        found = bpy.data.objects.get(item)
        if found is None:
            import difflib
            close = difflib.get_close_matches(item, bpy.data.objects.keys(), 3)
            raise ValueError("no {:s} {:s}{:s}".format(
                what, item, ", close: " + ", ".join(close) if close else ""))
        return found
    if isinstance(item, (tuple, list)):
        raise TypeError("{:s} is a list of {:d}, not one {:s}: give one of them".format(
            type(item).__name__, len(item), what))
    raise TypeError("{!r} is no object or name of one".format(item))


def _objects_of(objects):
    """[objects] of an object, a name or a list of them; None stays None (nothing given)."""
    if objects is None:
        return None
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    if not isinstance(objects, (list, tuple, set, frozenset)) and not hasattr(objects, "__iter__"):
        raise TypeError("{!r} is no object, name of one or list of them".format(objects))
    return list(dict.fromkeys(_object_of(item) for item in objects))


def _mode_name(mode):
    """The object mode for mode_set: "edit" and "EDIT_MESH" (bpy.context.mode) are EDIT."""
    name = str(mode or "OBJECT").upper().replace(" ", "_")
    name = 'EDIT' if name.startswith("EDIT_") and name != "EDIT_GPENCIL" else name
    name = _MODE_ALIASES.get(name, name)
    modes = bpy.types.Object.bl_rna.properties["mode"].enum_items.keys()
    if name not in modes:
        raise ValueError("no mode {!r}, modes: {:s}".format(mode, " ".join(modes)))
    return name


def _mode_set(mode, ob):
    """Switch `ob`, the active object, into the object mode. The override keeps a context the
    agent's code may have set from pointing mode_set to another object."""
    with bpy.context.temp_override(active_object=ob, object=ob):
        bpy.ops.object.mode_set(mode=mode)


def _leave_modes(layer):
    """Back to object mode, from any mode of any object of the view layer."""
    for _round in range(4):
        moded = [ob for ob in layer if ob.mode != 'OBJECT']
        if not moded:
            return
        ob = layer.active if layer.active in moded else moded[0]
        layer.active = ob
        _mode_set('OBJECT', ob)


def _select_only(layer, objects):
    """Exactly these objects selected in the view layer."""
    chosen = set(ob.name for ob in objects)
    for ob in layer:
        if ob.select_get() != (ob.name in chosen):
            ob.select_set(ob.name in chosen)


def _ctx_restore(layer, active, selected, moded, mode, hidden):
    """Put back what ctx() changed, as far as it still exists: an operator may have removed
    objects (join) or made new ones. Never an error of its own: the agent's matters more."""
    with contextlib.suppress(Exception):
        _leave_modes(layer)
    with contextlib.suppress(Exception):
        _select_only(layer, [ob for ob in selected if _alive(ob) and ob.name in layer])
        if active is None or _alive(active) and active.name in layer:
            layer.active = active
    if mode != 'OBJECT' and _alive(active) and active.name in layer:
        with contextlib.suppress(Exception):
            # Several objects in edit mode go back into it together, as they were.
            _select_only(layer, [ob for ob in moded if _alive(ob) and ob.name in layer])
            _mode_set(mode, active)
            _select_only(layer, [ob for ob in selected if _alive(ob) and ob.name in layer])
    for ob, viewport, hide, select in hidden:
        if _alive(ob):
            with contextlib.suppress(Exception):
                ob.hide_viewport = viewport
                ob.hide_select = select
                if ob.name in layer:
                    ob.hide_set(hide)


@contextlib.contextmanager
def ctx(objects, mode="OBJECT", select_all=True):
    """With these objects selected (the first one active) and in the mode, operators find the
    context they poll for. Hidden objects are shown meanwhile: hidden ones can be neither
    selected nor edited. The mode, the selection, the active object and what was hidden come
    back afterwards, also after an error. objects None: the selection as it is."""
    layer = bpy.context.view_layer.objects
    obs = _objects_of(objects)
    mode = _mode_name(mode)
    if any(ob.name not in layer for ob in obs or ()):
        # The view layer learns of objects linked by code (mesh()) only when it is updated.
        bpy.context.view_layer.update()
    for ob in obs or ():
        if ob.name not in layer:
            raise ValueError("{:s} is in no collection of the view layer: "
                             "bpy.context.collection.objects.link(ob)".format(ob.name))
    active = layer.active
    selected = [ob for ob in layer if ob.select_get()]
    moded = [ob for ob in layer if ob.mode != 'OBJECT']
    mode_before = active.mode if active is not None and active in moded else (
        moded[0].mode if moded else 'OBJECT')
    hidden = []
    try:
        _leave_modes(layer)
        if obs is not None:
            for ob in obs:
                state = (ob, ob.hide_viewport, ob.hide_get(), ob.hide_select)
                if any(state[1:]):
                    hidden.append(state)
                    ob.hide_viewport = False
                    ob.hide_set(False)
                    ob.hide_select = False
            _select_only(layer, obs)
            layer.active = obs[0] if obs else None
        target = layer.active
        if mode != 'OBJECT':
            if target is None:
                raise ValueError("{:s} mode needs an object: give it, as op(name, ob)".format(mode))
            try:
                _mode_set(mode, target)
            except (RuntimeError, TypeError) as ex:
                # mode_set lists only the modes of the active object's type: a light has one.
                text = str(ex).split("\n")[0]
                modes = re.search(r"not found in \((.*)\)", text)
                why = "its modes: " + " ".join(re.findall(r"\w+", modes.group(1))) if modes else \
                    re.sub(r"^Operator bpy\.ops\.\S+ (failed, )?", "", text)
                raise RuntimeError("{:s} ({:s}) can not go into {:s} mode; {:s}".format(
                    target.name, target.type, mode, why)) from None
            if target.mode != mode:
                raise RuntimeError("{:s} ({:s}) can not go into {:s} mode".format(
                    target.name, target.type, mode))
            module = _SELECT_ALL.get(target.type)
            if mode == 'EDIT' and select_all and module:
                getattr(bpy.ops, module).select_all(action='SELECT')
        yield target
    finally:
        _ctx_restore(layer, active, selected, moded, mode_before, hidden)


def _op_find(name):
    """(idname, operator) of "uv.smart_project", "bpy.ops.uv.smart_project" or with "()"."""
    idname = re.sub(r"^bpy\.ops\.|\(.*\)$", "", str(name).strip())
    operator = _api_operator(idname)
    if operator is None:
        raise ValueError("no op {:s}{:s}".format(idname, _api_close(idname, _api_op_names())))
    return idname, operator


def _op_mode(idname):
    for starts, mode in _OP_MODES:
        if idname.startswith(starts):
            return mode
    return 'OBJECT'


def _op_why(idname, operator):
    """One line on why the operator does not run: Blender's word for it, the state, and what
    is most likely missing."""
    layer = bpy.context.view_layer.objects
    active = layer.active
    text = "op {:s} can not run ({:s}): {:s} mode, active {:s}, {:d} selected".format(
        idname, _api_poll(operator), bpy.context.mode,
        "{:s} ({:s})".format(active.name, active.type) if active else "none",
        sum(1 for ob in layer if ob.select_get()))
    if idname.startswith(_OP_EDITORS):
        return text + "; it needs a {:s} editor, there is none without a window: use the " \
            "data API (api find TEXT)".format(idname.split(".")[0])
    for starts, types in _OP_TYPES:
        if idname.startswith(starts) and (active is None or active.type not in types):
            return text + "; it needs a {:s} object: op({!r}, ob)".format(
                " or ".join(types), idname)
    if active is None:
        return text + "; give it the objects: op({!r}, ob)".format(idname)
    return text


def _members():
    """The objects of the context, from the view layer: an override the agent's code is in
    must not point the operator to others."""
    layer = bpy.context.view_layer.objects
    selected = [ob for ob in layer if ob.select_get()]
    found = {"selected_objects": selected,
             "selected_editable_objects": [ob for ob in selected if ob.library is None]}
    if layer.active is not None:
        found.update(active_object=layer.active, object=layer.active)
    return found


def op(name, /, objects=None, mode=None, select_all=True, **params):
    """Run the operator with the objects selected and the first active, in the mode it needs,
    and everything as it was afterwards (ctx). Returns the active object after it: the one an
    operator made or joined into. `name` is positional only: an operator may have a
    parameter of that name (geometry.attribute_add)."""
    idname, operator = _op_find(name)
    mode = _op_mode(idname) if mode is None else mode
    with ctx(objects, mode, select_all):
        with bpy.context.temp_override(**_members()):
            if not operator.poll():
                raise RuntimeError(_op_why(idname, operator))
            result = operator(**params)
        made = bpy.context.view_layer.objects.active
    if 'CANCELLED' in result:
        raise RuntimeError("op {:s} was cancelled, nothing changed".format(idname))
    if 'FINISHED' not in result:
        # Modal: it waits for the mouse or keys, which never come without a window.
        raise RuntimeError("op {:s} did not finish ({:s}): it waits for input, there is none"
                           .format(idname, " ".join(sorted(result))))
    return made if made is not None and _alive(made) else result


def _transform_parts(transform):
    """{"location", "rotation", "scale"} that apply() bakes: True is rotation and scale."""
    parts = ("location", "rotation", "scale")
    if transform is True:
        return {"rotation", "scale"}
    if not transform:
        return set()
    words = re.findall(r"\w+", transform.lower()) if isinstance(transform, str) else [
        str(word).lower() for word in transform]
    if words == ["all"]:
        return set(parts)
    wrong = [word for word in words if word not in parts]
    if wrong:
        raise ValueError("apply: transform is True, False, 'all' or of location rotation "
                         "scale, not {!r}".format(transform))
    return set(words)


def _apply_modifiers(ob, which):
    """Bake modifiers into the mesh in stack order: True all that render, or the names given.
    From the evaluated mesh, so it works on a mesh that copies share too: only this object
    gets the new one."""
    if ob.type != 'MESH':
        raise ValueError("apply: modifiers only on a mesh, {:s} is a {:s}: op('object.convert', "
                         "ob, target='MESH') makes it one".format(ob.name, ob.type))
    mods = list(ob.modifiers)
    if which is True:
        chosen = [mod for mod in mods if mod.show_render]
    else:
        names = [which] if isinstance(which, str) else list(which)
        for name in names:
            if name not in ob.modifiers:
                raise ValueError("apply: {:s} has no modifier {:s}; it has: {:s}".format(
                    ob.name, name, ", ".join(mod.name for mod in mods) or "none"))
        chosen = [ob.modifiers[name] for name in names]
    if not chosen:
        return
    shown = [(mod, mod.show_viewport) for mod in mods]
    try:
        for mod in mods:
            mod.show_viewport = mod in chosen
        depsgraph = bpy.context.evaluated_depsgraph_get()
        data = bpy.data.meshes.new_from_object(ob.evaluated_get(depsgraph),
                                               preserve_all_data_layers=True, depsgraph=depsgraph)
    finally:
        for mod, value in shown:
            mod.show_viewport = value
    for mod in chosen:
        ob.modifiers.remove(mod)
    old = ob.data
    ob.data = data
    if old.users == 0:
        name = old.name
        bpy.data.meshes.remove(old)
        data.name = name
    else:
        _name_data(ob)


def apply(ob, transform=True, modifiers=False):
    """Bake the transform and the modifiers into the data, the object looks the same. First the
    modifiers, which work in the object's own space, then the transform."""
    ob = _object_of(ob)
    parts = _transform_parts(transform)
    if parts and ob.type not in _GEOMETRY_TYPES | {'ARMATURE', 'LATTICE', 'GREASEPENCIL'}:
        raise ValueError("apply: {:s} is a {:s}, it has no shape to bake its transform into"
                         .format(ob.name, ob.type))
    with ctx(ob):
        if modifiers:
            _apply_modifiers(ob, modifiers)
        if parts:
            # isolate_users: a linked copy (dup, scatter) gets its own mesh, the others stay.
            bpy.ops.object.transform_apply(location="location" in parts,
                                           rotation="rotation" in parts,
                                           scale="scale" in parts, isolate_users=True)
            _name_data(ob)
    return ob


def uv(ob, method="smart", **params):
    """UV unwrap the whole mesh. The projections around an axis follow the object, not the view
    that a Blender without a window does not have."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("uv: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    name = _UV_METHODS.get(str(method).lower())
    if name is None:
        raise ValueError("uv: no method {!r}, methods: {:s}".format(method, " ".join(_UV_METHODS)))
    if name in ("cylinder_project", "sphere_project"):
        params.setdefault("direction", 'ALIGN_TO_OBJECT')
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")
    op("uv." + name, ob, 'EDIT', **params)
    return ob


def join(objects, name=None):
    """Join the objects into the first one. A name replaces the object that has it, as add()."""
    obs = _objects_of(objects)
    if name is not None:
        _name_text(name, "join", "Table")
    if not obs:
        raise ValueError("join: no objects")
    first = obs[0]
    other = next((ob for ob in obs if ob.type != first.type), None)
    if other is not None:
        raise ValueError("join: {:s} is a {:s}, {:s} a {:s}: only objects of one type".format(
            other.name, other.type, first.name, first.type))
    if len(obs) > 1:
        # The mesh of the first one grows: objects outside the join that share it keep theirs.
        users = [ob for ob in bpy.data.objects if ob.data == first.data and ob not in obs]
        if users and first.data is not None:
            first.data = first.data.copy()
        joined = [ob.data for ob in obs[1:] if ob.data is not None and ob.data != first.data]
        first = op("object.join", obs, 'OBJECT')
        # Blender leaves the data of the joined objects behind, unused: it would pile up.
        bpy.data.batch_remove([data for data in dict.fromkeys(joined) if data.users == 0])
    if name:
        _replace(name, first)
    return first


def separate(ob, by="LOOSE"):
    """Split the mesh into objects. The parts are named "Name 2", "Name 3" ...: Name.001 would
    look like a step that ran twice."""
    ob = _object_of(ob)
    kind = str(by).upper()
    if kind not in ("LOOSE", "MATERIAL", "SELECTED"):
        raise ValueError("separate: by is LOOSE, MATERIAL or SELECTED, not {!r}".format(by))
    if ob.type != 'MESH':
        raise ValueError("separate: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if ob.data.users > 1:
        # Edit mode edits the mesh: its linked copies would lose the parts too.
        ob.data = ob.data.copy()
    before = set(bpy.data.objects)
    # Nothing to split is no error: one part is the answer.
    with ctx(ob, 'EDIT', select_all=kind != "SELECTED"):
        bpy.ops.mesh.separate(type=kind)
    parts = [item for item in bpy.data.objects if item not in before]
    for number, part in enumerate(parts, 2):
        part.name = "{:s} {:d}".format(ob.name, number)
        _name_data(part)
    return [ob] + parts


def _islands_closed(bm):
    """The faces of each closed part of the bmesh: every edge of it between two faces."""
    for face in bm.faces:
        face.tag = False
    found = []
    for start in bm.faces:
        if start.tag:
            continue
        start.tag = True
        island, todo, closed = [], [start], True
        while todo:
            face = todo.pop()
            island.append(face)
            for edge in face.edges:
                links = edge.link_faces
                if len(links) != 2:
                    closed = False
                for other in links:
                    if not other.tag:
                        other.tag = True
                        todo.append(other)
        if closed:
            found.append(island)
    for face in bm.faces:
        face.tag = False
    return found


def _outward(bm):
    """Normals of closed parts point outward. Open ones (a ground, a leaf) keep their side: no
    rule says which is out."""
    import bmesh
    for island in _islands_closed(bm):
        bmesh.ops.recalc_face_normals(bm, faces=island)
    bm.normal_update()


@contextlib.contextmanager
def edit(ob):
    """bmesh of the mesh, written back after the block, closed parts with outward normals. No
    operator, no mode switch: in edit mode it is the mesh being edited. In object mode an error
    inside leaves the mesh as it was."""
    import bmesh
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("edit: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    data = ob.data
    editing = ob.mode == 'EDIT'
    if editing:
        bm = bmesh.from_edit_mesh(data)
    else:
        bm = bmesh.new()
        bm.from_mesh(data)
    try:
        # bm.verts[i] works at once, not only after ensure_lookup_table().
        for elements in (bm.verts, bm.edges, bm.faces):
            elements.ensure_lookup_table()
        yield bm
        _outward(bm)
        if editing:
            bmesh.update_edit_mesh(data)
        else:
            bm.to_mesh(data)
            data.update()
    finally:
        if not editing:
            bm.free()


def mesh(name, verts, faces=(), edges=(), mat=None, loc=(0, 0, 0)):
    """A mesh object from vertices and index lists, checked before Blender sees them: a wrong
    index is one line here, not a crash or a silent hole."""
    import bmesh
    import warnings
    points = [tuple(float(c) for c in vert) for vert in verts]
    wrong = next((i for i, point in enumerate(points) if len(point) != 3), None)
    if wrong is not None:
        raise ValueError("mesh: vertex {:d} has {:d} coordinates, not 3".format(
            wrong, len(points[wrong])))
    faces = [[int(i) for i in face] for face in faces]
    edges = [[int(i) for i in edge] for edge in edges]
    for kind, items, least in (("face", faces, 3), ("edge", edges, 2)):
        for number, item in enumerate(items):
            if len(item) < least or kind == "edge" and len(item) != 2:
                raise ValueError("mesh: {:s} {:d} has {:d} vertices, {:s}".format(
                    kind, number, len(item), "3 or more" if kind == "face" else "2"))
            bad = next((i for i in item if not 0 <= i < len(points)), None)
            if bad is not None:
                raise ValueError("mesh: {:s} {:d} uses vertex {:d}, there are {:d} (0 to {:d})"
                                 .format(kind, number, bad, len(points), len(points) - 1))
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, edges, faces)
    if data.validate(clean_customdata=False):
        warnings.warn("mesh {:s}: Blender removed broken parts (a face twice, a vertex twice "
                      "in a face)".format(name), stacklevel=2)
    bm = bmesh.new()
    bm.from_mesh(data)
    _outward(bm)
    bm.to_mesh(data)
    bm.free()
    data.update()
    mat = _mat(mat)
    if mat is not None:
        data.materials.append(mat)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    _replace(name, ob)
    ob.location = loc
    return ob


def boolean(ob, cutter, op="DIFFERENCE", apply=False):
    """A Boolean modifier named after the cutter, set again when it runs again. The cutter is
    hidden in render and viewport: agents forget, and it shows as a solid box. apply: the cut is
    baked in and the cutter removed, unless another Boolean uses it."""
    ob = _object_of(ob)
    cutter = _object_of(cutter, "cutter")
    if cutter == ob:
        raise ValueError("boolean: the cutter is the object itself")
    if cutter.type != 'MESH':
        # Blender would take it without a word and cut nothing.
        raise ValueError("boolean: the cutter {:s} is a {:s}, not a mesh: op('object.convert', "
                         "cutter, target='MESH') makes it one".format(cutter.name, cutter.type))
    import warnings
    kind = str(op).upper()
    if kind not in ("DIFFERENCE", "UNION", "INTERSECT"):
        raise ValueError("boolean: op is DIFFERENCE, UNION or INTERSECT, not {!r}".format(op))
    # What ob shows without this cut: the one of a step run before is off meanwhile.
    old = ob.modifiers.get(cutter.name)
    shown = old.show_viewport if old is not None else None
    if old is not None:
        old.show_viewport = False
    before = _shown_mesh_facts(ob) if ob.type == 'MESH' else None
    if old is not None:
        old.show_viewport = shown
    hidden = (cutter.hide_render, cutter.hide_viewport)
    mod = modifier(ob, "BOOLEAN", name=cutter.name, operation=kind)
    mod.operand_type = 'OBJECT'
    mod.object = cutter
    cutter.hide_render = True
    cutter.hide_viewport = True
    # Checked: Blender says nothing when a cut leaves nothing or tears the surface open.
    said = _boolean_said(ob, cutter, mod, kind, before) if before is not None else None
    if not apply:
        if said:
            warnings.warn("boolean: " + said[0], stacklevel=2)
        return mod
    if said and said[1]:
        ob.modifiers.remove(mod)
        cutter.hide_render, cutter.hide_viewport = hidden
        raise ValueError("boolean: {:s}; nothing applied".format(said[0]))
    _apply_modifiers(ob, [mod.name])
    if said:
        warnings.warn("boolean: " + said[0], stacklevel=2)
    used = any(other.type == 'BOOLEAN' and other.object == cutter
               for item in bpy.data.objects for other in item.modifiers)
    if not used:
        _remove([cutter])
    return ob


def symmetrize(ob, axis="X", keep="+"):
    """Make the mesh the same on both sides of the plane through its origin across axis (its
    own X, Y or Z): keep "+" copies the half on the + side onto the - side, "-" the other way.
    The mesh changes (one that other objects share gets its own). Returns it."""
    import bmesh
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("symmetrize: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    index = _axes_of(axis, "symmetrize")
    if len(index) != 1:
        raise ValueError("symmetrize: one axis, X, Y or Z, not {!r}".format(axis))
    if keep not in ("+", "-"):
        raise ValueError("symmetrize: keep is \"+\" or \"-\", not {!r}".format(keep))
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    _object_mode()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.symmetrize(bm, input=bm.verts[:] + bm.edges[:] + bm.faces[:],
                         direction=("" if keep == "+" else "-") + "XYZ"[index[0]], dist=1e-4)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def _shown_mesh_facts(ob):
    """(faces, edges that are not between two faces) of the mesh ob shows."""
    import bmesh
    bpy.context.view_layer.update()
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    try:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        facts = (len(bm.faces), sum(1 for edge in bm.edges if not edge.is_manifold))
        bm.free()
    finally:
        shown.to_mesh_clear()
    return facts


def _boolean_said(ob, cutter, mod, kind, before):
    """What is wrong with the result of a Boolean modifier, None when nothing: no face left, or
    open edges that ob did not have."""
    faces, open_edges = _shown_mesh_facts(ob)
    if not faces:
        return ("nothing of {:s} is left: {:s}".format(ob.name, "the cutter {:s} covers it all"
                                                       .format(cutter.name) if kind != "INTERSECT"
                                                       else "it and {:s} do not overlap".format(
                                                           cutter.name)), True)
    if open_edges > before[1]:
        _cutter_faces, cutter_open = _shown_mesh_facts(cutter)
        why = ("the cutter {:s} is not closed ({:d} open edges)".format(cutter.name, cutter_open)
               if cutter_open else "faces of the cutter lie on faces of {:s}: move it 1 mm"
               .format(ob.name))
        return ("the result has {:d} open edges, {:s} had {:d}: {:s}".format(
            open_edges, ob.name, before[1], why), False)
    return None


def lowpoly(ob, faces=None, ratio=0.3):
    """The low-poly look: fewer faces (decimate: about `faces` triangles, or `ratio` of them),
    each one flat. Returns the modifier, set again when run again."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("lowpoly: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    mod = decimate(ob, ratio=None if faces is not None else ratio, faces=faces)
    ob.data.shade_flat()
    # Smoothing that modifiers add (Smooth by Angle, a bevel's hardened normals) would round the
    # facets again.
    for other in list(ob.modifiers):
        if other.type == 'NODES' and other.node_group is not None and \
                other.node_group.name.startswith("Smooth by Angle"):
            ob.modifiers.remove(other)
    return mod


def dup(ob, loc=None, rot=None, scale=None, linked=True, name=None):
    """A copy of the object in its collections, placed as given. linked: it shares the mesh, as
    scatter() copies do, so editing one edits all."""
    ob = _object_of(ob)
    if name is not None:
        # Before the copy is made: a wrong name leaves no copy behind.
        _name_text(name, "dup", "Box 2")
    if name is not None and name == ob.name:
        raise ValueError("dup: name {:s} is the original's own".format(name))
    copy = ob.copy()
    if not linked and ob.data is not None:
        copy.data = ob.data.copy()
    for collection in ob.users_collection or [bpy.context.collection]:
        collection.objects.link(copy)
    if name:
        # Not one of scatter()'s copies of the original: those are removed when it runs again.
        if "aif_copy_of" in copy:
            del copy["aif_copy_of"]
        _replace(name, copy)
    else:
        # Name.001 on purpose: the line on what a step changed does not call it a step that
        # ran twice. Not the original's name, scatter() and ring() would take it for theirs.
        copy["aif_copy_of"] = "dup of " + ob.name
    if loc is not None:
        copy.location = loc
    if rot is not None:
        copy.rotation_euler = _radians(rot)
    if scale is not None:
        copy.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    return copy


def _descendants(ob):
    found, todo = [], list(ob.children)
    while todo:
        child = todo.pop()
        found.append(child)
        todo.extend(child.children)
    return found


def _points_of(ob, depsgraph):
    """World positions (n x 3) of the vertices of the object as it renders, of the corners of
    its box for other types."""
    import numpy as np
    shown = ob.evaluated_get(depsgraph)
    if shown.type == 'MESH' and len(shown.data.vertices):
        local = np.empty(len(shown.data.vertices) * 3, dtype=np.float64)
        shown.data.vertices.foreach_get("co", local)
        local = local.reshape(-1, 3)
    else:
        local = np.array([tuple(corner) for corner in shown.bound_box], dtype=np.float64)
    matrix = np.array(shown.matrix_world)
    return local @ matrix[:3, :3].T + matrix[:3, 3]


def _height_under(scene, depsgraph, x, y, z, skip, only):
    """z of the first surface straight under (x, y, z) that is not of the objects `skip`, or
    of `only` when given; None where there is none."""
    origin, down = Vector((x, y, z)), Vector((0.0, 0.0, -1.0))
    for _step in range(64):
        hit, where, _normal, _index, other, _matrix = scene.ray_cast(depsgraph, origin, down)
        if not hit:
            return None
        name = getattr(other, "original", other).name
        if name == only if only is not None else name not in skip:
            return where.z
        origin = where + down * 1e-4
    return None


def place_on(ob, target=None, gap=0.0):
    """Move ob up or down until its lowest point rests on what is under it: rays straight down
    from points of ob find the surface under each, ob goes where none is below its surface and
    one touches. With a target only the target counts (from above its top: ob may be sunk in
    it); ob not over it is moved over its middle first. Nothing under it: z = 0."""
    import numpy as np
    ob = _object_of(ob)
    target = None if target is None else _object_of(target, "target")
    if target == ob:
        raise ValueError("place_on: the target is the object itself")
    view_layer = bpy.context.view_layer
    view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene
    group = [ob] + _descendants(ob)
    # Its children move with it: a table stands on the legs it has as children.
    parts = [item for item in group if item == ob or (
        item.type in _GEOMETRY_TYPES and not item.hide_render)]
    points = np.concatenate([_points_of(item, depsgraph) for item in parts])
    if len(points) > _PLACE_SAMPLES:
        half = _PLACE_SAMPLES // 2
        lowest = np.argpartition(points[:, 2], half)[:half]
        spread = np.linspace(0, len(points) - 1, half).astype(int)
        points = points[np.unique(np.concatenate([lowest, spread]))]
    skip = {item.name for item in group}
    if target is not None:
        top = _points_of(target, depsgraph)[:, 2].max()
        start = max(top, points[:, 2].max()) + 1e-3
    else:
        start = points[:, 2].max() + 1e-3

    def heights(points):
        """How far ob has to go up (down when negative) for no point to be under its surface,
        None when no point has a surface under it."""
        values = []
        for x, y, z in points:
            surface = _height_under(scene, depsgraph, x, y, start, skip,
                                    target.name if target is not None else None)
            if surface is not None:
                values.append(surface - z)
        return max(values) if values else None

    move = Vector((0.0, 0.0, 0.0))
    rise = heights(points)
    if rise is None and target is not None:
        box = _points_of(target, depsgraph)
        middle = (box.min(axis=0) + box.max(axis=0)) / 2 - (
            points.min(axis=0) + points.max(axis=0)) / 2
        move.x, move.y = middle[0], middle[1]
        points = points + np.array([middle[0], middle[1], 0.0])
        rise = heights(points)
        if rise is None:
            rise = top - points[:, 2].min()
    elif rise is None:
        rise = -points[:, 2].min()
    move.z = rise + gap
    ob.matrix_world = Matrix.Translation(move) @ ob.matrix_world
    view_layer.update()
    return ob


def origin(ob, where="BOTTOM"):
    """Move the origin of the object, not its shape: the middle of the bottom of its box, the
    middle of the box, the mean of its vertices, or a point in the world. Objects that share the
    mesh keep their shape where it is too, children stay where they are."""
    import numpy as np
    ob = _object_of(ob)
    if ob.type not in ('MESH', 'CURVE'):
        raise ValueError("origin: {:s} is a {:s}, only a mesh or a curve".format(ob.name, ob.type))
    view_layer = bpy.context.view_layer
    view_layer.update()
    data = ob.data
    if isinstance(where, str):
        if ob.type == 'MESH' and len(data.vertices):
            points = np.empty(len(data.vertices) * 3, dtype=np.float64)
            data.vertices.foreach_get("co", points)
            points = points.reshape(-1, 3)
        else:
            points = np.array([tuple(corner) for corner in ob.bound_box], dtype=np.float64)
        low, high = points.min(axis=0), points.max(axis=0)
        middle = (low + high) / 2
        point = {"BOTTOM": (middle[0], middle[1], low[2]), "CENTER": middle,
                 "GEOMETRY": points.mean(axis=0)}.get(where.upper())
        if point is None:
            raise ValueError("origin: where is BOTTOM, CENTER, GEOMETRY or a point (x, y, z), "
                             "not {!r}".format(where))
        point = Vector(tuple(point))
    else:
        point = ob.matrix_world.inverted() @ Vector(where)
    if point.length < 1e-9:
        return ob
    users = [item for item in bpy.data.objects if item.data == data]
    children = {child: child.matrix_world.copy() for user in users for child in user.children}
    data.transform(Matrix.Translation(-point), shape_keys=True)
    for user in users:
        user.matrix_world = user.matrix_world @ Matrix.Translation(point)
    view_layer.update()
    for child, matrix in children.items():
        child.matrix_world = matrix
    view_layer.update()
    return ob


