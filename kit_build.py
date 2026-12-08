# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# build_scene(): a scene from a description, as `build FILE` reads it from YAML or JSON. Every part
# is a call of a helper above, in a fixed order; build returns those calls as code.
_BUILD_ORDER = ("frames", "fps", "render", "world", "hdri", "sky", "materials", "objects",
                "camera", "steps", "shots", "frame", "post", "bake", "accept")
# Helpers that make an object: an entry of objects names one with its first argument.
_BUILD_MAKERS = ("add", "text", "lathe", "tube", "curve", "extrude", "mesh", "load", "light")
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
        self.lines.append(line)
        return result

    def entry(self, where, entry, choices):
        """(helper, its first argument, the rest) of {helper: value, key: value, ...}."""
        if not isinstance(entry, dict):
            raise ValueError("{:s}: give {{helper: value, ...}}, not {!r}".format(where, entry))
        found = [k for k in entry if k in choices]
        if len(found) != 1:
            raise ValueError("{:s}: name one of {:s}, not {:s}".format(
                where, " ".join(choices), " ".join(found) if found else "none"))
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
