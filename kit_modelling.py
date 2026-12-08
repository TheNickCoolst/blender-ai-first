# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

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


def _object_of(item, what="object"):
    """The object of a name, or the object itself."""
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
    raise TypeError("{!r} is no object or name of one".format(item))


def _objects_of(objects):
    """[objects] of an object, a name or a list of them; None stays None (nothing given)."""
    if objects is None:
        return None
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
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


# -----------------------------------------------------------------------------
# Wave 6b, shapes: bodies of revolution, prisms, tubes and curves from a few numbers, the node
# groups Blender ships, Array and Mirror in one call. Each saves the agent a page of bmesh or
# modifier code that it would otherwise get wrong first (normals inside, open caps, 5.x names).

def _shape_object(name, data, mat, loc=(0, 0, 0), rot=(0, 0, 0)):
    """A new object of the data in the active collection, with the material. An object of that
    name is replaced, so a step that runs again makes no Name.001."""
    _object_mode()
    mat = _mat(mat)
    if mat is not None:
        data.materials.append(mat)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    _replace(name, ob)
    ob.location = loc
    ob.rotation_euler = _radians(rot)
    return ob


def _shape_mesh(name, rings, along, cyclic=False, caps=False, sharp=(), seam=True):
    """A mesh of rings of points, each ring joined to the next by a band of faces.

    rings: lists of points, of one length, or of one point (a pole, where a profile touches
    the axis). The faces turn from point k to k + 1 of a ring and from ring i to i + 1 so that
    their normals point out when k runs counterclockwise around the direction of i. along: v of
    the UVs per ring, one more when `cyclic` (the last ring joins the first). caps: n-gons on the
    first and the last ring. sharp: rings whose edges stay sharp. seam: each ring is a full turn
    (its last point joins its first)."""
    import bmesh
    around = max(len(ring) for ring in rings)
    steps = around if seam else around - 1
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    verts = [[bm.verts.new(point) for point in ring] for ring in rings]
    pairs = [(i, i + 1) for i in range(len(rings) - 1)] + ([(len(rings) - 1, 0)] if cyclic else [])

    def face(corners, smooth=True):
        """corners: (vert, u, v). Two faces on the same points are one: a profile that runs
        along the axis has nothing to show there."""
        try:
            made = bm.faces.new([vert for vert, _u, _v in corners])
        except ValueError:
            return
        made.smooth = smooth
        for loop, (_vert, u, v) in zip(made.loops, corners):
            loop[uv].uv = (u, v)

    for i, j in pairs:
        low, high = verts[i], verts[j]
        if len(low) == 1 and len(high) == 1:
            continue
        for k in range(steps):
            k2 = (k + 1) % around
            u, u2 = k / steps, (k + 1) / steps
            if len(low) == 1:
                corners = [(low[0], (k + 0.5) / steps, along[i]), (high[k2], u2, along[i + 1]),
                           (high[k], u, along[i + 1])]
            elif len(high) == 1:
                corners = [(low[k], u, along[i]), (low[k2], u2, along[i]),
                           (high[0], (k + 0.5) / steps, along[i + 1])]
            else:
                corners = [(low[k], u, along[i]), (low[k2], u2, along[i]),
                           (high[k2], u2, along[i + 1]), (high[k], u, along[i + 1])]
            face(corners)
    if caps:
        for ring, start in ((verts[0], True), (verts[-1], False)):
            disc = [(vert, 0.5 + 0.5 * math.cos(2 * math.pi * k / around),
                     0.5 + 0.5 * math.sin(2 * math.pi * k / around)) for k, vert in enumerate(ring)]
            # The start cap looks back along the tube, the end cap forward.
            face(disc[::-1] if start else disc, smooth=False)
    for i in set(sharp) | ({0, len(rings) - 1} if caps else set()):
        ring = verts[i]
        for k in range(steps if len(ring) > 1 else 0):
            edge = bm.edges.get((ring[k], ring[(k + 1) % around]))
            if edge is not None:
                edge.smooth = False
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _shape_turn(a, b, c):
    """The angle in degrees by which a path through a, b, c turns at b, 0 when straight."""
    first, second = Vector(b) - Vector(a), Vector(c) - Vector(b)
    if first.length < 1e-9 or second.length < 1e-9:
        return 0.0
    return math.degrees(first.angle(second))


def lathe(name, profile, mat=None, segments=32, loc=(0, 0, 0), angle=360, rot=(0, 0, 0)):
    """A body of revolution: the profile [(r, z), ...] turned around the Z axis of the object.

    Where the profile touches the axis (r 0) the body is closed by a pole; a profile that ends
    where it starts is a ring (a tire, a washer). The normals point out whichever way the
    profile runs. Smooth, but the edges where the profile turns by more than 30 degrees stay
    sharp, like the rim of a glass."""
    points = [(float(r), float(z)) for r, z in profile]
    ring = len(points) > 2 and math.dist(points[0], points[-1]) < 1e-9
    if ring:
        points.pop()
    if len(points) < 2:
        raise ValueError("a profile needs 2 points or more: [(r, z), ...]")
    if any(r < 0 for r, _z in points):
        raise ValueError("r is the distance from the axis, 0 or more")
    if not 0 < angle <= 360 or segments < 3:
        raise ValueError("angle is more than 0 and at most 360 degrees, segments 3 or more")
    # Outward normals need the profile counterclockwise in the (r, z) plane, closed along the
    # axis when it is open: its signed area (shoelace) says which way it runs.
    loop = points if ring else points + [(0.0, points[-1][1]), (0.0, points[0][1])]
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(loop, loop[1:] + loop[:1]))
    if area < 0:
        points.reverse()
    seam = angle >= 360
    count = segments if seam else segments + 1
    turns = [math.radians(angle) * k / segments for k in range(count)]
    rings = [[(0.0, 0.0, z)] if r < 1e-9 else [(r * math.cos(a), r * math.sin(a), z)
                                               for a in turns] for r, z in points]
    path = points + points[:1] if ring else points
    lengths = [0.0]
    for p, q in zip(path, path[1:]):
        lengths.append(lengths[-1] + math.dist(p, q))
    along = [length / max(lengths[-1], 1e-9) for length in lengths]
    count = len(points)
    sharp = [i for i in range(count) if (ring or 0 < i < count - 1) and _shape_turn(
        points[i - 1], points[i], points[(i + 1) % count]) > 30]
    mesh = _shape_mesh(name, rings, along, cyclic=ring, sharp=sharp, seam=seam)
    return _shape_object(name, mesh, mat, loc, rot)


def _shape_loops(outline):
    """The loops of an outline: [(x, y), ...] or [[(x, y), ...], ...], without a last point
    that repeats the first, nor a point that repeats the one before."""
    first = outline[0] if len(outline) else ()
    loops = [outline] if len(first) and isinstance(first[0], (int, float)) else outline
    found = []
    for loop in loops:
        points = []
        for x, y in loop:
            if not points or math.dist(points[-1], (x, y)) > 1e-9:
                points.append((float(x), float(y)))
        if len(points) > 1 and math.dist(points[0], points[-1]) < 1e-9:
            points.pop()
        if len(points) < 3:
            raise ValueError("an outline needs 3 points or more: [(x, y), ...]")
        found.append(points)
    if not found:
        raise ValueError("no outline: [(x, y), ...], or [outer, hole, ...]")
    return found


def extrude(name, outline, depth, mat=None, loc=(0, 0, 0), bevel=0, rot=(0, 0, 0)):
    """A closed prism: the outline [(x, y), ...] filled and pushed up from z 0 to depth. Several
    loops [outer, hole, ...]: a loop inside another is a hole. bevel: rounded edges of that width
    (a Bevel modifier, to change later)."""
    import bmesh
    loops = _shape_loops(outline)
    if not depth:
        raise ValueError("depth 0 makes no prism")
    bm = bmesh.new()
    for points in loops:
        verts = [bm.verts.new((x, y, 0.0)) for x, y in points]
        for a, b in zip(verts, verts[1:] + verts[:1]):
            bm.edges.new((a, b))
    # Concave outlines and holes as Blender fills a 2D curve, as few faces as it can.
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=bm.edges[:],
                            normal=(0.0, 0.0, 1.0))
    if not bm.faces:
        bm.free()
        raise ValueError("the outline encloses nothing")
    for edge in [edge for edge in bm.edges if not edge.link_faces]:
        bm.edges.remove(edge)
    top = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])["geom"]
    bmesh.ops.translate(bm, vec=(0.0, 0.0, depth),
                        verts=[item for item in top if isinstance(item, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    ob = _shape_object(name, mesh, mat, loc, rot)
    if bevel:
        # Smooth with hardened normals: the bevels look round and the flat sides stay flat.
        mesh.shade_smooth()
        modifier(ob, "BEVEL", width=bevel, segments=3, limit_method='ANGLE', harden_normals=True)
    else:
        _smooth(mesh, 30)
    return ob


def _shape_spline(data, points, closed, smooth):
    """A spline through the points (x, y) or (x, y, z) in the curve data: Bezier with handles
    that Blender places itself, or straight lines."""
    points = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    if len(points) < 2:
        raise ValueError("a path needs 2 points or more: [(x, y, z), ...]")
    spline = data.splines.new('BEZIER' if smooth else 'POLY')
    # Before the points: the handles of the ends depend on it.
    spline.use_cyclic_u = closed
    if smooth:
        spline.bezier_points.add(len(points) - 1)
        for point, co in zip(spline.bezier_points, points):
            point.handle_left_type = point.handle_right_type = 'AUTO'
            point.co = co
    else:
        spline.points.add(len(points) - 1)
        for point, co in zip(spline.points, points):
            point.co = (*co, 1.0)
    return spline


def curve(name, points, mat=None, closed=False, smooth=True):
    """A curve object through the points: a path that follow-path constraints can use, or the
    middle line of a tube. smooth: a Bezier curve with automatic handles, else straight lines."""
    data = bpy.data.curves.new(name, 'CURVE')
    # New curve data is flat (2D) and no path.
    data.dimensions = '3D'
    data.use_path = True
    _shape_spline(data, points, closed, smooth)
    return _shape_object(name, data, mat)


def _shape_samples(spline):
    """(points, cyclic) along a spline as it renders: Bezier segments in steps of 8 degrees of
    turn at most, a straight one in one step."""
    from mathutils.geometry import interpolate_bezier
    cyclic = spline.use_cyclic_u
    if spline.type != 'BEZIER':
        return [point.co.xyz for point in spline.points], cyclic
    knots = list(spline.bezier_points)
    pairs = list(zip(knots, knots[1:] + (knots[:1] if cyclic else [])))
    samples = []
    for a, b in pairs:
        # How far the segment turns: from its start to the straight line and from there to its
        # end, so that an S with the same direction at both ends counts too.
        chord = b.co - a.co
        turn = sum(direction.angle(chord, 0.0) for direction in (
            a.handle_right - a.co, b.co - b.handle_left) if direction.length > 1e-9)
        steps = max(1, min(32, math.ceil(math.degrees(turn) / 8)))
        samples += interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, steps + 1)[:-1]
    if not cyclic:
        samples.append(knots[-1].co.copy())
    return samples, cyclic


def tube(name, points, radius, mat=None, closed=False, segments=12, smooth=True):
    """A closed mesh tube of the radius along the points [(x, y, z), ...] or along a curve object
    (its first spline, the tube where the curve is). smooth: round bends through the points (the
    path of curve() with them), else straight pieces with mitered corners.

    A mesh, not a curve with a bevel: its ends are closed n-gons, so the tube is one closed
    surface with outward normals that booleans, outlines (ink), solidify and the checks of
    qc take like any other mesh."""
    place = None
    if isinstance(points, bpy.types.Object):
        if points.type != 'CURVE' or not points.data.splines:
            raise ValueError("{:s} is no curve with a spline".format(points.name))
        # Where the curve is now, also when the step just moved it.
        bpy.context.view_layer.update()
        place = points.matrix_world.copy()
        samples, cyclic = _shape_samples(points.data.splines[0])
    else:
        data = bpy.data.curves.new(".aif-path", 'CURVE')
        try:
            samples, cyclic = _shape_samples(_shape_spline(data, points, closed, smooth))
        finally:
            bpy.data.curves.remove(data)
    if segments < 3 or radius <= 0:
        raise ValueError("segments 3 or more, radius more than 0")
    path = []
    for point in samples:
        if not path or (point - path[-1]).length > 1e-9:
            path.append(Vector(point))
    if cyclic and len(path) > 2 and (path[0] - path[-1]).length < 1e-9:
        path.pop()
    count = len(path)
    if count < 2:
        raise ValueError("the path has no length")
    ahead = [(path[(i + 1) % count] - path[i]).normalized() for i in range(count)]
    # The directions of the pieces before and after each point; the ends have one piece.
    pieces = [(ahead[i - 1], ahead[i]) if cyclic else
              (ahead[max(0, i - 1)], ahead[min(i, count - 2)]) for i in range(count)]
    tangents, normals, sharp, lengths = [], [], [], [0.0]
    normal = None
    for i, (before, after) in enumerate(pieces):
        tangent = before + after
        tangent = (after if tangent.length < 1e-6 else tangent).normalized()
        if normal is None:
            up = Vector((0, 0, 1)) if abs(tangent.z) < 0.9 else Vector((1, 0, 0))
            normal = tangent.cross(up).normalized()
        else:
            # Turned as little as the path turns (parallel transport), so the tube does not
            # twist along the way.
            normal = tangents[-1].rotation_difference(tangent) @ normal
            normal = (normal - normal.dot(tangent) * tangent).normalized()
        tangents.append(tangent)
        normals.append(normal)
        if i:
            lengths.append(lengths[-1] + (path[i] - path[i - 1]).length)
        if before.angle(after, 0.0) > math.radians(30):
            sharp.append(i)
    twist = 0.0
    if cyclic:
        lengths.append(lengths[-1] + (path[0] - path[-1]).length)
        # Around a loop the turned frame need not come back as it started: the difference goes
        # out evenly along the loop instead of into one twisted band at the start.
        back = tangents[-1].rotation_difference(tangents[0]) @ normals[-1]
        twist = math.atan2(tangents[0].dot(back.cross(normals[0])), back.dot(normals[0]))
    total = lengths[-1]
    circle = [(math.cos(2 * math.pi * k / segments), math.sin(2 * math.pi * k / segments))
              for k in range(segments)]
    rings = []
    for i, (before, after) in enumerate(pieces):
        tangent = tangents[i]
        normal = Matrix.Rotation(twist * lengths[i] / total, 3, tangent) @ normals[i]
        side = tangent.cross(normal)
        # A corner: the ring lies in the plane between both pieces, stretched across the bend
        # so that the tube keeps its width (a miter).
        bend = after - before
        bend -= bend.dot(tangent) * tangent
        axis = bend.normalized() if bend.length > 1e-9 else None
        stretch = 1.0 / max(tangent.dot(after), 0.25) - 1.0
        ring = []
        for c, s in circle:
            offset = c * normal + s * side
            if axis is not None:
                offset += stretch * offset.dot(axis) * axis
            ring.append(path[i] + radius * offset)
        rings.append(ring)
    along = [length / (2 * math.pi * radius) for length in lengths]
    mesh = _shape_mesh(name, rings, along, cyclic=cyclic, caps=not cyclic, sharp=sharp)
    ob = _shape_object(name, mesh, mat)
    if place is not None:
        ob.matrix_world = place
    return ob


def _ring_prism(bm, center, direction, outer, inner, length, segments):
    """A closed ring around the axis direction through center: outer and inner radius (inner 0:
    a disc), length along the axis. Its faces, the normals out."""
    import bmesh
    direction = Vector(direction).normalized()
    side = direction.orthogonal().normalized()
    other = direction.cross(side)
    circles = []
    for offset, radius in ((-0.5, outer), (0.5, outer), (0.5, inner), (-0.5, inner)):
        if radius <= 0:
            circles.append(None)
            continue
        middle = Vector(center) + direction * (offset * length)
        circles.append([bm.verts.new(middle + radius * (math.cos(2 * math.pi * k / segments) *
                                                         side + math.sin(2 * math.pi * k /
                                                                         segments) * other))
                        for k in range(segments)])
    faces = []
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
        low, high = circles[a], circles[b]
        if low is None and high is None:
            continue
        if low is None or high is None:
            ring = high if low is None else low
            faces.append(bm.faces.new(ring))
            continue
        for k in range(segments):
            k2 = (k + 1) % segments
            faces.append(bm.faces.new((low[k], low[k2], high[k2], high[k])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for face in faces:
        face.smooth = True
    return faces


def pipe(name, points, radius, mat=None, bend=None, wall=0.0, flanges=False, segments=16):
    """A pipe along the points [(x, y, z), ...]: straight runs joined by round elbows of the
    bend radius (None: 3 * radius, as elbows are), unlike tube's corners. wall: hollow, open
    ends that thick; flanges: rings at its ends and where each elbow begins and ends. Returns
    it."""
    import bmesh
    points = [Vector(point) for point in points]
    points = [p for i, p in enumerate(points) if i == 0 or (p - points[i - 1]).length > 1e-9]
    if len(points) < 2:
        raise ValueError("pipe: two points or more, apart")
    if radius <= 0 or not 0 <= wall < radius:
        raise ValueError("pipe: radius over 0, wall 0 or more and under the radius")
    bend = 3.0 * radius if bend is None else bend
    if bend <= radius:
        raise ValueError("pipe: bend {:g} is no more than the radius {:g}: the inside of the "
                         "elbow would fold".format(bend, radius))
    # How much of the runs before and after each corner its elbow takes, per meter of bend.
    takes = [0.0] * len(points)
    for i in range(1, len(points) - 1):
        a = (points[i] - points[i - 1]).normalized()
        b = (points[i + 1] - points[i]).normalized()
        turn = a.angle(b, 0.0)
        if turn > math.radians(179):
            raise ValueError("pipe: at point {:d} it turns back on itself".format(i))
        takes[i] = math.tan(turn / 2)
    room = min(((points[i + 1] - points[i]).length / (takes[i] + takes[i + 1])
                for i in range(len(points) - 1) if takes[i] + takes[i + 1] > 0), default=None)
    if room is not None and bend > room + 1e-9:
        raise ValueError("pipe: the elbows of bend {:g} do not fit between the points: bend={:.3g} "
                         "fits".format(bend, room))
    path, joints = [points[0]], []
    for i in range(1, len(points) - 1):
        if takes[i] < 1e-6:
            path.append(points[i])
            continue
        a = (points[i] - points[i - 1]).normalized()
        b = (points[i + 1] - points[i]).normalized()
        turn = a.angle(b, 0.0)
        start = points[i] - a * (bend * takes[i])
        inward = (b - a * a.dot(b)).normalized()
        middle = start + inward * bend
        axis = a.cross(b).normalized()
        steps = max(2, math.ceil(turn / math.radians(7.5)))
        for k in range(steps + 1):
            path.append(middle + Matrix.Rotation(turn * k / steps, 3, axis) @ (start - middle))
        joints += [(path[-steps - 1], a), (path[-1], b)]
    path.append(points[-1])
    ob = tube(name, path, radius, mat, segments=segments, smooth=False)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    if wall:
        # Open ends (the caps are the faces that are not smooth), then the wall inward.
        bmesh.ops.delete(bm, geom=[face for face in bm.faces if not face.smooth],
                         context='FACES_ONLY')
        shell = bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=wall)
        del shell
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if flanges:
        length = radius * 0.5
        ends = [(points[0], (points[1] - points[0]).normalized(), 1),
                (points[-1], (points[-1] - points[-2]).normalized(), -1)]
        for point, direction, inward in ends:
            _ring_prism(bm, point + direction * (inward * length / 2), direction, radius * 1.7,
                        radius, length, segments)
        for point, direction in joints:
            _ring_prism(bm, point, direction, radius * 1.7, radius, length, segments)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def array(ob, count, offset=(1, 0, 0), relative=True, merge=False):
    """The Array modifier: count copies in a row, each `offset` further, in sizes of the object
    (relative) or in meters. merge: copies that touch are welded into one mesh."""
    if isinstance(offset, (int, float)):
        offset = (offset, 0, 0)
    mod = modifier(ob, "ARRAY", count=count, use_relative_offset=relative,
                   use_constant_offset=not relative, use_merge_vertices=merge)
    if relative:
        mod.relative_offset_displace = offset
    else:
        mod.constant_offset_displace = offset
    return mod


def mirror(ob, axis="X", bisect=False):
    """The Mirror modifier across the planes of the object's origin on the axes ("X", "XY",
    "XYZ"). bisect: the mesh is cut at the plane first, so a half that reaches across does not
    show twice."""
    axes = axis.upper()
    if not axes or any(letter not in "XYZ" for letter in axes):
        raise ValueError("axis is one or more of X Y Z, as 'X' or 'XY'")
    flags = tuple(letter in axes for letter in "XYZ")
    return modifier(ob, "MIRROR", use_axis=flags,
                    use_bisect_axis=flags if bisect else (False, False, False))


# -----------------------------------------------------------------------------
# Detail: the modifiers an agent reaches for most, with sizes in meters in the world

# Faces a modifier may make at most: more stalls every look and render of the scene.
FACES_MAX = 2000000


def _modifier_mesh(ob, what):
    """The mesh object of an object or a name; else one line on how it becomes one."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("{:s}: {:s} is a {:s}, not a mesh: op('object.convert', {!r}, "
                         "target='MESH') makes it one".format(what, ob.name, ob.type, ob.name))
    return ob


def _uneven(values):
    sizes = [abs(value) for value in values]
    return max(sizes) - min(sizes) > 1e-6 * max(sizes)


def _world_scale(ob, what):
    """The one factor from the object's own units to meters in the world. A scale that differs
    by axis is applied to its mesh first where that changes nothing else (its own mesh, no
    children, no animation): a width in the modifier would else differ by axis."""
    if _uneven(ob.matrix_world.to_scale()) and _uneven(ob.scale):
        keys = ob.animation_data is not None and ob.animation_data.action is not None
        if ob.data.users == 1 and not ob.children and not keys:
            ob.data.transform(Matrix.Diagonal([abs(c) for c in ob.scale]).to_4x4(),
                              shape_keys=True)
            ob.scale = [math.copysign(1.0, c) for c in ob.scale]
            bpy.context.view_layer.update()
    scale = ob.matrix_world.to_scale()
    if _uneven(scale):
        raise ValueError("{:s}: {:s} is scaled unevenly ({:s}), the {:s} would differ by axis: "
                         "apply(ob) first".format(what, ob.name, ", ".join(
                             "{:.3g}".format(c) for c in scale), what))
    return abs(scale[0])


def _shown_without(ob, kind):
    """(faces, triangles, area in its own units) of the mesh the object shows without the
    modifier of `kind` that modifier() names and sets again."""
    mod = ob.modifiers.get(bpy.types.Modifier.bl_rna.properties["type"].enum_items[kind].name)
    shown = mod.show_viewport if mod is not None else None
    if mod is not None:
        mod.show_viewport = False
    try:
        evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        polygons = evaluated.data.polygons
        return (len(polygons), sum(len(p.vertices) - 2 for p in polygons),
                sum(p.area for p in polygons))
    finally:
        if mod is not None:
            mod.show_viewport = shown


def bevel(ob, width=None, segments=3, angle=30):
    """Round the edges sharper than `angle` degrees: a Bevel modifier. width in meters in the
    world, None: 5 % of the thinnest side of the object. Smooth shading with hardened normals:
    the bevels look round, the flat sides stay flat. Returns the modifier."""
    ob = _modifier_mesh(ob, "bevel")
    if not isinstance(segments, int) or segments < 1:
        raise ValueError("bevel: segments is a whole number of 1 or more, not {!r}".format(
            segments))
    if not 0 < angle <= 180:
        raise ValueError("bevel: angle is in degrees, over 0 up to 180, not {!r}".format(angle))
    scale = _world_scale(ob, "bevel")
    if width is None:
        sides = [side for side in ob.dimensions if side > 1e-6]
        if not sides:
            raise ValueError("bevel: {:s} has no size, give the width".format(ob.name))
        width = 0.05 * min(sides)
    if width <= 0:
        raise ValueError("bevel: width is in meters, over 0, not {!r}".format(width))
    ob.data.shade_smooth()
    return modifier(ob, "BEVEL", width=width / scale, segments=segments, limit_method='ANGLE',
                    angle_limit=math.radians(angle), harden_normals=True)


def solidify(ob, thickness=0.02, offset=-1, even=True):
    """Give a surface a thickness in meters: a Solidify modifier. offset -1: it grows behind the
    normals (inward on a closed shape), 1 in front, 0 both ways. even: the same thickness at
    corners. Returns the modifier."""
    ob = _modifier_mesh(ob, "solidify")
    if not thickness:
        raise ValueError("solidify: thickness 0 adds nothing")
    if not -1 <= offset <= 1:
        raise ValueError("solidify: offset is -1 to 1, not {!r}".format(offset))
    scale = _world_scale(ob, "solidify")
    return modifier(ob, "SOLIDIFY", thickness=thickness / scale, offset=offset,
                    use_even_offset=even, use_quality_normals=True)


def subdivide(ob, levels=2, simple=False, render=None):
    """Smoother: a Subdivision Surface modifier, `levels` in the viewport and `render` (None: the
    same) in renders, each level four times the faces. simple: the faces split, the shape kept.
    Smooth shading unless simple. Past FACES_MAX: an error that names the level that fits.
    Returns the modifier."""
    ob = _modifier_mesh(ob, "subdivide")
    render = levels if render is None else render
    for value in (levels, render):
        if not isinstance(value, int) or not 0 <= value <= 6:
            raise ValueError("subdivide: levels are 0 to 6, not {!r}".format(value))
    faces = max(1, _shown_without(ob, "SUBSURF")[0])
    top = max(levels, render)
    if faces * 4 ** top > FACES_MAX:
        fits = max(0, int(math.floor(math.log(FACES_MAX / faces, 4))))
        raise ValueError("subdivide: {:d} faces at level {:d} make {:d}, over {:d}: level {:d} "
                         "fits".format(faces, top, faces * 4 ** top, FACES_MAX, fits))
    if not simple:
        ob.data.shade_smooth()
    return modifier(ob, "SUBSURF", levels=levels, render_levels=render,
                    subdivision_type='SIMPLE' if simple else 'CATMULL_CLARK')


def decimate(ob, ratio=None, faces=None):
    """Fewer faces, the shape kept as far as it goes: a Decimate modifier (collapse). ratio: the
    share of the triangles kept (0.1: a tenth), or faces: about that many triangles. Returns the
    modifier; its face_count says how many faces it shows."""
    ob = _modifier_mesh(ob, "decimate")
    if (ratio is None) == (faces is None):
        raise ValueError("decimate: give ratio (0.1 keeps a tenth) or faces (about so many), "
                         "one of them")
    if faces is not None:
        if faces < 4:
            raise ValueError("decimate: faces is 4 or more, not {!r}".format(faces))
        ratio = min(1.0, faces / max(1, _shown_without(ob, "DECIMATE")[1]))
    if not 0 < ratio <= 1:
        raise ValueError("decimate: ratio is over 0 and up to 1, not {!r}".format(ratio))
    mod = modifier(ob, "DECIMATE", decimate_type='COLLAPSE', ratio=ratio)
    # Its face_count is set when the object is evaluated.
    bpy.context.evaluated_depsgraph_get()
    return mod


def remesh(ob, voxel=None, smooth=True):
    """One closed surface of even faces: a Remesh modifier (voxels). Joins overlapping parts into
    one shell, gives a shape faces to sculpt or decimate. voxel: the size of the faces in meters,
    None: 1/64 of the longest side. Past FACES_MAX: an error that names a voxel that fits.
    Returns the modifier."""
    ob = _modifier_mesh(ob, "remesh")
    scale = _world_scale(ob, "remesh")
    if voxel is None:
        voxel = max(ob.dimensions) / 64.0
    if voxel <= 0:
        raise ValueError("remesh: voxel is in meters, over 0, not {!r}".format(voxel))
    area = _shown_without(ob, "REMESH")[2] * scale * scale
    estimate = area / (voxel * voxel)
    if estimate > FACES_MAX:
        raise ValueError("remesh: voxel {:.3g} m makes about {:d} faces, over {:d}: voxel={:.3g} "
                         "fits".format(voxel, int(estimate), FACES_MAX,
                                       1.05 * math.sqrt(area / FACES_MAX)))
    return modifier(ob, "REMESH", mode='VOXEL', voxel_size=voxel / scale, adaptivity=0.0,
                    use_smooth_shade=smooth)
