"""kit_95_api.py (kit part, loaded with the other kit_*.py parts).

API lookup behind the command api.
"""

# -----------------------------------------------------------------------------
# For the command api of client.py: the Python API of the Blender that runs, looked up instead
# of remembered. Blender 5 renamed and removed much of what an agent knows from 4.x, and a step
# that fails on a wrong name costs a trace and a second try.

# An answer is cut after so many lines or characters, whichever comes first, with "N more".
# 2500 characters are about 600 tokens, about what a step that fails on a wrong name costs with
# its trace and the second try. All inputs of the Principled BSDF fit (1438); --grep narrows a
# type with more properties.
_API_LINES = 50
_API_CHARS = 2500
# Enum items shown in a list of properties, and for one property alone: all, there are 83
# modifier types.
_API_ITEMS = 10
_API_ITEMS_ONE = 120
# Types of Blender's own interface (WM_OT_, VIEW3D_PT_ ...): no code of the agent needs them.
_API_UI = re.compile(r"[A-Z0-9]+_[A-Z]{2,3}_")
# Subtypes that change what a number means, in a word. The others are said as they are.
_API_SUBTYPES = {"ANGLE": "radians", "EULER": "radians", "COLOR": "linear-color",
                 "COLOR_GAMMA": "srgb-color", "NONE": "", "UNSIGNED": "", "BYTE_STRING": ""}
# The node tree for the prefix of a node type. The other kinds are tried after it.
_API_TREES = (("ShaderNode", "ShaderNodeTree"), ("CompositorNode", "CompositorNodeTree"),
              ("TextureNode", "TextureNodeTree"), ("GeometryNode", "GeometryNodeTree"),
              ("FunctionNode", "GeometryNodeTree"))
# Node trees made for one answer by kind, removed when it is done: nothing of them stays in
# the file.
_api_trees = {}
# The types that pointers defined in Python lead to, by the pointer of the property, for one
# answer (see _api_props).
_api_targets = {}


def _api_short(text, width=90):
    """The first line of a description, cut to the width."""
    text = (text or "").strip().split("\n")[0]
    return text if len(text) <= width else text[:width - 3].rstrip() + "..."


def _api_num(value):
    """A number as short as it stays readable: 0.5, 1e-05, 3, True."""
    if isinstance(value, float):
        text = "{:.4g}".format(value)
        return "0" if text == "-0" else text
    return str(value)


def _api_literal(value):
    """A value as Python, long arrays in short: 'text', 0.5, (0, 0, 1), (0,)*16, identity."""
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, (set, frozenset)):
        return "{" + ", ".join(repr(item) for item in sorted(value)) + "}" if value else "set()"
    try:
        rows = list(value)
    except TypeError:
        return _api_num(value)
    # A matrix comes as rows.
    flat = [item for row in rows for item in (row if hasattr(row, "__iter__") else [row])]
    side = math.isqrt(len(flat))
    if len(flat) > 4 and side * side == len(flat) and flat == [
            float(i % (side + 1) == 0) for i in range(len(flat))]:
        return "identity"
    if len(flat) > 4 and len(set(flat)) == 1:
        return "({:s},)*{:d}".format(_api_num(flat[0]), len(flat))
    shown = ", ".join(_api_num(item) for item in flat[:4])
    return "(" + shown + (", ...)" if len(flat) > 4 else ",)" if len(flat) == 1 else ")")


def _api_join(items):
    """Enum items in braces: {A B C}, quoted when one has a space ('AgX - Punchy')."""
    if any(" " in item for item in items):
        return "{" + ", ".join(repr(item) for item in items) + "}"
    return "{" + " ".join(items) + "}"


def _api_props(rna):
    """The properties of a type that can be read without harm: not rna_type, and of the
    pointers that an add-on defined in Python only those whose type Blender still has.

    An add-on that is turned off, or registers its types again when a file is read, leaves such
    a pointer to the freed type: reading its fixed_type ends Blender (WindowManager.addon_tags
    of the extensions). Its type is taken from its definition in Python instead."""
    cls = getattr(bpy.types, rna.identifier, None)
    props = []
    for prop in rna.properties:
        if prop.identifier == "rna_type":
            continue
        if getattr(prop, "is_runtime", False) and prop.type in ('POINTER', 'COLLECTION'):
            kind = None
            for klass in cls.__mro__ if cls is not None else ():
                found = vars(klass).get(prop.identifier) or vars(klass).get(
                    "__annotations__", {}).get(prop.identifier)
                kind = getattr(found, "keywords", {}).get("type")
                if kind is not None:
                    break
            if not getattr(kind, "is_registered", False):
                continue
            _api_targets[prop.as_pointer()] = kind.bl_rna
        props.append(prop)
    return props


def _api_fixed(prop):
    """The type a pointer or collection leads to, None if it is not known."""
    if getattr(prop, "is_runtime", False):
        return _api_targets.get(prop.as_pointer())
    return prop.fixed_type


def _api_type(prop):
    """What a property holds: bool, float[3] radians, enum, Object, FCurve[]."""
    kind = prop.type
    if kind in ('POINTER', 'COLLECTION'):
        target = _api_fixed(prop)
        return (target.identifier if target else "struct") + ("[]" if kind == 'COLLECTION' else "")
    if kind == 'ENUM':
        return "set" if prop.is_enum_flag else "enum"
    text = {"BOOLEAN": "bool", "INT": "int", "FLOAT": "float", "STRING": "str"}.get(
        kind, kind.lower())
    if kind != 'STRING' and getattr(prop, "is_array", prop.array_length > 0):
        sizes = [size for size in prop.array_dimensions if size] or [prop.array_length or ""]
        text += "".join("[{}]".format(size) for size in sizes)
    subtype = _API_SUBTYPES.get(prop.subtype, prop.subtype.lower())
    return text + (" " + subtype if subtype else "")


def _api_range(prop):
    """' 0..1', ' >=0' or '': the limits Blender holds a number to."""
    if prop.type not in ('INT', 'FLOAT'):
        return ""
    # The limits of the type itself say nothing.
    big = 2 ** 31 - 1 if prop.type == 'INT' else 1e38
    low = prop.hard_min if prop.hard_min > -big else None
    high = prop.hard_max if prop.hard_max < big else None
    if low is not None and high is not None:
        return " {:s}..{:s}".format(_api_num(low), _api_num(high))
    if low is not None:
        return " >=" + _api_num(low)
    return " <=" + _api_num(high) if high is not None else ""


def _api_deprecated(prop, short=False):
    """' DEPRECATED since 5.0, removed in 6.0: what to use instead', '' for a property that is
    not. Blender 5 says so in its RNA, older ones do not."""
    if not getattr(prop, "is_deprecated", False):
        return ""
    if short:
        return " DEPRECATED"
    since, gone = (".".join(str(number) for number in tuple(version)[:2]) for version in (
        prop.deprecated_version, prop.deprecated_removal_version))
    return " DEPRECATED since {:s}, removed in {:s}: {:s}".format(
        since, gone, _api_short(prop.deprecated_note, 70))


def _api_live_items(owner, name, flag=False, call=None):
    """The enum items that work on a live struct. Blender fills some lists in only when it is
    asked with a context: bl_rna names EEVEE alone as RenderSettings.engine. A value that is no
    item is refused with all items in the message, and nothing changes. None if that fails.
    `call`: instead of setting owner.name, call it with the value that is no item."""
    import ast
    import warnings
    bad = {"__aif__"} if flag else "__aif__"
    try:
        with warnings.catch_warnings():
            # Of a deprecated property: the agent asked about it, it did not use it.
            warnings.simplefilter("ignore")
            if call is None:
                setattr(owner, name, bad)
            else:
                call(bad)
    except (TypeError, ValueError) as ex:
        # Only the refusal of this value lists the items of this property.
        match = re.search(r"__aif__.* not found in (\(.*\))", str(ex))
        try:
            items = ast.literal_eval(match.group(1)) if match else None
        except (ValueError, SyntaxError):
            items = None
        if items is not None:
            # One item comes without a comma: ('VIEWER').
            return [items] if isinstance(items, str) else list(items)
    except Exception:  # noqa: BLE001, a struct that refuses in another way has no list for us
        pass
    return None


def _api_call_items(owner, func, param):
    """The items of an enum parameter of a function that work, from a call that Blender refuses
    before the function runs: the parameter gets a value that is no item, the required ones
    before it stand-ins of their type."""
    method = getattr(owner, func.identifier, None) if owner is not None else None
    if method is None or not func.use_self:
        return None
    values = {}
    for other in func.parameters:
        if other.identifier == param.identifier:
            break
        if other.is_output or not other.is_required:
            continue
        if other.type == 'ENUM':
            value = set() if other.is_enum_flag else next(
                (item.identifier for item in other.enum_items), None)
        else:
            value = {"STRING": "", "INT": 0, "FLOAT": 0.0, "BOOLEAN": False}.get(other.type)
        if value is None:
            # A pointer: no stand-in that would not do something.
            return None
        if getattr(other, "is_array", False) and other.array_length:
            value = [value] * other.array_length
        values[other.identifier] = value
    return _api_live_items(None, None, param.is_enum_flag, lambda bad: method(
        **values, **{param.identifier: bad}))


def _api_items(prop, owner, limit):
    """(' {A B C}', items): the enum items of a property, those that work on the live struct
    when there is one, and the ones that need other settings of it."""
    static = [item.identifier for item in prop.enum_items]
    live = None
    if owner is not None and not prop.is_readonly:
        live = _api_live_items(owner, prop.identifier, prop.is_enum_flag)
    items = live or static
    # A list of one item (DEFAULT, NONE) stands in for one that Blender fills in when asked.
    other = [item for item in static if item not in items] if live and len(static) > 1 else []
    text = " " + _api_join(items[:limit])
    if len(items) > limit:
        text = text[:-1] + " +{:d} more}}".format(len(items) - limit)
    if other and limit < _API_ITEMS_ONE:
        text += " (+{:d} with other settings)".format(len(other))
    elif other:
        text += " (with other settings: {:s}{:s})".format(
            " ".join(other[:limit]), " ..." if len(other) > limit else "")
    return text, items


def _api_value(prop, value):
    """' =value' of a property: an enum item as it is, else Python."""
    if prop.type == 'ENUM' and isinstance(value, str) and " " not in value:
        return " =" + value if value else ""
    return " =" + _api_literal(value)


def _api_default(prop, items=None):
    """' =value' of a property that can be set, '' when it has none worth saying."""
    if prop.is_readonly or prop.type in ('POINTER', 'COLLECTION'):
        return ""
    if prop.type == 'ENUM':
        if prop.is_enum_flag:
            return _api_value(prop, set(prop.default_flag)) if prop.default_flag else ""
        # The default of a list that Blender fills in can be no item of it.
        value = prop.default
        return _api_value(prop, value) if value and (items is None or value in items) else ""
    if prop.type == 'STRING':
        return " =" + repr(prop.default) if prop.default else ""
    if getattr(prop, "is_array", prop.array_length > 0):
        return " =" + _api_literal(prop.default_array)
    return " =" + _api_num(prop.default)


def _api_prop(prop, live, one=False, fresh=None):
    """One line on a property: name: type {items} =default range ro DEPRECATED.

    live(): a struct of the type that exists, or None, for enum items Blender fills in when
    asked. fresh: a struct just made, its values are the defaults (those of a node can be other
    than the ones RNA names). one: the property alone, with all its items."""
    text = prop.identifier + ": " + _api_type(prop)
    items = None
    if prop.type == 'ENUM':
        listed, items = _api_items(prop, live() if not prop.is_readonly else None,
                                   _API_ITEMS_ONE if one else _API_ITEMS)
        text += listed
    elif prop.type == 'COLLECTION' and prop.srna is not None and len(prop.srna.functions):
        # What adds to the collection and removes from it: new() of fcurves.
        text += " (" + " ".join(func.identifier for func in prop.srna.functions) + ")"
    if fresh is not None and not prop.is_readonly and prop.type not in ('POINTER', 'COLLECTION'):
        text += _api_value(prop, getattr(fresh, prop.identifier))
    else:
        text += _api_default(prop, items)
    text += _api_range(prop)
    if prop.is_readonly and prop.type != 'COLLECTION':
        text += " ro"
    return text + _api_deprecated(prop)


def _api_param(param, items):
    """'name' of a required parameter, 'name=default' of another one."""
    name = param.identifier
    if param.is_required:
        return name
    if param.type in ('POINTER', 'COLLECTION'):
        return name + "=None"
    if param.type == 'STRING':
        return name + "=" + repr(param.default)
    default = _api_default(param, items)
    return name + ("=" + default[2:] if default else "")


def _api_signature(func, live, enums=None):
    """'new(data_path, index=0) -> FCurve' of an RNA function. enums gets (name, items) of its
    enum parameters, the items that work on the live struct when there is one."""
    args, outputs = [], []
    for param in func.parameters:
        if param.is_output:
            outputs.append(_api_type(param))
            continue
        items = None
        if param.type == 'ENUM':
            items = _api_call_items(live(), func, param) or [
                item.identifier for item in param.enum_items]
            if enums is not None:
                enums.append((param.identifier, items))
        args.append(_api_param(param, items))
    text = func.identifier + "(" + ", ".join(args) + ")"
    if outputs:
        text += " -> " + ", ".join(outputs)
    return text + ("" if func.use_self else " (of the class)")


def _api_python(cls, rna, inherited=False):
    """[(name, line)] of what Blender's own Python adds to a type, which RNA does not list:
    Mesh.from_pydata(), Object.children. inherited: of its base types too."""
    import inspect
    known = {prop.identifier for prop in rna.properties} | {
        func.identifier for func in rna.functions} | {"bl_rna"}
    found = []
    for klass in cls.__mro__ if inherited else (cls,):
        if klass is bpy.types.bpy_struct or klass is object:
            break
        for name, value in vars(klass).items():
            if name.startswith("_") or name in known or name in dict(found):
                continue
            if isinstance(value, (staticmethod, classmethod)):
                value = value.__func__
            if inspect.isfunction(value):
                try:
                    signature = re.sub(r"^\((self|cls)(, )?", "(", str(inspect.signature(value)))
                except (TypeError, ValueError):
                    signature = "(...)"
                found.append((name, name + signature))
            elif isinstance(value, property):
                found.append((name, name + ": python" + (" ro" if value.fset is None else "")))
    return found


def _api_match(grep, *names):
    """True when a name has the text, "emission color" matches emission_color too."""
    texts = {grep, grep.replace(" ", "_")}
    return any(text in name.lower() for name in names if name for text in texts)


def _api_lazy(find):
    """find() once, when it is asked for, then its value again."""
    found = []

    def get():
        if not found:
            found.append(find())
        return found[0]
    return get


def _api_tree(kind):
    """A node tree of the kind for this answer only, removed when it is done."""
    if kind not in _api_trees:
        _api_trees[kind] = bpy.data.node_groups.new(".aif-api", kind)
    return _api_trees[kind]


def _api_ids():
    """The data-blocks of the file, as their pointers."""
    return {block.as_pointer() for prop in bpy.data.bl_rna.properties
            if prop.type == 'COLLECTION' for block in getattr(bpy.data, prop.identifier)}


def _api_cleanup(before):
    """Remove the trees of this answer and what their nodes added (String to Curves loads a
    font): every data-block that was not there before."""
    _api_targets.clear()
    while _api_trees:
        bpy.data.node_groups.remove(_api_trees.popitem()[1])
    added = [block for prop in bpy.data.bl_rna.properties if prop.type == 'COLLECTION'
             for block in getattr(bpy.data, prop.identifier) if block.as_pointer() not in before]
    if added:
        bpy.data.batch_remove(set(added))


def _api_instance(rna):
    """A struct of the type that exists in the file, for the enum items that work on it. None
    if none is found. Searched along pointers from the scene and the first item of each kind of
    data; for the types of nodes from a geometry node tree of its own, which takes every kind
    of socket."""
    cls = getattr(bpy.types, rna.identifier, None)
    if cls is None:
        return None
    roots = []
    if "Node" in rna.identifier:
        tree = _api_tree("GeometryNodeTree")
        tree.interface.new_socket("Value", in_out='INPUT', socket_type='NodeSocketFloat')
        tree.nodes.new("GeometryNodeSetPosition")
        roots.append(tree)
    context = bpy.context
    roots += [context.scene, context.view_layer, context.preferences]
    for prop in bpy.data.bl_rna.properties:
        data = getattr(bpy.data, prop.identifier) if prop.type == 'COLLECTION' else None
        if data is not None and len(data):
            roots.append(data[0])
    queue, seen = [root for root in roots if root is not None], set()
    old = bpy.app.version < (5, 0, 0)
    while queue:
        item = queue.pop(0)
        if isinstance(item, cls):
            return item
        kind = item.bl_rna.identifier
        if kind in seen or old and isinstance(item, bpy.types.Paint):
            # Before Blender 5 the paint settings of a mode not used yet (UvSculpt.palette in
            # 4.2) hold pointers whose reading crashes Blender.
            continue
        seen.add(kind)
        for prop in _api_props(item.bl_rna):
            target = _api_fixed(prop) if prop.type in ('POINTER', 'COLLECTION') else None
            target = target.identifier if target is not None else ""
            # The depsgraph makes what it lists when asked, and deprecated ones warn.
            if not target or target.startswith("Depsgraph") or getattr(
                    prop, "is_deprecated", False):
                continue
            try:
                value = getattr(item, prop.identifier)
                if prop.type == 'COLLECTION':
                    value = value[0] if len(value) else None
            except Exception:  # noqa: BLE001, a pointer that can not be read leads nowhere
                continue
            if isinstance(value, bpy.types.bpy_struct):
                queue.append(value)
    return None


def _api_type_names():
    """The names of the types in bpy.types that code uses, not those of the interface."""
    return [name for name in dir(bpy.types) if not name.startswith("_") and not
            _API_UI.match(name) and hasattr(getattr(bpy.types, name), "bl_rna")]


def _api_op_names():
    return [module + "." + name for module in dir(bpy.ops)
            for name in dir(getattr(bpy.ops, module))]


def _api_close(word, names, limit=4):
    """', close: A B' with names like the word: the same but for case, those that have it in
    them (shortest first), the most alike. '' when none comes close."""
    import difflib
    lower = word.lower()
    by_case = {}
    for name in names:
        by_case.setdefault(name.lower(), name)
    found = [by_case[lower]] if lower in by_case else []
    found += sorted((name for name in by_case.values() if lower in name.lower()), key=len)
    found += [by_case[name] for name in difflib.get_close_matches(lower, list(by_case), limit)]
    found = list(dict.fromkeys(found))[:limit]
    return ", close: " + " ".join(found) if found else ""


def _api_find_type(name):
    """The RNA of the type of that name, or of the only one that has it but for case."""
    cls = getattr(bpy.types, name, None)
    if cls is None or not hasattr(cls, "bl_rna"):
        same = [other for other in _api_type_names() if other.lower() == name.lower()]
        cls = getattr(bpy.types, same[0]) if len(same) == 1 else None
    return cls.bl_rna if cls is not None else None


def _api_operator(name):
    """bpy.ops.module.name of 'module.name', None if Blender has no such operator. bpy.ops
    makes a wrapper for any name, only its listing says which exist."""
    module, _dot, function = name.partition(".")
    if not function or module not in dir(bpy.ops):
        return None
    ops = getattr(bpy.ops, module)
    return getattr(ops, function) if function in dir(ops) else None


def _api_title(rna, path=None):
    """'Scene(ID): description' of a type, 'Scene.eevee -> SceneEEVEE: ...' when the agent came
    by a pointer."""
    text = (path + " -> " if path else "") + rna.identifier
    if rna.base is not None:
        text += "(" + rna.base.identifier + ")"
    description = _api_short(rna.description, 80)
    return text + (": " + description if description else "")


def _api_struct(rna, live, grep, title, fresh=None):
    """(lines, tail) on a type: its own properties and functions, one tail line for what it
    inherits. With grep those with the text in their name, inherited or not. fresh: a struct of
    the type just made, whose values are the defaults."""
    cls = getattr(bpy.types, rna.identifier, None)
    base = None if grep else rna.base
    props = [prop for prop in _api_props(rna) if not (base and prop.identifier in base.properties)]
    funcs = [func for func in rna.functions if not (base and func.identifier in base.functions)]
    if fresh is not None:
        # Of a node only what code calls on it, not input_template() of its class.
        funcs = [func for func in funcs if func.use_self]
    python = _api_python(cls, rna, inherited=bool(grep)) if cls is not None else []
    if grep:
        props = [prop for prop in props if _api_match(grep, prop.identifier, prop.name)]
        funcs = [func for func in funcs if _api_match(grep, func.identifier)]
        python = [entry for entry in python if _api_match(grep, entry[0])]
    lines = [title]
    for prop in props:
        lines.append(_api_prop(prop, live, one=bool(grep) and len(props) <= 3, fresh=fresh))
        if grep and len(props) <= 3 and prop.description:
            # A few found: what they are for is worth its characters.
            lines.append("  " + _api_short(prop.description, 120))
    lines += [_api_signature(func, live) for func in funcs] + [line for _name, line in python]
    tail = []
    if base is not None:
        count = len([prop for prop in base.properties if prop.identifier != "rna_type"])
        tail.append("+ {:d} props, {:d} functions of {:s}: api {:s}".format(
            count, len(base.functions), base.identifier, base.identifier))
    return lines, tail


def _api_sockets(sockets, grep):
    """A line per socket: name: type =default, 'off' when its node does not use it now. With
    their index when names repeat (the inputs of Math are all Value)."""
    names = [socket.name for socket in sockets]
    numbered = len(set(names)) < len(names)
    lines = []
    for index, socket in enumerate(sockets):
        if grep and not _api_match(grep, socket.name, socket.identifier):
            continue
        kind = socket.bl_idname.replace("NodeSocket", "", 1) or socket.type.lower()
        text = ("[{:d}] ".format(index) if numbered else "") + socket.name + ": " + kind
        if socket.type == 'MENU':
            # Its items are those of the node, set by name: inputs["Type"].default_value = "Bloom".
            items = _api_live_items(socket, "default_value")
            text += " " + _api_join(items) if items else ""
        value = getattr(socket, "default_value", None)
        if value is not None and not isinstance(value, bpy.types.bpy_struct):
            text += " =" + _api_literal(value)
        if not socket.enabled:
            text += " off"
        lines.append(text)
    return lines


def _api_node(rna):
    """A new node of the type in a tree of this answer, None for a type that is no node of its
    own (ShaderNode) or fits no tree."""
    name = rna.identifier
    kinds = [tree for prefix, tree in _API_TREES if name.startswith(prefix)]
    for kind in dict.fromkeys(kinds + [tree for _prefix, tree in _API_TREES]):
        try:
            return _api_tree(kind).nodes.new(name)
        except RuntimeError as ex:
            if "undefined" in str(ex):
                return None
    return None


def _api_node_lines(rna, node, grep):
    """(lines, tail) on a node type: its settings with the values a new node has (RNA can name
    other defaults), its inputs and outputs as a new node has them."""
    title = '{:s}({:s}) "{:s}": {:s}'.format(rna.identifier, rna.base.identifier, rna.name,
                                             _api_short(rna.description, 70))
    lines, tail = _api_struct(rna, lambda: node, grep, title, fresh=node)
    inputs, outputs = _api_sockets(node.inputs, grep), _api_sockets(node.outputs, grep)
    lines += (["inputs:"] + inputs if inputs else []) + (["outputs:"] + outputs if outputs else [])
    if not grep:
        lines.append("in nodes() and geonodes(): " + _api_node_text(node))
    return lines, tail


def _api_one(rna, prop, live):
    """Lines on one property: all its items, what it is for; of a collection what adds to it."""
    lines = [rna.identifier + "." + _api_prop(prop, live, one=True)]
    if prop.description:
        lines.append("  " + _api_short(prop.description, 200))
    if prop.type == 'COLLECTION':
        owner = live()
        items = getattr(owner, prop.identifier, None) if owner is not None else None
        for func in prop.srna.functions if prop.srna is not None else ():
            lines += _api_function(func, lambda: items, prop.identifier + ".")
        if _api_fixed(prop) is not None:
            lines.append("  items: api " + _api_fixed(prop).identifier)
    return lines


def _api_function(func, live, prefix):
    """Lines on one RNA function: its call, what it does, the items of its enum parameters."""
    enums = []
    lines = [prefix + _api_signature(func, live, enums)]
    if func.description:
        lines.append("  " + _api_short(func.description, 200))
    for name, items in enums:
        lines.append("  {:s}: {:s}".format(name, _api_join(items[:_API_ITEMS_ONE])))
    return lines


def _api_python_one(cls, name, prefix):
    """Lines on a method or property of Blender's own Python, its doc in short."""
    import inspect
    for klass in cls.__mro__:
        if name in vars(klass) and hasattr(klass, "bl_rna"):
            value = vars(klass)[name]
            line = dict(_api_python(klass, klass.bl_rna)).get(name, name)
            doc = inspect.getdoc(getattr(value, "__func__", value)) or ""
            return [prefix + line] + (["  " + _api_short(doc, 200)] if doc else [])
    return None


def _api_path(path, grep):
    """(found, lines, tail) for TYPE.prop.prop: a type, the type a pointer leads to, one
    property or one function. bpy.context. and bpy.data. go by what is there now."""
    parts = path.split(".")
    if parts[0] == "bpy" and len(parts) > 1 and parts[1] in ("context", "data"):
        owner = getattr(bpy, parts[1])
        rna, parts = owner.bl_rna, parts[2:]
    else:
        owner = None
        rna = _api_find_type(parts[0])
        if rna is None:
            return False, ["no type {:s}{:s}; api find TEXT searches names".format(
                parts[0], _api_close(parts[0], _api_type_names()))], []
        parts = parts[1:]
    title = None
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        live = _api_lazy(lambda rna=rna, owner=owner: owner if owner is not None else
                         _api_instance(rna))
        prop = next((prop for prop in _api_props(rna) if prop.identifier == part), None)
        cls = getattr(bpy.types, rna.identifier, None)
        if prop is None:
            func = rna.functions.get(part)
            if func is not None and last:
                return True, _api_function(func, live, rna.identifier + "."), []
            python = _api_python_one(cls, part, rna.identifier + ".") if cls else None
            if python is not None and last:
                return True, python, []
            # bpy.context.object is no property of the context, it is there all the same.
            value = getattr(owner, part, None) if owner is not None else None
            if isinstance(value, bpy.types.bpy_struct):
                rna, owner = value.bl_rna, value
                continue
            if owner is not None and value is None and hasattr(owner, part):
                return False, ["{:s}.{:s} is None now".format(rna.identifier, part)], []
            names = [prop.identifier for prop in rna.properties] + [
                func.identifier for func in rna.functions] + (
                [name for name, _line in _api_python(cls, rna, True)] if cls else [])
            return False, ["no {:s}.{:s}{:s}".format(rna.identifier, part, _api_close(
                part, names))], []
        if prop.type == 'POINTER' or prop.type == 'COLLECTION' and not last:
            if owner is not None:
                owner = getattr(owner, part, None)
                if prop.type == 'COLLECTION':
                    owner = owner[0] if owner is not None and len(owner) else None
            if last:
                title = rna.identifier + "." + part + _api_deprecated(prop)
            # What is there now can be more than the type says: Object.data is a Mesh.
            rna = owner.bl_rna if isinstance(owner, bpy.types.bpy_struct) else _api_fixed(prop)
            if rna is None:
                return False, ["{:s} leads to no type".format(part)], []
            continue
        if not last:
            return False, ["{:s}.{:s} is {:s}, it has no {:s}".format(
                rna.identifier, part, _api_type(prop), parts[index + 1])], []
        return True, _api_one(rna, prop, live), []
    live = _api_lazy(lambda: owner if owner is not None else _api_instance(rna))
    cls = getattr(bpy.types, rna.identifier, None)
    if title is None and cls is not None and issubclass(cls, bpy.types.Node):
        node = _api_node(rna)
        if node is not None:
            return (True, *_api_node_lines(rna, node, grep))
    return (True, *_api_struct(rna, live, grep, _api_title(rna, title)))


def _api_poll(op):
    """Why the operator does not run where `run` runs code, as Blender says when it is called.
    A made-up keyword makes the call fail before the operator runs even when its poll passes
    this time: nothing is done."""
    try:
        op(aif_no_such_property=True)
    except RuntimeError as ex:
        match = re.search(r"\.poll\(\) (.+)", str(ex))
        if match:
            return re.sub(r"^failed, ", "", match.group(1).strip())
    except Exception:  # noqa: BLE001, it has no message for us
        pass
    return "context is incorrect"


def _api_op(name, grep):
    """(found, lines, tail) on an operator: its parameters, without those of the file browser
    that Blender hides (filter_glob ...), and why it does not run here if it does not."""
    name = re.sub(r"^bpy\.ops\.|\(.*\)$", "", name.strip())
    if not name:
        return False, ["api op MODULE.NAME, as wm.obj_export"], []
    op = _api_operator(name)
    if op is None:
        return False, ["no op {:s}{:s}".format(name, _api_close(name, _api_op_names()))], []
    rna = op.get_rna_type()
    title = op.idname_py() + ": " + _api_short(rna.description, 80)
    if not op.poll():
        title += "; poll fails here: " + _api_poll(op)
    # The parameters as a struct, for the enum items that work: its last used values.
    last = _api_lazy(lambda: bpy.context.window_manager.operator_properties_last(
        op.idname_py()))
    props = [prop for prop in _api_props(rna) if not prop.is_hidden and (
        not grep or _api_match(grep, prop.identifier, prop.name))]
    lines = [title]
    for prop in props:
        # A few: all their items and what they are for.
        lines.append(_api_prop(prop, last, one=len(props) <= 3))
        if len(props) <= 3 and prop.description:
            lines.append("  " + _api_short(prop.description, 120))
    if not props:
        lines.append("nothing with {:s} in its name".format(grep) if grep else "no parameters")
    return True, lines, []


def _api_new_nodes():
    """(type name, node) of a new node of every node type, each removed after it was used."""
    for name in _api_type_names():
        cls = getattr(bpy.types, name)
        node = _api_node(cls.bl_rna) if issubclass(cls, bpy.types.Node) else None
        if node is not None:
            yield name, node
            node.id_data.nodes.remove(node)


def _api_find(text):
    """(found, lines, tail): the properties, sockets of nodes, functions, types and operators
    with the text in their name. The same name first, then those that start with it. A property
    is named where it is defined, not again in every type that inherits it."""
    word = text.strip().lower().replace(" ", "_")
    if not word:
        return False, ["api find TEXT: names of properties, sockets, types and ops with TEXT"], []
    hits, names = [], set()

    def hit(full, short, kind, line):
        """A hit when the name has the word; line() makes its line only then."""
        # Type.name with a dot in the text, else the name alone: fcurves is no hit in
        # FCurveSample.co.
        name = (full if "." in word else short).lower().replace(" ", "_")
        names.add(short)
        if word in name:
            hits.append((0 if word == name else 1 if name.startswith(word) else 2, kind, line()))

    for type_name in _api_type_names():
        cls = getattr(bpy.types, type_name)
        rna = cls.bl_rna
        base = rna.base
        hit(type_name, type_name, 3, lambda: "type " + type_name)
        for prop in _api_props(rna):
            if not (base and prop.identifier in base.properties):
                full = type_name + "." + prop.identifier
                hit(full, prop.identifier, 0, lambda: full + ": " + _api_type(prop) +
                    _api_deprecated(prop, True))
        for func in rna.functions:
            if base is None or func.identifier not in base.functions:
                full = type_name + "." + func.identifier
                hit(full, func.identifier, 2, lambda: full + "()")
        for name, _line in _api_python(cls, rna):
            full = type_name + "." + name
            hit(full, name, 2, lambda: full + " (python)")
    # The names of sockets are what code of the agent gets wrong most: Emission Color.
    for type_name, node in _api_new_nodes():
        for side, sockets in (("input", node.inputs), ("output", node.outputs)):
            for socket in sockets:
                hit(type_name + "." + socket.name, socket.name, 1, lambda: "{:s} {:s} {:s}: {:s}"
                    .format(type_name, side, socket.name,
                            socket.bl_idname.replace("NodeSocket", "", 1)))
    for name in _api_op_names():
        hit(name, name.split(".")[1], 4, lambda: "op " + name)
    if not hits:
        return False, ["nothing has {:s} in its name{:s}".format(
            text.strip(), _api_close(word, sorted(names)))], []
    return True, list(dict.fromkeys(line for _rank, _kind, line in sorted(hits))), []


def _api_cut(lines, tail, full, limit, hint):
    """The lines as one text, cut after `limit` lines or _API_CHARS characters, with how many
    lines were left out. The tail lines come last, always."""
    if full:
        return "\n".join(lines + tail)
    kept, size = [], sum(len(line) + 1 for line in tail)
    for line in lines:
        if len(kept) >= limit or size + len(line) > _API_CHARS:
            break
        kept.append(line)
        size += len(line) + 1
    if len(kept) < len(lines):
        kept.append("... {:d} more lines: {:s}".format(len(lines) - len(kept), hint))
    return "\n".join(kept + tail)


def aif_api(words, grep=None, full=False):
    """The answer of `client.py api`: [found, text].

    words: [TYPE.PROP], [node type], ["op", "module.name"] or ["find", TEXT ...]."""
    words = [word for word in words if word]
    grep = grep.strip().lower() if grep else None
    limit, hint = _API_LINES, "--grep TEXT or --full"
    before = _api_ids()
    try:
        if not words:
            found, lines, tail = False, ["api TYPE[.PROP], api op MODULE.NAME, api find TEXT"], []
        elif words[0] == "find":
            found, lines, tail = _api_find(" ".join(words[1:]))
            limit, hint = 30, "a longer TEXT, or --full"
        elif words[0] == "op":
            found, lines, tail = _api_op(" ".join(words[1:]), grep)
        elif words[0] == "examples":
            found, lines, tail = _api_examples(" ".join(words[1:]))
            limit = 40
        elif words[0].startswith("bpy.ops.") or _api_operator(words[0]) is not None:
            found, lines, tail = _api_op(words[0], grep)
        else:
            path = ".".join(words)
            path = path[len("bpy.types."):] if path.startswith("bpy.types.") else path
            found, lines, tail = _api_path(path, grep)
        return [found, _api_cut(lines, tail, full, limit, hint)]
    finally:
        _api_cleanup(before)
