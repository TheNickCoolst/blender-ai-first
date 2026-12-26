"""kit_90_build.py (kit part, loaded with the other kit_*.py parts).

build_scene: a scene from a YAML or JSON description.
"""

# -----------------------------------------------------------------------------
# build_scene(): a scene from a description, as `build FILE` reads it from YAML or JSON. Every part
# is a call of a helper above, in a fixed order; build returns those calls as code.
_BUILD_ORDER = ("frames", "fps", "render", "world", "hdri", "sky", "materials", "objects",
                "camera", "steps", "shots", "frame", "post", "bake", "accept")
# Helpers that make an object: an entry of objects names one with its first argument.
_BUILD_MAKERS = ("add", "text", "lathe", "tube", "curve", "extrude", "mesh", "load", "light",
                 "prop", "furniture", "vehicle", "building", "plant", "rock", "terrain",
                 "figure", "interior", "landscape", "town")
_BUILD_MATERIALS = ("pbr", "flat", "toon", "gradient")
# Parameters that never name an object, though their value is a string.
_BUILD_PLAIN = {"name", "mat", "path", "kind", "style", "preset", "body", "shape", "interp",
                "mode", "axis", "engine", "frames"}


def _build_helper(name):
    import inspect
    helper = globals().get(name)
    if name.startswith("_") or name.startswith("aif_") or not inspect.isfunction(helper) or \
            name == "build_scene":
        raise ValueError("no helper {:s}".format(name))
    return helper


def _build_variable(name):
    """A Python name for an object of that name that hides no helper: "Box 1" -> box_1."""
    text = re.sub(r"\W+", "_", name.lower()).strip("_") or "ob"
    if text[0].isdigit():
        text = "ob_" + text
    return text + "_ob" if text in globals() or text in {"bpy", "math", "random", "result"} \
        else text


class _Builder:
    def __init__(self):
        self.lines = []
        self.objects = {}      # name: (object, variable)

    def text(self, value):
        """value as code: built objects by their variable."""
        if isinstance(value, bpy.types.Object):
            for ob, variable in self.objects.values():
                if ob == value:
                    return variable
            return "bpy.data.objects[{!r}]".format(value.name)
        if isinstance(value, (list, tuple)):
            return "[" + ", ".join(self.text(v) for v in value) + "]"
        if isinstance(value, dict):
            return "{" + ", ".join("{!r}: {:s}".format(k, self.text(v))
                                   for k, v in value.items()) + "}"
        return repr(value)

    def objectify(self, value, param):
        """Names of built objects in the value become the objects, except where a name is meant."""
        if param in _BUILD_PLAIN:
            return value
        if isinstance(value, str) and value in self.objects:
            return self.objects[value][0]
        if isinstance(value, list):
            return [self.objectify(v, param) for v in value]
        return value

    def call(self, where, name, args=(), kwargs=None, keep=False):
        """Call the helper, write the line; keep: a new object gets a variable."""
        import inspect
        kwargs = dict(kwargs or {})
        helper = _build_helper(name)
        params = inspect.signature(helper).parameters
        args = [self.objectify(a, p) for a, p in zip(args, list(params))]
        kwargs = {k: self.objectify(v, k) for k, v in kwargs.items()}
        line = "{:s}({:s})".format(name, ", ".join([self.text(a) for a in args] + [
            "{:s}={:s}".format(k, self.text(v)) for k, v in kwargs.items()]))
        try:
            result = helper(*args, **kwargs)
        except Exception as exc:
            raise type(exc)("{:s}: {:s}: {}".format(where, line, exc)) from None
        if keep and isinstance(result, bpy.types.Object):
            variable = _build_variable(result.name)
            self.objects[result.name] = (result, variable)
            line = "{:s} = {:s}".format(variable, line)
        elif keep and isinstance(result, tuple) and result and all(
                isinstance(ob, bpy.types.Object) for ob in result):
            # figure(): (mesh, armature), each by its name; what follows goes to the first.
            names = [_build_variable(ob.name) for ob in result]
            for ob, variable in zip(result, names):
                self.objects[ob.name] = (ob, variable)
            line = "{:s} = {:s}".format(", ".join(names), line)
            self.lines.append(line)
            return result[0]
        self.lines.append(line)
        return result

    def entry(self, where, entry, choices):
        """(helper, its first argument, the rest) of {helper: value, key: value, ...}."""
        if not isinstance(entry, dict):
            raise ValueError("{:s}: give {{helper: value, ...}}, not {!r}".format(where, entry))
        found = [k for k in entry if k in choices]
        if len(found) != 1:
            import difflib
            close = [] if found else [hit for key in entry for hit in difflib.get_close_matches(
                str(key), choices, 1)]
            raise ValueError("{:s}: name one of {:s}, not {:s}".format(
                where, " ".join(choices), " and ".join(found) if found else
                "none" + (" ({:s}?)".format(close[0]) if close else "")))
        rest = {k: v for k, v in entry.items() if k != found[0]}
        return found[0], entry[found[0]], rest

    def make(self, where, entry):
        """An entry of objects: the object, then what comes after it (rigid:, key:, ...)."""
        import inspect
        maker, first, rest = self.entry(where, entry, _BUILD_MAKERS)
        params = inspect.signature(_build_helper(maker)).parameters
        spread = any(p.kind == p.VAR_KEYWORD for p in params.values())
        name = rest.pop("name", None)
        where = "{:s} ({:s})".format(where, name or maker)
        kwargs, after = {}, []
        for key, value in rest.items():
            if key in params:
                kwargs[key] = value
            elif _build_after(key):
                after.append((key, value))
            elif spread:
                kwargs[key] = value
            else:
                import difflib
                close = difflib.get_close_matches(key, list(params) + list(_BUILD_AFTER_NAMES),
                                                  3)
                raise ValueError("{:s}: no {:s} for {:s}(){:s}".format(
                    where, key, maker, ", close: " + ", ".join(close) if close else ""))
        empty = inspect.Parameter.empty
        if "name" in params and (name is not None or params["name"].default is empty):
            kwargs["name"] = name if name is not None else maker.capitalize()
        if "mat" in params and params["mat"].default is empty:
            kwargs.setdefault("mat", None)
        # The value of the maker key is its first argument that is not the name.
        kwargs[next(p for p in params if p != "name")] = first
        # Required arguments in their order, as one writes them; the rest by name.
        args = []
        for param in params.values():
            if param.default is not empty or param.name not in kwargs or \
                    param.kind not in (param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD):
                break
            args.append(kwargs.pop(param.name))
        lead = next(iter(params))
        if not args and lead != "name" and lead in kwargs:
            args.append(kwargs.pop(lead))  # prop('mug', ...), not prop(..., kind='mug')
        ob = self.call(where, maker, args, kwargs, keep=True)
        for key, value in after:
            values = value if isinstance(value, list) and value and all(
                isinstance(v, dict) for v in value) else [value]
            for one in values:
                if one is None or one is True:
                    self.call(where, key, [ob])
                elif isinstance(one, dict):
                    self.call(where, key, [ob], one)
                else:
                    self.call(where, key, [ob, one])
        return ob


_BUILD_AFTER_NAMES = ("rigid", "collider", "cloth", "key", "ink", "parent", "follow",
                      "place_on", "loop", "shake", "array", "mirror", "scatter", "ring", "aim")


def _build_after(key):
    return key in _BUILD_AFTER_NAMES


# The parts of a scene file that hold several entries, and how they look (clientlib.PLAN_SHAPES).
_BUILD_SHAPES = {
    "materials": (dict, "a mapping of names to materials, {Gold: {pbr: gold}}"),
    "objects": (list, "a list of objects, [{add: cube, name: Box}, ...]"),
    "steps": (list, "a list of steps, [{helper: value, ...}, ...]"),
    "shots": (list, "a list of shots, [{name: Wide, for: 2 s, ...}, ...]"),
    "accept": ((list, str), "a criterion or a list of them, [length 5 s, no E]"),
}


def build_scene(spec):
    """A scene from a description: a dict of frames fps render world hdri sky materials objects
    camera steps shots frame post bake accept, done in that order with the helpers. Returns the
    code it ran, one call a line."""
    if not isinstance(spec, dict):
        raise ValueError("a scene is a mapping of: " + " ".join(_BUILD_ORDER))
    unknown = [k for k in spec if k not in _BUILD_ORDER]
    if unknown:
        import difflib
        close = difflib.get_close_matches(unknown[0], _BUILD_ORDER, 1)
        raise ValueError("no part {:s} in a scene{:s}; there are: {:s}".format(
            unknown[0], " (" + close[0] + "?)" if close else "", " ".join(_BUILD_ORDER)))
    for part, (kinds, like) in _BUILD_SHAPES.items():
        if spec.get(part) is not None and not isinstance(spec[part], kinds):
            raise ValueError("{:s}: {:s}, not {!r}".format(part, like, spec[part]))
    b = _Builder()
    if "frames" in spec or "fps" in spec:
        b.call("frames", "clear", [spec.get("frames", 1)], {"fps": spec.get("fps", 24)})
    if "render" in spec:
        b.call("render", "render_setup", [], spec["render"])
    for part, helper in (("world", "world"), ("hdri", "hdri"), ("sky", "sky")):
        if part in spec:
            value = spec[part]
            b.call(part, helper, *(([], value) if isinstance(value, dict) else ([value], {})))
    for name, entry in (spec.get("materials") or {}).items():
        where = "materials {:s}".format(name)
        if isinstance(entry, str):
            entry = {"pbr": entry}
        kind, first, rest = b.entry(where, entry, _BUILD_MATERIALS)
        b.call(where, kind, [name] + (list(first) if kind == "toon" else [first]), rest)
    for number, entry in enumerate(spec.get("objects") or []):
        b.make("objects[{:d}]".format(number), entry)
    if "camera" in spec:
        b.call("camera", "camera", [], spec["camera"], keep=True)
    for number, entry in enumerate(spec.get("steps") or []):
        where = "steps[{:d}]".format(number)
        if not isinstance(entry, dict) or not entry:
            raise ValueError("{:s}: give {{helper: value, ...}}, the helper first".format(where))
        # The first key names the helper, its value is the first argument.
        helper = next(iter(entry))
        first = entry[helper]
        rest = {k: v for k, v in entry.items() if k != helper}
        args = [] if first is None or first is True else [first]
        b.call(where, helper, args, rest)
    if spec.get("shots"):
        if not isinstance(spec["shots"], list):
            raise ValueError("shots: a list of shots, [{name: Wide, for: 2 s, ...}, ...]")
        b.call("shots", "shot_list", [spec["shots"]])
    if "frame" in spec:
        value = spec["frame"]
        b.call("frame", "frame", *(([], value) if isinstance(value, dict) else
                                   ([value] if value is not True else [], {})))
    if "post" in spec:
        b.call("post", "post", [], spec["post"])
    if spec.get("bake"):
        b.call("bake", "bake")
    if spec.get("accept"):
        lines = spec["accept"]
        # One list: the helper's *lines would take only as many as it has parameters.
        b.call("accept", "accept", [[lines] if isinstance(lines, str) else list(lines)],
               {"clear": True})
    return "\n".join(b.lines)


# Used by the commands of client.py

def _num(value):
    """2 decimals at most, no trailing zeros: 2.50 -> 2.5, 1.00 -> 1, -0.00 -> 0."""
    text = "{:.2f}".format(value).rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _vec(values):
    return "(" + ", ".join(_num(v) for v in values) + ")"


def _type_name(item):
    """"Ink (Solidify)" for a modifier or constraint, just the name when it says the type."""
    kind = item.bl_rna.properties["type"].enum_items[item.type].name
    return item.name if kind.startswith(item.name.split(".")[0]) else "{:s} ({:s})".format(
        item.name, kind)


def _animated(owner, prefix=""):
    """["location 1-24", ...]: the animated paths and the frames of their first and last key."""
    spans = {}
    for curve in _fcurves(owner) if hasattr(owner, "animation_data") else ():
        start, end = curve.range()
        low, high = spans.get(curve.data_path, (start, end))
        spans[curve.data_path] = (min(low, start), max(high, end))
    return [prefix + path + " " + _num(low) + ("" if high == low else "-" + _num(high))
            for path, (low, high) in spans.items()]


def _kind(ob):
    if ob.type == 'LIGHT':
        return "{:s} light, energy {:s},".format(ob.data.type.lower(), _num(ob.data.energy))
    if ob.type == 'CAMERA':
        data = ob.data
        kind = "scene camera" if bpy.context.scene.camera == ob else "camera"
        if data.type == 'PERSP':
            return "{:s} {:s} mm".format(kind, _num(data.lens))
        return "{:s} {:s} {:s}".format(kind, data.type.lower(), _num(data.ortho_scale))
    return ob.type.lower()


def _lowest_z(ob):
    """The lowest z in the world of the object as it renders (with its modifiers): what stands
    on the ground has 0 there."""
    import numpy as np
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    matrix = np.array(shown.matrix_world)
    if shown.type == 'MESH' and len(shown.data.vertices):
        points = np.empty(len(shown.data.vertices) * 3, dtype=np.float64)
        shown.data.vertices.foreach_get("co", points)
        points = points.reshape(-1, 3)
    else:
        points = np.array([tuple(corner) for corner in shown.bound_box])
    return float((points @ matrix[2, :3] + matrix[2, 3]).min())


_AXES = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}


def _front_of(ob):
    """The world direction (unit Vector) the front of ob points to, from its "front" property
    ("-Y", "+X": an axis of the object); None without one or with a broken one."""
    text = str(ob.get("front", "")).strip().upper()
    if len(text) == 1:
        text = "+" + text
    if len(text) != 2 or text[0] not in "+-" or text[1] not in _AXES:
        return None
    axis = Vector(_AXES[text[1]]) * (1 if text[0] == "+" else -1)
    turned = ob.matrix_world.to_3x3().normalized() @ axis
    return turned.normalized() if turned.length > 1e-9 else None


def _compass(direction):
    """A direction as the nearest axis or two: "+x", "-y +x" (45 degrees between them)."""
    parts = sorted(((abs(c), "{:s}{:s}".format("+" if c > 0 else "-", "xyz"[i]))
                    for i, c in enumerate(direction) if abs(c) > 0.38), reverse=True)
    return " ".join(name for _size, name in parts) or "?"


def _ray_past(scene, depsgraph, origin, direction, reach, skip):
    """(object name, distance) of the first surface along the ray that is not one of the names
    in skip; None when nothing is nearer than reach."""
    start, gone = Vector(origin), 0.0
    for _ in range(16):
        hit, where, _normal, _index, other, _matrix = scene.ray_cast(
            depsgraph, start, direction, distance=reach - gone)
        if not hit:
            return None
        gone += (where - start).length
        if other is not None and other.original.name not in skip:
            return other.original.name, gone
        start = where + direction * 1e-4
        gone += 1e-4
        if gone >= reach:
            return None
    return None


def _family(ob):
    """Names of ob and everything under it (not its parent, a room's walls): what a ray of it
    passes through."""
    return {ob.name} | {child.name for child in _descendants(ob)}


def _facing(ob, depsgraph=None, reach=5.0):
    """(front direction, (name, meters) of what is right in front of it or None) of an object
    with a "front" property, from the middle of its box; None without one."""
    front = _front_of(ob)
    if front is None:
        return None
    depsgraph = depsgraph or bpy.context.evaluated_depsgraph_get()
    middle = ob.matrix_world @ (sum((Vector(c) for c in ob.bound_box), Vector()) / 8)
    return front, _ray_past(bpy.context.scene, depsgraph, middle, front, reach, _family(ob))


def _facts(ob):
    """One to three lines about the object, what has its default value is left out. Where it is
    is said in the world, also for a child."""
    head = "{:s}: {:s} at {:s}".format(ob.name, _kind(ob), _vec(ob.matrix_world.translation))
    if len(ob.rotation_mode) == 3:
        rotation = ob.rotation_euler
    else:
        rotation = ob.matrix_basis.to_quaternion().to_euler()
    # A tracking constraint replaces the rotation, its own value would only mislead.
    if any(abs(a) > 1e-5 for a in rotation) and _aim(ob) is None:
        head += " rot " + _vec(math.degrees(a) for a in rotation)
    if any(abs(s - 1) > 1e-5 for s in ob.scale):
        head += " scale " + _vec(ob.scale)
    if ob.type in _GEOMETRY_TYPES and any(ob.dimensions):
        head += " size " + _vec(ob.dimensions) + " bottom z " + _num(_lowest_z(ob))
    if ob.parent:
        head += ", parent " + ob.parent.name
    details = []
    if ob.type == 'MESH':
        faces = len(ob.data.polygons)
        details.append("{:d} verts, {:d} face{:s}".format(
            len(ob.data.vertices), faces, "" if faces == 1 else "s"))
    if ob.material_slots:
        details.append("materials " + ", ".join(
            slot.material.name if slot.material else "(empty)" for slot in ob.material_slots))
    elif ob.type in _GEOMETRY_TYPES:
        details.append("no material")
    if ob.modifiers:
        details.append("modifiers " + ", ".join(
            _type_name(m) + ("" if m.show_render else " off") for m in ob.modifiers))
    if ob.constraints:
        details.append("constraints " + ", ".join(
            _type_name(c) + (" -> " + c.target.name if getattr(c, "target", None) else "") +
            (" muted" if c.mute else "") for c in ob.constraints))
    shown = ob.name in bpy.context.view_layer.objects and not ob.hide_get()
    hidden = [where for where, hide in (("render", ob.hide_render),
                                        ("viewport", ob.hide_viewport or not shown)) if hide]
    if hidden:
        details.append("hidden in " + " and ".join(hidden))
    facing = _facing(ob)
    if facing is not None:
        front, seen = facing
        details.append("front toward {:s}{:s}".format(_compass(front), ", {:s} {:s} m ahead"
                                                      .format(seen[0], _num(seen[1]))
                                                      if seen else ""))
    lines = [head] + (["  " + "; ".join(details)] if details else [])
    paths = _animated(ob) + _animated(ob.data, "data.")
    if paths:
        lines.append("  animated " + ", ".join(paths[:6]) + (" ..." if len(paths) > 6 else ""))
    return lines


def aif_track(pattern, start=None, end=None, step=None, limit=24, csv=False):
    """Where objects are, frame by frame: world position, the lowest point of what renders
    (z), and the speed in units per second, for motion checked by numbers. csv: every frame
    (step 1 unless given), all objects, as comma separated rows. Returns [found, text]."""
    import fnmatch
    scene = bpy.context.scene
    obs = [ob for ob in scene.objects if fnmatch.fnmatchcase(ob.name, pattern)]
    if not obs:
        import difflib
        close = difflib.get_close_matches(pattern, [ob.name for ob in scene.objects], 3)
        return [False, "no object {:s}{:s}".format(
            pattern, ", close: " + ", ".join(close) if close else "")]
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    if step is None:
        step = 1 if csv else max(1, math.ceil((end - start + 1) / 12))
    if csv:
        limit = None
    frames = list(range(start, end + 1, step))
    if frames[-1] != end:
        frames.append(end)
    fps = scene.render.fps / scene.render.fps_base
    now = scene.frame_current
    lines = ["object,frame,x,y,z,bottom,speed"] if csv else []
    try:
        for ob in obs if csv else obs[:4]:
            if not csv:
                lines.append("{:s}: frame x y z bottom speed".format(ob.name))
            last = None
            for number in frames[:limit]:
                scene.frame_set(number)
                place = ob.matrix_world.translation.copy()
                bottom = _lowest_z(ob)
                speed = "" if last is None else _num(
                    (place - last[1]).length / ((number - last[0]) / fps))
                if csv:
                    lines.append("{:s},{:d},{:.6g},{:.6g},{:.6g},{:s},{:s}".format(
                        '"{:s}"'.format(ob.name.replace('"', '""')) if "," in ob.name or
                        '"' in ob.name else ob.name, number, place.x, place.y, place.z,
                        "" if bottom is None else "{:.6g}".format(bottom), "" if last is None
                        else "{:.6g}".format((place - last[1]).length /
                                             ((number - last[0]) / fps))))
                else:
                    lines.append("  {:d} {:s} {:s} {:s} {:s} {:s}".format(
                        number, _num(place.x), _num(place.y), _num(place.z),
                        "-" if bottom is None else _num(bottom), speed).rstrip())
                last = (number, place)
    finally:
        scene.frame_set(now)
    if len(obs) > 4 and not csv:
        lines.append("... and {:d} more objects".format(len(obs) - 4))
    return [True, "\n".join(lines) + ("\n" if csv else "")]


def aif_import(path, size=None, ground=True, at=(0, 0, 0), name=None, look=None):
    """The import command: load(), then one line on what came in; look: a picture of it alone."""
    root = load(path, size, ground, at, name)
    obs = [ob for ob in _asset_tree(root) if ob is not root]
    if look:
        _alone_picture(obs, look)
    return "{:s}: {:s}{:s}".format(root.name, _asset_facts(obs),
                                   ", on the ground" if ground else "")


def _asset_counts(obs, unit):
    """What an export must keep: mesh objects, points of the shape as rendered (places in the
    world, rounded to unit: formats split vertices at seams, glTF and FBX do, the shape stays),
    materials."""
    import numpy as np
    depsgraph = bpy.context.evaluated_depsgraph_get()
    meshes = [ob for ob in obs if ob.type == 'MESH']
    parts = [np.empty((0, 3), dtype=np.int64)]
    for ob in meshes:
        shown = ob.evaluated_get(depsgraph)
        mesh = shown.to_mesh()
        # In arrays: a vertex at a time in Python took 0.2 s for 130 000 points, twice an export.
        co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", co)
        matrix = np.array(shown.matrix_world, dtype=np.float64)
        world = co.reshape(-1, 3).astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
        parts.append(np.round(world / unit).astype(np.int64))
        shown.to_mesh_clear()
    points = np.unique(np.concatenate(parts), axis=0)
    materials = {slot.material.name.split(".")[0] for ob in meshes for slot in ob.material_slots
                 if slot.material}
    return len(meshes), len(points), len(materials)


# What a format keeps of (meshes, points, materials, bones, motion): STL and PLY write one mesh
# without materials, OBJ no motion, Alembic no materials and no bones (its motion is baked).
_KEEPS = {".stl": (False, True, False, False, False), ".ply": (False, True, False, False, False),
          ".obj": (True, True, True, False, False), ".abc": (True, True, False, False, True)}
_KEEP_WHAT = ("meshes", "points", "materials", "bones", "motion")

# export --for: the settings a game engine or a printer takes and the endings it reads.
_ENGINES = {
    "unity": ((".fbx",), {"apply_scale_options": 'FBX_SCALE_ALL', "bake_space_transform": True,
                          "use_armature_deform_only": True, "add_leaf_bones": False}),
    "unreal": ((".fbx",), {"mesh_smooth_type": 'FACE', "use_tspace": True,
                           "use_armature_deform_only": True, "add_leaf_bones": False}),
    "godot": ((".glb", ".gltf"), {"export_yup": True}),
    "print": ((".stl", ".obj", ".ply"), {}),
}


def _asset_moves(obs):
    """True when something of the objects moves: an action on one of them, on what they hang
    from or on the armature that bends them."""
    seen = set(obs)
    for ob in obs:
        parent = ob.parent
        while parent is not None:
            seen.add(parent)
            parent = parent.parent
        seen.update(mod.object for mod in getattr(ob, "modifiers", ())
                    if mod.type == 'ARMATURE' and mod.object is not None)
    for ob in seen:
        for data in (ob, getattr(ob, "data", None),
                     getattr(getattr(ob, "data", None), "shape_keys", None)):
            anim = getattr(data, "animation_data", None)
            if anim is not None and (anim.action is not None or anim.drivers or
                                     len(anim.nla_tracks)):
                return True
    return False


def _asset_shape(obs, limit=4000):
    """The world places of the points of the meshes as they render now, at most limit of them
    (every nth): a numpy array."""
    import numpy as np
    depsgraph = bpy.context.evaluated_depsgraph_get()
    rows = []
    for ob in obs:
        if ob.type != 'MESH' or ob.hide_render:
            continue
        shown = ob.evaluated_get(depsgraph)
        mesh = shown.to_mesh()
        points = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", points)
        matrix = np.array(shown.matrix_world)
        points = points.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        rows.append(points)
        shown.to_mesh_clear()
    if not rows:
        return np.zeros((0, 3))
    points = np.concatenate(rows)
    return points[::max(1, len(points) // limit)]


def _asset_gap(one, two):
    """The largest distance from a point of either cloud to the nearest of the other."""
    from mathutils import kdtree
    if not len(one) or not len(two):
        return float("inf") if len(one) or len(two) else 0.0
    worst = 0.0
    for here, there in ((one, two), (two, one)):
        tree = kdtree.KDTree(len(there))
        for index, point in enumerate(there):
            tree.insert(point, index)
        tree.balance()
        worst = max(worst, max(tree.find(point)[2] for point in here))
    return worst


def _asset_bones(obs):
    """Bones of the armatures among the objects; the end bones FBX adds left out."""
    return sum(len([b for b in ob.data.bones if not b.name.endswith("_end")])
               for ob in obs if ob.type == 'ARMATURE')


def _asset_takes(came, actions, played):
    """FBX writes every action that fits an armature as a take, its reader gives each object
    the first one: the one it played when written instead, by its name (Object|Action)."""
    ends = {"|{:s}|{:s}".format(name, action) for name, action in played.items()}
    for ob in came:
        anim = ob.animation_data
        if anim is None or anim.action is None or anim.action.name[len(ob.name):] in ends:
            continue
        for action in actions:
            if action.name.startswith(ob.name + "|") and action.name[len(ob.name):] in ends:
                anim.action = action
                if getattr(anim, "action_slot", True) is None and len(action.slots):
                    anim.action_slot = action.slots[0]
                break


def aif_export(path, pattern=None, modifiers=True, look=None, engine=None):
    """The export command: the objects (all, or those whose names match the pattern) into a
    file by its ending, then read back into the file and compared: meshes, points, materials,
    bones, and the shape where every point is, at the first, middle and last frame when
    something moves; what was read removed again. look: a picture of what was read back,
    alone. engine: unity unreal godot print, the settings they take and what to fix first.
    Returns one line, or more with engine."""
    import fnmatch
    _export_ending(path)
    _engine_ok(engine, path)
    scene = bpy.context.scene
    obs = [ob for ob in scene.objects if ob.type in _EXPORTED
           and (pattern is None or fnmatch.fnmatchcase(ob.name, pattern))]
    if pattern is not None:
        # The objects named and what hangs below them.
        obs = list({o for ob in obs for o in [ob] + list(ob.children_recursive)})
    if not any(ob.type == 'MESH' for ob in obs):
        raise ValueError("nothing to export{:s}: no mesh".format(
            "" if pattern is None else " matches " + pattern))
    return _export_checked(path, obs, modifiers, look, engine)


# The kinds of objects an export takes along.
_EXPORTED = {'MESH', 'CURVE', 'FONT', 'SURFACE', 'META', 'EMPTY', 'ARMATURE', 'LIGHT', 'CAMERA'}
# The kinds of data an importer brings in besides objects: removed with what was read.
_IMPORTED_DATA = ("meshes", "materials", "images", "cameras", "lights", "actions", "armatures",
                  "curves", "node_groups", "textures", "collections", "cache_files", "fonts")


def _export_ending(path):
    ending = os.path.splitext(path)[1].lower()
    if ending not in _EXPORT:
        raise ValueError("can not export {!r}: {:s}".format(ending, " ".join(sorted(_EXPORT))))
    return ending


def _data_now():
    """What bpy.data holds of the kinds an import brings: to remove what one brought later."""
    return set(bpy.data.objects), {kind: set(getattr(bpy.data, kind)) for kind in _IMPORTED_DATA
                                   if hasattr(bpy.data, kind)}


def _data_back(before):
    """Remove the objects that came after _data_now(), and the data they left unused."""
    objects, datas = before
    came = [ob for ob in bpy.data.objects if ob not in objects]
    if came:
        bpy.data.batch_remove(came)
    # Twice: a mesh frees its materials, a material its images.
    for _round in range(3):
        for kind, known in datas.items():
            extra = [d for d in getattr(bpy.data, kind) if d not in known and d.users == 0]
            if extra:
                bpy.data.batch_remove(extra)


def _read_in(path):
    """The objects of a model file (by its ending, or a .blend's), into the scene as they are:
    no empty above them, not moved or scaled. Returns them."""
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise FileNotFoundError("no file {:s}".format(path))
    ending = os.path.splitext(full)[1].lower()
    if ending != ".blend" and ending not in _IMPORT:
        raise ValueError("can not import {!r}: {:s} .blend".format(
            ending, " ".join(sorted(_IMPORT))))
    _object_mode()
    before = set(bpy.data.objects)
    if ending == ".blend":
        with bpy.data.libraries.load(full, link=False) as (source, into):
            into.objects = list(source.objects)
        for ob in into.objects:
            if ob is not None and ob.name not in bpy.context.collection.objects:
                bpy.context.collection.objects.link(ob)
    else:
        import io
        operator, settings = _IMPORT[ending]
        with contextlib.redirect_stdout(io.StringIO()):
            _asset_op(operator)(filepath=full, **settings)
    return [ob for ob in bpy.data.objects if ob not in before]


def _engine_ok(engine, path):
    """Raises when a game engine or printer (--for) is unknown or does not read the file."""
    if engine is None:
        return
    ending = os.path.splitext(path)[1].lower()
    if engine not in _ENGINES:
        raise ValueError("--for is one of {:s}, not {!r}".format(" ".join(_ENGINES), engine))
    if ending not in _ENGINES[engine][0]:
        raise ValueError("{:s} reads {:s}, not {:s}".format(
            engine, " ".join(_ENGINES[engine][0]), ending))


def _export_checked(path, obs, modifiers=True, look=None, engine=None):
    """obs into a file by its ending, read back and compared, what was read removed again;
    look: a picture of what was read back; engine: as aif_export. Returns one line, or more
    with engine."""
    ending = _export_ending(path)
    scene = bpy.context.scene
    operator, settings = _EXPORT[ending]
    settings = dict(settings)
    moves = _asset_moves(obs)
    if operator == "wm.usd_export" and moves:
        settings["export_animation"] = True
    if engine is not None:
        settings.update(_ENGINES[engine][1])
    if not modifiers:
        for key in ("apply_modifiers", "use_mesh_modifiers", "export_apply"):
            if key in settings:
                settings[key] = False
    advice = _engine_advice(engine, obs) if engine is not None else []
    low, high = _asset_box(obs)
    size = (high - low).length
    unit = max(1e-6, size * 1e-4)
    now = scene.frame_current
    frames = sorted({scene.frame_start, (scene.frame_start + scene.frame_end) // 2,
                     scene.frame_end}) if moves else [now]
    if moves and operator == "wm.alembic_export":
        # Its motion is baked frame by frame: over the scene's range.
        settings.update(start=scene.frame_start, end=scene.frame_end)
    sent = _asset_counts(obs, unit) + (_asset_bones(obs),)
    played = {ob.name: ob.animation_data.action.name for ob in obs
              if ob.animation_data and ob.animation_data.action}
    shapes = {}
    for frame in sorted(set(frames) | {now}):
        scene.frame_set(frame)
        shapes[frame] = _asset_shape(obs)
    # Absolute: the USD and Alembic readers of Windows take a relative path from the drive's
    # root (C:\out\table.usdc), not from the working directory.
    full = os.path.abspath(path)
    try:
        scene.frame_set(now)
        with ctx(obs):
            _asset_op(operator)(filepath=full, **settings)
        # Read back: what came in is compared and removed, with its data. Readers set the
        # scene's frames and rate to the file's: they are put back.
        keep = (scene.frame_start, scene.frame_end, scene.render.fps, scene.render.fps_base)
        before = set(bpy.data.objects)
        datas = {kind: set(getattr(bpy.data, kind)) for kind in (
            "meshes", "materials", "images", "cameras", "lights", "actions", "armatures",
            "node_groups", "collections")}
        _object_mode()
        _asset_op(_IMPORT[ending][0])(filepath=full, **_IMPORT[ending][1])
        (scene.frame_start, scene.frame_end, scene.render.fps, scene.render.fps_base) = keep
        came = [ob for ob in bpy.data.objects if ob not in before]
        actions = [a for a in bpy.data.actions if a not in datas["actions"]]
        _asset_takes(came, actions, played)
        # Actions that went along and play nowhere: old ones a step run again left.
        takes = len(actions) - len(played) if ending == ".fbx" and played else 0
        back = _asset_counts(came, unit) + (_asset_bones(came),)
        gaps = {}
        for frame in shapes:
            scene.frame_set(frame)
            gaps[frame] = _asset_gap(shapes[frame], _asset_shape(came))
        if look:
            _alone_picture(came, look)
        bpy.data.batch_remove(came)
        for kind, known in datas.items():
            # Readers give actions a fake user: that one does not keep them.
            extra = [d for d in getattr(bpy.data, kind) if d not in known and
                     d.users == int(getattr(d, "use_fake_user", False))]
            if extra:
                bpy.data.batch_remove(extra)
    finally:
        scene.frame_set(now)
    keeps = _KEEPS.get(ending, (True, True, True, True, True))
    facts = "{:s}: {:d} meshes, {:d} points, {:d} materials".format(path, *sent[:3])
    if sent[3]:
        facts += ", {:d} bones".format(sent[3])
    if moves:
        facts += ", moves"
    lost = [what for what, kept in zip(_KEEP_WHAT, keeps) if not kept and (
        what not in ("bones", "motion") or (what == "bones" and sent[3]) or
        (what == "motion" and moves))]
    counted = all(a == b for a, b, kept in zip(sent, back, keeps) if kept)
    # The shape: off by a thousandth of the size is the same. A format without the motion is
    # compared at the frame it was written at.
    checked = frames if keeps[4] else [now]
    off, worst = max((gaps[frame], frame) for frame in checked)
    same = off <= max(1e-5, 1e-3 * size)
    if counted and same:
        line = facts + "; read back the same" + (
            ", the shape too at frames " + ", ".join(str(f) for f in checked)
            if moves and keeps[4] else "") + (
            " ({:s} keeps no {:s})".format(ending[1:], " or ".join(
                "objects apart" if what == "meshes" else what for what in lost))
            if lost else "")
    else:
        parts = []
        if not counted:
            parts.append("read back {:d} meshes, {:d} points, {:d} materials, {:d} "
                         "bones".format(*back))
        if not same:
            parts.append("the shape is off by {:s} at frame {:d} ({:.0f} % of its size){:s}"
                         .format(_num(off), worst, 100 * off / max(size, 1e-9),
                                 ": the motion did not come back as it was"
                                 if moves and keeps[4] else ""))
        line = facts + "; " + "; ".join(parts) + ": check it"
    if takes > 0:
        line += "; {:d} more actions went along as takes (unused ones: " \
            "bpy.data.orphans_purge())".format(takes)
    if engine is None:
        return line
    return "\n".join([line] + (advice or ["for {:s}: nothing to fix".format(engine)]))


def _engine_advice(engine, obs):
    """What to fix before the objects go to a game engine or a printer: one line each."""
    lines = []
    meshes = [ob for ob in obs if ob.type == 'MESH']
    if engine == "print":
        for ob in meshes[:6]:
            lines += ["{:s}: {:s}".format(ob.name, line) for line in printable(ob).splitlines()
                      if line.startswith(("E ", "W "))]
        return lines
    scaled = [ob.name for ob in obs if ob.type in ('MESH', 'ARMATURE') and
              any(abs(s - 1.0) > 1e-4 for s in ob.scale)]
    if scaled:
        lines.append("W scale: {:s} not at scale 1: the engine's physics and colliders see "
                     "another size; apply it: op(\"object.transform_apply\", ob, scale=True)"
                     .format(_names_short(scaled)))
    textured = [ob.name for ob in meshes if not ob.data.uv_layers and any(
        slot.material and slot.material.node_tree and any(
            node.type == 'TEX_IMAGE' for node in slot.material.node_tree.nodes)
        for slot in ob.material_slots)]
    if textured:
        lines.append("E no-uv: {:s} have an image texture and no UV map: uv(ob)".format(
            _names_short(textured)))
    odd = sorted({image.name for ob in meshes for slot in ob.material_slots if slot.material
                  and slot.material.node_tree for node in slot.material.node_tree.nodes
                  if node.type == 'TEX_IMAGE' and node.image is not None
                  for image in [node.image] if image.size[0] and any(
                      side & (side - 1) for side in image.size)})
    if odd and engine in ("unity", "unreal"):
        lines.append("W texture-size: {:s} not a power of 2 a side (512, 1024, 2048): no mip "
                     "maps, blurry or shimmering far away".format(_names_short(odd)))
    heavy = [(ob.name, len(ob.data.loop_triangles) if ob.data.loop_triangles else sum(
        len(p.vertices) - 2 for p in ob.data.polygons)) for ob in meshes]
    heavy = [(name, count) for name, count in heavy if count > 100000]
    if heavy:
        lines.append("W triangles: {:s}: heavy for a game, a LOD or decimate".format(
            ", ".join("{:s} {:.0f}k".format(name, count / 1000) for name, count in heavy[:4])))
    most = 0
    for ob in meshes:
        if any(mod.type == 'ARMATURE' for mod in ob.modifiers):
            most = max([most] + [sum(1 for g in v.groups if g.weight > 1e-4)
                                 for v in ob.data.vertices])
    if most > 4 and engine in ("unity", "godot"):
        lines.append("W bone-weights: a point follows up to {:d} bones; {:s} takes 4 by "
                     "default, the rest is dropped".format(most, engine.title()))
    return lines


def _names_short(names):
    """Names for a line: four, then how many more."""
    names = list(names)
    return ", ".join(names[:4]) + (" +{:d} more".format(len(names) - 4) if len(names) > 4 else "")


def aif_convert(source, path, modifiers=True, look=None, engine=None):
    """export --from: a model file into another format, the scene as it was before. The file
    is read in, written as path, read back and compared, and all of it removed. One line, or
    more with engine (as aif_export)."""
    if os.path.abspath(source) == os.path.abspath(path):
        raise ValueError("--from and the file are the same: {:s}".format(path))
    _export_ending(path)
    _engine_ok(engine, path)
    before = _data_now()
    try:
        obs = [ob for ob in _read_in(source) if ob.type in _EXPORTED]
        if not any(ob.type == 'MESH' for ob in obs):
            raise ValueError("{:s} has no mesh to export".format(source))
        line = _export_checked(path, obs, modifiers, look, engine)
    finally:
        _data_back(before)
    return line.replace(path + ":", "{:s} from {:s}:".format(path, source), 1)


def _missing_images(images):
    """Names of the files of images that are neither packed nor there."""
    gone = []
    for image in images:
        if image.source != 'FILE' or image.packed_file is not None:
            continue
        where = bpy.path.abspath(image.filepath) if image.filepath else ""
        if not where or not os.path.isfile(where):
            gone.append(os.path.basename(image.filepath) or image.name)
    return sorted(set(gone))


def aif_probe(path, look=None):
    """import --probe: what a model file holds, without keeping it: objects by kind, faces,
    materials, textures (and those missing), size, animation, bones, and a hint where the size
    looks like centimeters or millimeters. look: a picture of it alone. Lines."""
    before = _data_now()
    try:
        obs = _read_in(path)
        if not obs:
            raise RuntimeError("{:s} holds no objects".format(path))
        kinds = {}
        for ob in obs:
            kinds[ob.type.lower()] = kinds.get(ob.type.lower(), 0) + 1
        lines = ["{:s}: {:s}".format(path, _asset_facts(obs)) + " ({:s})".format(", ".join(
            "{:d} {:s}".format(n, kind) for kind, n in sorted(kinds.items(), key=lambda k: -k[1])))]
        new_images = [i for i in bpy.data.images if i not in before[1].get("images", ())]
        if new_images:
            gone = _missing_images(new_images)
            lines.append("textures: {:d}{:s}".format(len(new_images), "; missing: " + ", ".join(
                gone[:5]) + (" and {:d} more".format(len(gone) - 5) if len(gone) > 5 else "")
                if gone else ""))
        actions = [a for a in bpy.data.actions if a not in before[1].get("actions", ())]
        if actions:
            first = min(a.frame_range[0] for a in actions)
            last = max(a.frame_range[1] for a in actions)
            lines.append("animation: {:d} actions, frames {:d}-{:d} ({:s})".format(
                len(actions), int(first), int(last), ", ".join(
                    re.sub(r"\.\d{3}$", "", a.name) for a in actions[:4]) +
                (" ..." if len(actions) > 4 else "")))
        for ob in obs:
            if ob.type == 'ARMATURE':
                lines.append("armature {:s}: {:d} bones".format(ob.name, len(ob.data.bones)))
        # Without the .001 that a name in the scene gave them: as the file names them.
        names = [re.sub(r"\.\d{3}$", "", ob.name) for ob in obs if ob.parent not in obs]
        lines.append("top: " + ", ".join(names[:6]) + (
            " and {:d} more".format(len(names) - 6) if len(names) > 6 else ""))
        low, high = _asset_box(obs)
        side = max(high - low)
        if side > 50:
            lines.append("{:s} m across: made in {:s}? import --size S sets the size".format(
                _num(side), "millimeters" if side > 500 else "centimeters"))
        elif 0 < side < 0.05:
            lines.append("{:s} m across: tiny; import --size S sets the size".format(_num(side)))
        if look:
            _alone_picture(obs, look)
            lines.append("picture: {:s}".format(look))
    finally:
        _data_back(before)
    lines.append("the scene is as it was")
    return "\n".join(lines)


def _alone_picture(obs, path, width=320):
    """A small picture of these objects alone, from the front left and a bit above, in a light
    of its own: every other object, the scene's camera, world and render settings are as they
    were afterwards. Cycles on the CPU, few samples: the same on every machine, GPU or none."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    shown = [ob for ob in obs if _has_surface(ob)]
    if not shown:
        raise ValueError("nothing with a surface to show")
    low, high = _asset_box(shown)
    middle = (low + high) / 2
    reach = max(0.01, (high - low).length)
    cam_data = bpy.data.cameras.new("AIF alone")
    cam = bpy.data.objects.new("AIF alone", cam_data)
    sun_data = bpy.data.lights.new("AIF alone", 'SUN')
    sun_data.energy = 3.0
    sun = bpy.data.objects.new("AIF alone sun", sun_data)
    world = bpy.data.worlds.new("AIF alone")
    for ob in (cam, sun):
        scene.collection.objects.link(ob)
    try:
        cam.location = middle + Vector((1.0, -1.4, 0.8)).normalized() * reach * 2
        cam.rotation_euler = (middle - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sun.rotation_euler = (math.radians(40), math.radians(15), math.radians(30))
        tree = _nodes(world)
        if tree is not None and "Background" in tree.nodes:
            tree.nodes["Background"].inputs[0].default_value = (0.45, 0.47, 0.5, 1.0)
            tree.nodes["Background"].inputs[1].default_value = 1.0
        else:
            world.color = (0.45, 0.47, 0.5)
        keep = set(shown) | {cam, sun}
        changes = [(ob, "hide_render", True) for ob in scene.objects
                   if ob not in keep and not ob.hide_render]
        changes += [(scene, "camera", cam), (scene, "world", world),
                    (render, "engine", 'CYCLES'), (render, "resolution_x", width),
                    (render, "resolution_y", width), (render, "resolution_percentage", 100),
                    (render, "film_transparent", False), (render, "use_border", False),
                    (render, "filepath", render.filepath),
                    (scene.cycles, "device", 'CPU'), (scene.cycles, "samples", 16),
                    (scene.cycles, "use_denoising", False),
                    (scene.view_settings, "view_transform", 'Standard'),
                    (scene.view_settings, "look", 'None'),
                    (scene.view_settings, "exposure", 0.0), (scene.view_settings, "gamma", 1.0)]
        with tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "alone.png")
            with _changed(changes), _png(render.image_settings):
                bpy.context.view_layer.update()
                frame(shown, cam, margin=0.08)
                render.filepath = png
                bpy.ops.render.render(write_still=True)
            return aif_save_image(aif_pixels(png)[:, :, :3], path)
    finally:
        bpy.data.objects.remove(cam)
        bpy.data.objects.remove(sun)
        bpy.data.cameras.remove(cam_data)
        bpy.data.lights.remove(sun_data)
        bpy.data.worlds.remove(world)


def aif_deliver(path):
    """Pack the files the scene uses into the .blend, make the paths relative, save it: one
    file that opens anywhere. Returns one line with what it holds."""
    import bpy as _bpy
    with contextlib.suppress(RuntimeError):
        _bpy.ops.file.pack_all()
    _bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path), relative_remap=True)
    with contextlib.suppress(RuntimeError):
        _bpy.ops.file.make_paths_relative()
        _bpy.ops.wm.save_mainfile()
    packed = sum(1 for data in list(_bpy.data.images) + list(_bpy.data.fonts) +
                 list(_bpy.data.sounds) if getattr(data, "packed_file", None))
    return "{:s}: {:d} objects, {:d} files packed, {:.1f} MB".format(
        path, len(_bpy.data.objects), packed, os.path.getsize(path) / 1e6)


def _srgb_code(code):
    """The linear value whose sRGB byte is `code`: an object color that comes out of a Standard
    view as exactly that byte."""
    c = code / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _object_labels(scene, obs, width, frame=None):
    """Which object each pixel of the camera's picture shows, by a flat render with one color per
    object, `width` pixels across: an array of indexes into obs, -1 for the background (rows from
    the top). At most 215 objects tell apart."""
    import tempfile
    import numpy as np
    obs = obs[:215]
    codes = {}
    changes = [(ob, "color", None) for ob in obs]
    for index, ob in enumerate(obs):
        code = (40 + (index % 6) * 40, 40 + (index // 6 % 6) * 40, 40 + (index // 36) * 40)
        codes[code] = index
        changes[index] = (ob, "color", tuple(_srgb_code(c) for c in code) + (1.0,))
    render = scene.render
    shading = scene.display.shading
    changes += [(render, "engine", 'BLENDER_WORKBENCH'), (shading, "light", 'FLAT'),
                (shading, "color_type", 'OBJECT'), (shading, "show_shadows", False),
                (shading, "show_cavity", False), (shading, "show_object_outline", False),
                (shading, "show_specular_highlight", False), (shading, "show_xray", False),
                (render, "film_transparent", True), (scene.display, "render_aa", 'OFF'),
                (scene.view_settings, "view_transform", 'Standard'),
                (scene.view_settings, "look", 'None'), (scene.view_settings, "exposure", 0.0),
                (scene.view_settings, "gamma", 1.0),
                (render, "resolution_percentage",
                 max(1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory, _png(render.image_settings):
        path = os.path.join(directory, "visible.png")
        changes.append((render, "filepath", path))
        now = scene.frame_current
        with _changed(changes):
            image = render.image_settings
            mode = image.color_mode
            image.color_mode = 'RGBA'
            try:
                scene.frame_set(now if frame is None else frame)
                _render_still()
            finally:
                image.color_mode = mode
                scene.frame_set(now)
        pixels = aif_pixels(path)
    labels = np.full(pixels.shape[:2], -1, dtype=int)
    alpha = pixels[:, :, 3] > 0.5
    rgb = np.round(pixels[:, :, :3][alpha] * 255).astype(int)
    keys = np.array(list(codes), dtype=int)
    if len(rgb):
        nearest = np.abs(rgb[:, None, :] - keys[None, :, :]).sum(axis=2).argmin(axis=1)
        labels[alpha] = np.array([codes[tuple(k)] for k in keys])[nearest]
    return labels


def aif_visible(frame=None, width=160):
    """How much of the picture each object covers, by a flat render with one color per object:
    numbers instead of a picture. Objects in front of the camera that cover nothing are hidden
    behind others. Returns one line."""
    import numpy as np
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    obs = [ob for ob in scene.objects if _has_surface(ob) and not ob.hide_render][:215]
    if not obs:
        return "no objects"
    labels = _object_labels(scene, obs, width, frame)
    total = labels.size
    counts = {}
    for index, count in zip(*np.unique(labels[labels >= 0], return_counts=True)):
        counts[obs[index].name] = int(count)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    camera = scene.camera.evaluated_get(depsgraph)
    hidden = sorted(ob.name for ob in obs if ob.name not in counts and
                    _aif_in_view(scene, camera, ob.evaluated_get(depsgraph)))
    parts = ["{:s} {:s}%".format(name, _num(100.0 * count / total))
             for name, count in sorted(counts.items(), key=lambda item: -item[1])[:8]]
    if len(counts) > 8:
        parts.append("{:d} more".format(len(counts) - 8))
    line = ", ".join(parts) or "nothing"
    line += "; background {:s}%".format(_num(100.0 * int((labels < 0).sum()) / total))
    if hidden:
        line += "; in view but hidden behind others: " + ", ".join(hidden[:6])
    return line


def aif_why(name, frame=None):
    """inspect NAME --why: why the object is or is not seen in the camera's picture, the
    reasons that hold, most likely first: missing, hidden, no surface, no camera, behind it,
    outside the frame, past the clip distances, behind another object (which), tiny, dark or
    see-through. Returns lines."""
    from bpy_extras.object_utils import world_to_camera_view
    scene = bpy.context.scene
    ob = bpy.data.objects.get(name)
    if ob is None:
        import difflib
        near = difflib.get_close_matches(name, bpy.data.objects.keys(), n=3)
        return ["no object {:s}{:s}".format(name, "; like it: " + ", ".join(near)
                                            if near else "")]
    now = scene.frame_current
    if frame is not None and int(frame) != now:
        scene.frame_set(int(frame))
    try:
        return _why(scene, ob, world_to_camera_view)
    finally:
        if scene.frame_current != now:
            scene.frame_set(now)


def _why(scene, ob, to_view):
    reasons = []
    if ob.name not in scene.objects:
        return ["{:s} is not in the scene {:s}: link it, scene.collection.objects.link(ob)"
                .format(ob.name, scene.name)]
    if ob.hide_render:
        reasons.append("hidden from renders: hide_render is on")
    layer = bpy.context.view_layer

    def excluded(layer_collection):
        found = []
        for child in layer_collection.children:
            if ob.name in child.collection.all_objects:
                if child.exclude or child.collection.hide_render:
                    found.append(child.collection.name)
                found += excluded(child)
        return found
    gone = excluded(layer.layer_collection)
    if gone and ob.name not in scene.collection.objects:
        reasons.append("its collection is off for renders: {:s} (exclude or hide_render)"
                       .format(", ".join(gone)))
    surface = ob.type in _GEOMETRY_TYPES and not _volume_only(ob) and (
        ob.type != 'MESH' or len(ob.data.polygons) > 0)
    if not surface:
        kind = ob.type.lower().replace("_", " ")
        what = "a mesh without faces" if ob.type == 'MESH' else \
            ("an " if kind[0] in "aeiou" else "a ") + kind
        return ["{:s} is never seen: {:s} has no surface to render".format(ob.name, what)]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = ob.evaluated_get(depsgraph)
    if surface:
        size = max(shown.dimensions) if shown.dimensions else 0.0
        if size < 1e-6:
            reasons.append("it has no size: dimensions {:s}".format(
                ",".join(_num(v) for v in shown.dimensions)))
    camera = scene.camera
    if camera is None:
        return ["{:s}: no camera, nothing is seen: camera(...)".format(ob.name)] + \
            ["- " + r for r in reasons]
    cam = camera.evaluated_get(depsgraph)
    corners = [shown.matrix_world @ Vector(c) for c in shown.bound_box]
    views = [to_view(scene, cam, c) for c in corners]
    data = camera.data
    if all(v.z <= 0 for v in views):
        reasons.append("behind the camera")
    elif all(v.z > data.clip_end for v in views):
        reasons.append("past the camera's clip_end ({:s} m): camera.data.clip_end larger"
                       .format(_num(data.clip_end)))
    elif all(0 < v.z < data.clip_start for v in views):
        reasons.append("nearer than the camera's clip_start ({:s} m)".format(
            _num(data.clip_start)))
    else:
        ahead = [v for v in views if v.z > 0]
        xs, ys = [v.x for v in ahead], [v.y for v in ahead]
        if max(xs) < 0 or min(xs) > 1 or max(ys) < 0 or min(ys) > 1:
            side = "left" if max(xs) < 0 else "right" if min(xs) > 1 else \
                "below" if max(ys) < 0 else "above"
            reasons.append("outside the picture, {:s} of it: frame() or aim the camera".format(
                side))
    cover = None
    if not reasons:
        # Its own share of the picture, the others in front of it as they are.
        line = aif_visible()
        found = re.search(r"(?:^|, )" + re.escape(ob.name) + r" ([\d.]+)%", line)
        cover = float(found.group(1)) if found else 0.0
        if cover == 0.0:
            # What is in the way: the first surface from the camera to its middle.
            middle = sum(corners, Vector()) / 8.0
            start = cam.matrix_world.translation
            hit = scene.ray_cast(depsgraph, start, (middle - start).normalized(),
                                 distance=(middle - start).length)
            blocker = hit[4].name if hit[0] and hit[4] is not None and \
                hit[4].original.name != ob.name else None
            if blocker:
                reasons.append("in view but behind {:s}".format(blocker))
            else:
                # Nothing in the way of its middle: too small for a pixel of the count, or
                # covered around the middle only.
                reasons.append("tiny or covered: no pixel of a 160 wide picture; nearer, a "
                               "longer lens or frame(); visible says what covers what")
        elif cover < 0.05:
            reasons.append("tiny: {:s}% of the picture; nearer, a longer lens or frame()"
                           .format(_num(cover)))
    if not reasons:
        mats = [slot.material for slot in ob.material_slots if slot.material]
        for mat in mats:
            color = list(getattr(mat, "diffuse_color", (1, 1, 1, 1)))
            if color[3] < 0.05:
                reasons.append("material {:s} is see-through (alpha {:s})".format(
                    mat.name, _num(color[3])))
        lights = [o for o in scene.objects if o.type == 'LIGHT' and not o.hide_render]
        world = scene.world
        strength = 0.0
        if world is not None and world.node_tree is not None:
            back = next((n for n in world.node_tree.nodes if n.type == 'BACKGROUND'), None)
            if back is not None:
                strength = back.inputs["Strength"].default_value * max(
                    back.inputs["Color"].default_value[:3])
        emits = any(n.type == 'EMISSION' or (n.type == 'BSDF_PRINCIPLED' and max(
            n.inputs["Emission Color"].default_value[:3]) *
            n.inputs["Emission Strength"].default_value > 0)
            for mat in mats if mat.node_tree for n in mat.node_tree.nodes
            if n.type in ('EMISSION', 'BSDF_PRINCIPLED'))
        if not lights and strength < 0.01 and not emits and scene.render.engine != \
                'BLENDER_WORKBENCH':
            reasons.append("nothing lights it: no light, a black world; light(...) or world()")
    if not reasons:
        return ["{:s} is seen: {:s}% of the picture".format(ob.name, _num(cover))]
    return ["{:s} is not seen as it should be:".format(ob.name)] + ["- " + r for r in reasons]


def _reference_mask(path, wide, tall):
    """The outline in a reference picture, as a wide x tall mask: where it is not see-through,
    else where it differs from the color of its border (a plain background)."""
    import numpy as np
    px = aif_pixels(os.path.abspath(path))
    alpha = px[:, :, 3]
    if float(alpha.min()) < 0.5 < float(alpha.max()):
        mask = alpha > 0.5
    else:
        rgb = px[:, :, :3]
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        mask = np.abs(rgb - np.median(border, axis=0)).max(axis=2) > 0.12
    rows = (np.arange(tall) * mask.shape[0] / tall).astype(int)
    cols = (np.arange(wide) * mask.shape[1] / wide).astype(int)
    return mask[rows][:, cols]


def _silhouette(scene, obs, wide):
    """Where the objects cover the camera's picture, wide pixels across: a flat Workbench
    render, a mask (rows from the top)."""
    import tempfile
    render = scene.render
    shading = scene.display.shading
    keep = set(obs)
    changes = [(ob, "hide_render", True) for ob in scene.objects
               if ob not in keep and not ob.hide_render and ob.type != 'CAMERA']
    changes += [(render, "engine", 'BLENDER_WORKBENCH'), (shading, "light", 'FLAT'),
                (shading, "color_type", 'SINGLE'), (shading, "show_shadows", False),
                (shading, "show_cavity", False), (shading, "show_object_outline", False),
                (shading, "show_xray", False), (render, "film_transparent", True),
                (scene.display, "render_aa", 'OFF'),
                (render, "resolution_percentage",
                 max(1, min(100, math.ceil(100 * wide / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory, _png(render.image_settings):
        path = os.path.join(directory, "outline.png")
        changes.append((render, "filepath", path))
        with _changed(changes):
            image = render.image_settings
            mode = image.color_mode
            image.color_mode = 'RGBA'
            try:
                _render_still()
            finally:
                image.color_mode = mode
        return aif_pixels(path)[:, :, 3] > 0.5


def _overlap(a, b):
    """Intersection over union of two masks, 0 to 1."""
    union = int((a | b).sum())
    return float((a & b).sum()) / union if union else 0.0


def _mask_box(mask):
    """(middle x, middle y, width, height) of a mask's outline as shares of the picture, y from
    the top; None for an empty mask."""
    import numpy as np
    rows, cols = np.nonzero(mask)
    if not len(rows):
        return None
    tall, wide = mask.shape
    return ((cols.min() + cols.max() + 1) / 2 / wide, (rows.min() + rows.max() + 1) / 2 / tall,
            (cols.max() - cols.min() + 1) / wide, (rows.max() - rows.min() + 1) / tall)


def reference(path, objects=None, picture=None):
    """Compare the outline of the objects in the camera's picture with the one in a reference
    picture (alpha, or a plain background): how much they overlap, which way the subject sits
    off and how much bigger or smaller it is, with what to change. picture: a file with the
    reference faded and the scene's outline in red over it. Returns lines."""
    import numpy as np
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    if objects is None:
        obs = [ob for ob in scene.objects if _has_surface(ob) and not ob.hide_render]
    else:
        obs = [bpy.data.objects[o] if isinstance(o, str) else o for o in (
            [objects] if isinstance(objects, (str, bpy.types.Object)) else objects)]
    if not obs:
        raise ValueError("reference: no object with a surface to compare")
    render = scene.render
    wide = 160
    tall = max(1, round(wide * render.resolution_y * render.pixel_aspect_y /
                        (render.resolution_x * render.pixel_aspect_x)))
    want = _reference_mask(path, wide, tall)
    got = _silhouette(scene, obs, wide)
    if got.shape != want.shape:
        rows = (np.arange(tall) * got.shape[0] / tall).astype(int)
        cols = (np.arange(wide) * got.shape[1] / wide).astype(int)
        got = got[rows][:, cols]
    if not want.any():
        raise ValueError("reference: no outline in {:s} (no alpha, no plain background)"
                         .format(path))
    lines = ["outlines overlap {:s} (1: the same)".format(_num(_overlap(got, want)))]
    have, need = _mask_box(got), _mask_box(want)
    if have is None:
        lines.append("- the objects are not in the camera's picture: frame() them first")
    else:
        dx, dy = need[0] - have[0], need[1] - have[1]
        if abs(dx) > 0.03:
            lines.append("- in the reference the subject sits {:.0f}% of the picture further "
                         "{:s}: pan the camera {:s} (or move the subject that way)".format(
                             100 * abs(dx), "right" if dx > 0 else "left",
                             "left" if dx > 0 else "right"))
        if abs(dy) > 0.03:
            lines.append("- in the reference the subject sits {:.0f}% of the picture {:s}: "
                         "tilt the camera {:s}".format(100 * abs(dy), "lower" if dy > 0 else
                                                       "higher", "up" if dy > 0 else "down"))
        size = max(need[2] / have[2], need[3] / have[3])
        if abs(size - 1) > 0.08:
            lines.append("- the reference's subject is {:s}x as big: {:s}".format(
                _num(size), "come closer or a longer lens" if size > 1 else
                "step back or a shorter lens"))
        shape = (need[2] / need[3]) / (have[2] / have[3])
        if abs(shape - 1) > 0.15:
            lines.append("- its outline is {:s}: turn the subject or the camera around it".format(
                "wider for its height" if shape > 1 else "narrower for its height"))
        if len(lines) == 1:
            lines.append("+ placed and sized like the reference")
    if picture:
        base = aif_pixels(os.path.abspath(path))[:, :, :3]
        rows = (np.arange(tall) * base.shape[0] / tall).astype(int)
        cols = (np.arange(wide) * base.shape[1] / wide).astype(int)
        shown = 0.5 + 0.5 * base[rows][:, cols]
        shown[got] = 0.5 * shown[got] + 0.5 * np.array([1.0, 0.0, 0.0])
        aif_save_image(shown.astype(np.float32), os.path.abspath(picture))
        lines.append("{:s}: the reference faded, the scene's outline in red".format(picture))
    return "\n".join(lines)


def _filled(mask):
    """The mask with every row and every column filled between its first and last pixel, and
    of the two the part both fill: about the convex outline, for how solid a shape is."""
    import numpy as np
    out = []
    for m in (mask, mask.T):
        filled = np.zeros_like(m)
        for i, line in enumerate(m):
            hit = np.flatnonzero(line)
            if len(hit):
                filled[i, hit[0]:hit[-1] + 1] = True
        out.append(filled)
    return out[0] & out[1].T


def _holes(mask, least):
    """Gaps through the shape: background regions that do not reach the picture's border, of
    `least` pixels or more. Returns their sizes, biggest first."""
    import numpy as np
    open_ = ~mask
    tall, wide = mask.shape
    seen = np.zeros_like(mask)
    sizes = []
    for start in zip(*np.nonzero(open_)):
        if seen[start]:
            continue
        stack, size, border = [start], 0, False
        seen[start] = True
        while stack:
            y, x = stack.pop()
            size += 1
            border = border or y in (0, tall - 1) or x in (0, wide - 1)
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < tall and 0 <= nx < wide and open_[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if not border and size >= least:
            sizes.append(size)
    return sorted(sizes, reverse=True)


def silhouette(objects=None, picture=None, wide=160):
    """Does the subject read as a shape in black alone, as a pose should: its outline in the
    camera's picture, how much of the picture and of its own box it fills, how solid it is (a
    blob reads badly: arms against the body, a figure seen from the front) and the gaps that go
    through it (light between arm and body, between the legs). objects: the subject (default:
    what frame() fits). picture: the outline black on white. Returns lines."""
    import numpy as np
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    if objects is None:
        obs = _subjects(scene, bpy.context.evaluated_depsgraph_get())
    else:
        obs = [bpy.data.objects[o] if isinstance(o, str) else o for o in (
            [objects] if isinstance(objects, (str, bpy.types.Object)) else objects)]
    obs = [ob for ob in obs if _has_surface(ob)]
    if not obs:
        raise ValueError("silhouette: no object with a surface")
    mask = _silhouette(scene, obs, int(wide))
    tall = mask.shape[0]
    area = int(mask.sum())
    if not area:
        return "nothing of it in the picture: frame() the objects"
    box = _mask_box(mask)
    solid = area / max(1, int(_filled(mask).sum()))
    holes = _holes(mask, max(4, area // 200))
    lines = ["outline: {:.0f}% of the picture, {:.0f}% of its box; solid {:.2f} (1: a convex "
             "blob){:s}".format(100 * area / mask.size, 100 * area / max(1, box[2] * box[3] *
                                                                        mask.size), solid,
                               "; {:d} gap{:s} through it".format(len(holes), "s" * (
                                   len(holes) > 1)) if holes else "")]
    cut = [side for side, edge in (("left", mask[:, 0]), ("right", mask[:, -1]),
                                   ("top", mask[0]), ("bottom", mask[-1])) if edge.any()]
    if cut:
        lines.append("- cut off at the {:s} edge: frame() or a step back, unless meant".format(
            " and ".join(cut)))
    if solid > 0.85 and not holes:
        lines.append("- reads as a blob: in black alone nothing tells what it is; free the "
                     "arms and legs from the body, turn it a quarter to the camera, or raise "
                     "the camera")
    elif solid > 0.85:
        lines.append("+ gaps let light through, but the outer shape is plain: a limb that "
                     "reaches out reads better")
    else:
        lines.append("+ a clear shape: parts reach out{:s}".format(
            " and light shows through it" if holes else
            "; a gap through it (an arm off the body) reads better still"))
    if picture:
        shade = np.where(mask, 0.0, 1.0)
        aif_save_image(np.repeat(shade[:, :, None], 3, axis=2), os.path.abspath(picture))
        lines.append("{:s}: the outline, black on white".format(picture))
    return "\n".join(lines)


def match_camera(reference, objects=None, reach=20):
    """Turn the scene camera so the objects' outline matches the one in a reference picture
    (a photo or render with alpha, or on a plain background): pan and tilt, at most reach
    degrees each way; it stays where it is, its lens too. objects: names or objects, all with
    a surface by default. A camera that aims at a target (camera()) gets the target moved.
    Returns one line: the turn and the overlap of the outlines before and after."""
    from mathutils import Matrix
    width = 96
    reach = float(reach)
    scene = bpy.context.scene
    cam = scene.camera
    if cam is None:
        raise RuntimeError("no camera: make one with camera(...)")
    if objects is None:
        obs = [ob for ob in scene.objects if _has_surface(ob)]
    else:
        obs = [bpy.data.objects[o] if isinstance(o, str) else o for o in (
            [objects] if isinstance(objects, (str, bpy.types.Object)) else objects)]
    if not obs:
        raise ValueError("match_camera: no object with a surface to match")
    render = scene.render
    tall = max(1, round(width * render.resolution_y * render.pixel_aspect_y /
                        (render.resolution_x * render.pixel_aspect_x)))
    want = _reference_mask(reference, width, tall)
    if not want.any():
        raise ValueError("match_camera: no outline in {:s} (no alpha, no plain background)"
                         .format(reference))
    track = next((c for c in cam.constraints if c.type in ('TRACK_TO', 'DAMPED_TRACK')
                  and c.target is not None and not c.mute), None)
    bpy.context.view_layer.update()
    place = cam.matrix_world.translation.copy()
    base = cam.matrix_world.to_3x3().normalized()
    aim_from = track.target.location.copy() if track else None
    aim_world = track.target.matrix_world.translation.copy() if track else None
    distance = (aim_world - place).length if track else 0.0

    def turn(pan, tilt):
        """The camera's turn: pan about the world's up, tilt about its own right."""
        rot = Matrix.Rotation(math.radians(pan), 3, 'Z') @ \
            Matrix.Rotation(math.radians(tilt), 3, base.col[0])
        if track:
            view = rot @ -base.col[2]
            track.target.location = aim_from + (place + view * distance - aim_world)
        else:
            cam.matrix_world = Matrix.Translation(place) @ (rot @ base).to_4x4()
        bpy.context.view_layer.update()

    def score(pan, tilt):
        turn(pan, tilt)
        got = _silhouette(scene, obs, width)
        if got.shape != want.shape:
            return 0.0
        return _overlap(got, want)

    start = score(0.0, 0.0)
    best = (start, 0.0, 0.0)
    step = reach / 3.0
    center = (0.0, 0.0)
    tried = {}
    for _round in range(5):
        for i in (-3, -2, -1, 0, 1, 2, 3):
            for j in (-3, -2, -1, 0, 1, 2, 3):
                pan = max(-reach, min(reach, center[0] + i * step))
                tilt = max(-reach, min(reach, center[1] + j * step))
                key = (round(pan, 3), round(tilt, 3))
                if key not in tried:
                    tried[key] = score(pan, tilt)
                if tried[key] > best[0]:
                    best = (tried[key], pan, tilt)
        center = best[1:]
        step /= 3.0
    turn(best[1], best[2])
    if best[0] <= start:
        turn(0.0, 0.0)
        return "the camera stays: overlap of the outlines {:s}, no turn within {:s} degrees " \
            "does better".format(_num(start), _num(reach))
    return "camera turned {:s} degrees {:s}, {:s} {:s}: outlines overlap {:s} -> {:s}".format(
        _num(abs(best[1])), "left" if best[1] > 0 else "right", _num(abs(best[2])),
        "up" if best[2] > 0 else "down", _num(start), _num(best[0]))


def _aif_in_view(scene, camera, ob):
    """qc.py's test of the box against the view, when qc.py is loaded."""
    test = globals().get("_in_view")
    return True if test is None else test(scene, camera, ob)


# critique: the composition of a picture judged by rules of thumb, for an agent that cannot
# trust its own eye on a small preview. Each finding is a line: "-" to fix, with the fix, "+"
# holds, "~" a note. The score starts at 10 and loses the weight of each "-".
_CRITIQUE_WEIGHTS = {"small": 2, "cramped": 2, "placement": 1, "headroom": 1, "sky": 1,
                     "tilted": 1, "dark": 2, "bright": 2, "separation": 2, "room": 1,
                     "balance": 1, "missing": 3, "flat": 3}


def _picture_faults(px):
    """What is broken in a picture rather than badly composed (rgb, 0-1): Blender's magenta of
    an image texture whose file is missing, one flat color, render grain. Returns
    (magenta share, spread of the brightness, grain): grain is how far a pixel differs from the
    mean of the 8 around it, relative to their brightness (noise grows with the light), the
    upper quartile. Fine texture counts as grain too: a hint, not a verdict."""
    import numpy as np
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    magenta = float(((r > 0.9) & (b > 0.9) & (g < 0.15)).mean())
    luma = px @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    spread = float(luma.std())
    if min(luma.shape) < 8:
        return magenta, spread, 0.0
    pad = np.pad(luma, 1, mode="edge")
    tall, wide = luma.shape
    around = sum(pad[dy:dy + tall, dx:dx + wide] for dy in range(3) for dx in range(3)
                 if (dy, dx) != (1, 1)) / 8.0
    return magenta, spread, float(np.percentile(np.abs(luma - around) / (around + 0.05), 75))


def _critique_box(scene, camera, objects):
    """(left, right, bottom, top) on the picture, 0 to 1 and y up, of the objects' boxes, cut
    to the picture; None when nothing of them is in front of the camera and in the picture."""
    from bpy_extras.object_utils import world_to_camera_view
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [world_to_camera_view(scene, camera, shown.matrix_world @ Vector(corner))
              for shown in (ob.evaluated_get(depsgraph) for ob in objects)
              for corner in shown.bound_box]
    points = [p for p in points if p.z > 0]
    if not points:
        return None
    box = (max(0.0, min(p.x for p in points)), min(1.0, max(p.x for p in points)),
           max(0.0, min(p.y for p in points)), min(1.0, max(p.y for p in points)))
    return box if box[1] > box[0] and box[3] > box[2] else None


def _critique_thirds(value):
    """How a position 0 to 1 sits: "center", "third" or None, and the nearest of them."""
    for name, at, room in (("center", 0.5, 0.05), ("third", 1 / 3, 0.06), ("third", 2 / 3, 0.06)):
        if abs(value - at) <= room:
            return name
    return None


def aif_critique(path=None, frame=None, width=320):
    """Judge the composition of the camera's picture at frame: the picture in path, else a
    small render. Returns lines; the first has the score."""
    import os
    import tempfile
    import numpy as np
    scene = bpy.context.scene
    camera = scene.camera
    if camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    now = scene.frame_current
    frame = now if frame is None else int(frame)
    temp = None
    try:
        if frame != now:
            scene.frame_set(frame)
        px = _look_cached(scene, frame, width) if path is None else None
        if px is None and path is None:
            temp = os.path.join(tempfile.mkdtemp(prefix="aif-critique-"), "look.png")
            aif_look(temp, width=width, frame=frame)
        if px is None:
            px = aif_pixels(os.path.abspath(path or temp))[:, :, :3]
        depsgraph = bpy.context.evaluated_depsgraph_get()
        subjects = _subjects(scene, depsgraph)
        box = _critique_box(scene, camera, subjects) if subjects else None
        # Where the subjects go: their box a few frames on (or back, at the end).
        later = None
        if box and scene.frame_end > scene.frame_start:
            other = frame + 4 if frame + 4 <= scene.frame_end else frame - 4
            if scene.frame_start <= other <= scene.frame_end:
                scene.frame_set(other)
                later = (other, _critique_box(scene, camera, subjects))
                scene.frame_set(frame)
        right = camera.matrix_world.to_3x3().col[0].normalized()
        # Which object each pixel shows, for the light on each subject.
        labels, shown = None, []
        if len(subjects) > 1:
            shown = [ob for ob in scene.objects if _has_surface(ob) and not ob.hide_render]
            labels = _object_labels(scene, shown, px.shape[1], frame)
    finally:
        if scene.frame_current != now:
            scene.frame_set(now)
        if temp:
            with contextlib.suppress(OSError):
                os.remove(temp)
                os.rmdir(os.path.dirname(temp))
    height, wide = px.shape[:2]
    luma = px @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    found = []  # (sign, key, text)
    if box is None:
        found.append(("-", "small", "nothing in the picture: no subject in front of the camera; "
                                    "frame() them"))
    else:
        left, right_edge, bottom, top = box
        share = (right_edge - left) * (top - bottom)
        cut = [side for side, edge in (("left", left <= 0.0), ("right", right_edge >= 1.0),
                                       ("bottom", bottom <= 0.0), ("top", top >= 1.0)) if edge]
        if share < 0.04:
            found.append(("-", "small", "the subjects fill {:s}% of the picture: frame() them or "
                          "a longer lens".format(_num(100 * share))))
        elif share > 0.85 or len(cut) >= 2:
            found.append(("-", "cramped", "the subjects fill {:s}%{:s}: frame(margin=0.15)".format(
                _num(100 * share), ", cut at " + " and ".join(cut) if cut else "")))
        else:
            found.append(("+", "size", "the subjects fill {:s}% of the picture{:s}".format(
                _num(100 * share), ", cut at the " + cut[0] if cut else "")))
        cx, cy = (left + right_edge) / 2, (bottom + top) / 2
        x_at, y_at = _critique_thirds(cx), _critique_thirds(cy)
        where = "x {:s}, y {:s}".format(_num(cx), _num(cy))
        if x_at == "center" and y_at in ("center", None) and share < 0.6:
            found.append(("~", "placement", "centered ({:s}): calm and symmetric; on a third "
                          "(x 0.33 or 0.67) it reads livelier".format(where)))
        elif x_at or share >= 0.6:
            found.append(("+", "placement", "the subjects sit {:s}{:s}".format(
                where, " on a third" if x_at == "third" else "")))
        else:
            found.append(("-", "placement", "the subjects sit at {:s}: neither centered nor on a "
                          "third (x 0.33 or 0.67); aim the camera or move them".format(where)))
        if top >= 0.98 and bottom > 0.2:
            found.append(("-", "headroom", "no headroom: the top touches the edge while {:s}% "
                          "below is empty; aim the camera higher".format(_num(100 * bottom))))
        elif 1 - top > 0.5 and cy < 0.35:
            found.append(("-", "sky", "{:s}% of the picture is above the subjects: aim lower or "
                          "frame()".format(_num(100 * (1 - top)))))
        if later and later[1]:
            moved = (later[1][0] + later[1][1]) / 2 - cx
            if later[0] < frame:
                moved = -moved
            ahead = 1 - right_edge if moved > 0 else left
            if abs(moved) > 0.01 and ahead < 0.15:
                found.append(("-", "room", "no room ahead: the subjects move {:s} but {:s}% is "
                              "left in front of them; leave space where they go".format(
                                  "right" if moved > 0 else "left", _num(100 * ahead))))
        # Separation: the subjects against the rest of the picture.
        rows = slice(int((1 - top) * height), max(int((1 - bottom) * height),
                                                  int((1 - top) * height) + 1))
        cols = slice(int(left * wide), max(int(right_edge * wide), int(left * wide) + 1))
        inside = np.zeros(luma.shape, dtype=bool)
        inside[rows, cols] = True
        lit = float(luma[inside].mean())
        if share > 0.5 or lit < 0.1:
            pass  # Most of the picture, or too dark: inside and around say little.
        elif inside.any() and (~inside).any():
            a, b = float(luma[inside].mean()), float(luma[~inside].mean())
            hue = float(np.abs(px[inside].mean(axis=0) - px[~inside].mean(axis=0)).max())
            if abs(a - b) < 0.05 and hue < 0.08:
                found.append(("-", "separation", "the subjects ({:s}) hardly stand out from "
                              "around them ({:s}): a rim light, a darker background or a color "
                              "that differs".format(_num(a), _num(b))))
            else:
                found.append(("+", "separation", "subjects {:s}, around them {:s}".format(
                    _num(a), _num(b))))
    roll = math.degrees(math.asin(max(-1.0, min(1.0, right.z))))
    if 1.0 < abs(roll) < 45.0:
        found.append(("-", "tilted", "the horizon leans {:s} degrees: aim() the camera again "
                      "for a level picture".format(_num(roll))))
    # Exposure is judged on the subjects: a dark background is low key, no fault.
    mean = float(luma.mean())
    white = float((px.min(axis=2) > 0.98).mean())
    lit = lit if box is not None else mean
    if lit < 0.1:
        found.append(("-", "dark", "dark: the subjects {:s}, the picture {:s}; more light on "
                      "them, or exposure()".format(_num(lit), _num(mean))))
    elif white > 0.05 or lit > 0.85:
        found.append(("-", "bright", "bright: {:s}% clipped white, the subjects {:s}; less "
                      "light, or exposure()".format(_num(100 * white), _num(lit))))
    else:
        found.append(("+", "exposure", "subjects {:s}, the picture {:s}, {:s}% clipped".format(
            _num(lit), _num(mean), _num(100 * white))))
        if mean < 0.12:
            found.append(("~", "low key", "low key: a dark picture with lit subjects"))
        if labels is not None:
            found += _critique_light(px, luma, labels, shown, subjects)
    magenta, spread, grain = _picture_faults(px)
    if magenta > 0.01:
        found.append(("-", "missing", "{:s}% bright magenta: Blender's color of an image "
                      "texture whose file is missing; find the image (bpy.data.images, "
                      "filepath) or pack it".format(_num(100 * magenta))))
    if spread < 0.004:
        found.append(("-", "flat", "one flat color ({:s}): the camera sees nothing or only "
                      "the background; frame() them, check the light and hide_render".format(
                          _num(mean))))
    elif grain > 0.02:
        # A hint: fine texture (sand, fabric) reads as grain too.
        found.append(("~", "grain", "grainy (noise {:s}; clean renders are under 0.01): more "
                      "samples, film(denoise=True); or fine texture".format(_num(grain))))
    # Balance: where the detail is, by clear changes from pixel to pixel (not render noise).
    edges = np.abs(np.diff(luma, axis=1))[:-1, :] + np.abs(np.diff(luma, axis=0))[:, :-1]
    edges = edges * (edges > 0.03)
    if float(edges.sum()) > 0:
        weight_x = float((edges.sum(axis=0) * np.linspace(0, 1, edges.shape[1])).sum() /
                         edges.sum())
        if abs(weight_x - 0.5) > 0.22:
            found.append(("-", "balance", "the detail sits on the {:s} (x {:s}), the other side "
                          "is empty: move the camera or add something there".format(
                              "left" if weight_x < 0.5 else "right", _num(weight_x))))
    score = max(1, 10 - sum(_CRITIQUE_WEIGHTS.get(key, 1) for sign, key, _t in found
                            if sign == "-"))
    fixes = sum(1 for sign, _k, _t in found if sign == "-")
    head = "composition {:d}/10 at frame {:d} ({:d}x{:d}): {:s}".format(
        score, frame, wide, height, "{:d} to fix".format(fixes) if fixes else "nothing to fix")
    order = {"-": 0, "~": 1, "+": 2}
    return [head] + ["{:s} {:s}".format(sign, text)
                     for sign, _k, text in sorted(found, key=lambda f: order[f[0]])]


def _critique_light(px, luma, labels, shown, subjects):
    """The subjects that the light misses or burns out while the others are lit well: one line
    each, worst first, three at most. labels: which of `shown` each pixel shows."""
    import numpy as np
    if labels.shape != luma.shape:
        # A picture of another size (critique FILE): the labels scaled to it.
        rows = (np.arange(luma.shape[0]) * labels.shape[0] / luma.shape[0]).astype(int)
        cols = (np.arange(luma.shape[1]) * labels.shape[1] / luma.shape[1]).astype(int)
        labels = labels[rows][:, cols]
    found = []
    wanted = set(subjects)
    for index, ob in enumerate(shown):
        mine = labels == index
        share = float(mine.mean())
        if ob not in wanted or share < 0.01:
            continue
        lit = float(luma[mine].mean())
        white = float((px[mine].min(axis=1) > 0.98).mean())
        if lit < 0.06:
            found.append((lit, ("-", "unlit", "{:s} is in the dark ({:s}) while the rest is lit: "
                                "a light aimed at it, light(\"AREA\", ..., target=\"{:s}\"), or a "
                                "lighter color".format(ob.name, _num(lit), ob.name))))
        elif white > 0.4:
            found.append((-white, ("-", "burnt", "{:s} burns out: {:s}% of it clipped white; "
                                   "less light on it or a darker color".format(
                                       ob.name, _num(100 * white)))))
    return [line for _key, line in sorted(found, key=lambda f: f[0])[:3]]


def aif_imgstats(path, at=()):
    """Numbers of a picture instead of looking at it. Returns one line. at: [(x, y), ...]
    pixels, y from the top: a line each with the color around it, as stored, and its
    brightness, in place of the numbers of the whole."""
    import numpy as np
    px = aif_pixels(path)
    height, width = px.shape[:2]
    rgb = px[:, :, :3]
    if at:
        lines = []
        for x, y in at:
            if not (0 <= x < width and 0 <= y < height):
                raise ValueError("{:d} {:d} is outside the picture, 0-{:d} 0-{:d}".format(
                    x, y, width - 1, height - 1))
            # 3x3 around it: one pixel of a JPEG is its noise as much as its color.
            patch = rgb[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2].reshape(-1, 3).mean(axis=0)
            patch = np.clip(patch, 0.0, 1.0)
            lines.append("at {:d} {:d}: #{:s}, brightness {:s}".format(
                x, y, "".join("{:02x}".format(int(round(v * 255))) for v in patch),
                _num(float(patch @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)))))
        return "\n".join(lines)
    luma = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    low, high = np.percentile(luma, [5, 95])
    saturation = (rgb.max(axis=2) - rgb.min(axis=2)).mean()
    magenta, _spread, grain = _picture_faults(rgb)
    return ("{:d}x{:d}: brightness {:s}, contrast {:s}, {:s}% white, {:s}% black, "
            "saturation {:s}, noise {:s}{:s}".format(
                width, height, _num(float(luma.mean())), _num(float(high - low)),
                _num(100.0 * float((rgb.min(axis=2) > 0.98).mean())),
                _num(100.0 * float((rgb.max(axis=2) < 0.02).mean())), _num(float(saturation)),
                _num(grain), ", {:s}% missing-texture magenta".format(_num(100.0 * magenta))
                if magenta > 0.01 else ""))


def aif_diff(first, second, out=None):
    """What changed between two pictures of one size: the share of pixels, where, how much;
    out: a picture of the change (red where it changed). Returns one line."""
    import numpy as np
    a, b = aif_pixels(first)[:, :, :3], aif_pixels(second)[:, :, :3]
    if a.shape != b.shape:
        raise ValueError("the pictures differ in size: {:d}x{:d} and {:d}x{:d}".format(
            a.shape[1], a.shape[0], b.shape[1], b.shape[0]))
    change = np.abs(a - b).max(axis=2)
    moved = change > 0.05
    height, width = change.shape
    if out:
        picture = np.repeat(((a + b) / 4)[:, :, :1], 3, axis=2)
        picture[moved] = (1.0, 0.1, 0.1)
        aif_save_image(picture, out)
    if not moved.any():
        return "the same picture ({:d}x{:d})".format(width, height)
    rows, cols = np.nonzero(moved)
    return ("{:s}% of the pixels changed, by {:s} on average, at x {:d}-{:d} y {:d}-{:d} of "
            "{:d}x{:d} (y from the top)".format(
                _num(100.0 * float(moved.mean())), _num(float(change[moved].mean())),
                int(cols.min()), int(cols.max()), int(rows.min()), int(rows.max()), width, height))


def aif_measure(first, second, third=None):
    """How two objects stand to each other, by their boxes in the world: per axis the gap or the
    overlap, and the distance of their middles. A camera or light first: how far it aims off
    the second. A third: the angle at the second between the first and the third."""
    obs = []
    for name in (first, second) + ((third,) if third else ()):
        ob = bpy.data.objects.get(name)
        if ob is None:
            import difflib
            close = difflib.get_close_matches(name, bpy.data.objects.keys(), 3)
            raise ValueError("no object {:s}{:s}".format(
                name, ", close: " + ", ".join(close) if close else ""))
        obs.append(ob)
    # An empty: the box of what hangs under it (an imported model). A camera, light or an empty
    # with nothing under it has no box: its place is a point.
    boxes = []
    for ob in obs:
        solid = [o for o in [ob] + list(ob.children_recursive) if _has_surface(o)]
        boxes.append(_asset_box(solid) if solid else (ob.matrix_world.translation.copy(),) * 2)
    parts = []
    for axis, letter in enumerate("xyz"):
        (low_a, high_a), (low_b, high_b) = [(box[0][axis], box[1][axis]) for box in boxes[:2]]
        gap = max(low_b - high_a, low_a - high_b)
        if gap > 1e-6:
            where = ""
            if letter == "z":
                where = " ({:s} above)".format(obs[1].name if low_b > high_a else obs[0].name)
            parts.append("{:s} gap {:s}{:s}".format(letter, _num(gap), where))
        elif gap > -1e-6:
            parts.append("{:s} touching".format(letter))
        else:
            parts.append("{:s} overlap {:s}".format(letter, _num(-gap)))
    middles = [(box[0] + box[1]) / 2 for box in boxes]
    lines = ["{:s} to {:s}: {:s}; middles {:s} apart".format(
        obs[0].name, obs[1].name, ", ".join(parts), _num((middles[1] - middles[0]).length))]
    if obs[0].type in ('CAMERA', 'LIGHT') and (middles[1] - middles[0]).length > 1e-6:
        # Cameras and lights look along their -Z.
        bpy.context.view_layer.update()
        aim = obs[0].matrix_world.to_quaternion() @ Vector((0, 0, -1))
        off = math.degrees(aim.angle(middles[1] - obs[0].matrix_world.translation))
        lines.append("{:s} aims {:.0f} deg off {:s}{:s}".format(
            obs[0].name, off, obs[1].name, ": on it" if off < 2 else
            ": {:s} is behind it".format(obs[1].name) if off > 90 else ""))
    if third:
        legs = [middles[0] - middles[1], middles[2] - middles[1]]
        if min(leg.length for leg in legs) < 1e-6:
            lines.append("no angle at {:s}: its middle is where {:s}'s is".format(
                obs[1].name, obs[0].name if legs[0].length < 1e-6 else obs[2].name))
        else:
            lines.append("angle at {:s} between {:s} and {:s}: {:.0f} deg".format(
                obs[1].name, obs[0].name, obs[2].name, math.degrees(legs[0].angle(legs[1]))))
    return "\n".join(lines)


def aif_inspect(pattern, limit=8):
    """Facts about the objects whose names match the pattern (* and ? work).

    Returns [found, text]. Without a match the text is one line with names that come close.
    """
    import difflib
    import fnmatch
    import re
    scene = bpy.context.scene
    # The values of animated objects at the current frame, not the last ones keyed.
    scene.frame_set(scene.frame_current)
    names = sorted(ob.name for ob in scene.objects)
    matches = [name for name in names if fnmatch.fnmatchcase(name, pattern)]
    if not matches:
        close = difflib.get_close_matches(re.sub(r"[*?\[\]]", "", pattern), names, 3)
        return [False, "no object {:s}{:s}".format(
            pattern, ", close: " + ", ".join(close) if close else "")]
    lines = []
    for name in matches[:limit]:
        lines += _facts(scene.objects[name])
    if len(matches) > limit:
        lines.append("... and {:d} more".format(len(matches) - limit))
    return [True, "\n".join(lines)]


def aif_render_frame(frame, path):
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.render.filepath = path
    _render_still()


def aif_pixels(path):
    """Image file -> array (height, width, 4), top row first, values as stored (0 to 1)."""
    import numpy as np
    image = bpy.data.images.load(path, check_existing=False)
    try:
        if image.is_float:
            # As stored: a float picture is made linear by its color space.
            image.colorspace_settings.name = 'Non-Color'
        width, height = image.size
        if not width or not height:
            # Blender loads any file and gives it no pixels: diff said "the same picture".
            raise ValueError("{:s}: not a picture Blender can read".format(
                os.path.basename(path)))
        data = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(data)
    finally:
        bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[::-1]


def aif_save_image(pixels, path, quality=85):
    """Array (height, width, 3 or 4), top row first -> JPEG or PNG file, by the file ending."""
    import numpy as np
    height, width = pixels.shape[:2]
    data = np.ones((height, width, 4), dtype=np.float32)
    data[:, :, :pixels.shape[2]] = pixels
    image = bpy.data.images.new("aif_save", width, height)
    try:
        image.pixels.foreach_set(data[::-1].ravel())
        image.file_format = 'PNG' if path.lower().endswith(".png") else 'JPEG'
        image.save(filepath=os.path.abspath(path), quality=quality)
    finally:
        bpy.data.images.remove(image)
    return [width, height]


def _shrink(pixels, width):
    """Nearest-neighbor resize to the given width, good enough for a preview. Never wider: the
    pixels would only repeat, and cost the agent more tokens to read than the picture is worth."""
    import numpy as np
    if width >= pixels.shape[1]:
        return pixels
    height_new = max(1, round(pixels.shape[0] * width / pixels.shape[1]))
    rows = (np.arange(height_new) * pixels.shape[0] / height_new).astype(int)
    cols = (np.arange(width) * pixels.shape[1] / width).astype(int)
    return pixels[rows][:, cols]


def _shader_color(mat):
    """The color of the shader at the material output, when it is a plain value."""
    tree = mat.node_tree
    for node in tree.nodes if tree else ():
        if node.type == 'OUTPUT_MATERIAL' and node.is_active_output and \
                node.inputs["Surface"].is_linked:
            shader = node.inputs["Surface"].links[0].from_node
            for name in ("Base Color", "Color"):
                socket = shader.inputs.get(name)
                if socket is not None and not socket.is_linked:
                    return tuple(socket.default_value)
    return None


def _fast_settings(scene):
    """Workbench in solid colors: the layout, in a fraction of the time of a real render."""
    shading = scene.display.shading
    changes = [(scene.render, "engine", 'BLENDER_WORKBENCH'), (scene.display, "render_aa", 'FXAA'),
               (shading, "light", 'STUDIO'), (shading, "color_type", 'MATERIAL'),
               (shading, "show_shadows", False), (shading, "show_cavity", False)]
    # Workbench shows the display color of a material. The color in its nodes is closer to
    # what the real render shows, where there is one.
    for mat in bpy.data.materials:
        color = _shader_color(mat)
        if color is not None:
            changes.append((mat, "diffuse_color", color))
    return changes + _hulls_hidden(scene)


def _hulls_hidden(scene):
    """Changes that leave the outlines (ink) out: hulls whose material culls back faces, else
    they cover the object. Workbench does not cull by material, nor read the shader that does
    it for Cycles."""
    changes = []
    for ob in scene.objects:
        slots = ob.material_slots
        for mod in ob.modifiers:
            if mod.type == 'SOLIDIFY' and mod.use_flip_normals and mod.show_render and slots:
                hull = slots[min(mod.material_offset, len(slots) - 1)].material
                if hull and hull.use_backface_culling:
                    changes.append((mod, "show_render", False))
    return changes


@contextlib.contextmanager
def _changed(changes):
    """Set (owner, name, value) for a while. Everything is put back, also after an error."""
    before = []
    try:
        for owner, name, value in changes:
            old = getattr(owner, name)
            # Arrays are views of the property, they would change along.
            keep = old is None or isinstance(old, (str, int, float, bpy.types.ID))
            before.append((owner, name, old if keep else tuple(old)))
            setattr(owner, name, value)
        yield
    finally:
        for owner, name, value in reversed(before):
            setattr(owner, name, value)


@contextlib.contextmanager
def _png(image):
    """PNG files for a while, whatever the scene writes otherwise: the commands that read the
    frames (look, video, sheet, check) read PNG only."""
    before = [(name, getattr(image, name)) for name in (
        "media_type", "file_format", "color_mode", "color_depth") if hasattr(image, name)]
    try:
        if hasattr(image, "media_type"):
            image.media_type = 'IMAGE'
        image.file_format = 'PNG'
        yield
    finally:
        # In this order: a file format exists for its media type only.
        for name, value in before:
            with contextlib.suppress(TypeError):
                setattr(image, name, value)


def _crop_settings(scene, name, width):
    """Render settings for a picture of the part of the frame an object fills, with a little
    room around it, at about `width` pixels: a detail without a big picture."""
    from bpy_extras.object_utils import world_to_camera_view
    ob = bpy.data.objects.get(name)
    if ob is None:
        import difflib
        close = difflib.get_close_matches(name, bpy.data.objects.keys(), 3)
        raise ValueError("no object {:s}{:s}".format(
            name, ", close: " + ", ".join(close) if close else ""))
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = ob.evaluated_get(depsgraph)
    points = [world_to_camera_view(scene, scene.camera, shown.matrix_world @ Vector(c))
              for c in shown.bound_box]
    points = [p for p in points if p.z > 0]
    if not points:
        raise ValueError("{:s} is behind the camera".format(name))
    room = 0.05
    x0 = max(0.0, min(p.x for p in points) - room)
    x1 = min(1.0, max(p.x for p in points) + room)
    y0 = max(0.0, min(p.y for p in points) - room)
    y1 = min(1.0, max(p.y for p in points) + room)
    if x1 - x0 < 0.01 or y1 - y0 < 0.01:
        raise ValueError("{:s} is not in the picture: frame() it first".format(name))
    render = scene.render
    percentage = max(1, min(100, math.ceil(100 * width / ((x1 - x0) * render.resolution_x))))
    return [(render, "use_border", True), (render, "use_crop_to_border", True),
            (render, "border_min_x", x0), (render, "border_max_x", x1),
            (render, "border_min_y", y0), (render, "border_max_y", y1),
            (render, "resolution_percentage", percentage)]


def aif_look(path, width=480, frame=None, fast=False, crop=None, views=False, shading=None,
             gray=False):
    """Render one frame small, `fast` with Workbench; crop: only the part an object fills, in
    more detail; views: the camera's picture and three sides in one; shading: Workbench shaded
    for a question (_SHADINGS); gray: the picture in gray, for the values alone. Returns
    [width, height] of the picture, which is never wider than the render; with gray a third
    item, the shares of dark, middle and light."""
    import tempfile
    if views:
        return aif_look_views(path, width, frame)
    scene = bpy.context.scene
    render = scene.render
    # The file path as it is: aif_render_frame() sets it, it is put back afterwards.
    changes = [(render, "filepath", render.filepath), (render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    frame_before = scene.frame_current
    frame = frame_before if frame is None else frame
    with tempfile.TemporaryDirectory() as directory:
        png = os.path.join(directory, "look.png")
        try:
            key = _look_key(scene, frame, (width, bool(fast), crop, shading))
            pixels = _LOOK_CACHE.get(key) if key else None
            if pixels is None:
                extra = (_shading_settings(scene, shading) if shading else
                         _fast_settings(scene) if fast else
                         _preview_denoise(scene) + _preview_samples(scene)) + (
                    _crop_settings(scene, crop, width) if crop else [])
                with _changed(changes + extra), _png(render.image_settings), _previewing():
                    aif_render_frame(frame_before if frame is None else frame, png)
                pixels = _shrink(aif_pixels(png)[:, :, :3], width)
                _look_keep(key, pixels)
        finally:
            scene.frame_set(frame_before)
        if not gray:
            return aif_save_image(pixels, path)
        return _gray_look(pixels, path)


def _gray_look(pixels, path):
    """The look in gray (Rec. 709 luma of the shown values) and one line of how much of it is
    dark, middle and light: a picture that reads in gray reads in color."""
    import numpy as np
    luma = pixels[:, :, 0] * 0.2126 + pixels[:, :, 1] * 0.7152 + pixels[:, :, 2] * 0.0722
    size = aif_save_image(np.repeat(luma[:, :, None], 3, axis=2), path)
    dark, light = float((luma < 1 / 3).mean()), float((luma > 2 / 3).mean())
    line = "values: dark {:.0f}%, middle {:.0f}%, light {:.0f}% (thirds of gray)".format(
        100 * dark, 100 * (1 - dark - light), 100 * light)
    if max(dark, light, 1 - dark - light) > 0.9:
        line += "; nearly one value: shapes read by color alone"
    return list(size) + [line]


# The last pictures look rendered, by what the frame showed (_frame_print) and how it was
# looked at: the same look again, or critique after a look, costs no render. Few, small.
_LOOK_CACHE = {}
_LOOK_KEEP = 6


def _look_key(scene, frame, how):
    """The key of a look in _LOOK_CACHE: the fingerprint of the frame and `how`; None where the
    picture can not be known from it (a scene with no camera, an engine of an add-on)."""
    if scene.camera is None or scene.render.engine not in (
            'CYCLES', 'BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT', 'BLENDER_WORKBENCH'):
        return None
    try:
        return (scene.name_full, frame, how, _frame_print(scene, frame))
    except Exception:
        return None


def _look_keep(key, pixels):
    if key is None:
        return
    _LOOK_CACHE.pop(key, None)
    _LOOK_CACHE[key] = pixels
    while len(_LOOK_CACHE) > _LOOK_KEEP:
        _LOOK_CACHE.pop(next(iter(_LOOK_CACHE)))


def _look_cached(scene, frame, width):
    """A picture look already rendered of the frame as it is now, plain (not fast, cropped or
    shaded), at least `width` wide, made `width` wide; None if there is none."""
    if not _LOOK_CACHE:
        return None
    key = _look_key(scene, frame, None)
    if key is None:
        return None
    for (name, at, how, mark), pixels in reversed(list(_LOOK_CACHE.items())):
        if (name, at, mark) == (key[0], key[1], key[3]) and not any(how[1:]) and \
                how[0] >= width and pixels.shape[1] >= width:
            return _shrink(pixels, width)
    return None


_FRAME_FILE = re.compile(r"(-?\d+)\.png", re.IGNORECASE)


def _frames_made(directory):
    """{first, last, fps, factor} of frames inbetween wrote, or None."""
    import json
    path = os.path.join(directory, "frames.json")
    if not os.path.isfile(path):
        return None
    with open(path) as fh:
        return json.load(fh)


def _frames_of_scene(directory):
    """The files of the frames of the scene in the directory, as `render` names them (0001.png),
    in the order of their numbers. Other pictures, and frames past the end that an earlier,
    longer render left, are not part of the animation."""
    scene = bpy.context.scene
    first, last = scene.frame_start, scene.frame_end
    made = _frames_made(directory)
    if made:
        first, last = made["first"], made["last"]
    numbered = {}
    for name in os.listdir(directory):
        match = _FRAME_FILE.fullmatch(name)
        if match and first <= int(match.group(1)) <= last:
            numbered[int(match.group(1))] = name
    if not numbered:
        raise RuntimeError("No frames {:d}-{:d} in {:s}".format(first, last, directory))
    return [numbered[number] for number in sorted(numbered)]


def _picture_size(path):
    """(width, height) of a picture, from the head of a PNG file without loading it."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    image = bpy.data.images.load(path, check_existing=False)
    try:
        return tuple(image.size)
    finally:
        bpy.data.images.remove(image)


def aif_sheet(directory, path, count=8, columns=4, width=320, frames=None):
    """Several frames of an animation in one small picture; frames: those, in that order.
    Returns [width, height]."""
    import numpy as np
    names = _frames_of_scene(directory)
    if frames is not None:
        number = {int(_FRAME_FILE.fullmatch(name).group(1)): name for name in names}
        names = [number[frame] for frame in frames if frame in number]
        count = len(names)
    count = max(1, min(count, len(names)))
    columns = max(1, min(columns, count))
    picks = [names[round(i * (len(names) - 1) / max(1, count - 1))] for i in range(count)] \
        if frames is None else names
    paths = [os.path.join(directory, name) for name in picks]
    # No wider than the frames, and all as wide as the narrowest of them.
    width = min([width] + [_picture_size(p)[0] for p in paths])
    cells = [_shrink(aif_pixels(p)[:, :, :3], width) for p in paths]
    height = max(cell.shape[0] for cell in cells)
    rows = math.ceil(count / columns)
    sheet = np.zeros((rows * height, columns * width, 3), dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // columns) * height, (i % columns) * width
        sheet[y:y + cell.shape[0], x:x + width] = cell
    return aif_save_image(sheet, path)


# File formats of a still, by the ending of its name.
_STILL_FORMATS = {".png": 'PNG', ".jpg": 'JPEG', ".jpeg": 'JPEG', ".exr": 'OPEN_EXR',
                  ".webp": 'WEBP', ".tif": 'TIFF', ".tiff": 'TIFF'}


def aif_still(path, frame=None, transparent=False):
    """One frame at the full size of the render into path, the format by its ending: a picture
    to deliver, not to look at. Returns [width, height]."""
    ending = os.path.splitext(path)[1].lower()
    if ending not in _STILL_FORMATS:
        raise ValueError("a still is {:s}, not {!r}".format(
            " ".join(sorted(set(_STILL_FORMATS))), ending or path))
    scene = bpy.context.scene
    render = scene.render
    image = render.image_settings
    changes = []
    if hasattr(image, "media_type"):
        changes.append((image, "media_type", 'IMAGE'))
    kind = _STILL_FORMATS[ending]
    if kind == 'OPEN_EXR' and _passes_on(bpy.context.view_layer):
        # The passes with the picture, in layers of one file: a media type from Blender 5.
        if hasattr(image, "media_type"):
            changes = [(image, "media_type", 'MULTI_LAYER_IMAGE')]
        kind = 'OPEN_EXR_MULTILAYER'
    changes += [(image, "file_format", kind), (render, "filepath", path),
                (render, "film_transparent", bool(transparent or render.film_transparent))]
    if render.engine == 'BLENDER_WORKBENCH':
        changes += _hulls_hidden(scene)
    # Put back last, after the file format.
    changes.insert(0, (image, "color_depth", image.color_depth))
    now = scene.frame_current
    with _changed(changes):
        # Alpha where the format has it: a transparent PNG with RGB only would be black there.
        if kind in ('PNG', 'OPEN_EXR', 'OPEN_EXR_MULTILAYER', 'WEBP', 'TIFF'):
            image.color_mode = 'RGBA' if render.film_transparent else 'RGB'
        else:
            image.color_mode = 'RGB'
        scene.frame_set(now if frame is None else frame)
        try:
            _render_still()
        finally:
            scene.frame_set(now)
    return _file_size(scene)


def aif_estimate(start=None, end=None, every=1, draft=False):
    """How long render would take: one frame in the middle at two small sizes, timed; the
    part of the time that grows with the pixels is taken to the full size, the part that
    does not (the scene, shaders, the file) is counted once; times the frames. Returns
    [seconds a frame, frames, renders learned from]."""
    import tempfile
    import time
    scene = bpy.context.scene
    render = scene.render
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    frames = len(range(start, end + 1, every))
    with _changed(_draft_changes(scene) if draft else []):
        # The settings of the frames, not of the small ones.
        key = _render_key(scene)
        full = render.resolution_percentage

        def timed(percent, directory):
            with _changed([(render, "filepath", os.path.join(directory, "estimate.png")),
                           (render, "resolution_percentage", percent)]):
                began = time.perf_counter()
                _render_still()
                return time.perf_counter() - began
        with tempfile.TemporaryDirectory() as directory, _png(render.image_settings):
            now = scene.frame_current
            scene.frame_set((start + end) // 2)
            try:
                eighth, quarter, half = (max(1, full // part) for part in (8, 4, 2))
                # The first render of a scene compiles its shaders: not timed.
                timed(eighth, directory)
                took = timed(quarter, directory)
                # The second size: half when that is quick (a small time measured twice says
                # little), else an eighth.
                other = half if took < 2.0 else eighth
                again = timed(other, directory) if other != quarter else took
            finally:
                scene.frame_set(now)
    # A quarter of the size is a 16th of the pixels. The quarter alone times 16 took the part
    # that does not grow 16 times too: 6.2 s a frame said for an EEVEE scene that rendered in
    # 0.8 s. Two sizes tell the two parts apart; the renders after earlier estimates correct
    # what is left (_render_learned).
    share, share_other = (quarter / full) ** 2, (other / full) ** 2
    if other == quarter:
        raw = took / share
    else:
        grows = max(0.0, (again - took) / (share_other - share))
        raw = max(took, again, took - grows * share + grows)
    _render_log("estimate-2", key, raw)
    factor, learned = _render_learned(key[0])
    return [round(raw * factor, 2), frames, learned]


# The x264 of an ffmpeg program: its preset veryfast with a constant rate factor one step under
# Blender's (which encodes with preset medium, 18 frames a key frame, no B-frames) gives the same
# picture (PSNR against the frames within 0.2 dB) in a file 10-20 % smaller, 2-3x faster: 720p,
# 48 frames: 1.7 s -> 0.75 s. Lossless: QP 0 in YUV 4:4:4, as Blender does.
_X264_CRF = {"lossless": 0, "high": 19, "medium": 22, "low": 25}


def _ffmpeg_program():
    """The ffmpeg program for videos, None for Blender's own encoder. BLENDER_AI_FIRST_FFMPEG:
    a path to one, or 0 for Blender's always."""
    import shutil
    chosen = os.environ.get("BLENDER_AI_FIRST_FFMPEG", "")
    if chosen.lower() in ("0", "off", "no", "blender"):
        return None
    return shutil.which(chosen or "ffmpeg")


def _png_kind(path):
    """(bit depth, color type) from the head of a PNG file, None for another file."""
    with open(path, "rb") as fh:
        head = fh.read(26)
    if len(head) < 26 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return head[24], head[25]


def _encode_ffmpeg(directory, names, video, fps, quality):
    """The frames into an H.264 MP4 with an ffmpeg program, fed through a pipe in their order.
    False when there is none, or the frames or file are of a kind Blender's encoder treats its
    own way (no .mp4 ending: it adds one), or the program fails (built without libx264): then
    Blender's encoder does it."""
    import fractions
    import subprocess
    import tempfile
    program = _ffmpeg_program()
    kind = _png_kind(os.path.join(directory, names[0]))
    if program is None or kind is None or not video.lower().endswith(".mp4"):
        return False
    rate = fractions.Fraction(fps).limit_denominator(1001)
    crf = _X264_CRF[quality]
    command = [program, "-v", "error", "-y", "-f", "image2pipe", "-c:v", "png",
               "-framerate", "{:d}/{:d}".format(rate.numerator, rate.denominator), "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast"]
    command += (["-qp", "0", "-pix_fmt", "yuv444p"] if crf == 0 else
                ["-crf", str(crf), "-pix_fmt", "yuv420p"])
    # The colors as Blender writes them: BT.709, limited range, and said so in the file. Frames
    # with an alpha channel (gray or color) lie on black, as in Blender's.
    command += ["-vf", ("premultiply=inplace=1," if kind[1] in (4, 6) else "") +
                "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                "-f", "mp4", video]
    os.makedirs(os.path.dirname(os.path.abspath(video)), exist_ok=True)
    with tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                       stderr=errors)
        except OSError:
            return False
        stopped = False
        try:
            for name in names:
                if _cancelled():
                    stopped = True
                    break
                with open(os.path.join(directory, name), "rb") as fh:
                    process.stdin.write(fh.read())
        except (BrokenPipeError, OSError):
            pass
        finally:
            with contextlib.suppress(OSError):
                process.stdin.close()
            if stopped:
                process.kill()
            code = process.wait()
    if stopped:
        with contextlib.suppress(OSError):
            os.remove(video)
        raise RuntimeError("stopped: the video was not finished")
    if code != 0:
        with contextlib.suppress(OSError):
            os.remove(video)
        return False
    return True


def aif_encode(directory, video, fps=None, quality="high", audio=None, prores=False):
    """Cut the frames into a video inside Blender, in the size of the frames, with the titles of
    the scene over them (title_card, subtitles, lower_third, credits): .mp4 .mov .mkv H.264,
    .webm VP9 (see-through where the frames are), .gif (no sound, at most 640 wide by
    quality). Needs a Blender with FFmpeg, but for GIF. quality lossless high medium low;
    audio: a sound file underneath; prores: a .mov in ProRes (4444 with alpha), from 4.5."""
    import tempfile
    rates = {"lossless": 'LOSSLESS', "high": 'HIGH', "medium": 'MEDIUM', "low": 'LOW'}
    if quality not in rates:
        raise ValueError("quality is {:s}, not {!r}".format(" ".join(rates), quality))
    ending = os.path.splitext(video)[1].lower()
    gif = ending == ".gif"
    if ending not in (".mp4", ".mov", ".mkv", ".webm", ".gif"):
        raise ValueError("a video is .mp4 .mov .mkv .webm or .gif, not {:s}".format(
            ending or "without an ending"))
    if not gif and not bpy.app.build_options.codec_ffmpeg:
        raise RuntimeError("This Blender was built without FFmpeg: video FILE.gif works without")
    if audio is not None and gif:
        raise ValueError("a GIF has no sound: .mp4 or .webm with --audio")
    if prores and ending != ".mov":
        raise ValueError("--prores makes a .mov, not {:s}".format(ending))
    if prores and 'PRORES' not in [item.identifier for item in
                                   _ffmpeg_codecs(bpy.context.scene)]:
        raise RuntimeError("this Blender has no ProRes (it came with Blender 4.5): a .mov in "
                           "H.264 without --prores, a .webm keeps alpha")
    if audio is not None and not os.path.isfile(audio):
        raise FileNotFoundError("no sound file {:s}".format(audio))
    if audio is not None and not bpy.app.build_options.audaspace:
        # The bpy module of Blender 4.2 has no sound.
        raise RuntimeError("this Blender has no sound (built without Audaspace): make the video "
                           "without --audio, then ffmpeg -i FILM -i SOUND -c:v copy -shortest OUT")
    source = bpy.context.scene
    names = _frames_of_scene(directory)
    width, height = _picture_size(os.path.join(directory, names[0]))
    if (width % 2 or height % 2) and not gif:
        # H.264 takes no odd size. Said here with the way out, before a scene is made for it.
        raise RuntimeError("frames are {:d}x{:d}, a video needs an even width and height: "
                           "render_setup() rounds them".format(width, height))
    made = _frames_made(directory)
    rate = fps or (made["fps"] if made else source.render.fps / source.render.fps_base)
    # Frames alone into an .mp4: an ffmpeg program, faster; titles, sound, ProRes: Blender's.
    if (audio is None and not prores and not _title_list(source)
            and _encode_ffmpeg(directory, names, video, rate, quality)):
        return len(names)
    scene = bpy.data.scenes.new("Edit")
    try:
        scene.render.resolution_x = width
        scene.render.resolution_y = height
        scene.render.resolution_percentage = 100
        _set_fps(scene.render, rate)
        scene.frame_start = 1
        scene.frame_end = len(names)
        scene.view_settings.view_transform = 'Standard'
        editor = scene.sequence_editor_create()
        strip = _strips(editor).new_image("Frames", os.path.join(directory, names[0]), 1, 1)
        for name in names[1:]:
            strip.elements.append(name)
        _titles_into(scene, source, height, made["factor"] if made else 1)
        image = scene.render.image_settings
        if gif:
            with tempfile.TemporaryDirectory() as folder:
                if hasattr(image, "media_type"):
                    image.media_type = 'IMAGE'
                image.file_format = 'PNG'
                image.color_mode = 'RGB'
                scene.render.filepath = os.path.join(folder, "####")
                bpy.ops.render.render(animation=True, scene=scene.name)
                import numpy as np
                wide = min(width, _GIF_WIDTH[quality])
                frames = [np.clip(_shrink(aif_pixels(os.path.join(folder, name))[:, :, :3],
                                          wide) * 255 + 0.5, 0, 255).astype(np.uint8)
                          for name in sorted(os.listdir(folder)) if name.endswith(".png")]
            _gif_write(video, frames, rate)
            return len(names)
        _video_format(scene, video, rates[quality],
                      ending in (".webm", ".mov") and _frames_alpha(
                          os.path.join(directory, names[0])), prores)
        if audio is not None:
            _strips(editor).new_sound("Sound", audio, 2, 1)
            scene.render.ffmpeg.audio_codec = 'AAC' if ending != ".webm" else 'OPUS'
        scene.render.filepath = video
        bpy.ops.render.render(animation=True, scene=scene.name)
    finally:
        bpy.data.scenes.remove(scene)
    return len(names)


def _strip_frames(strip):
    """How many frames a strip of the sequencer shows: .duration from Blender 5.1,
    frame_final_duration before."""
    return strip.duration if hasattr(strip, "duration") else strip.frame_final_duration


def _concat_ffmpeg(clips, video, audio, ramp, quality):
    """aif_concat with an ffmpeg program: the same film (each part fitted into the size of the
    first, its own sound kept, out of black and back over ramp frames, audio under all of
    it) many times faster than Blender's sequencer, which took over four minutes for a film
    of five (720p), longer than a step may run. clips: [(path, size, frames, fps)]. Returns
    the frames of the film; 0 when there is no program, the file is no .mp4, or it fails:
    then Blender cuts it."""
    import subprocess
    import tempfile
    import time
    program = _ffmpeg_program()
    if program is None or not video.lower().endswith(".mp4"):
        return 0
    (width, height), rate = clips[0][1], clips[0][3]
    command = [program, "-v", "error", "-y"]
    voices = []
    for path, _size, _frames, _fps in clips:
        command += ["-i", path]
        try:
            said = subprocess.run([program, "-hide_banner", "-i", path], capture_output=True,
                                  text=True, errors="replace", timeout=30).stderr
        except (OSError, subprocess.SubprocessError):
            return 0
        voices.append(bool(re.search(r"Stream #\d+:\d+.*: Audio:", said)))
    if audio is not None:
        command += ["-i", audio]
    heard = audio is not None or any(voices)
    alike = "aformat=sample_rates=48000:channel_layouts=stereo"
    parts, joined, total = [], "", 0
    for index, (_path, _size, frames, _fps) in enumerate(clips):
        seconds = frames / rate
        count = min(ramp, frames // 2)
        picture = ("[{i}:v]fps={r:.6f},trim=end_frame={n},setpts=PTS-STARTPTS,"
                   "scale={w}:{h}:force_original_aspect_ratio=decrease,"
                   "pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1").format(
                       i=index, r=rate, n=frames, w=width, h=height)
        if count:
            picture += ",fade=t=in:s=0:n={c},fade=t=out:s={s}:n={c}".format(
                c=count, s=frames - 1 - count)
        parts.append(picture + "[v{:d}]".format(index))
        joined += "[v{:d}]".format(index)
        if heard:
            if voices[index]:
                voice = "[{:d}:a]{:s},atrim=0:{:.6f},apad=whole_dur={:.6f}".format(
                    index, alike, seconds, seconds)
                if count:
                    voice += ",afade=t=in:st=0:d={d:.6f},afade=t=out:st={s:.6f}:d={d:.6f}".format(
                        d=count / rate, s=seconds - count / rate)
            else:
                voice = "anullsrc=r=48000:cl=stereo,atrim=0:{:.6f}".format(seconds)
            parts.append(voice + "[a{:d}]".format(index))
            joined += "[a{:d}]".format(index)
        total += frames
    parts.append(joined + "concat=n={:d}:v=1:a={:d}[film]{:s}".format(
        len(clips), int(heard), "[voice]" if heard else ""))
    sound = "[voice]"
    if audio is not None:
        seconds = total / rate
        count = min(ramp, total // 2)
        under = "[{:d}:a]{:s},atrim=0:{:.6f}".format(len(clips), alike, seconds)
        if count:
            under += ",afade=t=out:st={:.6f}:d={:.6f}".format(seconds - count / rate,
                                                              count / rate)
        parts.append(under + "[under]")
        parts.append("[voice][under]amix=inputs=2:duration=first:normalize=0[sound]")
        sound = "[sound]"
    crf = _X264_CRF[quality]
    command += ["-filter_complex", ";".join(parts), "-map", "[film]"]
    if heard:
        command += ["-map", sound, "-c:a", "aac", "-b:a", "192k"]
    command += ["-c:v", "libx264", "-preset", "veryfast"]
    command += (["-qp", "0", "-pix_fmt", "yuv444p"] if crf == 0 else
                ["-crf", str(crf), "-pix_fmt", "yuv420p"])
    command += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-color_range", "tv", "-f", "mp4", video]
    os.makedirs(os.path.dirname(os.path.abspath(video)), exist_ok=True)
    with tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=errors)
        except OSError:
            return 0
        stopped = False
        while process.poll() is None:
            if _cancelled():
                stopped = True
                process.kill()
                break
            time.sleep(0.1)
        code = process.wait()
    if stopped or code != 0:
        with contextlib.suppress(OSError):
            os.remove(video)
        if stopped:
            raise RuntimeError("stopped: the film was not finished")
        return 0
    return total


def aif_concat(videos, video, audio=None, fade=0.0, quality="high"):
    """Videos one after the other in one file: a film of scenes that were each built, rendered
    and cut on their own (video DIR FILE keeps the titles of each). The size and frame rate
    of the first; each keeps its sound; audio: a sound file under all of it; fade: seconds
    each part comes out of black and goes back into it. .mp4 .mov .mkv .webm. Returns
    [frames, seconds, parts]."""
    rates = {"lossless": 'LOSSLESS', "high": 'HIGH', "medium": 'MEDIUM', "low": 'LOW'}
    if quality not in rates:
        raise ValueError("quality is {:s}, not {!r}".format(" ".join(rates), quality))
    ending = os.path.splitext(video)[1].lower()
    if ending not in (".mp4", ".mov", ".mkv", ".webm"):
        raise ValueError("concat makes .mp4 .mov .mkv or .webm, not {:s}".format(
            ending or "a file without an ending"))
    if not bpy.app.build_options.codec_ffmpeg:
        raise RuntimeError("This Blender was built without FFmpeg: it cannot read or write videos")
    if not videos:
        raise ValueError("concat: no videos to join")
    if isinstance(fade, bool) or not isinstance(fade, (int, float)) or fade < 0:
        raise ValueError("concat: --fade is seconds, 0 or more, not {!r}".format(fade))
    sound = bool(getattr(bpy.app.build_options, "audaspace", True))
    if audio is not None and not os.path.isfile(audio):
        raise FileNotFoundError("no sound file {:s}".format(audio))
    if audio is not None and not sound:
        raise RuntimeError("this Blender has no sound (built without Audaspace): concat without "
                           "--audio, then ffmpeg -i FILM -i SOUND -c:v copy -shortest OUT")
    clips = []
    for path in videos:
        if not os.path.isfile(path):
            raise FileNotFoundError("no video {:s}".format(path))
        if os.path.abspath(path) == os.path.abspath(video):
            raise ValueError("concat: {:s} is one of the videos and the file to write: another "
                             "name for the film".format(os.path.basename(video)))
        clip = bpy.data.movieclips.load(os.path.abspath(path))
        try:
            clips.append((os.path.abspath(path), tuple(clip.size), clip.frame_duration,
                          float(clip.fps)))
        finally:
            bpy.data.movieclips.remove(clip)
        if not clips[-1][2] or not clips[-1][1][0]:
            raise ValueError("{:s}: no frames to read".format(path))
    (width, height), rate = clips[0][1], clips[0][3]
    other = next((c for c in clips if abs(c[3] - rate) > 0.01), None)
    if other is not None:
        raise ValueError("concat: {:s} has {:g} frames a second, {:s} has {:g}: make them alike "
                         "(video DIR FILE --fps {:g})".format(
                             os.path.basename(other[0]), other[3],
                             os.path.basename(clips[0][0]), rate, rate))
    ramp = int(round(fade * rate))
    made = _concat_ffmpeg(clips, video, audio, ramp, quality)
    if made:
        return [made, round(made / rate, 2), len(clips)]
    scene = bpy.data.scenes.new("Edit")
    try:
        scene.render.resolution_x, scene.render.resolution_y = width, height
        scene.render.resolution_percentage = 100
        _set_fps(scene.render, rate)
        scene.view_settings.view_transform = 'Standard'
        editor = scene.sequence_editor_create()
        strips = _strips(editor)
        at, heard = 1, audio is not None
        for index, (path, _size, length, _fps) in enumerate(clips):
            try:
                strip = strips.new_movie("Part {:d}".format(index + 1), path, 1, at,
                                         fit_method='FIT')
            except TypeError:
                strip = strips.new_movie("Part {:d}".format(index + 1), path, 1, at)
            length = _strip_frames(strip) or length
            voice = None
            if sound:
                # Its own sound, if it has any: a film without sound gives no strip.
                try:
                    voice = strips.new_sound("Sound {:d}".format(index + 1), path, 2, at)
                except RuntimeError:
                    voice = None
                if voice is not None and not _strip_frames(voice):
                    strips.remove(voice)
                    voice = None
            heard = heard or voice is not None
            count = min(ramp, length // 2)
            if count:
                for frame, value in ((at, 0.0), (at + count, 1.0),
                                     (at + length - 1 - count, 1.0), (at + length - 1, 0.0)):
                    strip.blend_alpha = value
                    strip.keyframe_insert("blend_alpha", frame=frame)
                    if voice is not None:
                        voice.volume = value
                        voice.keyframe_insert("volume", frame=frame)
            at += length
        scene.frame_start, scene.frame_end = 1, at - 1
        if audio is not None:
            under = strips.new_sound("Music", audio, 3, 1)
            count = min(ramp, (at - 1) // 2)
            if count:
                for frame, value in ((at - 1 - count, 1.0), (at - 1, 0.0)):
                    under.volume = value
                    under.keyframe_insert("volume", frame=frame)
        _video_format(scene, video, rates[quality], False)
        if heard:
            scene.render.ffmpeg.audio_codec = 'AAC' if ending != ".webm" else 'OPUS'
        os.makedirs(os.path.dirname(os.path.abspath(video)), exist_ok=True)
        scene.render.filepath = video
        bpy.ops.render.render(animation=True, scene=scene.name)
        frames = at - 1
    finally:
        bpy.data.scenes.remove(scene)
    return [frames, round(frames / rate, 2), len(clips)]


